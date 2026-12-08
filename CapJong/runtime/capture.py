"""窗口捕获 —— PrintWindow 优先（后台可抓），mss 兜底。

对应 Architecture.md §L1 `capture.py`。

要点：
- 抓的是**客户区**，不是整个窗口 → 坐标天然与 CaptureTarget.region 对齐
- **PrintWindow + PW_RENDERFULLCONTENT**：直接问窗口"你自己画了什么"，
  与 z 序 / 遮挡 / 前后台**完全无关** → 游戏在后台也能识别（D-027）
- mss 只能抓屏幕像素，窗口被挡就抓到别的东西 → 降级兜底

实测（2560x1440 Steam 版雀魂，D-027）：
    PrintWindow(flag=2) 被完全遮挡时抓取，与前台画面差异仅 13/255
    PrintWindow(flag=0) 被遮挡时抓取 = 全黑（不可用）
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import time
from dataclasses import dataclass

import numpy as np

try:
    from .window_finder import client_origin_offset, is_valid
except ImportError:  # Direct script compatibility.
    from window_finder import client_origin_offset, is_valid
try:
    from .window_source import CaptureTarget
except ImportError:
    from window_source import CaptureTarget


@dataclass
class Frame:
    """一帧图像。`origin` 是该帧左上角对应的客户区相对坐标。"""

    image: np.ndarray  # HxWx3, uint8, RGB
    timestamp: float
    origin: tuple[int, int] = (0, 0)

    @property
    def shape(self) -> tuple[int, int]:
        return self.image.shape[0], self.image.shape[1]


class CaptureError(RuntimeError):
    pass


# --- Win32 GDI 绑定（PrintWindow 路径） --------------------------------

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

_user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
_user32.PrintWindow.restype = wt.BOOL
_user32.GetDC.argtypes = [wt.HWND]
_user32.GetDC.restype = wt.HDC
_user32.ReleaseDC.argtypes = [wt.HDC, wt.HWND]
_user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
_gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
_gdi32.CreateCompatibleDC.restype = wt.HDC
_gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
_gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
_gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
_gdi32.SelectObject.restype = wt.HGDIOBJ
_gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
_gdi32.DeleteDC.argtypes = [wt.HDC]
_gdi32.GetDIBits.argtypes = [
    wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT,
]
_gdi32.GetDIBits.restype = ctypes.c_int

PW_RENDERFULLCONTENT = 0x00000002
SRCCOPY = 0x00CC0020


def _window_size(hwnd: int) -> tuple[int, int]:
    """窗口矩形的屏幕尺寸（含标题栏/边框）。"""
    r = wt.RECT()
    _user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.right - r.left, r.bottom - r.top


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


class MssCapture:
    """mss 全屏抓取 + 裁剪。实现简单、稳定，作为主实现与兜底路径。"""

    def __init__(self):
        self._sct = None

    def start(self) -> bool:
        try:
            import mss

            self._sct = mss.mss()
            return True
        except Exception:
            self._sct = None
            return False

    def available(self) -> bool:
        return self._sct is not None

    def grab(self, region: tuple[int, int, int, int]) -> np.ndarray | None:
        if self._sct is None:
            return None
        try:
            left, top, width, height = region
            if width <= 0 or height <= 0:
                return None
            raw = self._sct.grab({"left": left, "top": top, "width": width, "height": height})
            return np.asarray(raw)[:, :, :3][:, :, ::-1].copy()
        except Exception:
            return None

    def stop(self) -> None:
        if self._sct is not None:
            try:
                self._sct.close()
            except Exception:
                pass
            self._sct = None


class PrintWindowCapture:
    """用 `PrintWindow(PW_RENDERFULLCONTENT)` 直接问窗口要它自己的画面。

    这是**唯一能在游戏处于后台/被遮挡时仍然拿到正确画面**的路径（D-027）。
    原理：Windows 合成器会缓存窗口的渲染结果，PrintWindow 直接取这个缓存，
    不经过屏幕像素 → 与 z 序、前后台、遮挡状态无关。

    代价：要求窗口是"正常可见"状态；完全最小化（`IsIconic`）时可能拿不到。
    """

    def __init__(self):
        pass

    def available(self) -> bool:
        return True

    def start(self) -> bool:
        return True

    def grab(self, hwnd: int, width: int, height: int,
             crop: tuple[int, int, int, int] | None = None) -> np.ndarray | None:
        """抓窗口。

        `crop` = 窗口坐标系内的 (x, y, w, h)，用于从"整窗画面"里裁出客户区。
        `PrintWindow` 渲染的是**整个窗口矩形**（含标题栏/边框），
        而下游坐标体系是客户区相对坐标 → 必须裁剪。
        """
        if width <= 0 or height <= 0:
            return None
        hdc = _user32.GetDC(hwnd)
        if not hdc:
            return None
        mem = _gdi32.CreateCompatibleDC(hdc)
        bmp = _gdi32.CreateCompatibleBitmap(hdc, width, height)
        old = _gdi32.SelectObject(mem, bmp)
        try:
            ok = _user32.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT)
            if not ok:
                return None
            bi = _BITMAPINFO()
            bi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
            bi.bmiHeader.biWidth = width
            bi.bmiHeader.biHeight = -height       # 自上而下
            bi.bmiHeader.biPlanes = 1
            bi.bmiHeader.biBitCount = 32
            bi.bmiHeader.biCompression = 0
            buf = np.zeros((height, width, 4), dtype=np.uint8)
            got = _gdi32.GetDIBits(mem, bmp, 0, height,
                                   buf.ctypes.data, ctypes.byref(bi), 0)
            if got == 0:
                return None
            # BGRA -> RGB
            rgb = np.empty((height, width, 3), dtype=np.uint8)
            rgb[:, :, 0] = buf[:, :, 2]
            rgb[:, :, 1] = buf[:, :, 1]
            rgb[:, :, 2] = buf[:, :, 0]
            if crop:
                cx, cy, cw, ch = crop
                rgb = rgb[cy:cy + ch, cx:cx + cw]
            return np.ascontiguousarray(rgb)
        finally:
            _gdi32.SelectObject(mem, old)
            _gdi32.DeleteObject(bmp)
            _gdi32.DeleteDC(mem)
            _user32.ReleaseDC(hwnd, hdc)

    def stop(self) -> None:
        pass


class WindowCapture:
    """统一的窗口捕获器。

    后端优先级（D-027）：
      1. `printwindow` —— 后台可抓，**默认首选**
      2. `mss`         —— 抓屏幕像素，窗口可见时等价，兜底
    """

    def __init__(self, backend: str = "printwindow"):
        self.backend = backend
        self.mss = MssCapture()
        self.pw = PrintWindowCapture()

    def start(self) -> str:
        if self.backend == "printwindow":
            self.pw.start()
            return self.backend
        if self.backend == "mss" and self.mss.start():
            return self.backend
        # 退化链：printwindow -> mss -> none
        if self.pw.start():
            self.backend = "printwindow"
        elif self.mss.start():
            self.backend = "mss"
        else:
            self.backend = "none"
        return self.backend

    def grab(self, target: CaptureTarget) -> Frame | None:
        if not is_valid(target.hwnd):
            return None

        # 客户区原点在屏幕上的绝对位置
        ox, oy = client_origin_offset(target.hwnd)
        abs_x = target.client_x + ox
        abs_y = target.client_y + oy

        if target.region:
            rx, ry, rw, rh = target.region
            abs_x += rx
            abs_y += ry
        else:
            rw, rh = target.client_size

        img = None
        if self.backend == "printwindow":
            # PrintWindow 抓的是整窗矩形（win_w x win_h），
            # 客户区在其中的偏移 = 窗口原点 - 客户区原点（D-027）
            ww, wh = _window_size(target.hwnd)
            ox, oy = client_origin_offset(target.hwnd)
            img = self.pw.grab(target.hwnd, ww, wh, crop=(-ox, -oy, rw, rh))
            if img is None and self.mss.available():
                # PrintWindow 偶发失败 -> 退回 mss
                img = self.mss.grab((abs_x, abs_y, rw, rh))
        elif self.backend == "mss":
            img = self.mss.grab((abs_x, abs_y, rw, rh))

        if img is None:
            return None

        origin = (target.region[0], target.region[1]) if target.region else (0, 0)
        return Frame(image=img, timestamp=time.perf_counter(), origin=origin)

    def stop(self) -> None:
        self.mss.stop()
        self.pw.stop()
        self.backend = "none"
