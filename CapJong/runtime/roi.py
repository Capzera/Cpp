"""区域布局模型（ROI Layout）。

设计要点：**归一化坐标**。
雀魂网页版客户区固定 1280x720，Steam 版可能是 910x512 / 1920x1080 / 2560x1440。
如果用绝对像素坐标，换个分辨率就全废。所有区域都存成
`0.0~1.0` 的归一化矩形（相对客户区宽高），运行期再乘回实际尺寸。

区域清单
    hand         我方手牌行（含摸进的那张，通常再往右偏一点）
    draw_slot    摸牌位（从牌堆摸出的牌，单独一块）
    river_self   我方牌河
    river_right  下家牌河
    river_away   对家牌河
    river_left   上家牌河
    dora         宝牌指示牌（牌山左上/右上角）
    buttons      操作按钮条（立直/和/吃/碰/杠/跳过）
    scores       分数板（4 家）
    meld_self    我方副露区
    meld_right   下家副露区
    meld_away    对家副露区
    meld_left    上家副露区
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict

Rect = tuple[float, float, float, float]  # x, y, w, h  (归一化)

REGION_NAMES = [
    "hand",
    "draw_slot",
    "river_self",
    "river_right",
    "river_away",
    "river_left",
    "dora",
    "buttons",
    "scores",
    "meld_self",
    "meld_right",
    "meld_away",
    "meld_left",
]


@dataclass
class LayoutSpec:
    """一套布局。所有矩形为归一化坐标。"""

    name: str = "custom"
    client_w: int = 1280
    client_h: int = 720
    regions: dict[str, Rect] = field(default_factory=dict)
    # 手牌行的牌位个数（摸牌后 14）
    hand_slots: int = 13
    # 每家牌河行数 × 列数
    river_grid: tuple[int, int] = (3, 6)
    note: str = ""

    # ---------- 序列化 ----------
    def to_dict(self) -> dict:
        d = asdict(self)
        d["regions"] = {k: [float(x) for x in v] for k, v in self.regions.items()}
        d["river_grid"] = list(self.river_grid)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "LayoutSpec":
        regions = {k: tuple(float(x) for x in v) for k, v in d.get("regions", {}).items()}
        grid = d.get("river_grid", [3, 6])
        return cls(
            name=d.get("name", "custom"),
            client_w=int(d.get("client_w", 1280)),
            client_h=int(d.get("client_h", 720)),
            regions=regions,
            hand_slots=int(d.get("hand_slots", 13)),
            river_grid=(int(grid[0]), int(grid[1])),
            note=d.get("note", ""),
        )

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: str) -> "LayoutSpec":
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f))

    # ---------- 坐标换算 ----------
    def pixel_rect(self, region: str, cw: int, ch: int) -> tuple[int, int, int, int] | None:
        """归一化矩形 -> 像素矩形 (x, y, w, h)。"""
        r = self.regions.get(region)
        if r is None:
            return None
        x, y, w, h = r
        px = int(round(x * cw))
        py = int(round(y * ch))
        pw = max(1, int(round(w * cw)))
        ph = max(1, int(round(h * ch)))
        px = max(0, min(px, cw - 1))
        py = max(0, min(py, ch - 1))
        pw = min(pw, cw - px)
        ph = min(ph, ch - py)
        return px, py, pw, ph

    def set_region(self, region: str, rect_px: tuple[int, int, int, int], cw: int, ch: int) -> None:
        x, y, w, h = rect_px
        self.regions[region] = (
            x / cw,
            y / ch,
            w / cw,
            h / ch,
        )

    def has(self, region: str) -> bool:
        return region in self.regions

    @classmethod
    def load_table(cls, path: str) -> "LayoutSpec":
        """加载 `runtime/table_layout.json`（已标定的牌桌区域地图）。"""
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


def default_layout_720p() -> LayoutSpec:
    """网页版 1280x720 的**初始猜测**布局。

    这只是起点 —— 必须用 `tools/calibrate_roi.py` 校准后才可靠。
    雀魂 720p 大致结构：
      - 手牌行：底部居中，约 13-14 张，牌宽 ~38px
      - 我方牌河：右下方 6 列 x 3 行
      - 宝牌指示：左上角
      - 操作按钮：右下角偏上
    """
    return LayoutSpec(
        name="mjs_720p_guess",
        client_w=1280,
        client_h=720,
        hand_slots=13,
        river_grid=(3, 6),
        regions={
            "hand": (0.335, 0.845, 0.345, 0.135),
            "draw_slot": (0.678, 0.838, 0.028, 0.135),
            "river_self": (0.330, 0.470, 0.225, 0.330),
            "river_right": (0.560, 0.420, 0.420, 0.230),
            "river_away": (0.330, 0.180, 0.225, 0.230),
            "river_left": (0.055, 0.300, 0.270, 0.330),
            "dora": (0.020, 0.020, 0.070, 0.120),
            "buttons": (0.700, 0.690, 0.270, 0.120),
            "scores": (0.020, 0.020, 0.180, 0.320),
            "meld_self": (0.180, 0.520, 0.140, 0.300),
            "meld_right": (0.560, 0.660, 0.300, 0.100),
            "meld_away": (0.180, 0.150, 0.140, 0.100),
            "meld_left": (0.030, 0.520, 0.140, 0.300),
        },
        note="初始猜测，未校准",
    )
