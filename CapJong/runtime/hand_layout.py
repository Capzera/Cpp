"""手牌 -> 屏幕坐标映射（D-130）。

**为什么需要**
    协议侧知道「该切哪张牌」（逻辑序号），
    覆盖层要在**画面上**画箭头，必须知道这张牌**在屏幕哪个位置**。

**几何（4K 3840x2160 实测，D-109）**
    我方手牌行：`y = 1855 .. 2143`
    * 单张牌宽 **190 px**，高 **288 px**
    * 13 张牌总宽 `13 x 190 = 2470`，居中于画面
      → 起始 `x = (3840 - 2470) / 2 = 685`
    * 实测第 1 张在 `x=447`，与理论值有偏差
      → 说明**实际居中基准不是画面中心**，或牌的 3D 投影有额外偏移。

    → 因此这里用**比例参数**表达，参数可在真实对局里标定：
      `hand_x_start_frac` / `hand_y_frac` / `tile_w_frac` / `tile_h_frac`

**定位约束**
    雀魂我方手牌牌面可见；此模块仅负责已标定的几何映射。
    当前按理牌顺序和独立摸牌位置映射；间距需通过实局截图核对。
    不能把几何映射正确等同于视觉牌面已验证。

**注意**
    * 手牌**排序会变**：摸牌后新牌插到最右，切牌后整体左移
      → 所以必须用「当前手牌列表」重新计算位置，
      而不是固定坐标。
    * 副露会占用手牌行左侧的空间（雀魂会把副露移到左边），
      → `hand_offset` 参数用于补偿。

**只读。**
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

#: 标定结果文件（由 `tools/vision/calibrate_hand.py` 生成）
GEOM_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "hand_geom.json")


@dataclass
class HandGeometry:
    """手牌行的几何参数（比例，相对画面尺寸）。"""

    #: 手牌行顶部 y 比例（4K 实测 1855/2160 = 0.859）
    y_frac: float = 0.858
    #: 单张牌高比例（288/2160 = 0.133）
    h_frac: float = 0.133
    #: 单张牌宽比例（190/3840 = 0.0495）
    w_frac: float = 0.0495
    #: 第一张牌的 x 起点比例（4K 实测 447/3840 = 0.116）
    x0_frac: float = 0.116
    #: 副露导致的整体左移量（像素），在标定时校准
    offset_px: int = 0
    #: 摸牌与理牌区之间的间隙；仅显式标记的摸牌位置使用。
    draw_gap_frac: float = 0.016

    def tile_box(self, index: int, screen_w: int, screen_h: int,
                 n_tiles: int, drawn: bool = False) -> tuple[int, int, int, int]:
        """第 `index` 张手牌的屏幕矩形 (x, y, w, h)。"""
        x = round(screen_w * (self.x0_frac + index * self.w_frac))
        x += self.offset_px
        if drawn and index == n_tiles - 1:
            x += round(screen_w * self.draw_gap_frac)
        y = int(screen_h * self.y_frac)
        w = int(screen_w * self.w_frac)
        h = int(screen_h * self.h_frac)
        return (x, y, w, h)

    def center(self, index: int, screen_w: int, screen_h: int,
               n_tiles: int) -> tuple[float, float]:
        x, y, w, h = self.tile_box(index, screen_w, screen_h, n_tiles)
        return (x + w / 2.0, y + h / 2.0)

    def find_index(self, tile_name: str, hand: list[str],
                   screen_w: int, screen_h: int,
                   prefer: int = 0) -> int:
        """在手牌里找某张牌的下标。

        `prefer` = 第几个同名牌（0 = 最左边那个）。
        画箭头要指向**具体那张**，所以必须区分同名牌。
        """
        hits = [i for i, t in enumerate(hand) if t == tile_name]
        if not hits:
            return -1
        idx = prefer if prefer < len(hits) else 0
        return hits[idx]


def load_geometry(path: str | None = None) -> HandGeometry:
    """读标定文件；没有就用默认值。

    **D-138**：`tools/vision/calibrate_hand.py` 会自动从真实截图测出这四个参数，
    写到 `runtime/hand_geom.json`。这个函数负责加载它，
    这样分辨率/窗口大小变化时不用改代码。
    """
    p = path or GEOM_FILE
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return HandGeometry()
    return HandGeometry(
        y_frac=float(d.get("y_frac", 0.858)),
        h_frac=float(d.get("h_frac", 0.133)),
        w_frac=float(d.get("w_frac", 0.0495)),
        x0_frac=float(d.get("x0_frac", 0.116)),
        offset_px=int(d.get("offset_px", 0)),
        draw_gap_frac=float(d.get("draw_gap_frac", 0.016)),
    )


def arrow_target(tile_name: str,
                 hand: list[str],
                 geom: HandGeometry,
                 screen_w: int,
                 screen_h: int,
                 prefer: int = 0, drawn: bool = False) -> tuple[int, int, int, int] | None:
    """算出某张牌的屏幕矩形（给覆盖层画箭头用）。"""
    idx = geom.find_index(tile_name, hand, screen_w, screen_h, prefer)
    if idx < 0:
        return None
    return geom.tile_box(idx, screen_w, screen_h, len(hand), drawn=drawn)


def main():
    """自测：4K 下算几个位置的框。"""
    g = HandGeometry()
    W, H = 3840, 2160
    hand = ["7m", "7m", "3p", "3p", "6p", "9p", "1s", "4s", "6s",
            "8s", "8s", "W", "P", "7p"]
    print(f"手牌 {len(hand)} 张，4K 画面 {W}x{H}:")
    for i in (0, 1, 6, 13):
        x, y, w, h = g.tile_box(i, W, H, len(hand))
        print(f"  #{i:2d}: ({x},{y}) {w}x{h}  中心{g.center(i, W, H, len(hand))}")
    print()
    for t in ("1s", "7m", "9p"):
        print(f"  {t} -> {arrow_target(t, hand, g, W, H)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
