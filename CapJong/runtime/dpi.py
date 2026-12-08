"""DPI 感知（D-029）。

必须在**任何**取坐标 / 建窗口之前调用，否则 Win32 会把坐标虚拟化。

坑
    本机物理屏 3840x2160，系统开了 150% 缩放。
    - 非 DPI 感知进程里 `GetSystemMetrics` 报 2560x1440（逻辑像素）
    - 而 mss / PrintWindow 抓到的是 3840x2160（物理像素）

    两者差 1.5 倍 → 用逻辑坐标换算鼠标点击位置会点歪 1.5 倍距离；
    用逻辑尺寸建 PrintWindow 的 DC 只会抓到窗口的左上角 2/3。

解法
    进程启动早期调用 `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)`，
    之后所有 Win32 坐标都是物理像素，与 mss / PrintWindow 对齐。
"""
from __future__ import annotations

import ctypes

DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
DPI_AWARENESS_PER_MONITOR = 2

_mode = "none"

try:
    # Windows 10 1703+：per-monitor v2，最好
    ctypes.windll.user32.SetProcessDpiAwarenessContext(
        DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
    _mode = "per-monitor-v2"
except Exception:
    try:
        # Windows 8.1+
        ctypes.windll.shcore.SetProcessDpiAwareness(DPI_AWARENESS_PER_MONITOR)
        _mode = "per-monitor"
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
            _mode = "system"
        except Exception:
            _mode = "none"

DPI_MODE = _mode


def is_dpi_aware() -> bool:
    return _mode != "none"
