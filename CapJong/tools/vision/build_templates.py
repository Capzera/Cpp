"""构建标准牌面模板集（从主对局图集 `atlas_mj_main_common_*`）。

数据源（D-011）：主对局 bundle 里的具名 Sprite：
    1m..9m / 1p..9p / 1s..9s / 1z..7z  → 34 种常规牌
    0m / 0p / 0s                       → 3 种赤宝牌
共 37 类，与 libriichi/mortal 的 tile_id 对齐（0-33 常规，34-36 赤）。

尺寸 26x40（雀魂的牌面原始贴图就是这个分辨率，游戏里按需缩放）。

用法:
    python tools/vision/build_templates.py
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

import cv2
import numpy as np
import UnityPy

ASSET_DIR = (
    r"D:\Program Files\Steam\steamapps\common\MahjongSoul"
    r"\Jantama_MahjongSoul_Data\StreamingAssets\StandaloneWindows"
)
UNITY_FALLBACK = "2022.3.62f2"

# 主对局 bundle 的稳定标识（文件名前缀会被混淆，但这段不变）
MAIN_BUNDLE_KEY = "cpopssddf9_b0b8040bed031a3206d1"

TILE_ID = {}
for i in range(1, 10):
    TILE_ID[f"{i}m"] = i - 1
    TILE_ID[f"{i}p"] = 9 + i - 1
    TILE_ID[f"{i}s"] = 18 + i - 1
for i in range(1, 8):
    TILE_ID[f"{i}z"] = 27 + i - 1
RED_ID = {"0m": 34, "0p": 35, "0s": 36}

PAT_NAME = {
    "1z": "E", "2z": "S", "3z": "W", "4z": "N",
    "5z": "Haku", "6z": "Hatsu", "7z": "Chun",
}
NAME_RE = re.compile(r"^([0-9][mps]|[1-7]z)$")


def crop_all(bundle_path: str):
    """裁出所有具名牌面（保留 alpha）。"""
    UnityPy.config.FALLBACK_UNITY_VERSION = UNITY_FALLBACK
    env = UnityPy.load(bundle_path)
    out = {}
    for o in env.objects:
        if o.type.name != "Sprite":
            continue
        try:
            d = o.read()
            nm = d.m_Name
            if not NAME_RE.match(nm):
                continue
            rd = d.m_RD
            if rd is None:
                continue
            tobj = rd.texture.read()
            img = np.array(tobj.image.convert("RGBA"))
            tr = rd.textureRect
            ih, iw = img.shape[:2]
            # Unity 原点在左下 → 翻转 y
            x0 = max(0, min(int(round(tr.x)), iw))
            x1 = max(0, min(int(round(tr.x + tr.width)), iw))
            y0 = max(0, min(ih - int(round(tr.y + tr.height)), ih))
            y1 = max(0, min(ih - int(round(tr.y)), ih))
            if x1 <= x0 or y1 <= y0:
                continue
            out[nm] = img[y0:y1, x0:x1]
        except Exception:
            continue
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=r"D:\CapJongData\templates\final")
    ap.add_argument("--map-out", default=r"d:\CapJong\runtime\tile_templates.json")
    ap.add_argument("--bundle-key", default=MAIN_BUNDLE_KEY)
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)

    paths = [
        p for p in glob.glob(os.path.join(ASSET_DIR, "*.majset")) if args.bundle_key in os.path.basename(p)
    ]
    if not paths:
        print("[ERROR] 没找到主对局 bundle")
        return 1
    print("bundle:", os.path.basename(paths[0])[:70])

    blobs = crop_all(paths[0])
    print(f"裁出 {len(blobs)} 种: {sorted(blobs)}")

    templates = []
    for nm in sorted(blobs, key=lambda n: TILE_ID.get(n, RED_ID.get(n, 99))):
        c = blobs[nm]
        fn = f"{nm}.png"
        cv2.imwrite(os.path.join(args.out, fn), c)
        templates.append(
            {
                "name": nm,
                "tile_id": TILE_ID.get(nm, RED_ID.get(nm, -1)),
                "pattern": PAT_NAME.get(nm, nm[1]),
                "is_red": nm in RED_ID,
                "size": [int(c.shape[1]), int(c.shape[0])],
                "file": fn,
            }
        )

    for t in templates:
        print("  %-4s id=%-3d %dx%d" % (t["name"], t["tile_id"], t["size"][0], t["size"][1]))

    missing = sorted((set(TILE_ID) | set(RED_ID)) - set(blobs))
    if missing:
        print("[WARN] 缺失:", missing)

    with open(args.map_out, "w", encoding="utf-8") as f:
        json.dump(
            {
                "source": "unity_sprite:atlas_mj_main_common",
                "unity_version": UNITY_FALLBACK,
                "templates": templates,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print("映射表 ->", args.map_out)

    # 拼图
    S = 64
    cols = 8
    rows = (len(templates) + cols - 1) // cols
    sheet = np.zeros((rows * (S + 20) + 20, cols * (S + 6) + 6, 3), dtype=np.uint8)
    sheet[:] = (35, 35, 35)
    for i, t in enumerate(templates):
        p = cv2.imread(os.path.join(args.out, t["file"]), cv2.IMREAD_UNCHANGED)
        if p is None:
            continue
        bgr = p[:, :, :3].copy()
        a = p[:, :, 3]
        bgr[a < 20] = (70, 70, 70)
        p = cv2.resize(bgr, (S, S), interpolation=cv2.INTER_AREA)
        r, c = divmod(i, cols)
        y0 = 20 + r * (S + 20)
        x0 = 6 + c * (S + 6)
        sheet[y0 : y0 + S, x0 : x0 + S] = p
        cv2.putText(sheet, t["name"], (x0 + 2, y0 - 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 230, 230), 1)
    sp = os.path.join(args.out, "_sheet.png")
    cv2.imwrite(sp, sheet)
    print("拼图 ->", sp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
