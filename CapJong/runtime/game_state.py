"""对局状态机 —— 把逐帧识别结果整合成稳定的局面。

为什么需要
    单帧识别会抖动：切牌动画、摸牌动画、副露出现/消失、立直牌翻转。
    直接拿单帧结果喂给 AI 会导致建议乱跳。
    状态机的职责：**跨帧融合**，只在局面真正变化时更新。

核心机制
    1. **事件抽取**：从一帧里抽"发生了什么"
       - 河里多了一张牌 -> 某家打出了 X
       - 手牌数从 13 -> 14 -> 摸牌
       - 手牌数从 14 -> 13 -> 打牌
       - 副露区变了 -> 吃/碰/杠
       - 宝牌指示变了 -> 换巡
    2. **合法性校验**：用麻将规则过滤不可能的事件
       - 每家最多 18 张牌（副露后）
       - 一巡内每人打 1 张
       - 4 张相同不能摸/打（除非暗杠）
    3. **状态提交**：连续 N 帧一致才提交新状态（防动画抖动）

输出
    `GameState` —— 一个可以直接喂给 libriichi 的自摸/打牌局面
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

# tile_id -> 牌名
from templates import ID37_TO_TILE as tile_id_to_name, TILE_TO_ID37 as name_to_tile_id


class Seat(str, Enum):
    """座位。相对我方（画面下方）的方位。"""

    SELF = "self"
    RIGHT = "right"   # 下家
    AWAY = "away"     # 对家
    LEFT = "left"     # 上家


SEAT_ORDER = [Seat.SELF, Seat.RIGHT, Seat.AWAY, Seat.LEFT]

# 区域名 -> 座位
REGION_SEAT = {
    "river_self": Seat.SELF,
    "river_right": Seat.RIGHT,
    "river_away": Seat.AWAY,
    "river_left": Seat.LEFT,
}
SEAT_REGION = {v: k for k, v in REGION_SEAT.items()}


class Phase(str, Enum):
    """对局阶段。"""

    LOBBY = "lobby"
    DEALING = "dealing"       # 发牌
    PLAYING = "playing"       # 正常进行
    DRAWING = "drawing"       # 摸牌动画中
    CALLING = "calling"       # 鸣牌（吃碰杠立直和）询问中
    SETTLE = "settle"         # 结算画面
    UNKNOWN = "unknown"


@dataclass
class Meld:
    """一组副露（吃/碰/杠）。"""

    type: str  # chi / pon / kan
    tiles: list[str]  # 包含副露的牌（碰/杠是 3-4 张，吃是 3 张）
    called_tile: str = ""  # 从别人手里吃/碰来的那张
    seat: Seat = Seat.SELF

    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "tiles": self.tiles,
            "called_tile": self.called_tile,
            "seat": self.seat.value,
        }


@dataclass
class GameState:
    """一个稳定的对局局面。"""

    phase: Phase = Phase.UNKNOWN
    turn: Seat = Seat.SELF
    hand: list[str] = field(default_factory=list)      # 我方手牌（13 或 14 张）
    opening_deal: bool = False
    drawn: str = ""                                    # 刚摸到的牌
    rivers: dict[Seat, list[str]] = field(default_factory=dict)
    melds: dict[Seat, list[Meld]] = field(default_factory=dict)
    dora_indicators: list[str] = field(default_factory=list)
    riichi: dict[Seat, bool] = field(default_factory=dict)
    scores: dict[Seat, int] = field(default_factory=dict)
    turn_count: int = 0
    last_update: float = 0.0
    #: 局标识（场/局/本场棒）—— 用于检测「新的一局」并重置推理状态
    chang: int = 0
    ju: int = 0
    ben: int = 0

    @property
    def round_key(self) -> tuple[int, int, int]:
        """本局的唯一标识。变化即表示新的一局开始。"""
        return (self.chang, self.ju, self.ben)

    def to_dict(self) -> dict:
        return {
            "phase": self.phase.value,
            "turn": self.turn.value,
            "hand": self.hand,
            "drawn": self.drawn,
            "rivers": {k.value: v for k, v in self.rivers.items()},
            "melds": {k.value: [m.to_dict() for m in v] for k, v in self.melds.items()},
            "dora_indicators": self.dora_indicators,
            "riichi": {k.value: v for k, v in self.riichi.items()},
            "scores": {k.value: v for k, v in self.scores.items()},
            "turn_count": self.turn_count,
            "round_key": list(self.round_key),
        }

    @property
    def is_my_turn(self) -> bool:
        return self.turn == Seat.SELF

    def all_discards(self) -> list[str]:
        out: list[str] = []
        for seat in SEAT_ORDER:
            out.extend(self.rivers.get(seat, []))
        return out

    def unseen_count(self, name: str) -> int:
        """某种牌还有几张没被看到（手里 + 副露 + 牌河）。"""
        total = 4 if name[0] in "123456789" and name[1] in "mps" else 4
        seen = 0
        seen += sum(1 for t in self.hand if t == name)
        seen += sum(1 for t in self.rivers.get(Seat.SELF, []) if t == name)
        for seat in SEAT_ORDER:
            for m in self.melds.get(seat, []):
                seen += sum(1 for t in m.tiles if t == name)
        for seat in (Seat.RIGHT, Seat.AWAY, Seat.LEFT):
            seen += sum(1 for t in self.rivers.get(seat, []) if t == name)
        return max(0, total - seen)


def count_tiles(tiles: list[str]) -> dict[str, int]:
    """统计牌数。赤宝牌按其本体计入（`0m` 计入 `5m` 的 4 张里）。"""
    out: dict[str, int] = {}
    for t in tiles:
        key = t
        if t.startswith("0"):
            key = "5" + t[1]
        out[key] = out.get(key, 0) + 1
    return out


def is_legal_hand(tiles: list[str]) -> bool:
    """检查手牌合法性。

    张数必须是 3n+1（13/16 张）或 3n+2（14/17 张），
    且同一种牌不超过 4 张。
    """
    n = len(tiles)
    if n % 3 not in (1, 2):
        return False
    cnt = count_tiles(tiles)
    return all(v <= 4 for v in cnt.values())


def tiles_to_ids(tiles: list[str]) -> list[int]:
    """牌名 -> tile_id 列表（赤宝牌 34/35/36）。"""
    RED = {"0m": 34, "0p": 35, "0s": 36}
    out = []
    for t in tiles:
        if t in RED:
            out.append(RED[t])
        else:
            out.append(name_to_tile_id(t))
    return out


class StateTracker:
    """跨帧融合，维护一个稳定的 `GameState`。"""

    # 连续多少帧一致才提交
    CONFIRM_FRAMES = 3

    def __init__(self):
        self.state = GameState()
        self._pending: dict = {}
        self._pending_count = 0
        self._last_hand_len = 0
        self._last_river_lens = {s: 0 for s in SEAT_ORDER}
        self.in_table = False

    # ---------- 主入口 ----------
    def update(self, reading) -> GameState:
        """喂入一帧的 `TableReading`，返回最新的稳定状态。"""
        snapshot = self._snapshot(reading)

        # 不是有效局面（大厅/菜单/结算画面）-> 不进入牌桌状态
        if not self._looks_like_table(snapshot):
            self.in_table = False
            self._pending = {}
            self._pending_count = 0
            return self.state

        if self._pending == snapshot:
            self._pending_count += 1
        else:
            self._pending = snapshot
            self._pending_count = 1

        # 第一帧直接提交（建立基线），之后要连续确认
        need = 1 if not self.in_table else self.CONFIRM_FRAMES
        if self._pending_count >= need:
            self._commit(snapshot)
            self.in_table = True
        return self.state

    # ---------- 有效性 ----------
    def _looks_like_table(self, snap: dict) -> bool:
        """判断这一帧是否像"牌桌画面"。

        判据：手牌张数合理（13/14/16/17），或至少有一条牌河有牌。
        大厅/菜单画面不会有这些。
        """
        n = len(snap.get("hand", []))
        if n in (13, 14, 16, 17):
            return True
        for v in snap.get("rivers", {}).values():
            if v:
                return True
        return False

    # ---------- 内部 ----------
    def _snapshot(self, reading) -> dict:
        """把一帧抽成可比对的快照。"""
        hand = [t.name for t in reading.hand]
        snap: dict = {"hand": hand}
        snap["rivers"] = {}
        for region, seat in REGION_SEAT.items():
            snap["rivers"][seat.value] = [t.name for t in reading.rivers.get(region, [])]
        snap["melds"] = {}
        for region, seat in (
            ("meld_self", Seat.SELF),
            ("meld_right", Seat.RIGHT),
            ("meld_away", Seat.AWAY),
            ("meld_left", Seat.LEFT),
        ):
            snap["melds"][seat.value] = [t.name for t in reading.melds.get(region, [])]
        snap["dora"] = [t.name for t in reading.dora]
        return snap

    def _commit(self, snap: dict):
        """把快照应用到状态上，同时推导事件。"""
        prev = self.state
        new = GameState(
            phase=prev.phase if prev.phase != Phase.UNKNOWN else Phase.PLAYING,
            turn=prev.turn,
            hand=list(snap["hand"]),
            drawn=prev.drawn,
            rivers={Seat(k): list(v) for k, v in snap["rivers"].items()},
            dora_indicators=list(snap["dora"]),
            riichi=dict(prev.riichi),
            scores=dict(prev.scores),
            turn_count=prev.turn_count,
        )

        # 手牌 13 -> 14：摸牌
        if len(new.hand) == 14 and len(prev.hand) == 13:
            new.drawn = new.hand[-1]
            new.turn = Seat.SELF
        elif len(new.hand) == 13 and len(prev.hand) == 14:
            new.drawn = ""
            new.turn = Seat.RIGHT
            new.turn_count += 1

        # 副露
        for k, v in snap["melds"].items():
            seat = Seat(k)
            prev_tiles = {t for m in prev.melds.get(seat, []) for t in m.tiles}
            cur = list(v)
            if cur and not prev_tiles:
                new.melds[seat] = [Meld(type="unknown", tiles=cur, seat=seat)]

        self.state = new
        self._last_hand_len = len(new.hand)
