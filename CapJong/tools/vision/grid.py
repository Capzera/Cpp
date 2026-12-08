"""在图上叠加坐标网格 + 刻度，用来肉眼读出元素的确切坐标。

用法：
    python tools/vision/grid.py in.png out.png 3400 700 3840 1400 100
    # 只在 (3400,700)-(3840,1400) 区域画网格，刻度间隔 100px
"""
from __future__ import annotations

import sys

import cv2
import numpy as np


def main():
    src, dst = sys.argv[1], sys.argv[2]
    x1, y1, x2, y2 = (int(v) for v in sys.argv[3:7])
    step = int(sys.argv[7]) if len(sys.argv) > 7 else 100

    img = cv2.imread(src)
    if img is None:
        print("读不了", src)
        return 1
    H, W = img.shape[:2]
    out = img.copy()

    # 全图稀疏网格
    for x in range(0, W, step * 2):
        cv2.line(out, (x, 0), (x, H), (0, 255, 255), 1)
    for y in range(0, H, step * 2):
        cv2.line(out, (0, y), (W, y), (0, 255, 255), 1)

    # 目标区域细网格 + 坐标标签
    for x in range(x1, x2, step):
        cv2.line(out, (x, y1), (x, y2), (0, 200, 255), 1)
        cv2.putText(out, str(x), (x + 2, y1 + 14), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (0, 255, 255), 1)
    for y in range(y1, y2, step):
        cv2.line(out, (x1, y), (x2, y), (0, 200, 255), 1)
        cv2.putText(out, str(y), (x1 + 2, y - 3), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (0, 255, 255), 1)

    cv2.imwrite(dst, out)
    print(f"-> {dst}  网格区域 ({x1},{y1})-({x2},{y2}) 步长 {step}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
