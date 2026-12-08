"""窗口枚举与元数据（Windows）。

对应 Architecture.md §L1 `window_finder.py`。
零外部依赖：ctypes + kernel32。

DPI（D-029）
    必须**先** import `dpi` 把进程设为 per-monitor DPI aware，
    否则 `GetClientRect` / `GetWindowRect` 返回的是**逻辑像素**，
    而 mss / PrintWindow 抓的是**物理像素** —— 两者差缩放倍率，
    会导致采集区域错位、点击位置点歪。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
from dataclasses import dataclass
from typing import Iterator

try:
    from . import dpi  # noqa: F401 -- enable DPI awareness before Win32 calls.
except ImportError:
    import dpi  # noqa: F401


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wt.LONG),
        ("top", wt.LONG),
        ("right", wt.LONG),
        ("bottom", wt.LONG),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG)]


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

user32.EnumWindows.argtypes = [EnumWindowsProc, wt.LPARAM]
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(POINT)]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.IsIconic.argtypes = [wt.HWND]
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = wt.LONG
user32.IsWindow.argtypes = [wt.HWND]

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [
    wt.HANDLE,
    wt.DWORD,
    wt.LPWSTR,
    ctypes.POINTER(wt.DWORD),
]
kernel32.CloseHandle.argtypes = [wt.HANDLE]

GWL_STYLE = -16
WS_CHILD = 0x40000000


@dataclass
class WindowInfo:
    """一个顶层窗口的元信息。坐标均为屏幕绝对坐标。"""

    hwnd: int
    pid: int
    process: str
    class_name: str
    title: str
    client_w: int
    client_h: int
    win_w: int
    win_h: int
    client_x: int
    client_y: int
    visible: bool
    minimized: bool

    @property
    def client_size(self) -> tuple[int, int]:
        return self.client_w, self.client_h

    @property
    def has_client_area(self) -> bool:
        return self.client_w > 0 and self.client_h > 0

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return (
            f"<WindowInfo {self.process} '{self.title[:28]}' "
            f"class={self.class_name} client={self.client_w}x{self.client_h}>"
        )


def _process_name(pid: int) -> str:
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        size = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value.rsplit("\\", 1)[-1]
        return ""
    finally:
        kernel32.CloseHandle(h)


def _class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _is_top_level(hwnd: int) -> bool:
    style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    return not bool(style & WS_CHILD)


def enumerate_windows(include_invisible: bool = False) -> list[WindowInfo]:
    """列出所有顶层窗口。"""
    rows: list[WindowInfo] = []

    def cb(hwnd, _lparam):
        visible = bool(user32.IsWindowVisible(hwnd))
        if not visible and not include_invisible:
            return True
        if not _is_top_level(hwnd):
            return True

        n = user32.GetWindowTextLengthW(hwnd)
        title = ""
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            title = buf.value

        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        c = RECT()
        w = RECT()
        user32.GetClientRect(hwnd, ctypes.byref(c))
        user32.GetWindowRect(hwnd, ctypes.byref(w))

        # 客户区原点的**屏幕绝对坐标**。
        # 注意：GetClientRect 返回的是客户区相对坐标（left/top 恒为 0），
        # 必须用 ClientToScreen 换算成屏幕绝对坐标，
        # 否则窗口不在屏幕原点时采集区域会整体偏移（D-027）。
        pt = POINT(0, 0)
        user32.ClientToScreen(hwnd, ctypes.byref(pt))

        rows.append(
            WindowInfo(
                hwnd=int(hwnd),
                pid=int(pid.value),
                process=_process_name(pid.value),
                class_name=_class_name(hwnd),
                title=title,
                client_w=c.right - c.left,
                client_h=c.bottom - c.top,
                win_w=w.right - w.left,
                win_h=w.bottom - w.top,
                client_x=pt.x,
                client_y=pt.y,
                visible=visible,
                minimized=bool(user32.IsIconic(hwnd)),
            )
        )
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return rows


def iter_windows(include_invisible: bool = False) -> Iterator[WindowInfo]:
    yield from enumerate_windows(include_invisible)


def is_valid(hwnd: int) -> bool:
    return bool(user32.IsWindow(hwnd))


def foreground_window() -> int:
    return int(user32.GetForegroundWindow() or 0)


def client_origin_offset(hwnd: int) -> tuple[int, int]:
    """客户区原点相对窗口左上角的偏移。

    Unity / Chromium 这类窗口的客户区原点通常与窗口原点不同，
    采集与点击都必须用这个偏移换算。
    """
    c = RECT()
    w = RECT()
    user32.GetClientRect(hwnd, ctypes.byref(c))
    user32.GetWindowRect(hwnd, ctypes.byref(w))
    return w.left - c.left, w.top - c.top
