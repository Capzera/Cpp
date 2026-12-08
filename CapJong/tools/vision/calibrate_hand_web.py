"""**浏览器端手牌几何标定**（D-158）。

**为什么需要**
    `runtime/hand_geom.json` 是用 **4K 原生客户端**（3840x2160）标定的，
    而浏览器端 Unity 以 **2560x1440** 后端分辨率渲染，再缩到 CSS 尺寸显示。
    两者的牌行位置/牌宽比例**不一定一致** —— 用错参数会让箭头指偏。

    `tools/vision/calibrate_hand.py` 的检测算法是**比例制**（按画面高度取百分比），
    所以可以直接套用到 1440 高的画面上；差别只在输出要写回同一份 JSON。

**流程**
    1. 用 CDP `Page.captureScreenshot` + clip 把 canvas 截成**后端分辨率**
       （`clip.scale = backend_w / css_w`）
    2. 复用 `tools/vision/calibrate_hand.py` 的 `detect_hand()` 测出牌行几何
    3. 多帧取中位数 -> 写 `runtime/hand_geom.json`

**只读。**
"""
from __future__ import annotations

import argparse
import base64
import json
import os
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
from calibrate_hand import detect_hand, fit_geometry  # noqa: E402

CDP_HTTP = "http://127.0.0.1:9222"
SHOT_DIR = Path(r"D:\CapJongData\shots\calib")


def page_targets() -> list[dict]:
    with urllib.request.urlopen(f"{CDP_HTTP}/json", timeout=8) as r:
        return json.loads(r.read())


def canvas_rect(conn: CDPConnection) -> dict | None:
    """取 canvas 的 CSS 矩形、后端分辨率与 devicePixelRatio。"""
    res: dict = {}

    def on_msg(obj):
        if obj.get("id") == 10:
            res["r"] = obj

    conn.on_message = on_msg
    conn.send_json({"id": 10, "method": "Runtime.evaluate", "params": {
        "expression": """(()=>{const c=document.getElementById('unity-canvas');
          if(!c) return 'none';
          const r=c.getBoundingClientRect();
          return JSON.stringify({x:r.x,y:r.y,w:r.width,h:r.height,
            bw:c.width,bh:c.height,dpr:window.devicePixelRatio});})()""",
        "returnByValue": True}})
    t0 = time.time()
    while "r" not in res and time.time() - t0 < 15:
        time.sleep(0.05)
    if "r" not in res:
        return None
    v = res["r"].get("result", {}).get("result", {}).get("value")
    if not v or v == "none":
        return None
    return json.loads(v)


def grab(conn: CDPConnection, rect: dict, path: Path) -> bool:
    """按后端分辨率截一张 canvas。

    **D-158**：CDP 的 `clip.scale` **还会再乘一遍 devicePixelRatio**，
    所以要拿到**正好后端分辨率**的图，得把 dpr 提前除掉：

        实测输出宽 = css_w * clip.scale * dpr
        => clip.scale = backend_w / (css_w * dpr)
    """
    dpr = float(rect.get("dpr") or 1.0)
    scale = rect["bw"] / (rect["w"] * dpr)
    clip = {"x": rect["x"], "y": rect["y"],
            "width": rect["w"], "height": rect["h"], "scale": scale}
    res: dict = {}

    def on_msg(obj):
        if obj.get("id") == 11:
            res["r"] = obj

    conn.on_message = on_msg
    conn.send_json({"id": 11, "method": "Page.captureScreenshot",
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
    ap = argparse.ArgumentParser(description="浏览器端手牌几何标定")
    ap.add_argument("--shots", type=int, default=12,
                    help="间隔多少秒截一张")
    ap.add_argument("--out", default=str(_ROOT / "runtime" / "hand_geom.json"))
    args = ap.parse_args()

    SHOT_DIR.mkdir(parents=True, exist_ok=True)

    targets = page_targets()
    pages = [t for t in targets if t.get("type") == "page"]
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
          f"后端 {rect['bw']}x{rect['bh']}")

    samples: list[dict] = []
    n = 0
    for i in range(args.shots):
        if i:
            time.sleep(args.shots)
        p = SHOT_DIR / f"calib_{i:02d}.png"
        if not grab(conn, rect, p):
            print(f"    [{i}] 截图失败")
            continue
        img = cv2.imread(str(p))
        if img is None:
            continue
        r = detect_hand(img)
        if r:
            samples.append(r)
            print(f"    [{i}] 测到 {r['n_detected']} 张  "
                  f"x0={r['x_start']:.0f} 步长={r['tile_w']:.1f}  "
                  f"y={r['y_top']:.0f}..{r['y_bot']:.0f}")
        else:
            print(f"    [{i}] 没测到手牌行（不在牌局中？）")

    conn.close()

    if not samples:
        print("\n!! 没测到任何帧 —— 请先进牌局再跑一次")
        return 2

    geo = fit_geometry(samples)
    geo["note"] = (f"浏览器端标定（D-158）：canvas 后端 "
                   f"{rect['bw']}x{rect['bh']}，{len(samples)} 帧")
    print(f"\n成功标定 {len(samples)} 帧")
    print(json.dumps(geo, ensure_ascii=False, indent=2))

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(geo, f, ensure_ascii=False, indent=2)
    print(f"\n已写入 {args.out}")

    # 与旧值对比
    old = _ROOT / "runtime" / "hand_geom.json"
    if old.exists():
        try:
            with open(old, encoding="utf-8") as f:
                prev = json.load(f)
            print("\n=== 与旧值对比 ===")
            for k in ("y_frac", "h_frac", "w_frac", "x0_frac"):
                a = float(prev.get(k, 0))
                b = float(geo[k])
                flag = "同 " if abs(a - b) < 0.01 else "!! "
                print(f"  {flag}{k}: 旧={a:.4f} 新={b:.4f} 差={abs(a-b):.4f}")
        except Exception as e:  # noqa: BLE001
            print(f"  (对比失败: {e})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
