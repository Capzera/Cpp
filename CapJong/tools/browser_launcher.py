"""**D-152 · 雀魂浏览器端启动器**。

**做什么**
    1. 用**系统已装的 Edge**（不下载任何东西）打开雀魂网页端；
    2. 沿用本项目专用浏览器配置与缓存，默认不使用代理；
       数据通道是本机 CDP 的 WebSocket 帧；
    3. 降 canvas 分辨率，解决「网页端很卡」；
    4. 用 CDP 把游戏画面 + WebSocket 帧喂给引擎。

**为什么不用原生客户端**
    原生客户端自己做 DNS -> `Host` 头是裸 IP -> 上游 410 Gone，
    连带出一堆 TLS / CDN / 死节点问题（见 docs/Decisions.md D-143~D-151）。
    浏览器端由**页面自己**建立 WebSocket，
    CDP 能直接拿到帧，**整套 MITM 补丁全部不需要**。

**只读本地状态，不修改客户端。**
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

#: 项目根 = tools/ 的上一级
_ROOT = Path(__file__).resolve().parent.parent
#: `cdp_client.py` 在 `runtime/` 下
for _p in (str(_ROOT / "runtime"), str(_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from cdp_client import CDPConnection, find_game_page, list_pages  # noqa: E402

#: 系统里的 Edge（不下载浏览器）
EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]

#: 雀魂网页端
GAME_URL = "https://game.maj-soul.com/1/"

#: 浏览器用户数据目录（放 D:\CapJongData，不进项目目录）
PROFILE_DIR = Path(r"D:\CapJongData\captures\edgeprofile")


def find_browser() -> str | None:
    for p in EDGE_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def cdp_ready(port: int, timeout: float = 20.0) -> bool:
    """等 CDP 端口起来。"""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/json/version", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:  # noqa: BLE001
            time.sleep(1)
    return False


def launch_browser(browser: str, port: int, proxy: str | None,
                   width: int, height: int, url: str) -> subprocess.Popen:
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    args = [
        browser,
        f"--user-data-dir={PROFILE_DIR}",
        f"--remote-debugging-port={port}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-features=msEdgeSidebarV2,msEdgeShoppingAssistant",
        "--disable-background-networking",
        "--disable-sync",
        "--password-store=basic",
        "--use-mock-keychain",
        f"--window-size={width},{height}",
        # 隐藏「同步浏览数据」这类弹窗
        "--disable-infobars",
    ]
    if proxy:
        args.append(f"--proxy-server={proxy}")
    else:
        # D-152：默认**不走代理**。
        # 之前误设 `--proxy-server=127.0.0.1:10999` 而那个端口没人监听
        # -> 页面直接 ERR_PROXY_CONNECTION_FAILED，白屏。
        # CDP 能直接从页面里取 WebSocket 帧，根本不需要代理。
        args.append("--no-proxy-server")
        args.append("--proxy-bypass-list=*")
    args.append(url)
    print(f"[browser] 启动 {Path(browser).name} "
          f"(CDP :{port}, 代理 {proxy or '无'})", flush=True)
    return subprocess.Popen(args)


def tune_canvas(port: int, max_height: int = 720) -> bool:
    """降低 Unity canvas 的渲染分辨率，解决网页端卡顿。

    `unity-canvas` 默认后端 2560×1440，
    但显示只有 924×520 -> 按 1440p 渲染再缩放，浪费巨大。
    → 把 canvas 的 width/height 压到显示尺寸的 2 倍以内。
    """
    page = find_game_page(port)
    if not page:
        return False
    try:
        conn = CDPConnection(page["webSocketDebuggerUrl"])
        conn.connect()
    except Exception as e:  # noqa: BLE001
        print(f"[browser] 调 canvas 失败: {e}", flush=True)
        return False

    expr = f"""
(function(){{
  const c = document.getElementById('unity-canvas');
  if (!c) return 'no-canvas';
  const cw = c.clientWidth || {max_height * 16 // 9};
  const ch = c.clientHeight || {max_height};
  const scale = Math.min(1.0, {max_height} / Math.max(1, ch));
  const w = Math.round(cw * scale), h = Math.round(ch * scale);
  c.width = w; c.height = h;
  return JSON.stringify({{w:w, h:h, display:[cw, ch]}});
}})()
"""
    conn.send_json({
        "id": 1, "method": "Runtime.evaluate",
        "params": {"expression": expr, "returnByValue": True},
    })
    time.sleep(2.0)
    conn.close()
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="雀魂浏览器端启动器")
    ap.add_argument("--cdp-port", type=int, default=9222)
    ap.add_argument("--proxy", default="",
                    help="HTTP 代理（host:port）；"
                         "**默认空 = 不走代理** —— CDP 直接从页面取帧，"
                         "不需要代理（D-152）")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--url", default=GAME_URL)
    ap.add_argument("--no-launch", action="store_true",
                    help="不启动浏览器，只连已有的 CDP")
    args = ap.parse_args()

    if not args.no_launch:
        browser = find_browser()
        if not browser:
            print("[browser] 找不到 Edge/Chrome", flush=True)
            return 2
        proxy = args.proxy or None
        launch_browser(browser, args.cdp_port, proxy,
                       args.width, args.height, args.url)
        if not cdp_ready(args.cdp_port):
            print("[browser] CDP 端口没起来", flush=True)
            return 3

    print(f"[browser] CDP 就绪，页面列表：", flush=True)
    for p in list_pages(args.cdp_port):
        print(f"  {p.get('type'):6s} {p.get('title', '')[:30]:30s} "
              f"{p.get('url', '')[:60]}", flush=True)

    time.sleep(3)
    tune_canvas(args.cdp_port, args.height)
    print("[browser] 完成。保持浏览器开着。", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
