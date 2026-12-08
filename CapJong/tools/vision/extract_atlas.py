"""从客户端资源里导出**牌面图集**（atlas），用于视觉层模板。

**关键发现（D-098）**
    `.majset` 内部的资源路径**没有混淆**（只有文件名混淆）：
    ```
    myassets/ui/mj/main/pic/common/atlas_mj_main_common_1.png
    myassets/ui/mj/main/pic/common/atlas_mj_main_common_config.json
    ```
    → 这是**牌面图集**（atlas）+ 它的**布局配置**（config.json 给出每张牌的 UV 矩形）。
    → 有了 atlas + config，就能**精确裁出 34 种牌面**，零标注、零训练。

**本脚本**
    1. 找到所有 `atlas_mj_*` 图集与对应 `*_config.json`
    2. 导出 atlas PNG
    3. 解析 config.json，按 UV 矩形裁出每一张牌 -> 存成单张 PNG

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
OUT = Path(r"D:\CapJongData\templates")
ATLAS_DIR = OUT / "atlas"
TILE_DIR = OUT / "tiles"


def save_container(env, dest_dir: Path, want: re.Pattern):
    """把 bundle 里匹配 want 的资源存到 dest_dir。"""
    saved = []
    for name, obj in env.container.items():
        if not want.search(name):
            continue
        # 同一路径会有 Texture2D + Sprite 两个条目，只处理一次
        if obj.type.name == "Sprite":
            continue
        try:
            data = obj.read()
        except Exception:
            continue
        if obj.type.name == "Texture2D":
            img = data.image
            p = dest_dir / Path(name).name
            p.parent.mkdir(parents=True, exist_ok=True)
            img.save(p)
            saved.append((name, p, img.size))
        elif obj.type.name == "TextAsset":
            sc = getattr(data, "m_Script", None)
            if isinstance(sc, bytes):
                txt = sc.decode("utf-8", "replace")
            elif isinstance(sc, str):
                txt = sc
            else:
                txt = str(sc)
            p = dest_dir / Path(name).name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(txt, encoding="utf-8")
            saved.append((name, p, None))
    return saved


def main():
    ATLAS_DIR.mkdir(parents=True, exist_ok=True)
    TILE_DIR.mkdir(parents=True, exist_ok=True)

    sets = sorted(CLIENT.rglob("*.majset"), key=lambda x: -x.stat().st_size)
    want = re.compile(r"atlas_mj|atlas.*mj|tile.*atlas", re.I)
    total = 0
    print(f"扫描 {len(sets)} 个包 ...", flush=True)
    for i, f in enumerate(sets):
        if total > 30:
            break
        try:
            env = UnityPy.load(str(f))
        except Exception:
            continue
        names = [n for n in env.container if want.search(n)]
        if not names:
            continue
        print(f"\n★ {f.name[:50]}")
        for n in names[:12]:
            print(f"    {n}")
        for s in save_container(env, ATLAS_DIR, want):
            total += 1
            print(f"    -> {s[1].name} {s[2] or ''}")
        if i % 300 == 0:
            print(f"  ...{i}/{len(sets)}", flush=True)

    print(f"\n共导出 {total} 个文件 -> {ATLAS_DIR}")
    # 列出结果
    for p in sorted(ATLAS_DIR.glob("*")):
        print(f"  {p.name}  {p.stat().st_size/1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
