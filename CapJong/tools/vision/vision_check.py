"""**浏览器端一站式：截 canvas -> 视觉读手牌**（D-163 的执行工具）。

**为什么做这个**
    协议路径（CDP 抓 WS 帧）实测**不可用**：
    浏览器端（2026, WebGL 4.0.51）的 `ActionPrototype.data`
    与 2020 年原生客户端样本**结构不同**，不是明文 protobuf，
    穷举了 XOR/位移/压缩/base64/全部 pb 类都解不开。

    而项目硬性约束（§1）本来就说：
        「所有状态只能来自**屏幕截图**与本地推断」
    → **视觉链路才是正路**，协议只是加分项。

**所以本工具直接跑视觉链路**
    1. CDP 截 canvas（正好后端分辨率 2560x1440）
    2. `HandReader` 读手牌行、切牌、逐张识别
    3. 打印识别结果 + 存图供人工核对

**用法**
    python tools/vision/vision_check.py                # 单帧
    python tools/vision/vision_check.py --shots 10     # 连拍 10 帧
    python tools/vision/vision_check.py --shots 10 --interval 2
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np

_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_ROOT / "runtime"), str(_ROOT / "tools" / "vision"), str(_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from cdp_client import CDPConnection  # noqa: E402
from vision_hand import HandReader  # noqa: E402
from tile_matcher import TileMatcher  # noqa: E402

SHOT_DIR = Path(r"D:\CapJongData\shots\vision")


def page_targets() -> list[dict]:
    with urllib.request.urlopen("http://127.0.0.1:9222/json", timeout=8) as r:
        return json.loads(r.read())


def eval_js(conn, expr, mid=20, timeout=15):
    res: dict = {}

    def on_msg(obj):
        if obj.get("id") == mid:
            res["r"] = obj

    conn.on_message = on_msg
    conn.send_json({"id": mid, "method": "Runtime.evaluate", "params": {
        "expression": expr, "returnByValue": True}})
    t0 = time.time()
    while "r" not in res and time.time() - t0 < timeout:
        time.sleep(0.05)
    if "r" not in res:
        return None
    return (res["r"].get("result", {}).get("result", {}) or {}).get("value")


def canvas_rect(conn) -> dict | None:
    v = eval_js(conn, r"""(()=>{const c=document.getElementById('unity-canvas');
      if(!c) return 'none';
      const r=c.getBoundingClientRect();
      return JSON.stringify({x:r.x,y:r.y,w:r.width,h:r.height,
        bw:c.width,bh:c.height,dpr:window.devicePixelRatio});})()""")
    if not v or v == "none":
        return None
    return json.loads(v)


def grab(conn, rect, path) -> bool:
    dpr = float(rect.get("dpr") or 1.0)
    scale = rect["bw"] / (rect["w"] * dpr)
    clip = {"x": rect["x"], "y": rect["y"],
            "width": rect["w"], "height": rect["h"], "scale": scale}
    res: dict = {}

    def on_msg(obj):
        if obj.get("id") == 21:
            res["r"] = obj

    conn.on_message = on_msg
    conn.send_json({"id": 21, "method": "Page.captureScreenshot",
                    "params": {"format": "png", "clip": clip}})
    t0 = time.time()
    while "r" not in res and time.time() - t0 < 25:
        time.sleep(0.05)
    if "r" not in res:
        return False
    data = res["r"].get("result", {}).get("data")
    if not data:
        return False
    path.write_bytes(base64.b64decode(data))
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="浏览器端视觉读手牌自检")
    ap.add_argument("--shots", type=int, default=1)
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--outdir", default=str(SHOT_DIR))
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    pages = [t for t in page_targets() if t.get("type") == "page"]
    if not pages:
        print("[!] 没有页面目标")
        return 2

    conn = CDPConnection(pages[0]["webSocketDebuggerUrl"])
    conn.connect()
    conn.send_json({"id": 1, "method": "Page.enable"})

    rect = canvas_rect(conn)
    if not rect:
        print("[!] 找不到 unity-canvas")
        return 2
    print(f"[i] canvas CSS {rect['w']:.0f}x{rect['h']:.0f}  "
          f"后端 {rect['bw']}x{rect['bh']}  dpr={rect['dpr']}")

    try:
        matcher = TileMatcher()
    except Exception as e:
        print(f"[!] TileMatcher 初始化失败: {e}")
        return 2

    reader = HandReader(matcher)

    for i in range(args.shots):
        if i:
            time.sleep(args.interval)
        p = outdir / f"vis_{time.strftime('%H%M%S')}_{i:02d}.png"
        if not grab(conn, rect, p):
            print(f"  [{i}] 截图失败")
            continue
        img = cv2.imread(str(p))
        if img is None:
            print(f"  [{i}] 读图失败")
            continue
        r = reader.read(img)
        print(f"\n=== [{i}] {p.name}  ({img.shape[1]}x{img.shape[0]}) ===")
        if not r.ok:
            print(f"  ❌ {r.note}  row={r.row}")
            continue
        print(f"  ✅ 牌行 y={r.row[0]}..{r.row[1]}  "
              f"切出 {len(r.tiles)} 张")
        for k, t in enumerate(r.tiles):
            print(f"    {k:2d} {t.name:>4}  score={t.score:.3f} "
                  f"margin={t.margin:.3f}  x={t.x} w={t.w}")
        print(f"  手牌: {r.as_text()}")

    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
