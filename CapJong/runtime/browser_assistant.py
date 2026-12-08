"""**D-152 · 浏览器端实时助手**（CDP 数据通道）。

**架构**
    ```
    Edge (--remote-debugging-port=9222)
        |  CDP: Network.webSocketFrameReceived   <- 服务端下行帧
        v
    cdp_client.WebSocketCollector
        v
    liqi_proto.LiqiParser / StateBuilder        <- 复用现有解析
        v
    mjai_bridge.LibriichiBridge -> libriichi.PlayerState
        v
    ai_engine.MortalEngine -> 切牌建议
        v
    decision_overlay -> overlay.OverlayWindow    <- 三角形箭头
    ```

**与 `runtime/assistant.py` 的关系**
    `assistant.py` 是**协议侧**入口（从 TCP/WS 收帧）；
    本模块是**浏览器侧**入口（从 CDP 收帧）。
    两边共用同一套 `LivePipeline` + 引擎 + 覆盖层，逻辑不重复。

**用法**
    ```
    python -m runtime.browser_assistant --cdp-port 9222
    ```

**只读（不点鼠标）。**
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(_ROOT / "runtime"), str(_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from assistant import LiveAssistant  # noqa: E402
from browser_overlay import BrowserOverlay  # noqa: E402
from cdp_client import WebSocketCollector  # noqa: E402
from decision_overlay import decision_to_scene  # noqa: E402
from hand_layout import load_geometry  # noqa: E402


class BrowserAssistant:
    """CDP -> LiveAssistant。"""

    def __init__(self, cdp_port: int = 9222,
                 screen_w: int = 3840, screen_h: int = 2160,
                 window_x: int = 0, window_y: int = 0,
                 top_n: int = 3, create_overlay: bool = True,
                 create_status: bool = True):
        self.col = WebSocketCollector()
        self.cdp_port = cdp_port
        # 浏览器端用**页面内 DOM 覆盖层**（D-158），
        # 不再叠加 Win32 分层窗口 —— 否则会在浏览器上方多一层置顶窗。
        self.asst = LiveAssistant(
            screen_w=screen_w, screen_h=screen_h,
            window_x=window_x, window_y=window_y,
            top_n=top_n,
            create_overlay=False, create_status=create_status,
        )
        self._n_ws = 0
        self._decision_lock = threading.RLock()
        self._render_thread: threading.Thread | None = None

        #: 浏览器端箭头覆盖层（D-158）。与 Win32 覆盖层二选一：
        #: 浏览器端用页面内 DOM 层，更干净、不挡鼠标。
        self.overlay = None
        self._geom = load_geometry()
        self._dbg_on = False
        from diagnostics import Diagnostics
        self.diagnostics = Diagnostics()

    def reset_session(self, reason):
        with self._decision_lock:
            self.asst.pipe.reset_session(reason)
            self.asst.last_decision = None
            self.asst.decision_game = None
            self.asst.last_scene = None
            self._dbg_on = False
            self.diagnostics.reset(reason)
        # DOM/OCR cleanup belongs to the render thread.
        self._reset_overlay = True

    def start(self) -> bool:
        ok = self.col.start(self.cdp_port)
        if not ok:
            return False
        print("[browser-assistant] CDP 已连接，开始接收帧 ...", flush=True)

        # 注入 DOM 覆盖层
        conn = getattr(self.col, "_conn", None)
        if conn is not None:
            try:
                self.overlay = BrowserOverlay(conn)
                self.overlay.ensure()
                if self.overlay.sync_geometry():
                    print(f"[browser-assistant] 覆盖层就绪 "
                          f"(canvas {self.overlay.backend[0]}x{self.overlay.backend[1]})",
                          flush=True)
                else:
                    print("[browser-assistant] 覆盖层几何读取失败", flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"[browser-assistant] 覆盖层注入失败: {e}", flush=True)
                self.overlay = None
        return True

    def pump(self, timeout: float = 0.2) -> int:
        """把 CDP 收到的帧喂进管线，返回处理帧数。"""
        n = 0
        for kind, raw in self.col.drain_events():
            if kind == "reset":
                self.reset_session(raw)
                continue
            with self._decision_lock:
                self.asst.on_frame(raw, from_client=True)
                self.diagnostics.observe(self.asst.pipe)
            n += 1
        self._n_ws += n
        return n

    def render(self) -> None:
        """把当前决策画成浏览器内的箭头。

        **D-159：这一段必须「绝不阻塞」。**
            断网 / 页面重载后，CDP 的 `Runtime.evaluate` 可能永远不返回。
            若在这里同步等几秒，主循环就停了 ->
            tkinter 浮窗不再处理事件 -> Windows 判「未响应」。

            → ① `_eval` 超时压到 3 秒；
              ② 渲染**失败就跳过**，绝不重试到卡死；
              ③ 检测到页面被重载（覆盖层消失）时，**重新注入**。
        """
        if self.overlay is None:
            return
        if getattr(self, "_reset_overlay", False):
            self.overlay.reset_session()
            self._reset_overlay = False
        if not self.overlay.conn_alive():
            print("[browser-assistant] CDP 连接已断，尝试重连 ...", flush=True)
            self.overlay = None
            self._reconnect()
            return

        with self._decision_lock:
            dec = self.asst.last_decision
            gs = getattr(self.asst, "decision_game", None)
            st = self.asst.pipe.status()
        active = st.get("round_active", False)
        # **D-161：判断「是否在真实对局中」不能只看 round_active。**
        #   实测（大厅里）：
        #     `round_active=True` 但 `my_seat=-1`、`my_hand=[]`
        #   因为**大厅界面自己也会发 ActionNewRound / ActionDealTile**
        #   （大厅的牌桌预览动画），被状态机当成了对局开始。
        #
        #   → 真正可靠的两个条件：
        #     ① 座位已知（my_seat >= 0）
        #     ② 我方手牌非空
        #   两条都满足才算「在牌局中」。
        in_game = (st.get("my_seat", -1) >= 0
                   and len(st.get("my_hand") or []) > 0
                   and active)
        # **D-160：本局已结束 -> 旧决策必须作废。**
        #   否则流局/断线后，页面里还留着上一局的「听牌 / 等待对手行动」，
        #   看起来像工具在给错误建议。
        if dec is None or gs is None or not in_game:
            if self._dbg_on:
                self._dbg_on = False
                print(f"[browser-assistant] 清空覆盖层 "
                      f"(in_game={in_game} seat={st.get('my_seat')} "
                      f"hand={len(st.get('my_hand') or [])} "
                      f"frames={st.get('frames')})", flush=True)
            self.overlay.clear()
            return
        if not self._dbg_on:
            self._dbg_on = True
            print(f"[browser-assistant] 进入对局，绘制建议 "
                  f"(kind={dec.kind} shanten={getattr(dec, 'shanten', None)} "
                  f"recs={len(getattr(dec, 'recommendations', None) or [])})",
                  flush=True)

        # 用**画布后端分辨率**算坐标（2560x1440 空间）
        bw, bh = self.overlay.backend
        scene = decision_to_scene(
            dec, gs.hand, bw, bh,
            geom=self._geom, top_n=self.asst.top_n,
            banner=self.asst.pipe.status().get("banner", ""),
            drawn=bool(gs.drawn),
        )

        marks = []
        for m in scene.marks:
            x, y, w, h = m.box
            r, g, b = m.color
            marks.append({
                "x": x, "y": y, "w": w, "h": h,
                "rank": m.rank,
                "color": f"rgb({r},{g},{b})",
                "label": m.label,
            })
        texts = [{"x": t.x, "y": t.y, "text": t.text} for t in scene.texts]
        self.overlay.update(marks, texts, scene.banner, action=getattr(dec, "action", ""),
                            action_candidates=getattr(dec, 'action_candidates', []))

    def _reconnect(self) -> None:
        """重新 attach 到页面并注入覆盖层。"""
        try:
            if not self.col.start(self.cdp_port):
                return
            conn = getattr(self.col, "_conn", None)
            if conn is None:
                return
            self.overlay = BrowserOverlay(conn)
            self.overlay.ensure()
            if self.overlay.sync_geometry():
                print(f"[browser-assistant] 重连成功，"
                      f"canvas {self.overlay.backend[0]}x{self.overlay.backend[1]}",
                      flush=True)
            else:
                print("[browser-assistant] 重连成功但几何读取失败", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"[browser-assistant] 重连失败: {e}", flush=True)
            self.overlay = None

    def refresh_status(self) -> None:
        """刷新状态浮窗，**额外报告工具健康度**（D-159）。"""
        self.asst.refresh_status()
        if self.asst.status_win is None:
            return
        # 覆盖层 / CDP 的健康度 —— 这些从外面看不出来
        if self.overlay is None:
            hint = "覆盖层: 断（CDP 重连中）"
        elif not self.overlay.conn_alive():
            hint = "覆盖层: CDP 已断"
        else:
            hint = f"覆盖层: {self.overlay.backend[0]}x{self.overlay.backend[1]}"
        self.asst.status_win.update_status(
            frames=self.asst.n_frames,
            decisions=self.asst.pipe.status().get("decisions", 0),
            connected=self.asst.n_frames > 0,
            advice=self._advice_text(),
            rank=self.asst.pipe.status().get("rank"),
            rank_tied=self.asst.pipe.status().get("rank_tied", False),
            round_name=self.asst.pipe.status().get("round_name", ""),
            log=f"{hint} | {self.asst._status_log(self.asst.pipe.status())}",
        )

    def _advice_text(self) -> str:
        """当前建议的文字。"""
        dec = self.asst.last_decision
        if dec is None:
            return "—"
        note = getattr(dec, "note", "")
        if getattr(dec, "kind", "none") not in {"discard", "none"}:
            return f"▶ {note or getattr(dec, 'action', '') or dec.kind}"
        recs = getattr(dec, "recommendations", None)
        if recs:
            top = recs[0]
            suffix = f" | {note}" if note else ""
            return f"▶ 切 {top.name}  p={top.prob:.3f}{suffix}"
        return f"▶ {getattr(dec, 'kind', '?')}"

    def run(self, fps: float = 15.0) -> None:
        """主循环。

        **D-159：这一层是「最后一道防线」。**
            ① 任何异常都不能让进程死掉 —— 死了就没有浮窗，
               用户只看到「工具没了」，完全不知道哪一环断了；
            ② 渲染放到**后台线程**做 —— CDP 的同步等待再慢，
               也只卡后台线程，不会卡住 tkinter 的事件循环
               （卡住 = Windows 判「未响应」）。
        """
        dt = 1.0 / fps
        self._render_thread = threading.Thread(
            target=self._render_loop, daemon=True)
        self._render_thread.start()

        last_status = 0.0
        while True:
            try:
                self.pump()
            except Exception as e:  # noqa: BLE001
                self.diagnostics.logger.exception("pump failed")
                print(f"[browser-assistant] pump 异常: {e}", flush=True)
            now = time.time()
            if now - last_status >= 0.2:
                try:
                    self.asst.refresh_status()
                except Exception as e:  # noqa: BLE001
                    print(f"[browser-assistant] 状态刷新异常: {e}", flush=True)
                last_status = now
            time.sleep(dt)

    def _render_loop(self) -> None:
        """后台渲染线程：画箭头 + 定期健康检查。"""
        n = 0
        while True:
            try:
                # 定期检查页面是否被重载（断网恢复、SW 更新都会重载）
                n += 1
                if n % 20 == 0:
                    self._health_check()
                self.render()
            except Exception as e:  # noqa: BLE001
                self.diagnostics.logger.exception("render failed")
                print(f"[browser-assistant] 渲染异常: {e}", flush=True)
                time.sleep(1.0)
                continue
            time.sleep(0.1)

    def _health_check(self) -> None:
        """检查覆盖层是否还在（页面重载会清空 DOM），掉了就重新注入。"""
        if self.overlay is None:
            return
        ok = self.overlay.ensure()
        self.overlay.sync_geometry()
        if not ok:
            print("[browser-assistant] 页面可能已重载，重新注入覆盖层 ...",
                  flush=True)
            self.overlay.ensure()
            self.overlay.sync_geometry()

    def close(self) -> None:
        if self.overlay is not None:
            self.overlay.close()
        self.col.stop()
        self.asst.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="雀魂浏览器端实时助手")
    ap.add_argument("--cdp-port", type=int, default=9222)
    ap.add_argument("--screen", default="3840x2160")
    ap.add_argument("--window", default="0,0", help="浏览器窗口左上角 x,y")
    ap.add_argument("--model", default="suphx")
    ap.add_argument("--model-path", help="本地兼容权重路径；指定后加载失败即退出，不回退模型")
    ap.add_argument("--no-overlay", action="store_true")
    ap.add_argument("--no-status", action="store_true")
    args = ap.parse_args()

    sw, _, sh = args.screen.partition("x")
    wx, _, wy = args.window.partition(",")

    engine = None
    try:
        from ai_engine import MortalEngine
        # `MortalEngine.best(prefer="suphx")` —— 小苏菲权重优先
        engine = MortalEngine(args.model_path) if args.model_path else MortalEngine.best(prefer=args.model)
    except Exception as e:  # noqa: BLE001
        print(f"[browser-assistant] 模型加载失败: {e}", flush=True)
        if args.model_path:
            return 2

    ba = BrowserAssistant(
        cdp_port=args.cdp_port,
        screen_w=int(sw), screen_h=int(sh),
        window_x=int(wx or 0), window_y=int(wy or 0),
        create_overlay=not args.no_overlay,
        create_status=not args.no_status,
    )
    if engine is not None:
        ba.asst.engine = engine
        ba.asst.pipe.engine = engine

    if not ba.start():
        print("[browser-assistant] attach 失败，先启动浏览器："
              " python tools/browser_launcher.py", flush=True)
        return 2

    try:
        ba.run()
    except KeyboardInterrupt:
        pass
    finally:
        ba.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
