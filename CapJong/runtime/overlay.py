"""透明覆盖层 —— 在雀魂窗口上直接画建议箭头（M4）。

为什么不用 PyQt6
    项目已经有一套纯 ctypes 的 Win32 封装（`window_finder.py`），
    覆盖层用同一套底层做，**不引入新依赖**，也不和 Qt 事件循环打架。

原理
    创建一个**分层窗口**（WS_EX_LAYERED）：
      * `UpdateLayeredWindow` + `ULW_ALPHA` 逐像素 alpha -> 真透明
      * `WS_EX_TRANSPARENT` 鼠标穿透 -> 不挡雀魂的点击
      * `WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE` 不进任务栏、不抢焦点
    窗口位置**跟随**目标窗口的客户区（每帧 `SetWindowPos`）。

绘制
    自己维护一块 32bpp **预乘 alpha** 的 BGRA 画布（numpy），
    所有图形（箭头/框/文字）都由 numpy 画好，再整块推给窗口。

    文字用 GDI 渲染成"黑底白字"，黑底即 alpha=0，
    白字覆盖率即 alpha -> 天然得到抗锯齿的半透明文字。

坐标系
    画布坐标 = **客户区相对坐标**，与 `CaptureTarget` / 识别结果一致，
    所以识别框可以直接拿来画，不用换算。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
from dataclasses import dataclass, field

import numpy as np

# ----------------------------------------------------------------------
# Win32 常量
# ----------------------------------------------------------------------
WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
HWND_TOPMOST = -1
SW_SHOWNA = 8
SW_SHOW = 5

ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01

DIB_RGB_COLORS = 0
SRCCOPY = 0x00CC0020
TRANSPARENT = 1
DT_CALCRECT = 0x00000400
DT_SINGLELINE = 0x00000020
DT_NOPREFIX = 0x00000800
ANTIALIASED_QUALITY = 4
CLEARTYPE_QUALITY = 5

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)


class BLENDFUNCTION(ctypes.Structure):
    """Alpha 混合参数。"""

    _fields_ = [
        ("BlendOp", wt.BYTE),
        ("BlendFlags", wt.BYTE),
        ("SourceConstantAlpha", wt.BYTE),
        ("AlphaFormat", wt.BYTE),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


user32.GetDC.restype = wt.HDC
user32.GetDC.argtypes = [wt.HWND]
user32.ReleaseDC.argtypes = [wt.HDC, wt.HWND]
user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [
    wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID,
]
user32.SetWindowPos.argtypes = [
    wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wt.UINT,
]
user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, wt.LONG]
user32.SetWindowLongW.restype = wt.LONG
user32.DefWindowProcW.restype = ctypes.c_longlong
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.RegisterClassW.argtypes = [wt.LPVOID]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowTextW.argtypes = [wt.HWND, wt.LPCWSTR]
user32.MoveWindow.argtypes = [
    wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT,
]

gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateDIBSection.restype = wt.HBITMAP
gdi32.CreateDIBSection.argtypes = [
    wt.HDC, ctypes.c_void_p, wt.DWORD,
    ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD,
]
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.CreateFontW.restype = wt.HGDIOBJ
gdi32.CreateFontW.argtypes = [
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD,
    wt.DWORD, wt.LPCWSTR,
]
gdi32.SetBkMode.argtypes = [wt.HDC, ctypes.c_int]
gdi32.SetTextColor.argtypes = [wt.HDC, wt.COLORREF]
gdi32.SetBkMode.restype = ctypes.c_int
gdi32.SetTextColor.restype = wt.COLORREF

# DrawTextW 在 user32 里
user32.DrawTextW.argtypes = [
    wt.HDC, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.RECT), wt.UINT,
]
user32.DrawTextW.restype = ctypes.c_int

user32.UpdateLayeredWindow.argtypes = [
    wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE),
    wt.HDC, ctypes.POINTER(wt.POINT), wt.COLORREF,
    ctypes.POINTER(BLENDFUNCTION), wt.DWORD,
]
user32.UpdateLayeredWindow.restype = wt.BOOL
user32.DestroyWindow.argtypes = [wt.HWND]
user32.RegisterClassW.restype = wt.ATOM
user32.PeekMessageW.argtypes = [
    ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT,
]
user32.PeekMessageW.restype = wt.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.restype = ctypes.c_longlong
user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
user32.PostQuitMessage.argtypes = [ctypes.c_int]


# ----------------------------------------------------------------------
# 绘制原语（全部在 numpy 上做）
# ----------------------------------------------------------------------
def _blend(canvas: np.ndarray, rgb: tuple[int, int, int], alpha: float, x0: int, y0: int,
           x1: int, y1: int, mask: np.ndarray) -> None:
    """把 `rgb` 按 `mask`（0~1 的覆盖率）合成到画布的指定区域。

    画布是**预乘 alpha** 的 BGRA，所以这里必须用 `rgb * a` 写入。
    `mask` 的形状必须正好是 (y1-y0, x1-x0)。
    """
    h, w = canvas.shape[:2]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    if x1 <= x0 or y1 <= y0:
        return
    m = mask[: y1 - y0, : x1 - x0]
    if m.size == 0:
        return
    a = (m * alpha).astype(np.float32)
    reg = canvas[y0:y1, x0:x1].astype(np.float32)
    # 预乘：out_rgb = src_rgb * a + dst_rgb * (1 - a)
    for i in range(3):
        reg[:, :, 2 - i] = rgb[i] * a + reg[:, :, 2 - i] * (1 - a)
    reg[:, :, 3] = a * 255.0 + reg[:, :, 3] * (1 - a)
    canvas[y0:y1, x0:x1] = np.clip(reg, 0, 255).astype(np.uint8)


def fill_polygon(canvas: np.ndarray, pts: list[tuple[float, float]],
                 rgb: tuple[int, int, int], alpha: float = 1.0, ss: int = 4) -> None:
    """抗锯齿填充多边形（凸或简单凹多边形）。

    做法：在 `ss` 倍超采样网格上做**射线法**判内外，
    再把每个像素的 `ss*ss` 个子样本取平均 -> 得到覆盖率。
    """
    if len(pts) < 3:
        return
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, x1 = int(np.floor(min(xs))), int(np.ceil(max(xs)))
    y0, y1 = int(np.floor(min(ys))), int(np.ceil(max(ys)))
    h, w = canvas.shape[:2]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    if x1 <= x0 or y1 <= y0:
        return

    # 多边形顶点（超采样坐标，与采样点同一坐标系）
    P = np.array(pts, dtype=np.float64) * ss

    # 采样点中心（超采样坐标）
    gx = (np.arange(x0 * ss, x1 * ss, dtype=np.float64) + 0.5)
    gy = (np.arange(y0 * ss, y1 * ss, dtype=np.float64) + 0.5)
    XX, YY = np.meshgrid(gx, gy)

    inside = np.zeros(XX.shape, dtype=bool)
    n = len(P)
    for i in range(n):
        ax, ay = P[i]
        bx, by = P[(i + 1) % n]
        if ay == by:
            continue
        cond = (ay > YY) != (by > YY)
        xint = (bx - ax) * (YY - ay) / (by - ay) + ax
        inside ^= cond & (XX < xint)

    # 折回原分辨率：(h, w, ss, ss) -> (h, w)
    mask = inside.reshape(y1 - y0, x1 - x0, ss, ss).mean(axis=(2, 3))
    _blend(canvas, rgb, alpha, x0, y0, x1, y1, mask)


def draw_rect(canvas: np.ndarray, x: int, y: int, w: int, h: int,
              rgb: tuple[int, int, int], alpha: float = 1.0, thickness: int = 2) -> None:
    """画矩形边框。"""
    t = max(1, thickness)
    fill_polygon(canvas, [(x, y), (x + w, y), (x + w, y + t), (x, y + t)], rgb, alpha)
    fill_polygon(canvas, [(x, y + h - t), (x + w, y + h - t), (x + w, y + h), (x, y + h)],
                 rgb, alpha)
    fill_polygon(canvas, [(x, y), (x + t, y), (x + t, y + h), (x, y + h)], rgb, alpha)
    fill_polygon(canvas, [(x + w - t, y), (x + w, y), (x + w, y + h), (x + w - t, y + h)],
                 rgb, alpha)


def draw_arrow(canvas: np.ndarray, cx: float, cy: float, size: float = 14.0,
               rgb: tuple[int, int, int] = (0, 230, 120), alpha: float = 0.95,
               up: bool = True) -> None:
    """在 (cx, cy) 画一个实心三角箭头（尖端朝上或朝下）。"""
    s = size
    if up:
        pts = [(cx, cy - s), (cx - s * 0.85, cy + s * 0.7), (cx + s * 0.85, cy + s * 0.7)]
    else:
        pts = [(cx, cy + s), (cx - s * 0.85, cy - s * 0.7), (cx + s * 0.85, cy - s * 0.7)]
    fill_polygon(canvas, pts, rgb, alpha)


# ----------------------------------------------------------------------
# 标注数据
# ----------------------------------------------------------------------
@dataclass
class TileMark:
    """一张牌上的标记。"""

    box: tuple[int, int, int, int]   # 客户区相对坐标 (x, y, w, h)
    rank: int = 0                     # 1 = 最优
    color: tuple[int, int, int] = (0, 230, 120)
    label: str = ""


@dataclass
class TextMark:
    """一段文本。"""

    x: int
    y: int
    text: str
    color: tuple[int, int, int] = (255, 255, 255)
    size: int = 15
    bold: bool = False
    outline: bool = True


@dataclass
class OverlayScene:
    """一帧要画的所有东西。"""

    marks: list[TileMark] = field(default_factory=list)
    texts: list[TextMark] = field(default_factory=list)
    banner: str = ""                  # 顶部横幅（如"进攻/守备"）


# ----------------------------------------------------------------------
# 覆盖层窗口
# ----------------------------------------------------------------------
class OverlayWindow:
    """置顶、透明、鼠标穿透的覆盖层窗口。"""

    def __init__(self, title: str = "CapJongOverlay"):
        self.title = title
        self.hwnd: int | None = None
        self._hdc: int | None = None
        self._mem_dc: int | None = None
        self._bmp: int | None = None
        self._bits_ptr = None
        self._canvas: np.ndarray | None = None
        self._size = (0, 0)
        self._font_cache: dict[tuple[int, bool], int] = {}
        self._class_name = "CapJongOverlayClass"
        self._registered = False
        self._wndproc = None      # 必须持有引用，否则被 GC 后回调会崩
        self._old_bmp = None

    # ---------- 窗口创建 ----------
    def create(self) -> bool:
        if self.hwnd:
            return True

        hinst = ctypes.windll.kernel32.GetModuleHandleW(None)

        wndproc = ctypes.WINFUNCTYPE(
            ctypes.c_longlong, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM
        )(lambda h, m, w, l: user32.DefWindowProcW(h, m, w, l))
        # 保持引用，否则回调被 GC 后窗口消息一到就崩
        self._wndproc = wndproc

        class WNDCLASS(ctypes.Structure):
            _fields_ = [
                ("style", wt.UINT), ("lpfnWndProc", ctypes.c_void_p),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR),
            ]

        wc = WNDCLASS()
        wc.style = 0x0008 | 0x0002  # CS_DBLCLKS | CS_OWNDC  (0x8 | 0x2)
        wc.lpfnWndProc = ctypes.cast(wndproc, ctypes.c_void_p).value
        wc.hInstance = hinst
        wc.lpszClassName = self._class_name
        user32.RegisterClassW(ctypes.byref(wc))
        self._registered = True

        ex = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        self.hwnd = int(user32.CreateWindowExW(
            ex, self._class_name, self.title, WS_POPUP,
            0, 0, 10, 10, None, None, hinst, None,
        ) or 0)
        if not self.hwnd:
            return False

        # 屏幕 DC + 内存 DC + 32bpp DIB
        self._hdc = int(user32.GetDC(None))
        self._mem_dc = int(gdi32.CreateCompatibleDC(self._hdc))
        self._ensure_dib(1, 1)
        return True

    def _ensure_dib(self, w: int, h: int) -> None:
        """确保 DIB 尺寸够大（只增不减，避免频繁重分配）。"""
        if self._size[0] >= w and self._size[1] >= h and self._bits_ptr is not None:
            return
        bw = max(w, self._size[0], 64)
        bh = max(h, self._size[1], 64)

        if self._bmp:
            gdi32.SelectObject(self._mem_dc, self._old_bmp)
            gdi32.DeleteObject(self._bmp)
        if self._bits_ptr:
            self._bits_ptr = None

        bi = BITMAPINFO()
        bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bi.bmiHeader.biWidth = bw
        bi.bmiHeader.biHeight = -bh          # 负数 = 自上而下
        bi.bmiHeader.biPlanes = 1
        bi.bmiHeader.biBitCount = 32
        bi.bmiHeader.biCompression = 0       # BI_RGB

        bits = ctypes.c_void_p()
        bmp = gdi32.CreateDIBSection(
            self._mem_dc, ctypes.byref(bi), DIB_RGB_COLORS,
            ctypes.byref(bits), None, 0,
        )
        if not bmp:
            return
        self._bmp = int(bmp)
        self._old_bmp = gdi32.SelectObject(self._mem_dc, self._bmp)
        self._bits_ptr = bits
        self._size = (bw, bh)
        self._canvas = np.frombuffer(
            (ctypes.c_ubyte * (bw * bh * 4)).from_address(bits.value),
            dtype=np.uint8,
        ).reshape(bh, bw, 4)

    # ---------- 绘制 ----------
    def _font(self, size: int, bold: bool):
        key = (size, bold)
        f = self._font_cache.get(key)
        if f is None:
            f = int(gdi32.CreateFontW(
                -size, 0, 0, 0,
                700 if bold else 400,   # 粗体
                0, 0, 0,
                1,                      # DEFAULT_CHARSET
                0, 0, 0, 0,
                "Microsoft YaHei UI",
            ))
            self._font_cache[key] = f
        return f

    def _draw_text(self, canvas: np.ndarray, mark: TextMark) -> None:
        """用 GDI 渲染文字到画布。

        技巧：先在目标区域填 0（透明黑），再用 GDI 以**白色**画字。
        GDI 只写 RGB 不写 alpha，于是白色字的覆盖率就编码在 RGB 里 ——
        取出来当 alpha，再换成想要的颜色，得到抗锯齿的半透明文字。

        `outline=True` 时额外画一圈深色描边，保证在浅色牌面上也看得清。
        """
        h, w = canvas.shape[:2]
        font = self._font(mark.size, mark.bold)
        old_font = gdi32.SelectObject(self._mem_dc, font)
        old_bk = gdi32.SetBkMode(self._mem_dc, TRANSPARENT)
        old_color = gdi32.SetTextColor(self._mem_dc, 0x00FFFFFF)

        # 量一下文字大小
        rc = wt.RECT(0, 0, 0, 0)
        user32.DrawTextW(self._mem_dc, mark.text, len(mark.text), ctypes.byref(rc),
                         DT_CALCRECT | DT_SINGLELINE | DT_NOPREFIX)
        tw = max(1, rc.right - rc.left)
        th = max(1, rc.bottom - rc.top)

        x = mark.x
        y = mark.y
        pad = 2 if mark.outline else 0
        # 目标区域（留余量给描边）
        rx0, ry0 = max(0, x - pad), max(0, y - pad)
        rx1, ry1 = min(w, x + tw + pad), min(h, y + th + pad)
        if rx1 <= rx0 or ry1 <= ry0:
            gdi32.SelectObject(self._mem_dc, old_font)
            gdi32.SetBkMode(self._mem_dc, old_bk)
            gdi32.SetTextColor(self._mem_dc, old_color)
            return

        reg = canvas[ry0:ry1, rx0:rx1]
        reg[:] = 0  # 透明底

        # 描边：先用深色画一圈偏移的字，再正常画白字
        if mark.outline:
            old_color2 = gdi32.SetTextColor(self._mem_dc, 0x00000000)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                rcs = wt.RECT(x + dx, y + dy, x + tw + 4 + dx, y + th + 4 + dy)
                user32.DrawTextW(self._mem_dc, mark.text, len(mark.text),
                                 ctypes.byref(rcs), DT_SINGLELINE | DT_NOPREFIX)
            gdi32.SetTextColor(self._mem_dc, old_color2)

        rc2 = wt.RECT(x, y, x + tw + 4, y + th + 4)
        user32.DrawTextW(self._mem_dc, mark.text, len(mark.text), ctypes.byref(rc2),
                         DT_SINGLELINE | DT_NOPREFIX)

        # 白度 = 覆盖率 -> alpha
        cov = reg[:, :, 0].astype(np.float32) / 255.0
        a = cov * 255.0
        # 换成想要的颜色（预乘）
        for i in range(3):
            reg[:, :, 2 - i] = mark.color[i] * (a / 255.0)
        reg[:, :, 3] = a

        gdi32.SelectObject(self._mem_dc, old_font)
        gdi32.SetBkMode(self._mem_dc, old_bk)
        gdi32.SetTextColor(self._mem_dc, old_color)

    def render(self, scene: OverlayScene, width: int, height: int) -> np.ndarray:
        """把场景画成画布（返回 BGRA numpy 数组）。"""
        self._ensure_dib(width, height)
        canvas = self._canvas
        if canvas is None:
            return np.zeros((height, width, 4), dtype=np.uint8)
        # 只清掉实际使用到的区域
        canvas[:height, :width] = 0

        for m in scene.marks:
            x, y, w, h = m.box
            color = m.color
            draw_rect(canvas, x, y, w, h, color, 0.95, 2)
            if m.rank:
                # D-133：箭头画在牌**上方**，尖端朝下指向牌。
                # （手牌在画面最底部，牌下方没有空间，
                #   箭头会被画到屏幕外。）
                ax, ay = x + w / 2, max(14.0, y - 16)
                draw_arrow(canvas, ax, ay, 13, color, 0.95, up=False)
                # 序号画在牌内左上角
                self._draw_text(canvas, TextMark(
                    x + 4, y + 20, str(m.rank), color, 15, True))

        for t in scene.texts:
            self._draw_text(canvas, t)

        if scene.banner:
            self._draw_text(canvas, TextMark(
                16, 12, scene.banner, (255, 235, 120), 17, True))

        return canvas[:height, :width]

    # ---------- 推送到屏幕 ----------
    def pump(self) -> None:
        """处理窗口消息（关键！）。

        分层窗口必须有人**持续派发消息**才会真正显示出来：
        `UpdateLayeredWindow` 只是把位图交给 DWM，
        窗口的显示、置顶、移动都要靠消息循环驱动。

        少了这一步，窗口存在但**屏幕上什么都看不到**。
        """
        msg = wt.MSG()
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):  # PM_REMOVE
            if msg.message == 0x0012:  # WM_QUIT
                return
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def push(self, width: int, height: int, x: int, y: int) -> bool:
        """把画布推到屏幕上的 (x, y)（屏幕绝对坐标）。"""
        if not self.hwnd or self._canvas is None:
            return False
        if not self._size[0] >= width or not self._size[1] >= height:
            self._ensure_dib(width, height)

        # 画布是预乘 alpha，UpdateLayeredWindow 要的就是预乘
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        pt_dst = wt.POINT(int(x), int(y))
        sz = wt.SIZE(int(width), int(height))
        pt_src = wt.POINT(0, 0)

        # 必须先显示窗口，否则 ULW 的内容没人显示
        if not user32.IsWindowVisible(self.hwnd):
            user32.ShowWindow(self.hwnd, SW_SHOWNA)

        ok = user32.UpdateLayeredWindow(
            self.hwnd, self._hdc, ctypes.byref(pt_dst), ctypes.byref(sz),
            self._mem_dc, ctypes.byref(pt_src), 0, ctypes.byref(blend), ULW_ALPHA,
        )
        if not ok:
            return False
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, int(x), int(y),
                            int(width), int(height), SWP_NOACTIVATE | SWP_SHOWWINDOW)
        # 派发消息，让 DWM 真正把这一帧画出来
        self.pump()
        return True

    def hide(self) -> None:
        if self.hwnd:
            user32.ShowWindow(self.hwnd, 0)
            self.pump()

    def show(self) -> None:
        if self.hwnd:
            user32.ShowWindow(self.hwnd, SW_SHOW)
            self.pump()

    def destroy(self) -> None:
        """按正确顺序释放 GDI 资源（顺序错了会崩）。

        顺序：先销毁窗口 -> 恢复旧位图并删��� -> 删内存 DC -> 释放屏幕 DC。
        """
        if self.hwnd:
            try:
                user32.DestroyWindow(self.hwnd)
            except Exception:
                pass
            self.hwnd = None
        self.pump()

        if self._mem_dc and self._bmp:
            try:
                if self._old_bmp:
                    gdi32.SelectObject(self._mem_dc, self._old_bmp)
                gdi32.DeleteObject(self._bmp)
            except Exception:
                pass
        self._bmp = None
        self._old_bmp = None
        self._canvas = None
        self._bits_ptr = None

        if self._mem_dc:
            try:
                gdi32.DeleteDC(self._mem_dc)
            except Exception:
                pass
            self._mem_dc = None

        if self._hdc:
            try:
                user32.ReleaseDC(None, self._hdc)
            except Exception:
                pass
            self._hdc = None

        for f in self._font_cache.values():
            try:
                gdi32.DeleteObject(f)
            except Exception:
                pass
        self._font_cache.clear()
        self._size = (0, 0)
