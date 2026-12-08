"""按 Sprite 的 UV 矩形从 atlas 图集里裁出 34 种牌面。

**关键发现（D-099）**
    `atlas_mj_main_common_config.json` 里**直接用协议牌名做 sprite 名**：
    ```
    0m 0p 0s 1m 1p 1s 1z 2m ... 9s   <- 37 个（含赤 0m/0p/0s）
    ```
    → **零标注、零训练**：这就是权威的牌面 -> sprite 映射。
    config 的值是**图集页号**（0/1/2）；
    每个 sprite 的**精确裁剪矩形**在 bundle 的 Sprite 对象里
    （`m_Rect` = x,y,w,h；`m_Texture` = 指向哪张图集贴图）。

**输出**
    `D:\\CapJongData\\templates\\tiles\\<牌名>.png` —— 每种牌一张透明底 PNG

**只读。**
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

import UnityPy  # noqa: E402
from PIL import Image  # noqa: E402

UnityPy.config.FALLBACK_UNITY_VERSION = "2022.3.62f2"

CLIENT = Path(r"D:\Program Files\Steam\steamapps\common\MahjongSoul")
ATLAS_DIR = Path(r"D:\CapJongData\templates\atlas")
TILE_DIR = Path(r"D:\CapJongData\templates\tiles")

TILES = ([f"{i}{s}" for s in "mps" for i in range(1, 10)] +
         [f"{i}z" for i in range(1, 8)])
AKA = ["0m", "0p", "0s"]


def main():
    TILE_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 找含 atlas_mj_main_common 的 bundle
    target = None
    for p in CLIENT.rglob("*.majset"):
        try:
            env = UnityPy.load(str(p))
        except Exception:
            continue
        names = list(env.container.keys())
        if any("atlas_mj_main_common_config" in n for n in names):
            if any(n.endswith("atlas_mj_main_common_0.png") for n in names):
                target = (p, env)
                break
    if not target:
        print("!! 找不到 atlas_mj_main_common")
        return 1
    p, env = target
    print(f"bundle: {p.name}")

    # 2. 建立 page index -> PIL Image
    pages: dict[int, Image.Image] = {}
    page_of: dict[str, int] = {}
    for name, obj in env.container.items():
        if obj.type.name != "Texture2D":
            continue
        if not name.endswith(".png"):
            continue
        if "atlas_mj_main_common_" not in name:
            continue
        # 从文件名尾部拿页号
        tail = name.rsplit("_", 1)[-1].replace(".png", "")
        try:
            idx = int(tail)
        except ValueError:
            continue
        img = obj.read().image
        pages[idx] = img.convert("RGBA")
        print(f"  页 {idx}: {img.size}")

    # 3. 读 config 的 sprite -> page 映射
    cfg_name = next(n for n in env.container
                    if "atlas_mj_main_common_config" in n)
    cfg_obj = env.container[cfg_name]
    sc = cfg_obj.read().m_Script
    cfg = json.loads(sc if isinstance(sc, str) else sc.decode())
    print(f"  config: {len(cfg)} 项")

    # 4. 遍历 Sprite 对象，拿到 name -> (page, rect)
    spr: dict[str, tuple[int, tuple[int, int, int, int]]] = {}
    for obj in env.objects:
        if obj.type.name != "Sprite":
            continue
        try:
            d = obj.read()
        except Exception:
            continue
        nm = d.m_Name
        if nm not in cfg:
            continue
        page = cfg[nm]
        try:
            rect = d.m_Rect
            r = (int(rect.x), int(rect.y), int(rect.width), int(rect.height))
        except Exception:
            continue
        spr[nm] = (page, r)

    print(f"  Sprite 对象 {len(spr)} 个（含牌名）")
    for t in ["1m", "5m", "9s", "1z", "5z"]:
        if t in spr:
            print(f"    {t}: page={spr[t][0]} rect={spr[t][1]}")

    # 5. 裁图
    n_ok = 0
    for t in TILES + AKA:
        if t not in spr:
            continue
        page, (x, y, w, h) = spr[t]
        img = pages.get(page)
        if img is None or w <= 0 or h <= 0:
            continue
        # Unity 的 rect 原点在左下，PNG 在左上 -> y 翻转
        y2 = img.height - y - h
        crop = img.crop((x, y2, x + w, y2 + h))
        crop.save(TILE_DIR / f"{t}.png")
        n_ok += 1

    print(f"\n裁出 {n_ok} 张 -> {TILE_DIR}")
    missing = [t for t in TILES if not (TILE_DIR / f"{t}.png").exists()]
    print(f"缺失 {len(missing)}: {missing}")
    # 尺寸统计
    from collections import Counter
    c = Counter()
    for t in TILES + AKA:
        f = TILE_DIR / f"{t}.png"
        if f.exists():
            c[Image.open(f).size] += 1
    print("尺寸分布:", c.most_common(10))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
