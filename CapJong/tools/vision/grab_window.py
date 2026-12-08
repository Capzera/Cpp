"""直接抓窗口自身内容（PrintWindow），不管它被不被遮挡。

为什么需要
    屏幕截图（mss）抓的是**屏幕像素**。如果窗口被别的窗口盖住、
    或者在另一个虚拟桌面上，抓到的就是**下面的东西**。
    `PrintWindow` 直接问窗口"你自己画了什么"，与 z 序无关。

    对 Unity / Chromium 这类 GPU 渲染的窗口，
    需要 `PW_RENDERFULLCONTENT`（flag=2）才能拿到内容。

同时提供 OCR 定位 UI 元素的能力。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import subprocess
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "runtime"))

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
user32.PrintWindow.restype = wt.BOOL
user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC
user32.ReleaseDC.argtypes = [wt.HDC, wt.HWND]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]

gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.GetDIBits.argtypes = [
    wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT,
]
gdi32.GetDIBits.restype = ctypes.c_int
gdi32.BitBlt.argtypes = [
    wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HDC, ctypes.c_int, ctypes.c_int, wt.UINT,
]

PW_RENDERFULLCONTENT = 0x00000002
SRCCOPY = 0x00CC0020

OCR_PS = os.path.join(os.path.dirname(__file__), "ocr.ps1")
TMP_DIR = r"D:\CapJongData\captures\_pwtmp"


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


def grab_window(hwnd: int, flags: int = PW_RENDERFULLCONTENT) -> np.ndarray | None:
    """抓窗口内容，返回 BGR 图像。"""
    rc = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc))
    w, h = rc.right - rc.left, rc.bottom - rc.top
    if w <= 0 or h <= 0:
        return None

    hdc = user32.GetDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(mem, bmp)
    ok = user32.PrintWindow(hwnd, mem, flags)
    if not ok:
        # 退回 BitBlt
        gdi32.BitBlt(mem, 0, 0, w, h, hdc, 0, 0, SRCCOPY)

    bi = BITMAPINFO()
    bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.bmiHeader.biWidth = w
    bi.bmiHeader.biHeight = -h          # 自上而下
    bi.bmiHeader.biPlanes = 1
    bi.bmiHeader.biBitCount = 32
    bi.bmiHeader.biCompression = 0

    buf = np.zeros((h, w, 4), dtype=np.uint8)
    got = gdi32.GetDIBits(mem, bmp, 0, h, buf.ctypes.data,
                          ctypes.byref(bi), 0)
    gdi32.SelectObject(mem, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(hwnd, hdc)

    if got == 0:
        return None
    return buf[:, :, :3].copy()           # BGRA -> BGR


def ocr_lines(img: np.ndarray, path: str | None = None) -> list[dict]:
    """对图像做 OCR，返回 [{text, x, y, w, h}]。"""
    if path is None:
        os.makedirs(TMP_DIR, exist_ok=True)
        path = os.path.join(TMP_DIR, "ocr.png")
    cv2.imwrite(path, img)
    try:
        out = subprocess.run(
            ["powershell", "-ExecutionPolicy", "Bypass", "-File", OCR_PS,
             "-Image", path, "-Json"],
            capture_output=True, text=True, timeout=90,
            encoding="utf-8", errors="replace",
        )
        if out.returncode != 0 or not out.stdout.strip():
            return []
        return json.loads(out.stdout.strip()).get("lines", [])
    except Exception:
        return []
    finally:
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass


def find_windows(process: str) -> list:
    from window_finder import enumerate_windows
    return [w for w in enumerate_windows(include_invisible=True)
            if w.process.lower() == process.lower()]


def main():
    proc = sys.argv[1] if len(sys.argv) > 1 else "Jantama_MahjongSoul.exe"
    out = sys.argv[2] if len(sys.argv) > 2 else r"D:\CapJongData\captures\mjs_pw.png"
    wins = find_windows(proc)
    if not wins:
        print(f"没找到 {proc} 的窗口")
        return 1
    w = wins[0]
    print(f"窗口 hwnd={w.hwnd} client={w.client_w}x{w.client_h} title='{w.title}'")

    img = grab_window(w.hwnd)
    if img is None:
        print("抓不到窗口内容")
        return 1
    cv2.imwrite(out, img)
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    print(f"已存 {out}  shape={img.shape}  亮度均值={g.mean():.1f} "
          f"最亮={g.max()}  非黑像素={int((g > 20).sum())}")

    lines = ocr_lines(img)
    print(f"\nOCR 找到 {len(lines)} 行文字:")
    for ln in lines:
        print(f"  ({ln['x']:>5},{ln['y']:>5}) {ln['w']:>4}x{ln['h']:<4} {ln['text']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
