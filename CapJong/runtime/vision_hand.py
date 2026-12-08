"""我方手牌分割 + 识别（视觉层主链路，D-109）。

**实测几何（4K 3840x2160，2026-12-08 实战录制）**
    | 项 | 像素 | 比例 |
    |---|---|---|
    | 手牌行 y 起点 | 1860 | 0.861 |
    | 手牌行 y 终点 | 2145 | 0.993 |
    | 单张牌宽 | ~190 | 0.0495 |
    | 手牌 x 范围 | 446..2905 | **居中，随副露变化** |

    ⚠️ **修正 D-048 的旧结论**
        旧标注写「手牌行 y: 0.75~0.96」，那是**牌河**的区域，
        真正的手牌行在 **y=0.861~0.993**（贴着画面下沿）。
        旧 ROI 把牌河切成了手牌 —— 这就是识别一直全错的原因。

**分割策略**
    1. 在 y=0.84~0.99 的带内做**行投影**，找手牌行的上下边界
       （手牌行是「整行几乎全是米白」的极值带）
    2. 在该行内做**列投影** -> 暗缝切分
       （注意：牌与牌**紧贴**，暗缝很窄甚至没有 ->
        改用**等距周期** + 列投影的谷值定位）
    3. 每张牌裁出来后，用 `TileMatcher` 识别

**只读。**
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

#: 手牌行的可能 y 范围（4K 实测 1860/2160=0.861 ~ 2145/2160=0.993）
HAND_Y = (0.845, 0.995)

#: 单张牌宽占画面宽的比例（4K 实测 190/3840=0.0495）
TILE_W_FRAC = 0.0495

#: 手牌行在带内的行投影阈值（相对）
ROW_BRIGHT_FRAC = 0.55


@dataclass
class TileHit:
    name: str = ""
    x: int = 0
    y: int = 0
    w: int = 0
    h: int = 0
    score: float = 0.0
    margin: float = 0.0

    @property
    def rect(self) -> tuple[int, int, int, int]:
        return (self.x, self.y, self.w, self.h)


@dataclass
class HandReading:
    tiles: list[TileHit] = field(default_factory=list)
    ok: bool = False
    note: str = ""
    row: tuple[int, int] = (0, 0)     # 手牌行的 y 范围

    @property
    def names(self) -> list[str]:
        return [t.name for t in self.tiles]

    def as_text(self) -> str:
        return " ".join(self.names)


def _gray(img: np.ndarray) -> np.ndarray:
    if img.ndim == 3:
        return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return img


def find_hand_row(gray: np.ndarray) -> tuple[int, int] | None:
    """在手牌候选带里找出真正的手牌行（y0, y1）。"""
    H, W = gray.shape[:2]
    y0 = int(H * HAND_Y[0])
    y1 = int(H * HAND_Y[1])
    band = gray[y0:y1, :]
    if band.size == 0:
        return None
    bright = (band > 150).sum(axis=1)
    thr = bright.max() * ROW_BRIGHT_FRAC
    rows = np.where(bright > thr)[0]
    if len(rows) == 0:
        return None
    # 取最长的连续段
    best = (0, 0)
    s = rows[0]
    for a, b in zip(rows, rows[1:]):
        if b - a > 3:
            if b - s > best[1] - best[0]:
                best = (s, b)
            s = b
    if rows[-1] - s > best[1] - best[0]:
        best = (s, rows[-1])
    if best[1] - best[0] < H * 0.02:
        return None
    return (y0 + int(best[0]), y0 + int(best[1]) + 1)


def find_hand_span(gray: np.ndarray, row: tuple[int, int]) \
        -> tuple[int, int] | None:
    """在手牌行内找左右边界。

    **实测（D-109）**：手牌是一整排**紧贴**的牌，
    牌间只有**个别**零列（不是每张牌都有），
    所以不能用「亮段」切边界 —— 必须用**最左/最右的亮列**。
    """
    y0, y1 = row
    band = gray[y0:y1, :]
    col = (band > 150).sum(axis=0)
    W = gray.shape[1]
    thr = max(2.0, col.max() * 0.20)
    on = col > thr
    if on.sum() < W * 0.03:
        return None
    # 最左 / 最右的亮列，允许中间有短空洞
    idx = np.where(on)[0]
    a, b = int(idx.min()), int(idx.max()) + 1
    if b - a < W * 0.05:
        return None
    return (a, b)


def split_tiles(gray: np.ndarray, row: tuple[int, int],
                span: tuple[int, int]) -> list[tuple[int, int, int, int]]:
    """把手牌行切成单张牌。

    **实测（D-109）**：4K 实战帧里，牌与牌之间存在**完全为零**的列
    （整列没有任何米白像素），因为牌之间有暗缝/桌布。
    例：x=632, x=824 处 col 值为 0。

    所以切分用**零列**作为硬边界；找不到零列时退回到**局部低谷**。
    """
    y0, y1 = row
    x0, x1 = span
    band = gray[y0:y1, x0:x1]
    col = (band > 150).sum(axis=0).astype(np.float32)
    n = len(col)
    if n < 20:
        return []

    # --- 1) 硬边界：整列 0 亮像素 ---
    zero = np.where(col <= 1)[0]
    hard = []
    if len(zero):
        s = zero[0]
        for a, b in zip(zero, zero[1:]):
            if b - a > 1:
                hard.append((s, a))
                s = b
        hard.append((s, zero[-1] + 1))

    total = x1 - x0
    est_w = total / 13.0
    if est_w < 8:
        est_w = 8

    if hard:
        bounds = [0] + [b for (_, b) in hard] + [n - 1]
    else:
        # --- 2) 退路：列投影局部低谷 ---
        k = max(3, n // 90)
        col_s = np.convolve(col, np.ones(k) / k, mode="same")
        thr = col_s.min() + (col_s.max() - col_s.min()) * 0.30
        valleys = []
        i = 1
        while i < n - 1:
            if col_s[i] < thr and col_s[i] <= col_s[i - 1] and \
                    col_s[i] <= col_s[i + 1]:
                j = i
                while j < n - 1 and col_s[j] < thr:
                    j += 1
                valleys.append((i + j - 1) // 2)
                i = j
            else:
                i += 1
        bounds = [0] + valleys + [n - 1]

    # 合并太近的边界
    clean = [bounds[0]]
    for b in bounds[1:]:
        if b - clean[-1] >= est_w * 0.45:
            clean.append(b)
    if clean[-1] != n - 1:
        clean.append(n - 1)

    out = []
    for s, e in zip(clean, clean[1:]):
        if e - s < est_w * 0.35:
            continue
        seg = gray[y0:y1, x0 + s:x0 + e]
        br = (seg > 150).sum(axis=1)
        nz = np.where(br > (e - s) * 0.4)[0]
        if len(nz) == 0:
            continue
        sy0, sy1 = int(nz.min()), int(nz.max()) + 1
        out.append((x0 + s, y0 + sy0, e - s, sy1 - sy0))
    return out


class HandReader:
    """手牌读取器。"""

    def __init__(self, matcher):
        self.matcher = matcher

    def read(self, frame: np.ndarray) -> HandReading:
        if frame is None or getattr(frame, "size", 0) == 0:
            return HandReading(ok=False, note="空帧")
        gray = _gray(frame)
        row = find_hand_row(gray)
        if row is None:
            return HandReading(ok=False, note="找不到手牌行")
        span = find_hand_span(gray, row)
        if span is None:
            return HandReading(ok=False, note="找不到手牌范围", row=row)
        boxes = split_tiles(gray, row, span)
        if not boxes:
            return HandReading(ok=False, note="切不出牌", row=row)
        tiles = []
        for (x, y, w, h) in boxes:
            g = self.matcher.match_tile(frame[y:y + h, x:x + w])
            tiles.append(TileHit(g.name, x, y, w, h, g.score, g.margin))
        return HandReading(tiles=tiles, ok=True, row=row)
