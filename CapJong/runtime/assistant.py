"""**完整实时助手** —— 协议流 + AI 决策 + 覆盖层箭头（D-132）。

LiveAssistant 提供共享决策接口；命令行入口转交浏览器助手。

    WebSocket(Protobuf)                [浏览器 CDP]
        |
        v
    liqi_proto.LiqiParser              解析
        v
    liqi_proto.StateBuilder            累积状态
        v
    proto_adapter.to_game_state        座位/牌名转换
        v
    mjai_bridge.LibriichiBridge        MJAI 事件流
        v
    libriichi.PlayerState              可推理局面
        v
    ai_engine.build_decision           切牌建议
        v
    decision_overlay.decision_to_scene 像素标记
        v
    overlay.OverlayWindow              画三角形箭头

**硬性约束（§1）**
    * 本模块复用当前浏览器入口，不启动 MITM 或 TCP 中继
    * **不自动打牌**：只画建议箭头，鼠标点击是独立可选模块
      默认关闭
    * 覆盖层**鼠标穿透**（`WS_EX_TRANSPARENT`），不影响游戏操作

**用法**
    ```
    python -m runtime.assistant --cdp-port 9222
    ```
    或者作为库：
    ```
    from runtime.assistant import LiveAssistant
    a = LiveAssistant()
    a.on_frame(payload, from_client=True)
    a.render()
    ```

**只读（不点鼠标）。**
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ai_engine import MortalEngine  # noqa: E402
from decision_overlay import decision_to_scene  # noqa: E402
from hand_layout import HandGeometry, load_geometry  # noqa: E402
from live_pipeline import LivePipeline  # noqa: E402


class LiveAssistant:
    """协议流 -> 建议 -> 覆盖层。"""

    def __init__(self, engine=None, geom: HandGeometry | None = None,
                 screen_w: int = 3840, screen_h: int = 2160,
                 window_x: int = 0, window_y: int = 0,
                 top_n: int = 3, create_overlay: bool = True,
                 create_status: bool = True):
        self.engine = engine
        self.pipe = LivePipeline(engine=engine)
        # D-138：优先用标定文件里的几何参数（tools/vision/calibrate_hand.py 生成）
        self.geom = geom if geom is not None else load_geometry()
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.window_x = window_x
        self.window_y = window_y
        self.top_n = top_n

        self.overlay = None
        if create_overlay:
            try:
                from overlay import OverlayWindow
                self.overlay = OverlayWindow()
                self.overlay.create()
            except Exception as e:  # noqa: BLE001
                print(f"[assistant] 覆盖层创建失败（不影响决策）: {e}")
                self.overlay = None

        # D-139：状态浮窗（常驻可见，出问题时也能看出是哪一环断了）
        self.status_win = None
        if create_status:
            try:
                from status_window import StatusWindow
                self.status_win = StatusWindow()
            except Exception as e:  # noqa: BLE001
                print(f"[assistant] 状态浮窗创建失败（不影响决策）: {e}")
                self.status_win = None

        self.last_scene = None
        self.last_decision = None
        self.n_frames = 0
        self.t0 = time.time()

    # ---------------------------------------------------------- 输入
    def on_frame(self, payload: bytes, from_client: bool = False):
        """喂一帧协议数据，返回决策（可能为 None）。

        **D-160**：本局结束（流局 / 对局结束）时，**旧决策必须清掉**。
            否则覆盖层里会留着上一局的「听牌 / 等待对手行动」，
            看起来像工具在给过期建议 —— 这是最容易被误当成「工具抽风」的情况。
        """
        self.n_frames += 1
        self.pipe.on_ws_frame(payload, from_client)
        dec = self.pipe.decision()
        # 文本和框选绑定到决策时的手牌，不能拿旧决策配新状态。
        self.decision_game = self.pipe.last_game if dec is not None else None
        if dec is not None and getattr(dec, "kind", "none") != "none":
            self.last_decision = dec
        else:
            # 没有新决策 + 本局已结束 -> 旧决策作废
            self.last_decision = None
            self.last_scene = None
        return dec

    # ---------------------------------------------------------- 输出
    def build_scene(self):
        """根据当前决策生成覆盖层场景。"""
        if self.last_decision is None:
            return None
        gs = getattr(self, "decision_game", None)
        if gs is None:
            return None
        # 覆盖层要画牌名（协议名 -> 协议名即可，牌序一致）
        scene = decision_to_scene(
            self.last_decision, gs.hand, self.screen_w, self.screen_h,
            geom=self.geom, top_n=self.top_n,
            banner=self.pipe.status().get("banner", ""),
            drawn=bool(gs.drawn),
        )
        self.last_scene = scene
        return scene

    def render(self) -> bool:
        """把当前场景推到屏幕上。"""
        if self.overlay is None:
            return False
        scene = self.build_scene()
        if scene is None:
            return False
        canvas = self.overlay.render(scene, self.screen_w, self.screen_h)
        if canvas is None:
            return False
        return self.overlay.push(self.screen_w, self.screen_h,
                                 self.window_x, self.window_y)

    # ---------------------------------------------------------- 状态浮窗
    def refresh_status(self):
        """刷新状态浮窗（D-139）。

        **D-159**：把「工具自身健康度」也报出来。
            覆盖层被页面重载冲掉、CDP 断连这类问题，
            从外面看是「工具还开着但没反应」——最难排查。
            → 浮窗必须说清楚**哪一环**断了。
        """
        if self.status_win is None:
            return
        st = self.pipe.status()
        dec = self.last_decision
        advice = ""
        if dec is not None and getattr(dec, "recommendations", None):
            top = dec.recommendations[0]
            advice = f"▶ 切 {top.name}  p={top.prob:.3f}"
        elif dec is not None:
            advice = f"▶ {getattr(dec, 'kind', '?')}"
        self.status_win.update_status(
            frames=self.n_frames,
            decisions=st.get("decisions", 0),
            connected=self.n_frames > 0,
            advice=advice,
            rank=st.get("rank"),
            rank_tied=st.get("rank_tied", False),
            round_name=st.get("round_name", ""),
            log=self._status_log(st),
            wait_detail=st.get('wait_detail', ''),
        )

    def _status_log(self, st: dict) -> str:
        """底部小字：最近一条诊断信息。"""
        if self.n_frames == 0:
            return "未收到协议帧（需重开对局）"
        err = st.get("error") or ""
        if err:
            return f"错误: {err[:40]}"
        if not st.get("round_active"):
            return "结算中..." if st.get('settling') else "未在牌局中"
        turn = st.get("turn_count")
        turn_text = "自家巡目未知" if turn is None else (
            f"自家第{turn}巡" if turn else "自家尚未行牌")
        dora = " ".join(st.get("dora_tiles", [])) or "未知"
        return f"{turn_text} | 宝牌 {dora}"

    def hide(self):
        if self.overlay:
            self.overlay.hide()

    def close(self):
        if self.overlay:
            try:
                self.overlay.destroy()
            except Exception:  # noqa: BLE001
                pass
            self.overlay = None
        if self.status_win:
            try:
                self.status_win.close()
            except Exception:  # noqa: BLE001
                pass
            self.status_win = None

    # ---------------------------------------------------------- 状态
    def status(self) -> dict:
        s = self.pipe.status()
        s["frames"] = self.n_frames
        s["uptime"] = round(time.time() - self.t0, 1)
        s["has_decision"] = self.last_decision is not None
        return s


def main() -> int:
    """Delegate the historical module entry point to the browser assistant."""
    from browser_assistant import main as browser_main
    return browser_main()


if __name__ == "__main__":
    raise SystemExit(main())
