"""后台反馈 HUD —— 游戏在后台时也能看到 AI 建议。

为什么需要（D-028）
    M4 的覆盖层是**贴在游戏窗口上**的。游戏被切到后台时，
    覆盖层也跟着被盖住，用户什么反馈都收不到。
    但"切屏去看建议"恰恰是辅助工具最影响体验的场景
    （比如一边开会一边打雀魂）。

    所以要一条**独立于游戏焦点**的输出通道：
    一个独立的、永远置顶的小面板，贴在**屏幕角落**，
    显示 Top-N 建议 + 向听数 + 当前牌型判断。

实现
    复用 `overlay.OverlayWindow`（纯 Win32 分层窗口，D-025），
    只是在**屏幕角落**开一个自己的小窗口，而不是覆盖游戏窗口。
    好处：零新依赖、同一套渲染管线（抗锯齿文字 / 半透明底板）。

对外接口
    hud = HudWindow()
    hud.create()
    hud.update(scene_text_lines, ...)   # 每次决策更新
    hud.pump()                          # 必须在循环里持续调用
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
from dataclasses import dataclass, field

import numpy as np

from overlay import (
    OverlayScene,
    OverlayWindow,
    TextMark,
    user32,
)

# 面板配色 (RGB)
BG = (18, 20, 26)
BG_BORDER = (70, 78, 92)
FG = (232, 236, 242)
FG_DIM = (150, 158, 172)
GOOD = (80, 230, 140)
WARN = (255, 205, 90)
ACCENT = (255, 240, 150)

RANK_COLORS = [(80, 230, 140), (255, 210, 90), (255, 150, 90), (130, 200, 255)]


@dataclass
class HudPanel:
    """HUD 显示的一行。"""

    kind: str = "text"     # text / rec / warn / sep
    text: str = ""
    color: tuple[int, int, int] = FG
    size: int = 15
    bold: bool = False


@dataclass
class HudState:
    """HUD 的完整内容。"""

    title: str = "CapJong 助手"
    status: str = ""           # 副标题，如"手牌 13 张 · 巡目 3"
    panels: list[HudPanel] = field(default_factory=list)
    footer: str = ""


class HudWindow:
    """屏幕角落的独立置顶面板。

    与 `OverlayWindow` 的区别：
      - 不覆盖游戏窗口，自己占屏幕一角
      - 有底板（不透明半透明矩形），文字清晰可读
      - 鼠标穿透（`WS_EX_TRANSPARENT`），不挡用户操作
    """

    def __init__(self, width: int = 340, title: str = "CapJongHud"):
        self.width = width
        self.title = title
        self.hwnd: int | None = None
        self._win = None
        self._state = HudState()
        self._pos: tuple[int, int] = (0, 0)
        self._height = 120
        self._corner = "bottom-right"

    # ---------- 生命周期 ----------
    def create(self) -> bool:
        """创建 HUD 窗口。"""
        from overlay import OverlayWindow

        # 复用 OverlayWindow 的 Win32 分层窗口能力，但场景不同
        self._win = OverlayWindow(self.title)
        if not self._win.create():
            return False
        self.hwnd = self._win.hwnd
        return True

    def destroy(self) -> None:
        if self._win is not None:
            self._win.destroy()
            self._win = None
        self.hwnd = None

    def pump(self) -> None:
        if self._win is not None:
            self._win.pump()

    # ---------- 内容 ----------
    def set_state(self, state: HudState) -> None:
        self._state = state

    def set_corner(self, corner: str) -> None:
        """'top-right' / 'bottom-right' / 'top-left' / 'bottom-left'"""
        self._corner = corner

    def _screen_pos(self, h: int) -> tuple[int, int]:
        sw = user32.GetSystemMetrics(0)   # SM_CXSCREEN
        sh = user32.GetSystemMetrics(1)   # SM_CYSCREEN
        margin = 24
        if "bottom" in self._corner:
            y = sh - h - margin
        else:
            y = margin
        if "right" in self._corner:
            x = sw - self.width - margin
        else:
            x = margin
        return int(x), int(y)

    def _build_scene(self) -> OverlayScene:
        scene = OverlayScene()
        st = self._state

        scene.texts.append(TextMark(14, 10, st.title, ACCENT, 16, True))
        if st.status:
            scene.texts.append(TextMark(14, 32, st.status, FG_DIM, 13, False))

        y = 54
        for p in st.panels:
            if p.kind == "sep":
                scene.texts.append(TextMark(14, y, "-" * 24, FG_DIM, 10, False))
                y += 16
                continue
            scene.texts.append(TextMark(14, y, p.text, p.color, p.size, p.bold))
            y += p.size + 9

        if st.footer:
            scene.texts.append(TextMark(14, y + 4, st.footer, FG_DIM, 12, False))
            y += 20

        return scene

    def _layout_height(self) -> int:
        """按内容估算面板高度。"""
        st = self._state
        h = 54
        for p in st.panels:
            h += 16 if p.kind == "sep" else p.size + 9
        if st.footer:
            h += 20
        return h + 10

    # ---------- 渲染推送 ----------
    def render(self) -> bool:
        """渲染并推送到屏幕。"""
        if self._win is None:
            return False
        st = self._state
        h = self._layout_height()
        w = self.width
        self._height = h

        # 手动构建画布：先铺底板，再画文字
        self._win._ensure_dib(w, h)
        canvas = self._win._canvas
        if canvas is None:
            return False
        canvas[:h, :w] = 0

        # 半透明底板（premultiplied alpha）
        _fill_rect(canvas, 0, 0, w, h, BG, 0.88)
        _stroke_rect(canvas, 0, 0, w, h, BG_BORDER, 0.9)

        # 把文字画到底板上
        for t in self._build_scene().texts:
            self._win._draw_text(canvas, t)

        x, y = self._screen_pos(h)
        ok = self._win.push(w, h, x, y)
        if ok:
            self._win.pump()
        return ok


def _fill_rect(canvas: np.ndarray, x: int, y: int, w: int, h: int,
               color: tuple[int, int, int], alpha: float) -> None:
    """填一个半透明矩形（画布是预乘 alpha 的 BGRA）。"""
    x0, y0 = max(0, int(x)), max(0, int(y))
    x1, y1 = min(canvas.shape[1], int(x + w)), min(canvas.shape[0], int(y + h))
    if x1 <= x0 or y1 <= y0:
        return
    a = int(max(0.0, min(1.0, alpha)) * 255)
    b, g, r = color[0], color[1], color[2]
    reg = canvas[y0:y1, x0:x1]
    reg[:, :, 0] = (b * a) // 255
    reg[:, :, 1] = (g * a) // 255
    reg[:, :, 2] = (r * a) // 255
    reg[:, :, 3] = a


def _stroke_rect(canvas: np.ndarray, x: int, y: int, w: int, h: int,
                 color: tuple[int, int, int], alpha: float) -> None:
    """画 1px 边框（只描边，不填充）。"""
    _fill_rect(canvas, x, y, w, 1, color, alpha)
    _fill_rect(canvas, x, y + h - 1, w, 1, color, alpha)
    _fill_rect(canvas, x, y, 1, h, color, alpha)
    _fill_rect(canvas, x + w - 1, y, 1, h, color, alpha)
