"""截图采集工具 —— 建标注集用。

用法:
    python tools/vision/capture.py --source steam --out D:\\CapJongData\\captures\\steam
    python tools/vision/capture.py --source browser --out ... --interval 0.5 --count 100
    python tools/vision/capture.py --source steam --out ... --once
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "runtime"))

from capture import WindowCapture  # noqa: E402
from window_source import build_source  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="auto", help="auto / browser / steam / manual")
    ap.add_argument("--hwnd", type=int, default=0)
    ap.add_argument("--out", default=r"D:\CapJongData\captures")
    ap.add_argument("--interval", type=float, default=1.0, help="抓帧间隔(秒)")
    ap.add_argument("--count", type=int, default=0, help="抓多少帧，0=直到 Ctrl-C")
    ap.add_argument("--once", action="store_true", help="只抓一帧就退出")
    ap.add_argument("--prefix", default="shot")
    args = ap.parse_args()

    src = build_source(args.source, args.hwnd or None)
    target = src.find()
    if target is None:
        print(f"[ERROR] {args.source} 没找到窗口")
        return 1

    print(f"目标: {target.process} '{target.title}' {target.client_size} kind={target.kind.value}")
    os.makedirs(args.out, exist_ok=True)

    cap = WindowCapture()
    backend = cap.start()
    print(f"捕获后端: {backend}")
    if backend == "none":
        return 1

    import cv2

    n = 0
    try:
        while args.count == 0 or n < args.count:
            f = cap.grab(target)
            if f is None:
                print("[WARN] 抓取失败（窗口最小化或被遮挡？）")
                time.sleep(max(args.interval, 0.5))
                continue
            path = os.path.join(args.out, f"{args.prefix}_{n:05d}.png")
            cv2.imwrite(path, f.image[:, :, ::-1])
            n += 1
            if n <= 3 or n % 20 == 0:
                print(f"[{n}] {f.shape[1]}x{f.shape[0]} -> {path}")
            if args.once:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n中断")
    finally:
        cap.stop()

    print(f"共保存 {n} 张到 {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
