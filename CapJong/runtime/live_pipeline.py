"""**实时主路径** —— 协议状态 -> AI 决策（D-123）。

    WebSocket(Protobuf)
        -> liqi_proto.LiqiParser / StateBuilder
        -> proto_adapter.to_game_state
        -> mjai_bridge.LibriichiBridge
        -> libriichi.PlayerState
        -> ai_engine.build_decision
        -> Decision

**为什么单独一层**
    `ai_engine.build_decision` 只吃 libriichi 的 `PlayerState`，
    而协议侧的状态要经过「座位重映射 + 牌名转换 + 副露/牌河拆分」才能用。
    这一层把那条链条固化下来，避免每个调用方各写一遍。

**用法**
    ```
    from live_pipeline import LivePipeline
    pipe = LivePipeline()
    pipe.on_ws_frame(payload_bytes, from_client=True)
    d = pipe.decision()          # -> ai_engine.Decision | None
    ```

**只读（不点鼠标）。**
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from game_state import GameState, Phase, Seat  # noqa: E402
from liqi_proto import LiqiParser, StateBuilder, Z_MAP  # noqa: E402
from mjai_bridge import LibriichiBridge  # noqa: E402
from proto_adapter import hand_tile_ids, to_game_state  # noqa: E402
from visible_filter import VisibleOnlyFilter, audit_state  # noqa: E402


class LivePipeline:
    """协议流 -> 决策。"""

    def __init__(self, engine=None, seat_delta: int | None = None,
                 visible_only: bool = True):
        self.parser = LiqiParser()
        self.builder = StateBuilder()
        self.bridge = LibriichiBridge()
        self.engine = engine
        self.seat_delta = seat_delta
        #: D-155：在**解析出口**就剥掉任何"他人暗手"字段，
        #: 使其根本没有机会进入内存（而非下游过滤）。
        self.visible_only = visible_only
        self.filter = VisibleOnlyFilter() if visible_only else None

        self.last_game: GameState | None = None
        self.last_decision = None
        self.last_error = ""
        self.n_frames = 0
        self.n_decisions = 0
        self._pending_tiles: list[str] = []
        self._pending_public_events: list[dict] = []
        self._unseated_messages = []
        self.last_message = None

    def reset_session(self, reason="lobby"):
        """Release all match state; keep only the loaded immutable model."""
        import logging
        self.parser.reset()
        self.builder = StateBuilder()
        self.bridge.reset()
        self.filter = VisibleOnlyFilter() if self.visible_only else None
        self.last_game = self.last_decision = self.last_message = None
        self.last_error = ""
        self._pending_tiles.clear()
        self._pending_public_events.clear()
        self._unseated_messages.clear()
        logging.getLogger("capjong").info("session reset: %s", reason)

    # ---------------------------------------------------------- 输入
    def on_ws_frame(self, payload: bytes, from_client: bool = False):
        """喂一帧 WebSocket 二进制载荷。"""
        self.n_frames += 1
        try:
            msg = self.parser.parse(payload, from_client)
        except Exception as e:  # noqa: BLE001
            self.last_error = f"parse: {type(e).__name__}: {e}"
            return None
        if msg is None:
            return None
        return self.on_ws_message(msg)

    def on_ws_message(self, msg):
        """喂一个已解析的 ParsedMessage。"""
        self.last_message = msg
        if msg.action_name == "ActionNewRound" and not msg.action_payload.get("tiles"):
            self.reset_session("empty lobby deal")
            return msg
        # D-155：可见性过滤必须在 StateBuilder 之前。
        if self.filter is not None:
            self.filter.apply(msg)
            if self.builder.state.my_seat >= 0:
                self.filter.set_my_seat(self.builder.state.my_seat)
        if msg.kind == "req" and msg.method.endswith(".authGame"):
            self.reset_session("authGame")
            self.last_message = msg
        if msg.action_name == "ActionNewRound":
            self._unseated_messages.clear()
        if msg.action_name and self.builder.state.my_seat < 0:
            import copy
            self._unseated_messages.append(copy.deepcopy(msg))
            d = msg.action_payload
            op = d.get("operation")
            seat = (int(d.get("seat", 0)) if msg.action_name == "ActionDealTile" and d.get("tile")
                    else int(op.get("seat", 0)) if isinstance(op, dict) and op.get("operationList") else None)
            if seat is None:
                self.builder.feed(msg)
                return msg
            queued, self._unseated_messages = self._unseated_messages, []
            self.builder = StateBuilder()
            self.builder.state.my_seat = seat
            self.bridge.reset()
            self._pending_public_events.clear()
            for observed in queued:
                self.on_ws_message(observed)
            return msg
        try:
            self.builder.feed(msg)
        except Exception as e:  # noqa: BLE001
            self.last_error = f"feed: {type(e).__name__}: {e}"
            return msg
        if msg.action_name == "ActionNewRound":
            # (chang, ju, ben) repeats when a NEW match starts at East 1.
            # A round-start event is authoritative even when that tuple repeats.
            self.bridge.reset()
            self.last_decision = None
            self.last_game = None
            self.last_error = ""
            self._pending_public_events.clear()
        if self.bridge.ready and msg.action_payload.get("liqi") is not None:
            liqi = msg.action_payload["liqi"]
            actor = (int(liqi.get("seat", 0)) - self.builder.state.my_seat) % 4
            self._pending_public_events.append({"type": "reach_accepted", "actor": actor})
        if msg.action_name == "ActionDealTile" and self.bridge.ready:
            seat = int(msg.action_payload.get("seat", 0))
            me = self.builder.state.my_seat
            if seat != me:
                # 对手摸牌只提供未知牌，但必须推进巡序 / 牌山和动作窗口。
                self._pending_public_events.append({"type": "tsumo", "actor": (seat - me) % 4, "pai": "?"})
        # Advance the bridge for EACH ordered action, including buffered actions
        # before seat identification. Never collapse a batch into a snapshot.
        if (msg.action_name and self.builder.state.round_active
                and self.builder.state.my_seat >= 0):
            self.sync()
        return msg

    # ---------------------------------------------------------- 输出
    def game_state(self) -> GameState | None:
        """当前局面（协议状态 -> 通用局面）。"""
        proto = self.builder.state
        if proto.my_seat < 0 or not proto.players:
            return None
        try:
            gs = to_game_state(proto, self.seat_delta)
        except Exception as e:  # noqa: BLE001
            self.last_error = f"to_game_state: {type(e).__name__}: {e}"
            return None
        self.last_game = gs
        return gs

    def sync(self):
        """把局面同步进 libriichi，返回 {'events', 'error'}。"""
        gs = self.game_state()
        if gs is None:
            return {"events": [], "error": "no state"}
        try:
            pending, self._pending_public_events = self._pending_public_events, []
            if pending:
                public_result = self.bridge.sync_events(pending)
                if public_result.get("error"):
                    self.last_error = public_result["error"]
                    return public_result
            res = self.bridge.sync(gs)
        except Exception as e:  # noqa: BLE001
            self.last_error = f"bridge: {type(e).__name__}: {e}"
            return {"events": [], "error": self.last_error}
        if res.get("error"):
            if self.last_error != res["error"]:
                print(f"[pipeline] seat={self.builder.state.my_seat} "
                      f"event={self.builder.state.last_event} {res['error']}", flush=True)
            self.last_error = res["error"]
        return res

    def decision(self):
        """算出当前决策。

        返回 `ai_engine.Decision`，或 `None`（状态不足 / 引擎未加载）。
        """
        gs = self.game_state()
        if gs is None or not self.builder.state.round_active:
            self.last_decision = None
            return None
        if self.builder.last_error:
            self.last_error = self.builder.last_error
            return None
        if self.engine is None:
            return None
        result = self.sync()
        if result.get("error"):
            self.last_decision = None
            return None
        self.last_error = ""
        state = self.bridge.my_state()
        try:
            from ai_engine import build_decision
            tile_ids = hand_tile_ids(gs)
            d = build_decision(self.engine, state, tile_ids,
                               riichi_state=self.bridge.riichi_discard_state)
            from shanten import calculate_shanten
            from game_state import Seat
            d.shanten = calculate_shanten(tile_ids, len(gs.melds.get(Seat.SELF, [])))
            d.tenpai = d.shanten == 0
        except Exception as e:  # noqa: BLE001
            self.last_error = f"decision: {type(e).__name__}: {e}"
            return None
        self.last_decision = d
        self.n_decisions += 1
        return d

    def wait_detail(self) -> str:
        """Visible counts include called discards only once (rivers are history)."""
        from collections import Counter
        from liqi_proto import tile_to_id37
        proto = self.builder.state
        def base(t):
            return {34: 4, 35: 13, 36: 22}.get(t, t)
        def label(t):
            return dict(zip([f'{i}z' for i in range(1, 8)], '东南西北白发中')).get(t, t)
        seen = Counter(base(t) for t in proto.my_hand_ids())
        seen.update(base(tile_to_id37(t)) for t in proto.dora_indicators)
        for player in proto.players.values():
            seen.update(base(t) for t in player.river)
            for meld in player.melds:
                seen.update(base(t) for t in meld['tiles'])
                if 'called_tile' in meld:
                    seen[base(meld['called_tile'])] -= 1
        if proto.last_event == 'ActionHule':
            for win in proto.current_action.get('hules', []):
                if int(win.get('seat', 0)) == proto.my_seat:
                    count = int(win.get('count', 0))
                    return f"和牌：{label(win.get('huTile', '?'))} {count}{'倍役满' if win.get('yiman') else '番'} {win.get('fu', 0)}符"
            return ''
        if not proto.round_active:
            return ''
        infos = proto.my_tingpais
        prefix = '听牌：'
        if infos and 'infos' in infos[0]:
            dec = self.last_decision
            recs = (getattr(dec, 'riichi_recommendations', []) or
                    getattr(dec, 'recommendations', []))
            if not recs:
                return ''
            discard = recs[0].name
            match = next((x for x in infos if x.get('tile') == discard), None)
            if match is None:
                return ''
            infos = match.get('infos', [])
            prefix = f'切{label(discard)}后听：'
        if not infos:
            return ''
        rows = []
        for info in infos:
            tile = info.get('tile', '')
            tid = tile_to_id37(tile)
            if tid < 0:
                continue
            ron = (f"{info['count']}{'倍役满' if info.get('yiman') else '番'}" if 'count' in info else '番数未知')
            if not info.get('haveyi', False):
                ron = '无役/不可荣和'
            tsumo = (f"{info['countZimo']}{'倍役满' if info.get('yimanZimo') else '番'}" if 'countZimo' in info else '番数未知')
            rows.append(f'{label(tile)} 剩{max(0, 4-seen[base(tid)])}张 荣{ron}/摸{tsumo}')
        return prefix + '\n'.join(rows) if rows else ''

    # ---------------------------------------------------------- 状态
    def status(self) -> dict:
        proto = self.builder.state
        me = proto.players.get(proto.my_seat)
        scores_known = len(proto.players) == 4 and all(
            p.score_known for p in proto.players.values())
        # Protocol seats remain the initial East/South/West/North order;
        # ju rotates the dealer, not these seats. Equal scores prefer lower seat.
        rank = 1 + sum(p.score > me.score or
                       (p.score == me.score and seat < proto.my_seat)
                       for seat, p in proto.players.items()) \
            if scores_known and me is not None else None
        rank_tied = False
        round_name = ""
        if proto.round_known and 0 <= proto.chang < 4 and 0 <= proto.ju < 4:
            round_name = f"{'东南西北'[proto.chang]}{'一二三四'[proto.ju]}局 {proto.ben}本场"
        st = {
            "rank": rank,
            "rank_tied": rank_tied,
            "rank_policy": "initial_seat",
            "round_name": round_name,
            "turn_count": me.turn_count if me is not None and proto.round_known else None,
            "draw_counts": {seat: p.draw_count for seat, p in proto.players.items() if seat >= 0},
            "discard_counts": {seat: p.discard_count for seat, p in proto.players.items() if seat >= 0},
            "turn_counts": {seat: p.turn_count for seat, p in proto.players.items() if seat >= 0},
            "dora_tiles": [dict(zip([f'{i}z' for i in range(1, 8)], '东南西北白发中')).get(t, t)
                           for t in proto.dora_tiles()],
            "settling": proto.round_known and not proto.round_active,
            "wait_detail": self.wait_detail(),
            "frames": self.n_frames,
            "decisions": self.n_decisions,
            "my_seat": proto.my_seat,
            "chang": proto.chang,
            "ju": proto.ju,
            "ben": proto.ben,
            "round_active": proto.round_active,
            "dora": list(proto.dora_indicators),
            "left_tiles": proto.left_tile_count,
            "my_hand": list(proto.players.get(proto.my_seat).hand)
            if proto.my_seat in proto.players else [],
            "error": self.last_error,
        }
        # D-155：自审计 —— 若有他人暗手残留，明确报出来。
        leaks = audit_state(proto)
        st["boundary_violations"] = leaks
        if self.filter is not None:
            st["filter"] = self.filter.stats()
        return st


def main():
    """自测：从参考流量跑完整流水线。"""
    import pickle

    from ai_engine import MortalEngine

    pkl = r"D:\CapJongData\ws_dump_ref.pkl"
    if not Path(pkl).exists():
        print("!! 没有参考流量")
        return 1

    print("== 加载 AI 引擎 ==")
    try:
        engine = MortalEngine.best(device="cuda", prefer="suphx")
    except Exception as e:  # noqa: BLE001
        print(f"!! 引擎加载失败: {e}")
        return 1

    pipe = LivePipeline(engine=engine)
    d = pickle.load(open(pkl, "rb"))
    print(f"== 回放 {len(d)} 帧 ==")
    for i, f in enumerate(d):
        pipe.on_ws_frame(f.content, f.from_client)
        if i % 100 == 0:
            st = pipe.status()
            print(f"  frame{i}: 座{st['my_seat']} 手牌{len(st['my_hand'])} "
                  f"宝牌{st['dora']} err={st['error'][:60]}")
    print(f"== 最终状态 ==")
    for k, v in pipe.status().items():
        print(f"  {k}: {v}")

    print("== 决策 ==")
    dec = pipe.decision()
    if dec is None:
        print("  无决策（状态不足）")
    else:
        print(f"  kind={dec.kind} note={dec.note}")
        print(f"  向听数={dec.shanten} 听牌={dec.waits}")
        for r in dec.recommendations:
            print(f"    {r.name:4s} Q={r.q:+.4f} 概率={r.prob:.3f}"
                  f"{' [赤]' if r.is_red else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
