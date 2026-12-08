"""4K 牌桌 ROI 标定（基于 2026-12-08 实战录制实测）。

**来源**：`D:\\CapJongData\\captures\\session\\20261208_081204_pm_east4\\frames\\`
（PM 的东四局实战，含吃/碰/杠、立直、和牌）

**设计原则**
    所有 ROI 都用**比例**表达（不是写死像素），
    这样 2560x1440 / 1920x1080 也能用。
    比例按 3840x2160 实测。

---
## 实测几何（3840x2160）
| 区域 | 像素范围 | 比例 |
|---|---|---|
| 我方手牌行 | 竖立牌，高约 450px；牌面 y=1620..2071 | y: 0.75~0.96 |
| 手牌牌宽 | 184 px | 画面宽的 4.8% |
| 手牌 x 范围 | **居中**，x≈780..2960（随副露数量变化） | 动态 |
| 我方副露区 | 左下角，x=250..520, y=1330..1560 | x: 0.065~0.135, y: 0.615~0.722 |
| 对家副露区 | 右上角 | x: 0.78~1.0, y: 0.05~0.42 |
| 右家副露区 | 右下角 | x: 0.80~1.0, y: 0.45~0.90 |

---
## 三条关键教训（D-046 / D-047）
    **D-046 副露牌没有暗缝**
        副露牌是**横置**的，且**紧挨**排列，牌与牌之间没有暗缝
        （雀魂把它们渲染成一个整体）。
        列亮度在整块区域都是背景亮度（220~230），用"亮列段"根本切不开。
        必须用**连通域**（每张牌的米白牌面是独立的亮块）。

    **D-047 手牌行的 x 范围是动态的**
        副露会**缩短手牌**（吃碰杠 3 张 -> 手牌少 3 张），手牌**居中**排列
        -> 起点随副露数量变化，不能写死。
        而且牌桌右下角有"剩余牌数"等 UI，列投影会被污染。
        正确做法：先定位「整列亮像素高」的**连续区段**，取最长的一段作为手牌。

    **D-048 手牌行 y 范围必须覆盖整个牌高**
        牌高 ~450px（4K），牌面在 y=1620..2071。
        只取底部 10%（y>1944）会只剩牌的**下半截**，墨迹不完整 -> 识别全错。
"""

from __future__ import annotations

import cv2
import numpy as np

# ----------------------------------------------------------------------
# 比例常量（按 3840x2160 实测校准）
# ----------------------------------------------------------------------

# 我方手牌行（x 动态，这里只给 y 范围）
HAND_ROW_Y = (0.75, 0.96)

# 我方副露区（吃/碰/杠/暗杠）
MELD_ME = (0.055, 0.145, 0.605, 0.730)      # x0, x1, y0, y1

# 对家副露区
MELD_KA = (0.775, 1.000, 0.045, 0.425)

# 右家副露区
MELD_SHIMO = (0.795, 1.000, 0.445, 0.905)

# 牌河（我方下河 / 对家上河）—— 整条，识别时再按连通域分牌
RIVER_ME = (0.18, 0.82, 0.50, 0.72)         # x0, x1, y0, y1
RIVER_KA = (0.18, 0.82, 0.30, 0.50)

# 4K 基准
BASE_W = 3840
BASE_H = 2160

# 牌面亮度下限（米白牌面）
TILE_BRIGHT = 190

# 手牌：整列亮像素 >= 牌高的这个比例 -> 该列属于手牌
HAND_COL_FRAC = 0.30


def _px(frac_box, w: int, h: int) -> tuple[int, int, int, int]:
    """把比例框 (x0, x1, y0, y1) 转成像素框。"""
    x0, x1, y0, y1 = frac_box
    return (int(round(x0 * w)), int(round(x1 * w)),
            int(round(y0 * h)), int(round(y1 * h)))


def crop(img: np.ndarray, frac_box) -> np.ndarray:
    """按比例框裁剪。"""
    h, w = img.shape[:2]
    x0, x1, y0, y1 = _px(frac_box, w, h)
    x0 = max(0, min(x0, w - 1))
    x1 = max(x0 + 1, min(x1, w))
    y0 = max(0, min(y0, h - 1))
    y1 = max(y0 + 1, min(y1, h))
    return img[y0:y1, x0:x1]


def _runs_of(mask: np.ndarray, min_len: int = 1) -> list[tuple[int, int]]:
    """布尔数组里连续 True 段的 [start, end) 区间。"""
    out = []
    i = 0
    n = len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            if j - i >= min_len:
                out.append((i, j))
            i = j
        else:
            i += 1
    return out


def split_hand_row(img: np.ndarray) -> list[tuple[int, int, int, int]]:
    """切我方手牌行（竖立的牌，牌与牌之间**有暗缝**）。

    步骤（D-047 ~ D-050）
        1. 取 y = HAND_ROW_Y 的条带（覆盖**整个牌高**，D-048）
        2. 列投影 -> 每列的亮像素数
        3. 用**暗缝**（整列几乎没有亮像素）把牌切开

    关键（D-050）：暗缝阈值必须是**相对**的
        手牌会随打牌**留出空隙**，整行的亮像素总数在 200~2500 之间波动
        （13 张牌 vs 剩 3 张）。用绝对阈值会在不同帧上失效。
        所以暗缝判据用「这一列相对本行最大值的比例」，
        而不是固定像素数。

    另外：**手牌是居中的**，且长度随副露/打牌变化 -> x 范围必须动态。

    返回 [(x, y, w, h), ...]
    """
    h, w = img.shape[:2]
    y0 = int(round(HAND_ROW_Y[0] * h))
    y1 = int(round(HAND_ROW_Y[1] * h))
    sub = img[y0:y1]
    if sub.size == 0:
        return []
    band_h = sub.shape[0]
    gray = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
    mask = (gray > 150).astype(np.uint8)
    colsum = mask.sum(axis=0)
    if colsum.max() == 0:
        return []

    # --- 暗缝：整列几乎没有亮像素 ---
    # 阈值取「本行最大列亮度的 12%」—— 牌面列几乎是满亮（~450），
    # 牌缝列只有边缘的几十像素。
    gthr = max(4.0, colsum.max() * 0.12)
    ginv = colsum < gthr
    gaps = [(s, e) for s, e in _runs_of(ginv, 1) if 3 <= e - s <= 14]

    if not gaps:
        return []

    # --- 确定手牌的 x 范围 ---
    # 牌面列：亮像素 >= 本行最大值的 45%
    on = colsum >= colsum.max() * 0.45
    tile_cols = [r for r in _runs_of(on, 20)]
    if not tile_cols:
        return []
    a = tile_cols[0][0]
    b = tile_cols[-1][1]

    # 只保留手牌区间**内部**的暗缝
    inner = [(s, e) for s, e in gaps if a < s and e < b]
    if not inner:
        return []

    bounds = [(a, inner[0][0])]
    bounds += [(inner[k][1], inner[k + 1][0]) for k in range(len(inner) - 1)]
    if inner[-1][1] < b:
        bounds.append((inner[-1][1], b))

    out = []
    for s0, s1 in bounds:
        if s1 - s0 < 30:
            continue
        seg = sub[:, s0:s1]
        rows = np.where((seg > 150).any(axis=1))[0]
        if len(rows) == 0:
            continue
        sy0, sy1 = int(rows.min()), int(rows.max()) + 1
        out.append((s0, y0 + sy0, s1 - s0, sy1 - sy0))
    return out


def find_tile_blobs(img: np.ndarray, region, min_w: int = 40,
                    max_w: int = 260, min_h: int = 60, max_h: int = 320,
                    min_area: int = 1200) -> list[tuple[int, int, int, int]]:
    """在给定区域内找「牌身白色连通块」。

    为什么必须用连通域而不是亮段切分（D-046）
        副露牌是**横置**的，且**紧挨**排列，牌与牌之间**没有暗缝**
        （雀魂把多张牌合成一个整体渲染）。
        列亮度在整块区域都是背景亮度（220~230），
        用"亮列段"根本切不开。
        但每张牌的**牌面**（米白）是一个独立的亮连通域 -> 连通域能切开。

    返回 [(x, y, w, h), ...]，坐标相对 `img`。
    """
    x0, x1, y0, y1 = region
    sub = img[y0:y1, x0:x1]
    if sub.size == 0:
        return []
    gray = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
    mask = (gray > TILE_BRIGHT).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE,
                            cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask, 8)
    out = []
    for i in range(1, n):
        bx, by, bw, bh, area = st[i]
        if not (min_w <= bw <= max_w and min_h <= bh <= max_h):
            continue
        if area < min_area:
            continue
        out.append((x0 + int(bx), y0 + int(by), int(bw), int(bh)))
    out.sort(key=lambda b: (b[1], b[0]))
    return out


def meld_regions(img: np.ndarray) -> dict[str, list[tuple[int, int, int, int]]]:
    """一次性取出三家的副露牌块。"""
    h, w = img.shape[:2]
    out = {}
    for name, box in (("me", MELD_ME), ("ka", MELD_KA), ("shimo", MELD_SHIMO)):
        reg = _px(box, w, h)
        out[name] = find_tile_blobs(img, reg)
    return out
