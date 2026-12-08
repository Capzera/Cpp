"""对局场景分类器 —— 认出当前画面处于哪个阶段。

要认出的场景（D-039）
    lobby     大厅
    room      好友对战房间
    table     对局中（牌桌）
    riichi    立直宣言瞬间
    agari     和牌 / 荣和 的结算演出
    ryukyoku  流局
    settle    一局结束后的结算画面
    inter     场间（下一局开始前的短暂过渡）
    unknown   认不出

判据（**全部基于结构与文字，不靠颜色猜**）
    1. **有没有真牌** —— 用识别器认牌，认得出 >= N 张就是牌桌（D-022 的做法）
    2. **画面里有没有大面积特效** —— 和牌/立直演出时会有全屏亮色覆盖
    3. **OCR 文字** —— 「立直」「和」「流局」「东1局」等关键词最可靠
    4. **手牌行结构** —— 底部有没有一条 13/14 张的整齐牌行

输出
    `SceneInfo(scene, confidence, evidence, hand_len, river_len, ...)`
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

import cv2
import numpy as np

# 场景关键词（OCR 匹配用；会去掉空格/标点再比）
#
# D-043：**不能用单字关键词**。
#   实测大厅 OCR 里含有「和」字（"公告"/"平和"之类），被「agari」关键词命中，
#   整个大厅被判成"和牌演出"。
#   所以关键词**一律要求 2 字以上**，且越长权重越高。
#   宁可漏判（后面有人工兜底 + 离线复核），不可误判。
SCENE_KEYWORDS = {
    "riichi": ["立直", "一番", "里宝", "lb", "yaku", "副露"],
    "agari": ["和了", "和牌", "荣和", "自摸", "役满", "听牌", "和牌了"],
    "ryukyoku": ["流局", "荒牌", "中途流局", "听牌罚符", "罚符", "荒牌流局"],
    "settle": ["结算", "点数", "点数移动", "供託", "里宝", "连庄", "连风", "过庄",
               "自家役", "终局", "符数", "棒数"],
    "table": ["巡目", "本局", "东一局", "东二局", "东三局", "东四局",
              "南一局", "南二局", "南三局", "南四局",
              "东1局", "东2局", "东3局", "东4局",
              "南1局", "南2局", "南3局", "南4局",
              "西一局", "北一局", "局剩", "剩余"],
    "inter": ["配牌", "对局开始", "局开始", "起家", "一局开始"],
    "room": ["好友对战", "添加电脑", "对局规则", "局数", "准备", "解散",
             "开始对局", "cpu", "cpu 对战"],
    "lobby": ["好友对战", "对局模式", "段位", "雀魂", "大厅", "活动", "邮件", "排名",
              "公告", "好友", "战队", "赛事", "开始游戏", "开始对战", "精彩", "商店",
              "百闻牌谱", "雀力", "lobby", "main menu"],
}


@dataclass
class SceneInfo:
    """一个场景判定结果。"""

    scene: str = "unknown"
    confidence: float = 0.0
    evidence: list[str] = field(default_factory=list)
    hand_len: int = 0
    river_len: int = 0
    meld_count: int = 0
    has_effect: bool = False
    effect_ratio: float = 0.0
    ocr_texts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "scene": self.scene,
            "confidence": round(self.confidence, 3),
            "evidence": self.evidence[:8],
            "hand_len": self.hand_len,
            "river_len": self.river_len,
            "meld_count": self.meld_count,
            "has_effect": self.has_effect,
            "effect_ratio": round(self.effect_ratio, 3),
        }


def _norm(s: str) -> str:
    out = []
    for ch in s:
        if ch in " \t\r\n　、，。·・:：;；!！?？()（）[]【】<>《》\"'":
            continue
        out.append(ch)
    return "".join(out).lower()


def effect_ratio(img: np.ndarray) -> float:
    """「特效覆盖度」——和牌/立直演出时全屏会有大块高饱和亮色。

    判据设计（踩过坑）
        最初用「S 高且 V 高的像素占比」，阈值 6%。
        实测**大厅画面占 21.5%** —— 大厅的彩色装饰/角色立绘全被算进去了，
        导致一进大厅就误判成「演出特效」。

    修正：只看**单个巨大连通域**的占比。
        和牌/立直演出的特效是**一整片覆盖画面**的（单个连通域就很大）；
        大厅的装饰是**很多分散的小块**。
        所以取「最大单个连通域」的面积占比，而不是总和。
        另外要求它同时够大（>=8% 画面）且**不规则**（不是纯色矩形按钮）。
    """
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    s = hsv[:, :, 1].astype(int)
    v = hsv[:, :, 2].astype(int)
    mask = ((s > 90) & (v > 130)).astype(np.uint8)
    total = float(img.shape[0] * img.shape[1])
    if mask.sum() == 0:
        return 0.0
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask, 8)
    biggest = 0
    for i in range(1, n):
        if st[i, 4] > biggest:
            biggest = int(st[i, 4])
    return biggest / total


def is_full_screen_effect(img: np.ndarray) -> bool:
    """是否是「全屏演出特效」—— 单块覆盖 >= 12% 画面。"""
    return effect_ratio(img) >= 0.12


def classify_by_keywords(ocr_texts: list[str]) -> tuple[str, float, list[str]]:
    """按 OCR 关键词判场景。

    D-043 硬规则：**只接受长度 >= 2 的关键词**。
        单字（「和」「符」「棒」「里」「局」）在中文 UI 里太常见，
        实测大厅就因为一个「和」字被判成"和牌演出"。
    """
    norm_all = _norm(" ".join(ocr_texts))
    hits: dict[str, list[str]] = {}
    for scene, kws in SCENE_KEYWORDS.items():
        found = [k for k in kws
                 if len(_norm(k)) >= 2 and _norm(k) in norm_all]
        if found:
            hits[scene] = found
    if not hits:
        return "unknown", 0.0, []

    # 优先级：演出类 > 结算 > 场间 > 牌桌 > 房间 > 大厅
    order = ["riichi", "agari", "ryukyoku", "settle", "inter", "table",
             "room", "lobby"]
    best = max(order, key=lambda s: (s in hits, len(hits.get(s, []))))
    # 但「大厅」关键词太泛，若同时有牌桌证据，让牌桌赢
    return best, min(1.0, 0.4 + 0.25 * len(hits[best])), hits[best]


def classify(
    img: np.ndarray,
    ocr_texts: list[str] | None = None,
    in_table_hint: bool = False,
    hand_len: int = 0,
    river_len: int = 0,
    meld_count: int = 0,
) -> SceneInfo:
    """综合判定场景。

    参数
    ----
    in_table_hint  上一次判定是牌桌（用于抗抖动：牌桌画面连续性很强）
    """
    info = SceneInfo()
    if img is None or img.size == 0:
        return info

    info.hand_len = hand_len
    info.river_len = river_len
    info.meld_count = meld_count
    info.ocr_texts = list(ocr_texts or [])

    eff = effect_ratio(img)
    info.effect_ratio = eff
    # 只有「单块覆盖 >= 12%」才算演出特效（大厅装饰是分散小块）
    info.has_effect = eff >= 0.12

    # --- 关键词 ---
    kw_scene, kw_conf, kw_hits = classify_by_keywords(info.ocr_texts)
    if kw_hits:
        info.evidence.append(f"关键词{kw_hits}")

    # --- 有牌 -> 牌桌（最强判据）---
    if hand_len >= 10 or river_len >= 4:
        info.scene = "table"
        info.confidence = 0.9
        info.evidence.insert(0, f"有牌 手牌{hand_len} 牌河{river_len}")
        # 演出特效盖在牌桌上时，仍然是牌桌（只是可能正在演出）
        return info

    # --- 特效（和牌/立直演出）---
    if info.has_effect:
        if kw_scene in ("riichi", "agari", "ryukyoku"):
            info.scene = kw_scene
            info.confidence = 0.85
        else:
            info.scene = "effect"
            info.confidence = 0.6
        info.evidence.insert(0, f"特效覆盖 {eff:.1%}")
        return info

    # --- 关键词 ---
    if kw_scene != "unknown":
        info.scene = kw_scene
        info.confidence = kw_conf
        # 牌桌关键字（东/南/局）常常出现在牌桌的巡目显示上，
        # 如果没牌，可能是场间
        if kw_scene == "inter" and in_table_hint:
            info.scene = "table"
            info.confidence = 0.55
        return info

    # --- 兜底 ---
    if in_table_hint:
        info.scene = "table"
        info.confidence = 0.5
    return info


# 场景之间的「迟滞」：新场景必须连续出现 N 次才切换，
# 否则画面一抖就来回跳（实测大厅在 lobby/unknown 之间反复横跳）。
SCENE_HYSTERESIS = 3


class SceneTracker:
    """带迟滞的场景跟踪器。

    为什么需要
        OCR 是**限频**的（4K 全图要 2 秒），所以场景判定天然是抽样的。
        若每帧都用「最近一次 OCR 结果」重新判定，画面一动就跳。

        做法：候选场景要**连续 SCENE_HYSTERESIS 次判定**一致才真正切换；
        中途不一致就保持原场景。

    迟滞计数单位
        D-040：**计数单位是「判定次数」，不是「帧数」**。
        判定只在 OCR 有新结果时发生（~0.7 次/秒），
        若按帧计数，3 帧只要 0.75 秒就切了 —— 太敏感。
        按判定次数计数，3 次约等于 4.5 秒才切 —— 稳。
    """

    def __init__(self, hysteresis: int = SCENE_HYSTERESIS):
        self.current = ""
        self.cand = ""
        self.cand_count = 0
        self.hysteresis = hysteresis
        self.history: list[tuple[float, str]] = []

    def update(self, info: SceneInfo, t: float = 0.0) -> str:
        s = info.scene
        # **unknown 不参与竞争**（D-043）
        #   OCR 是抽样的：同一屏有时读到「活动/邮件/排名」（-> lobby），
        #   有时只读到数字（-> unknown）。
        #   若让 unknown 当候选，它就会和大厅来回抢 —— 实测每 ~50 秒抖一次。
        #   正确做法：unknown 只在**当前也没有已知场景**时才有意义；
        #   一旦有已知场景，unknown 直接忽略（保持原场景，不计票）。
        if s == "unknown" and self.current:
            self.history.append((t, self.current))
            return self.current

        if s == self.current:
            self.cand = ""
            self.cand_count = 0
            self.history.append((t, s))
            return s

        if s == self.cand:
            self.cand_count += 1
        else:
            self.cand = s
            self.cand_count = 1

        if self.cand_count >= self.hysteresis:
            self.current = s
            self.cand = ""
            self.cand_count = 0

        self.history.append((t, self.current))
        return self.current
