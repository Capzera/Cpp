"""**正面朝上牌面**的检测 + 识别（D-115）。

**背景（D-109 定的物理事实）**
    本方视角：
    * 我方手牌（底部）→ **背面朝上，牌面不可见**（物理限制）
    * 弃牌 / 他家弃牌 / 副露 / 摸牌 → **正面朝上，可读**

    所以本模块负责「**画面里所有能看见牌面的区域**」。

**检测策略（比全局阈值稳）**
    1. 局部对比：减去大尺度背景（`cv2.medianBlur` 的大核），
       消除桌布/木纹的明暗渐变
    2. 高通后的亮区 = 牌面（米白）
    3. 连通域 + **尺寸/长宽比/面积** 三重过滤
    4. 交给 `TileMatcher` 用墨迹 IoU 判别牌种

**只读。**
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

try:
    from .tile_matcher import TileMatcher, _gray
except ImportError:  # Direct script compatibility.
    from tile_matcher import TileMatcher, _gray


@dataclass
class DetectedTile:
    name: str
    score: float
    margin: float
    x: int
    y: int
    w: int
    h: int

    @property
    def confident(self) -> bool:
        return self.score > 0.45 and self.margin > 0.03


def local_bright_mask(gray: np.ndarray,
                      bg_kernel: int = 61,
                      delta: int = 18) -> np.ndarray:
    """局部高通：牌面（米白）在局部比背景亮。"""
    bg = cv2.medianBlur(gray, bg_kernel | 1)
    m = ((gray.astype(np.int16) - bg.astype(np.int16)) > delta)
    return m.astype(np.uint8)


def detect_tiles(img: np.ndarray,
                 matcher: TileMatcher | None = None,
                 min_size: int = 18,
                 max_size: int = 140,
                 min_area: int = 260,
                 bg_kernel: int = 61,
                 delta: int = 18,
                 max_per_frame: int = 200) -> list[DetectedTile]:
    """在图里找出所有正面朝上的牌面。

    **D-121：必须过滤 UI 元素。**
        实战帧里 UI（头像框、聊天气泡、按钮、计数器）比牌面更亮更方，
        初版把它们全当牌面 -> 单帧误检 **154 个**（真实可见牌约 40 个）。
        过滤手段（按可靠性排序）：
        1. **位置白名单**：牌只出现在桌面区域内，排除上下 HUD 与左右侧栏
        2. **形状**：牌面是**扁矩形**（3D 透视压扁），长宽比 < 1.4
        3. **纹理**：牌面必须有足够的高频细节（文字/圆点）
    """
    if img is None or getattr(img, "size", 0) == 0:
        return []
    m = matcher or TileMatcher()
    g = _gray(img)
    H, W = g.shape[:2]

    mask = local_bright_mask(g, bg_kernel, delta)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    # 高频细节图：牌面文字/圆点会产生明显细节，UI 大色块不会
    hp = cv2.absdiff(g, cv2.GaussianBlur(g, (0, 0), 1.6))

    n, lab, st, _ = cv2.connectedComponentsWithStats(mask, 8)
    out: list[DetectedTile] = []
    for k in range(1, n):
        bx, by, bw, bh, area = st[k]
        if area < min_area:
            continue
        if not (min_size <= bw <= max_size and min_size <= bh <= max_size):
            continue
        # 牌面是扁矩形（3D 透视），排除正方形的 UI 方块
        if not (0.55 < bw / bh < 1.45):
            continue
        # 位置：桌面区（排除最上/最下的 HUD 带）
        cy = by + bh / 2
        if cy < H * 0.05 or cy > H * 0.92:
            continue
        # 细节量：牌面必须有字/圆点
        blk = hp[by:by + bh, bx:bx + bw]
        detail = float(blk.mean())
        if detail < 4.0:
            continue
        face = img[by:by + bh, bx:bx + bw]
        guess = m.match_face(face)
        if not guess.name:
            continue
        out.append(DetectedTile(guess.name, guess.score, guess.margin,
                                 int(bx), int(by), int(bw), int(bh)))
        if len(out) >= max_per_frame:
            break
    return out


def main():
    import sys
    from pathlib import Path

    m = TileMatcher()
    f = (r"D:\CapJongData\captures\session\20261208_081204_pm_east4"
         r"\frames\1796689033_296_table.jpg")
    if not Path(f).exists():
        print("!! 没有实战帧")
        return 1
    img = cv2.imread(f)
    tiles = detect_tiles(img, m)
    print(f"检出 {len(tiles)} 个牌面")
    for t in tiles:
        flag = "✓" if t.confident else " "
        print(f" {flag} {t.name:4s} {t.score:.3f} m={t.margin:.3f} "
              f"@({t.x},{t.y}) {t.w}x{t.h}")

    vis = img.copy()
    for t in tiles:
        col = (0, 255, 0) if t.confident else (0, 165, 255)
        cv2.rectangle(vis, (t.x, t.y), (t.x + t.w, t.y + t.h), col, 2)
        cv2.putText(vis, f"{t.name}", (t.x, t.y - 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1)
    outp = r"D:\CapJongData\captures\_detect.jpg"
    cv2.imwrite(outp, vis)
    print(f"-> {outp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
