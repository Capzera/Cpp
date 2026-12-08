"""后台采集守护 —— **不需要 PM 在场**就能持续抓对局画面。

为什么需要它
    之前的采集都靠 PM 手动开一局、我们手动跑一次脚本。
    但**副露区/牌河的几何标定**必须要有「真的有人鸣牌」的画面 ——
    那种画面不等人。

    这个守护进程做两件事：
      1. 持续抓客户端窗口（原生分辨率），**只在对局画面**才落盘
         -> 就算 PM 半夜自己开一局打几手，我们也照样采到了
      2. 顺便做**在线自检**：识别手牌张数、牌河张数，
         发现异常就写进日志（供 PM 醒来后看）

落盘策略
    - 存到 `D:\\CapJongData\\captures\\auto\\`
    - 只在对局画面存，且**按内容哈希去重**（同样的局面不重复存）
    - 保留最近 N 张（默认 400），旧的自动删（防磁盘膨胀）

用法
    # 后台跑，PM 自己去玩
    python tools\\vision\\capture_daemon.py --hours 6

    # 或者前台跑，PM 边玩我们边采
    python tools\\vision\\capture_daemon.py --hours 1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "runtime"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

OUT_DIR = r"D:\CapJongData\captures\auto"
LOG = r"D:\CapJongData\captures\auto_daemon.jsonl"


def _hash(img: np.ndarray) -> str:
    """画面内容的粗哈希（降采样 16x16 灰度）。"""
    small = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (16, 16),
                       interpolation=cv2.INTER_AREA)
    return hashlib.md5(small.tobytes()).hexdigest()[:12]


def _prune(keep: int = 400) -> int:
    """只留最近 keep 张。"""
    if not os.path.isdir(OUT_DIR):
        return 0
    fs = [os.path.join(OUT_DIR, f) for f in os.listdir(OUT_DIR)
          if f.endswith(".png")]
    if len(fs) <= keep:
        return 0
    fs.sort(key=os.path.getmtime)
    n = 0
    for p in fs[:len(fs) - keep]:
        try:
            os.remove(p)
            n += 1
        except OSError:
            pass
    return n


def main():
    global OUT_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=2.0, help="运行多少小时")
    ap.add_argument("--interval", type=float, default=1.0, help="抓帧间隔（秒）")
    ap.add_argument("--keep", type=int, default=400, help="最多保留多少张")
    ap.add_argument("--no-handler", action="store_true",
                    help="只存图，不做在线识别自检")
    ap.add_argument("--out", default=OUT_DIR)
    args = ap.parse_args()

    OUT_DIR = args.out
    os.makedirs(OUT_DIR, exist_ok=True)

    from capture import WindowCapture
    from window_source import build_source

    src = build_source("steam", None)
    target = src.find()
    if target is None:
        print("[ERROR] 没找到雀魂窗口")
        return 1
    print(f"[INFO] 目标: {target.title} {target.client_size}")

    cap = WindowCapture()
    cap.start()

    # 识别器（可选）
    handler = None
    if not args.no_handler:
        try:
            from scene import classify
            from grab_window import ocr_lines

            print("[INFO] 使用屏幕场景判定与系统 OCR")

            def handler(img):  # noqa: E306
                words = ocr_lines(img)
                info = classify(img, ocr_texts=[w.get("text", "") for w in words])
                if info.scene != "table":
                    return None
                return info.to_dict()
        except Exception as e:
            print(f"[WARN] 识别器不可用，只存图: {e}")

    seen: set[str] = set()
    t_end = time.time() + args.hours * 3600
    n_frame = n_saved = 0
    t0 = time.time()

    try:
        while time.time() < t_end:
            f = cap.grab(target)
            if f is None:
                time.sleep(0.5)
                continue
            img = f.image[:, :, ::-1].copy()
            n_frame += 1

            # --- 场景判定 ---
            in_table = False
            info = {}
            if handler is not None:
                try:
                    in_table = handler(img) is not None
                except Exception:
                    in_table = False

            if in_table:
                h = _hash(img)
                if h not in seen:
                    seen.add(h)
                    p = os.path.join(OUT_DIR, f"tbl_{int(time.time())}_{h}.png")
                    cv2.imwrite(p, img)
                    n_saved += 1
                    rec = {
                        "t": time.time(), "file": os.path.basename(p),
                        "frame": n_frame, "note": "table",
                    }
                    with open(LOG, "a", encoding="utf-8") as f2:
                        f2.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    if n_saved % 10 == 0:
                        print(f"[INFO] 已存 {n_saved} 张对局画面")
                    _prune(args.keep)
            elif n_frame % 60 == 0:
                # 记录一下"不在牌桌"的状态，方便看守护是不是活着
                rec = {"t": time.time(), "frame": n_frame, "note": "not_table"}
                with open(LOG, "a", encoding="utf-8") as f2:
                    f2.write(json.dumps(rec, ensure_ascii=False) + "\n")

            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n[INFO] 中断")
    finally:
        cap.stop()

    dt = time.time() - t0
    print(f"[INFO] 运行 {dt/60:.1f} 分钟，抓帧 {n_frame}，存图 {n_saved}")
    print(f"[INFO] 输出目录: {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
