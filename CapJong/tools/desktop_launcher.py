"""Supervise the dedicated browser and the local assistant as one session."""
from __future__ import annotations

import argparse
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request

from browser_launcher import GAME_URL, cdp_ready, find_browser, launch_browser

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = Path(r'D:\CapJongData\logs')


def game_page_ready(port: int) -> bool:
    import json
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list', timeout=2) as response:
        pages = json.load(response)
    from urllib.parse import urlparse
    return any(p.get('type') == 'page' and urlparse(p.get('url', '')).hostname
               in {'game.maj-soul.com', 'game.mahjongsoul.com', 'mahjongsoul.game.yo-star.com'}
               for p in pages)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Check local prerequisites without launching')
    parser.add_argument('--cdp-port', type=int, default=9222)
    args = parser.parse_args()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, handlers=[RotatingFileHandler(
        LOG_DIR / 'launcher.log', maxBytes=1024*1024, backupCount=2, encoding='utf-8')])
    browser = find_browser()
    if not browser:
        raise RuntimeError('未找到 Edge 或 Chrome，请先安装浏览器。')
    if not (ROOT / 'runtime' / 'browser_assistant.py').is_file():
        raise RuntimeError('启动器必须与完整 CapJong 项目一起使用。')
    # libriichi is built outside the environment's site-packages.
    engine_path = str(Path(r'D:\CapJongData\mortal-src\target\release'))
    if engine_path not in sys.path:
        sys.path.insert(0, engine_path)
    if args.check:
        import importlib.util
        for name in ('torch', 'tkinter', 'libriichi'):
            if importlib.util.find_spec(name) is None:
                raise RuntimeError(f'缺少运行依赖：{name}')
        print('Local prerequisites verified')
        return 0
    child = None
    try:
        # Existing profile preserves the user's own browser session/cache.
        launch_browser(browser, args.cdp_port, None, 1600, 900, GAME_URL)
        if not cdp_ready(args.cdp_port, timeout=30):
            raise RuntimeError('专用浏览器启动失败，详情见 launcher.log。')
        deadline = time.monotonic()+30
        while not game_page_ready(args.cdp_port):
            if time.monotonic() > deadline:
                raise RuntimeError('未找到雀魂网页。')
            time.sleep(.5)
        with (LOG_DIR / 'assistant-console.log').open('w', encoding='utf-8') as output:
            child = subprocess.Popen([sys.executable, '-u', '-m', 'runtime.browser_assistant',
                                      '--cdp-port', str(args.cdp_port), '--model', 'suphx'],
                                     cwd=ROOT, stdout=output, stderr=subprocess.STDOUT,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            misses = 0
            while child.poll() is None:
                time.sleep(1)
                try:
                    alive = game_page_ready(args.cdp_port)
                except (OSError, ValueError, urllib.error.URLError):
                    alive = False
                misses = 0 if alive else misses+1
                if misses >= 3:
                    logging.info('Dedicated browser/game page closed; stopping assistant')
                    return 0
            if child.returncode:
                raise RuntimeError('助手启动失败，详情见 D:\\CapJongData\\logs\\assistant-console.log。')
        return 0
    except Exception:
        logging.exception('Launcher failed')
        raise
    finally:
        if child and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)


if __name__ == '__main__':
    raise SystemExit(main())
