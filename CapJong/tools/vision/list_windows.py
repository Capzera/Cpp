"""列出本机所有可见窗口，供标定与目标窗口匹配使用。

用法:
    python tools/vision/list_windows.py
    python tools/vision/list_windows.py --json
    python tools/vision/list_windows.py --filter suphx
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import json
import sys


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wt.LONG),
        ("top", wt.LONG),
        ("right", wt.LONG),
        ("bottom", wt.LONG),
    ]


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
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [wt.HANDLE]


def _process_name(pid):
    """取进程可执行文件名，不依赖 psutil。失败返回空串。"""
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


def _class_name(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def enumerate_windows(include_invisible=False):
    rows = []

    def cb(hwnd, _):
        if not include_invisible and not user32.IsWindowVisible(hwnd):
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
        cw, ch = c.right - c.left, c.bottom - c.top
        rows.append(
            {
                "hwnd": int(hwnd),
                "pid": int(pid.value),
                "process": _process_name(pid.value),
                "class": _class_name(hwnd),
                "title": title,
                "client_w": cw,
                "client_h": ch,
                "win_w": w.right - w.left,
                "win_h": w.bottom - w.top,
                "client_x": c.left,
                "client_y": c.top,
                "has_client": cw > 0 and ch > 0,
            }
        )
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--filter", default="")
    ap.add_argument("--all", action="store_true", help="包含不可见窗口")
    args = ap.parse_args()

    rows = enumerate_windows(include_invisible=args.all)

    if args.filter:
        key = args.filter.lower()
        rows = [
            r
            for r in rows
            if key in r["title"].lower()
            or key in r["process"].lower()
            or key in r["class"].lower()
        ]

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0

    if not rows:
        print("(无匹配窗口)")
        return 0

    print(f"{'hwnd':<12}{'pid':<7}{'process':<20}{'class':<28}{'client':>12}  title")
    print("-" * 110)
    for r in rows:
        if not r["has_client"] and not args.all:
            continue
        print(
            f"{r['hwnd']:<12}{r['pid']:<7}{r['process'][:19]:<20}"
            f"{r['class'][:27]:<28}{r['client_w']:>5}x{r['client_h']:<6}  {r['title'][:60]}"
        )
    print(f"\n共 {len(rows)} 个窗口")
    return 0


if __name__ == "__main__":
    sys.exit(main())
