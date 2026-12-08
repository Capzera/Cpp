"""**正确地**导出 hi-res 牌面贴图（D-114）。

**问题**
    `tools/extract_tiles_hi.py` 导出的 90x130 图像**是空白的**（alpha=0）。
    原因：Unity 的 `Sprite` 是**带 pivot 的裁剪版**，
    `m_Rect` 是**原始贴图里被保留的那块矩形**，
    但当 sprite 被裁剪（trim）过时，
    真正的图像位置要用 `m_Rect` + `m_Offset`（或用 `m_TextureRect`）。

    正确做法：**用 `m_TextureRect`（贴图坐标）**，它就是贴图上的位置；
    若为空则回退到 `m_Rect`。

**输出**
    `D:\\CapJongData\\templates\\tiles_hi\\<牌名>.png`（覆盖旧的空白版）

**只读。**
"""
from __future__ import annotations

import json
import re
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

import UnityPy  # noqa: E402
from PIL import Image  # noqa: E402

UnityPy.config.FALLBACK_UNITY_VERSION = "2022.3.62f2"

CLIENT = Path(r"D:\Program Files\Steam\steamapps\common\MahjongSoul")
OUT = Path(r"D:\CapJongData\templates\tiles_hi")
TILE_RE = re.compile(r"^(?:[1-9][mpsz]|0[ mps])$")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for p in sorted(CLIENT.rglob("*.majset"), key=lambda x: -x.stat().st_size):
        try:
            env = UnityPy.load(str(p))
        except Exception:
            continue
        names = list(env.container.keys())
        cfgname = next((n for n in names if "config.json" in n), None)
        if not cfgname:
            continue
        try:
            sc = env.container[cfgname].read().m_Script
            cfg = json.loads(sc if isinstance(sc, str) else sc.decode())
        except Exception:
            continue
        tiles = [k for k in cfg if TILE_RE.match(k)]
        if len(tiles) < 30:
            continue
        # 收集 sprite 的 rect / texture_rect
        spr = {}
        for obj in env.objects:
            if obj.type.name != "Sprite":
                continue
            try:
                d = obj.read()
            except Exception:
                continue
            if d.m_Name not in tiles:
                continue
            r = d.m_Rect
            tr = getattr(d, "m_TextureRect", None)
            spr[d.m_Name] = {
                "rect": (int(r.x), int(r.y), int(r.width), int(r.height)),
                "tex_rect": (int(tr.x), int(tr.y), int(tr.width), int(tr.height))
                if tr is not None else None,
                "pivot": (float(d.m_Pivot.x), float(d.m_Pivot.y)),
                "offset": (float(d.m_Offset.x), float(d.m_Offset.y)),
            }
        if not spr:
            continue
        sizes = {v["rect"][2:] for v in spr.values()}
        if (90, 130) not in sizes:
            print(f"  跳过 {p.name[:45]} 尺寸{sizes}")
            continue

        print(f"★ {p.name[:55]}")
        for k in ("3p", "5p", "1m", "7z"):
            if k in spr:
                print(f"    {k}: {spr[k]}")
        pages = {}
        for name, obj in env.container.items():
            if obj.type.name != "Texture2D" or not name.endswith(".png"):
                continue
            tail = name.rsplit("_", 1)[-1].replace(".png", "")
            try:
                idx = int(tail)
            except ValueError:
                continue
            try:
                pages[idx] = obj.read().image.convert("RGBA")
            except Exception:
                continue
        print(f"    图集页 {sorted(pages)}")

        n = 0
        for name in sorted(spr):
            info = spr[name]
            page = cfg.get(name)
            img = pages.get(page)
            if img is None:
                continue
            # 优先用 texture_rect（贴图真实坐标）
            tr = info["tex_rect"]
            if tr and tr[2] > 0 and tr[3] > 0:
                x, y, w, h = tr
            else:
                x, y, w, h = info["rect"]
            if w <= 0 or h <= 0:
                continue
            y2 = img.height - y - h
            crop = img.crop((x, y2, x + w, y2 + h))
            if crop.getbbox() is None:
                continue
            crop.save(OUT / f"{name}.png")
            n += 1
        print(f"    导出 {n} 张（非空）-> {OUT}")
        from collections import Counter
        c = Counter()
        for f in OUT.glob("*.png"):
            im = Image.open(f)
            a = im.split()[-1] if im.mode == "RGBA" else None
            bbox = im.getbbox()
            c[(im.size, bbox is not None and bbox != (0, 0, im.size[0],
                                                      im.size[1]))] += 1
        print(f"    尺寸/非空统计: {c.most_common(6)}")
        return 0
    print("!! 没找到 90x130 的包")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
