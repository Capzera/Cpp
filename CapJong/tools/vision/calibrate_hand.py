"""**手牌几何自动标定**（D-138）。

**背景**
    `runtime/hand_layout.py` 的 `HandGeometry` 用了 D-109 手工测的四个比例参数。
    手工测量会随分辨率 / 窗口大小 / 雀魂版本漂移，
    所以改成**从真实截图里自动测出来**。

**为什么能用图像做（尽管 D-119 说牌面不可见）**
    D-119 证明的是「**牌面**不可见」，
    但**牌背**（米白色矩形 + 描边）是可见的，
    而牌背的**位置和尺寸**正是我们要的几何信息。

**算法**
    1. 在画面下方 1/4 区域（手牌行所在带）找**米白色**像素
       （低饱和 + 高亮度）
    2. 按列投影，得到每个牌的左右边界
    3. 用边界序列做**等差拟合**（牌间距均匀），
       抗单张牌的检测抖动
    4. 用行投影定出手牌的上下边界
    5. 输出 `x0 / 间距 / y / 高` 四个参数

**用法**
    ```
    python tools/vision/calibrate_hand.py                       # 用默认帧目录
    python tools/vision/calibrate_hand.py --frame <jpg 路径>
    python tools/vision/calibrate_hand.py --frames <目录> --out runtime/hand_geom.json
    ```

**只读。**
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

import cv2
import numpy as np

#: 项目根
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_RUNTIME = os.path.join(_ROOT, "runtime")
for _p in (_RUNTIME, os.path.join(_ROOT, "tools", "vision")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

#: 默认帧目录
DEFAULT_FRAMES = (r"D:\CapJongData\captures\session"
                  r"\20261208_081204_pm_east4\frames")

#: **手牌行的像素范围**（4K 2160 高度，D-109 实测 + D-138 复核）
#: 手牌牌背：y = 1873..2143，高 **270 px**
HAND_Y_TOP_FRAC = 0.867     # 1873 / 2160
HAND_Y_BOT_FRAC = 0.991     # 2143 / 2160

#: 行投影用的**更宽**的带（要包住牌的上下边界 + 余量）
HAND_ROW_BAND_FRAC = (0.80, 1.00)

#: 牌背是**米白色**（低饱和 + 高亮度）
#: 用灰度 + 亮度阈值即可，避开彩色 UI 干扰
GRAY_THRESH = 150
MIN_COL_HITS = 60           # 该列至少 60 个像素是亮的
MIN_RUN_PX = 40             # 牌宽至少 40 px


def _candidate_rows(h: int) -> tuple[int, int]:
    """手牌行所在的高度带（画面下方）。"""
    return int(h * 0.78), int(h * 0.995)


def detect_hand(img: np.ndarray) -> dict | None:
    """从一帧里测出手牌几何。

    **D-138 复核**：手牌牌背在 4K 下是 `y = 1873..2143`（高 270 px），
    牌宽 **190 px**，首张左边界 **x = 446**，
    间距 = 190（完全等距）。
    """
    h, w = img.shape[:2]
    y0 = int(h * HAND_Y_TOP_FRAC)
    y1 = int(h * HAND_Y_BOT_FRAC)
    band = img[y0:y1]
    if band.size == 0:
        return None

    # **行投影用更宽的带**：牌的上下边界不能被 band 裁掉，
    # 否则 y_top / y_bot 会被 band 的边缘「吃掉」，
    # 测出来永远等于 band 本身。
    ry0 = int(h * HAND_ROW_BAND_FRAC[0])
    ry1 = int(h * HAND_ROW_BAND_FRAC[1])
    rowband = img[ry0:ry1]

    # 牌背是米白色（低饱和高亮）
    gray = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(band, cv2.COLOR_BGR2HSV)
    bright = (gray > GRAY_THRESH) & (hsv[:, :, 1] < 90)
    mask = (bright.astype(np.uint8)) * 255

    # **不要**做横向闭运算：牌与牌之间只有 ~6px 缝隙，
    # 闭运算会把 13 张牌连成一整块（实测 med_w=1321）。
    # 牌背内部的深色花纹不影响「列投影」——
    # 一张牌 270px 高，只要亮度高的行够多，这一列就会超过阈值。

    col = (mask > 0).sum(axis=0)

    # ---- 行投影（在更宽的带上做）----
    rgray = cv2.cvtColor(rowband, cv2.COLOR_BGR2GRAY)
    rhsv = cv2.cvtColor(rowband, cv2.COLOR_BGR2HSV)
    rmask = ((rgray > GRAY_THRESH) & (rhsv[:, :, 1] < 90)).astype(np.uint8)
    row = (rmask > 0).sum(axis=1)

    # ---- 列投影：找牌的左右边界 ----
    on = col >= MIN_COL_HITS
    runs = []
    i = 0
    while i < len(on):
        if on[i]:
            j = i
            while j < len(on) and on[j]:
                j += 1
            if (j - i) >= MIN_RUN_PX:
                runs.append((i, j - 1))
            i = j
        else:
            i += 1
    if len(runs) < 8:
        return None

    widths = np.array([b - a + 1 for a, b in runs], dtype=np.float64)
    med_w = float(np.median(widths))
    # 只保留宽度接近中位数的（去噪点、去背景大块）
    runs = [(a, b) for a, b in runs
            if med_w * 0.6 <= (b - a + 1) <= med_w * 1.5]
    if len(runs) < 8:
        return None

    centers = np.array([(a + b) / 2.0 for a, b in runs], dtype=np.float64)

    # ---- 间距：相邻中心差的中位数 ----
    diffs = np.diff(centers)
    step = float(np.median(diffs))
    if step <= 1:
        return None

    # ---- 等差拟合（抗漏检/误检）----
    for _ in range(4):
        idx = np.arange(len(centers), dtype=np.float64)
        pred = centers[0] + idx * step
        resid = np.abs(centers - pred)
        good = resid <= step * 0.30
        if good.sum() < 8:
            break
        kept = centers[good]
        step = float(np.median(np.diff(kept))) if len(kept) > 1 else step
        base = kept.min()
        centers = base + np.arange(len(kept), dtype=np.float64) * step

    n = len(centers)
    x_start = float(centers.min())
    x_end = float(centers.max())
    tile_w = step

    # ---- 行投影：手牌上下边界 ----
    # 阈值放宽：只要该行有 8 个以上像素是亮的就是手牌行
    thr_r = max(5.0, float(row.max()) * 0.15)
    ys = np.where(row >= max(8, thr_r))[0]
    if len(ys) < 5:
        return None
    y_top = float(ys.min()) + ry0
    y_bot = float(ys.max()) + ry0
    tile_h = y_bot - y_top

    return {
        "n_detected": n,
        "x_start": x_start,
        "x_end": x_end,
        "tile_w": tile_w,
        "y_top": y_top,
        "y_bot": y_bot,
        "tile_h": tile_h,
        "frame_w": w,
        "frame_h": h,
    }


def fit_geometry(samples: list[dict]) -> dict:
    """多帧取中位数，得到稳定的比例参数。"""
    def med(key):
        return float(np.median([s[key] for s in samples]))

    n = int(np.median([s["n_detected"] for s in samples]))
    tile_w = med("tile_w")
    # 中心 -> 左边界
    x0 = med("x_start") - tile_w / 2.0

    frame_w = med("frame_w")
    frame_h = med("frame_h")
    return {
        "y_frac": med("y_top") / frame_h,
        "h_frac": med("tile_h") / frame_h,
        "w_frac": tile_w / frame_w,
        "x0_frac": x0 / frame_w,
        "offset_px": 0,
        "n_tiles_detected": n,
        "sample_count": len(samples),
        "note": "由 tools/vision/calibrate_hand.py 自动测出（D-138）",
    }


def main():
    ap = argparse.ArgumentParser(description="标定手牌几何")
    ap.add_argument("--frames", default=DEFAULT_FRAMES)
    ap.add_argument("--frame", default=None, help="单帧路径")
    ap.add_argument("--out", default=os.path.join(_RUNTIME, "hand_geom.json"))
    ap.add_argument("--limit", type=int, default=40)
    args = ap.parse_args()

    if args.frame:
        paths = [args.frame]
    else:
        paths = sorted(glob.glob(os.path.join(args.frames, "*.jpg")))
        if not paths:
            print(f"!! 没找到帧: {args.frames}")
            return 1
        # 均匀抽样
        step = max(1, len(paths) // args.limit)
        paths = paths[::step][:args.limit]

    print(f"采样 {len(paths)} 帧 ...")
    samples = []
    for p in paths:
        img = cv2.imread(p)
        if img is None:
            continue
        if img.shape[0] != 2160:
            continue          # 只用 4K 帧（其它分辨率几何不同）
        r = detect_hand(img)
        if r:
            samples.append(r)
    if not samples:
        print("!! 没测到任何帧")
        return 2

    geo = fit_geometry(samples)
    print(f"成功标定 {len(samples)}/{len(paths)} 帧")
    print("\n=== 标定结果 ===")
    print(json.dumps(geo, ensure_ascii=False, indent=2))

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(geo, f, ensure_ascii=False, indent=2)
    print(f"\n已写入 {args.out}")

    # 对比当前硬编码参数
    from hand_layout import HandGeometry
    cur = HandGeometry()
    print("\n=== 与当前默认值对比 ===")
    for k in ("y_frac", "h_frac", "w_frac", "x0_frac"):
        a, b = getattr(cur, k), geo[k]
        flag = "OK " if abs(a - b) < 0.005 else "!! "
        print(f"  {flag}{k}: 默认={a:.4f} 实测={b:.4f} 差={abs(a-b):.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
