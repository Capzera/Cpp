"""WindowSource 抽象 —— 隔离"网页版 / Steam 版"的差异。

设计依据 Architecture.md §4.1 与 Decisions.md D-009：
L1 层负责把不同客户端统一成同一个「可截图的矩形区域」，
L2 以上完全不感知客户端类型。

三种实现：
- BrowserWindowSource : Chromium / Edge（网页版，含小苏菲启动的那种）
- SteamWindowSource  : Unity IL2CPP（Steam 版雀魂）
- ManualWindowSource : 兜底，用户手动指定 hwnd
"""
from __future__ import annotations

import enum
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

try:
    from .window_finder import WindowInfo, enumerate_windows
except ImportError:  # Direct script compatibility.
    from window_finder import WindowInfo, enumerate_windows


class ClientKind(enum.Enum):
    """客户端类型。"""

    BROWSER = "browser"
    STEAM = "steam"
    MANUAL = "manual"


# 已知窗口特征表：进程名 / 窗口类名 / 标题关键字
BROWSER_PROCESSES = {
    "chrome.exe",
    "msedge.exe",
    "msedgewebview2.exe",
    "brave.exe",
    "vivaldi.exe",
}

STEAM_MAHJONG_PROCESS = "Jantama_MahjongSoul.exe"
STEAM_MAHJONG_CLASS = "UnityWndClass"
MAHJONG_TITLE_KEYS = ("雀魂", "Mahjong", "MahjongSoul", "雀魂麻將")


@dataclass
class CaptureTarget:
    """一个可采集的目标：窗口 + 客户区内要截的子区域。

    所有坐标一律用**客户区相对坐标**（左上原点），这是跨客户端复用的关键。
    `client_x/y` 是客户区原点的**屏幕绝对坐标**，仅供捕获层换算用。
    """

    hwnd: int
    client_size: tuple[int, int]
    kind: ClientKind
    title: str = ""
    process: str = ""
    client_x: int = 0
    client_y: int = 0
    # 客户区内的采集区域 (x, y, w, h)；None 表示整块客户区
    region: tuple[int, int, int, int] | None = None
    meta: dict = field(default_factory=dict)

    @property
    def size(self) -> tuple[int, int]:
        if self.region:
            return self.region[2], self.region[3]
        return self.client_size

    def contains(self, x: int, y: int) -> bool:
        """客户区相对坐标 (x, y) 是否落在采集区域内。"""
        if not self.region:
            return 0 <= x < self.client_size[0] and 0 <= y < self.client_size[1]
        rx, ry, rw, rh = self.region
        return rx <= x < rx + rw and ry <= y < ry + rh


class WindowSource(ABC):
    """所有窗口来源的基类。"""

    kind: ClientKind = ClientKind.MANUAL

    @abstractmethod
    def find(self) -> CaptureTarget | None:
        """找到当前可用的目标；找不到返回 None。"""

    @abstractmethod
    def list_candidates(self) -> list[CaptureTarget]:
        """列出所有候选目标（用于让用户选择）。"""

    # --- 公共工具 ---

    @staticmethod
    def _to_target(w: WindowInfo, kind: ClientKind) -> CaptureTarget:
        return CaptureTarget(
            hwnd=w.hwnd,
            client_size=(w.client_w, w.client_h),
            kind=kind,
            title=w.title,
            process=w.process,
            client_x=w.client_x,
            client_y=w.client_y,
        )

    @staticmethod
    def _looks_like_mahjong(w: WindowInfo) -> bool:
        t = w.title.lower()
        return any(k.lower() in t for k in MAHJONG_TITLE_KEYS)


class ManualWindowSource(WindowSource):
    """兜底：用户手动指定 hwnd。

    无论前面两种怎么失败，只要 hwnd 对就能用 —— 保证项目不会被
    "认不出窗口" 卡死。
    """

    kind = ClientKind.MANUAL

    def __init__(self, hwnd: int | None = None):
        self.hwnd = hwnd

    def find(self) -> CaptureTarget | None:
        if self.hwnd is None:
            return None
        for w in enumerate_windows(include_invisible=True):
            if w.hwnd == self.hwnd:
                if not w.has_client_area:
                    return None
                return self._to_target(w, ClientKind.MANUAL)
        return None

    def list_candidates(self) -> list[CaptureTarget]:
        if self.hwnd is None:
            return []
        t = self.find()
        return [t] if t else []


class BrowserWindowSource(WindowSource):
    """网页版：Chromium / Edge 渲染的雀魂。

    实测特征（小苏菲 v2.0.4 用 Playwright 启动 Edge）：
      - 窗口类名 `Chrome_WidgetWin_1`
      - viewport 1280x720，`--force-device-scale-factor=1`
    """

    kind = ClientKind.BROWSER

    def __init__(self, prefer_title: str | None = None):
        self.prefer_title = prefer_title

    def list_candidates(self) -> list[CaptureTarget]:
        out = []
        for w in enumerate_windows():
            if w.process.lower() not in BROWSER_PROCESSES:
                continue
            if not w.has_client_area:
                continue
            out.append(self._to_target(w, ClientKind.BROWSER))
        return out

    def find(self) -> CaptureTarget | None:
        cands = self.list_candidates()
        if not cands:
            return None
        # 优先按标题匹配雀魂
        for c in cands:
            if self.prefer_title and self.prefer_title.lower() in c.title.lower():
                return c
        for c in cands:
            if self._looks_like_mahjong(WindowInfo(
                c.hwnd, 0, c.process, "", c.title,
                c.client_size[0], c.client_size[1], 0, 0, 0, 0, True, False
            )):
                return c
        # 退而求其次：取客户区面积最大的那个（游戏窗口通常最大）
        return max(cands, key=lambda c: c.client_size[0] * c.client_size[1])


class SteamWindowSource(WindowSource):
    """Steam 版：Unity IL2CPP 客户端。

    实测特征：
      - 进程 `Jantama_MahjongSoul.exe`
      - 窗口类名 `UnityWndClass`
      - 启动初期是 158x26 的占位小窗，**进对局后才是真实尺寸**
        → 判定"已就绪"的依据是客户区尺寸够大且宽高比合理
    """

    kind = ClientKind.STEAM

    # 低于这个尺寸认为是启动占位窗
    MIN_CLIENT_W = 400
    MIN_CLIENT_H = 300

    def __init__(self, min_client: tuple[int, int] | None = None):
        self.min_client = min_client or (self.MIN_CLIENT_W, self.MIN_CLIENT_H)

    def list_candidates(self) -> list[CaptureTarget]:
        out = []
        for w in enumerate_windows(include_invisible=True):
            if w.process.lower() != STEAM_MAHJONG_PROCESS.lower():
                continue
            if not w.has_client_area:
                continue
            out.append(self._to_target(w, ClientKind.STEAM))
        return out

    def is_ready(self, t: CaptureTarget) -> bool:
        w, h = t.client_size
        return w >= self.min_client[0] and h >= self.min_client[1]

    def find(self) -> CaptureTarget | None:
        cands = self.list_candidates()
        if not cands:
            return None
        ready = [c for c in cands if self.is_ready(c)]
        if ready:
            return max(ready, key=lambda c: c.client_size[0] * c.client_size[1])
        # 还没进对局 —— 返回占位窗，让上层知道"客户端在但未就绪"
        return max(cands, key=lambda c: c.client_size[0] * c.client_size[1])


def build_source(prefer: str = "auto", hwnd: int | None = None) -> WindowSource:
    """按名字构造 WindowSource。"""
    p = (prefer or "auto").lower()
    if p == "browser":
        return BrowserWindowSource()
    if p == "steam":
        return SteamWindowSource()
    if p == "manual":
        return ManualWindowSource(hwnd)
    if p == "auto":
        # 自动：Steam 优先（特征更明确），其次网页版
        s = SteamWindowSource().find()
        if s and SteamWindowSource().is_ready(s):
            return SteamWindowSource()
        b = BrowserWindowSource().find()
        if b:
            return BrowserWindowSource()
        return SteamWindowSource()
    raise ValueError(f"未知的 source 类型: {prefer}")
