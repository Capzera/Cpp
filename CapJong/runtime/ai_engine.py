"""M3 决策引擎 —— 用 Mortal v4 权重做推理，产出打牌建议。

流程
    GameState -> libriichi 观测向量 -> Mortal -> Q 值 -> Top-N 打牌建议

动作空间（ACTION_SPACE = 46，来自 `libriichi/src/state/obs_repr.rs`）
    0  - 33  : 弃牌，索引 = tile_id（0=1m ... 33=7z）
    34 - 36  : 弃牌，索引 = 赤宝牌 tile_id（34=0m / 35=0p / 36=0s）
    37       : 立直
    38 - 40  : 吃（上/中/下）
    41       : 碰
    42       : 杠（暗杠/大明杠/加杠）
    43       : 和牌（自摸/荣和）
    44       : 流局（九莲宝灯等）
    45       : 跳过（不鸣牌）  == ACTION_SPACE - 1

    注意：**弃牌用的是 tile_id 本身当索引**，不是"10 + tile_id"，
    赤宝牌占 34/35/36 三位。之前写成 10+ 是错的。

置信度
    Q 值不是胜率。取 softmax(Q / T) 得到可解释的相对偏好分布。
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

import numpy as np

_LIBRIICHI_PATH = r"D:\CapJongData\mortal-src\target\release"
_MORTAL_SRC = r"D:\CapJongData\mortal-src"
for p in (_LIBRIICHI_PATH, _MORTAL_SRC):
    if p not in sys.path:
        sys.path.insert(0, p)

import torch  # noqa: E402

from libriichi.consts import ACTION_SPACE  # noqa: E402

# 动作索引常量
ACT_RIICHI = 37
ACT_CHI_LOW = 38
ACT_CHI_MID = 39
ACT_CHI_HIGH = 40
ACT_PON = 41
ACT_KAN = 42
ACT_AGARI = 43
ACT_RYUKYOKU = 44
ACT_PASS = 45

RED_IDS = (34, 35, 36)

DEFAULT_MODEL = r"D:\CapJongData\models\mortal_298k.pth"

# 小苏菲 / 雀魂大教练 的权重（**Mortal 同格式**，但顶层键名不同，见 D-054）
SUPHX_MODELS = {
    "4p_ms": r"D:\CapJongData\models\suphx_【小苏菲】X【微软研究院】限时联动四麻模型.pth",
    "4p_bc": r"D:\CapJongData\models\suphx_【雀魂大教练】X【小苏菲】限时联动四麻模型.pth",
}
# 三麻模型（obs 通道 622，与四麻不兼容，暂缓 —— 见 D-054）
SUPHX_MODEL_3P = r"D:\CapJongData\models\suphx_【雀魂大教练】X【小苏菲】限时联动三麻模型.pth"

# tile_id -> 牌名
_TILE_NAMES = (
    [f"{i}m" for i in range(1, 10)]
    + [f"{i}p" for i in range(1, 10)]
    + [f"{i}s" for i in range(1, 10)]
    + ["1z", "2z", "3z", "4z", "5z", "6z", "7z"]
    + ["0m", "0p", "0s"]
)


def tile_id_to_name(tile_id: int) -> str:
    return _TILE_NAMES[tile_id]


@dataclass
class Recommendation:
    """一条建议。"""

    tile_id: int
    name: str
    q: float
    prob: float
    is_red: bool = False

    def to_dict(self) -> dict:
        return {
            "tile_id": self.tile_id,
            "name": self.name,
            "q": round(self.q, 5),
            "prob": round(self.prob, 5),
            "is_red": self.is_red,
        }


@dataclass
class Decision:
    """一次完整决策。"""

    kind: str = "none"  # discard / riichi / tsumo / ron / call / none
    recommendations: list[Recommendation] = field(default_factory=list)
    shanten: int = 0
    tenpai: bool = False
    waits: list[str] = field(default_factory=list)
    note: str = ""
    action_id: int | None = None
    action: str = ""
    action_candidates: list[dict] = field(default_factory=list)
    riichi_recommendations: list[Recommendation] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "recommendations": [r.to_dict() for r in self.recommendations],
            "shanten": self.shanten,
            "tenpai": self.tenpai,
            "waits": self.waits,
            "note": self.note,
            "action_id": self.action_id,
            "action": self.action,
            "action_candidates": self.action_candidates,
            "riichi_recommendations": [r.to_dict() for r in self.riichi_recommendations],
        }


class MortalEngine:
    """封装 Mortal v4 推理。

    **支持两种权重格式（D-054）**
    ```
    A) 官方 Mortal 格式（mortal-298k）:
        { 'mortal': Brain.state_dict(), 'current_dqn': DQN.state_dict(),
          'config': {'control': {'version': 4},
                     'resnet': {'conv_channels': 192, 'num_blocks': 40}} }

    B) 小苏菲 / 雀魂大教练 格式:
        { 'yakuman': Brain.state_dict(), 'current_dqn': DQN.state_dict(),
          'yaku_config': {'control': {'version': 3},
                          'resnet': {'conv_channels': 64, 'num_blocks': 12}} }
    ```
    两者加载后**完全等价** —— 同一套 `Brain` / `DQN` 架构。
    """

    def __init__(
        self,
        model_path: str = DEFAULT_MODEL,
        device: str = "cuda",
        version: int | None = None,
        temperature: float = 0.5,
    ):
        from mortal.model import Brain, DQN

        self.device = torch.device(device if torch.cuda.is_available() else "cpu")
        self.temperature = temperature
        self.model_path = model_path

        ckpt = torch.load(model_path, map_location="cpu", weights_only=False)

        # ---- 识别格式，取出 (brain_weights, dqn_weights, version, resnet_cfg) ----
        if "yakuman" in ckpt:
            # B) 小苏菲格式
            brain_w = ckpt["yakuman"]
            yc = ckpt.get("yaku_config", {})
            version = version or yc.get("control", {}).get("version", 3)
            resnet_cfg = yc.get("resnet", {})
        else:
            # A) 官方 Mortal 格式
            brain_w = ckpt["mortal"]
            cfg = ckpt.get("config", {})
            version = version or cfg.get("control", {}).get("version", 4)
            resnet_cfg = cfg.get("resnet", {})

        self.version = version
        self.config = {"control": {"version": version}, "resnet": resnet_cfg}
        conv_channels = resnet_cfg.get("conv_channels", 192)
        num_blocks = resnet_cfg.get("num_blocks", 40)

        self.brain = Brain(
            conv_channels=conv_channels,
            num_blocks=num_blocks,
            is_oracle=False,
            version=version,
        )
        self.dqn = DQN(version=version)

        self.brain.load_state_dict(brain_w)
        self.dqn.load_state_dict(ckpt["current_dqn"])
        self.brain.to(self.device).eval()
        self.dqn.to(self.device).eval()

    @classmethod
    def best(cls, device: str = "cuda", prefer: str = "suphx") -> "MortalEngine":
        """挑一个可用的模型来加载。

        `prefer="suphx"` -> 小苏菲权重优先（训练数据更新、更贴近雀魂）
        `prefer="mortal"` -> 官方 mortal-298k 优先
        """
        order = (
            [SUPHX_MODELS["4p_ms"], SUPHX_MODELS["4p_bc"], DEFAULT_MODEL]
            if prefer == "suphx"
            else [DEFAULT_MODEL, SUPHX_MODELS["4p_ms"], SUPHX_MODELS["4p_bc"]]
        )
        last = None
        for p in order:
            if not os.path.exists(p):
                continue
            try:
                e = cls(p, device=device)
                print(f"[ai_engine] 已加载 {os.path.basename(p)} "
                      f"(version={e.version})")
                return e
            except Exception as ex:  # noqa: BLE001
                last = ex
                print(f"[ai_engine] {os.path.basename(p)} 加载失败: {ex}")
        raise RuntimeError(f"没有可用模型: {last}")

    @torch.inference_mode()
    def q_values(self, obs: np.ndarray, mask: np.ndarray) -> np.ndarray:
        """算 Q 值。obs: (1012, 34) float32；mask: (46,) bool。"""
        t_obs = torch.as_tensor(np.asarray(obs, dtype=np.float32), device=self.device).unsqueeze(0)
        t_mask = torch.as_tensor(np.asarray(mask, dtype=bool), device=self.device).unsqueeze(0)
        phi = self.brain(t_obs)
        q = self.dqn(phi, t_mask)
        return q[0].detach().cpu().numpy()


def softmax_probs(q: np.ndarray, temperature: float = 0.5) -> np.ndarray:
    """在合法动作上做 softmax。"""
    valid = np.isfinite(q)
    if not valid.any():
        return np.zeros_like(q)
    z = np.where(valid, q, -np.inf) / max(1e-6, temperature)
    z = z - np.nanmax(z[valid])
    e = np.exp(np.clip(z, -60, 0))
    e = np.where(valid, e, 0.0)
    return e / max(1e-9, e.sum())


def build_discard_recommendations(
    engine: MortalEngine,
    state,
    hand_tile_ids: list[int],
    top_n: int = 5,
) -> list[Recommendation]:
    """算出 Top-N 打牌建议。

    mask 由 libriichi 的 `encode_obs` 内部按 `discard_candidates_aka` 生成，
    所以我们不需要自己构造弃牌 mask —— 引擎只会给合法牌打分。

    **D-128：`encode_obs` 的 version 参数必须跟权重一致**
        小苏菲 / 雀魂大教练的权重是 **version 3**（`yaku_config.control.version`），
        官方 Mortal 是 **version 4**。
        传错 version 会走错分支：
        v4 会去取 `single_player_tables`，在非单_player 局面下 `.unwrap()` 崩溃
        （`obs_repr.rs:595 called Option::unwrap() on a None value`）。
        → 一律用 `engine.version`。
    """
    obs_mask = state.encode_obs(engine.version, False)
    obs, mask = obs_mask[0], obs_mask[1]
    q = engine.q_values(obs, mask)

    probs = softmax_probs(q, engine.temperature)

    # 弃牌动作 = 索引 0..36（tile_id 本身）
    cand = []
    for tid in range(37):
        if not mask[tid]:
            continue
        cand.append(
            Recommendation(
                tile_id=tid,
                name=tile_id_to_name(tid),
                q=float(q[tid]),
                prob=float(probs[tid]),
                is_red=tid in RED_IDS,
            )
        )
    cand.sort(key=lambda r: -r.q)

    # 同一"种"牌（普通 5 与赤 5）只保留分最高的那个
    seen: set[str] = set()
    out: list[Recommendation] = []
    for r in cand:
        base = "5" + r.name[1] if r.is_red else r.name
        if base in seen:
            continue
        seen.add(base)
        out.append(r)
        if len(out) >= top_n:
            break
    return out


def _value(obj, name: str, default):
    """Read a PyO3 property or method without confusing either form."""
    value = getattr(obj, name, default)
    return value() if callable(value) else value


def _action_candidates(cans) -> list[dict]:
    """Expose every legal non-discard action, not just a generic call flag."""
    out = []
    for attr, action_id, kind, label in (
        ("can_chi_low", ACT_CHI_LOW, "chi", "吃（低）"),
        ("can_chi_mid", ACT_CHI_MID, "chi", "吃（中）"),
        ("can_chi_high", ACT_CHI_HIGH, "chi", "吃（高）"),
        ("can_pon", ACT_PON, "pon", "碰"),
        ("can_daiminkan", ACT_KAN, "kan", "大明杠"),
        ("can_kakan", ACT_KAN, "kan", "加杠"),
        ("can_ankan", ACT_KAN, "kan", "暗杠"),
        ("can_riichi", ACT_RIICHI, "riichi", "立直"),
        ("can_tsumo_agari", ACT_AGARI, "tsumo", "自摸"),
        ("can_ron_agari", ACT_AGARI, "ron", "荣和"),
        ("can_ryukyoku", ACT_RYUKYOKU, "ryukyoku", "九种九牌流局"),
    ):
        if getattr(cans, attr, False):
            out.append({"action_id": action_id, "action": kind, "label": label})
    if getattr(cans, "can_pass", False) or any(x["action"] in {"chi", "pon", "ron"} or x["label"] == "大明杠" for x in out):
        out.append({"action_id": ACT_PASS, "action": "pass", "label": "跳过"})
    return out


def build_decision(engine: MortalEngine, state, hand_tile_ids: list[int], riichi_state=None) -> Decision:
    """综合出一次决策，保留 libriichi 的精确合法动作集合。"""
    cans = state.last_cans
    shanten = int(_value(state, "real_time_shanten", _value(state, "shanten", 0)))
    waits = [tile_id_to_name(i) for i, w in enumerate(state.waits) if w]
    tenpai = shanten == 0 and bool(waits)
    actions = _action_candidates(cans)
    obs, mask = state.encode_obs(engine.version, False)[:2]
    legal = np.flatnonzero(mask)
    if not len(legal):
        return Decision("none", shanten=shanten, tenpai=tenpai, waits=waits,
                        note="等待对手行动")
    q = engine.q_values(obs, mask)
    probs = softmax_probs(q, engine.temperature)
    # Use the SAME Q vector for discards and all special actions. Never turn
    # an available action into a recommendation just because it exists.
    ranked = []
    for tid in legal:
        tid = int(tid)
        if tid < 37:
            ranked.append({"action_id": tid, "action": "discard", "label": "切 " + tile_id_to_name(tid)})
        else:
            matches = [a for a in actions if a["action_id"] == tid]
            if not matches:
                raise ValueError(f"Legal action {tid} has no display mapping")
            ranked.extend(dict(a) for a in matches)
    for action in ranked:
        idx = action["action_id"]
        action["q"] = float(q[idx])
        action["prob"] = float(probs[idx])
    ranked.sort(key=lambda a: -a["q"])
    recs = [Recommendation(a["action_id"], tile_id_to_name(a["action_id"]),
                           a["q"], a["prob"], a["action_id"] in RED_IDS)
            for a in ranked if a["action"] == "discard"][:5]
    best = ranked[0]
    kind = best["action"]
    note = "建议" + best["label"]
    if kind == "kan":
        candidates = []
        for attr in ("ankan_candidates", "kakan_candidates"):
            for tile in _value(state, attr, []):
                candidates.append(str(tile))
        if candidates:
            note += "：" + " / ".join(candidates)
        if len(candidates) > 1:
            note += "（多个杠牌候选尚未细分评分）"
    riichi_recs = []
    if kind == "riichi" and riichi_state is not None:
        branch = riichi_state()
        riichi_recs = build_discard_recommendations(engine, branch, hand_tile_ids)
        if riichi_recs:
            note = "建议立直 → 切 " + riichi_recs[0].name
    return Decision(kind, recommendations=recs if kind == "discard" else [],
                    shanten=shanten, tenpai=tenpai, waits=waits, note=note,
                    action_id=best["action_id"], action=kind, action_candidates=ranked,
                    riichi_recommendations=riichi_recs)
