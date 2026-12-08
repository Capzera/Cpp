"""协议侧状态 -> 通用局面（**D-122，实时主路径的接线层**）。

**为什么需要这一层**
    项目里有两套 `GameState`：
    * `liqi_proto.GameState` —— 协议侧（Protobuf）产出的**权威**状态
    * `game_state.GameState` —— 视觉侧产出的状态

    `mjai_bridge.LibriichiBridge` 只吃后者（`Seat` / `Meld` / 牌名字符串）。
    本模块把前者**无损转换**成后者，于是：
    ```
    WebSocket Protobuf
        -> liqi_proto.StateBuilder   (权威状态)
        -> proto_adapter.to_game_state (本模块)
        -> mjai_bridge.LibriichiBridge (MJAI 事件流)
        -> libriichi.PlayerState      (可推理局面)
        -> ai_engine.build_decision   (切牌建议)
    ```

**座位映射**
    协议用 0..3 的绝对座位；我方是 `my_seat`。
    MJAI actor 是**相对我方**的：
    ```
    actor 0 = 我方
    actor 1 = 下家（我方右侧）
    actor 2 = 对家
    actor 3 = 上家（我方左侧）
    ```
    协议座位与相对座位的换算依赖**牌河的顺时针顺序**，
    这里用「`(seat - my_seat) % 4`」的逆时针假设，
    需在真实对局核对一次（见 D-013 同类问题）。
    → `seat_delta` 可外部覆盖。

**副露类型编码（协议 `ActionChiPengGang` / meld dict）**
    | 协议 type | 含义 |
    |---|---|
    | 0 | 吃（chi）|
    | 1 | 碰（pon）|
    | 2 | 大明杠（daiminkan）|
    | 3 | 暗杠（ankan）|
    | 4 | 加杠（kakan，状态机内部归一化）|

**只读。**
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from game_state import GameState, Meld, Phase, Seat  # noqa: E402
from liqi_proto import GameState as ProtoState  # noqa: E402

#: 协议 meld type -> 我们的类型名
MELD_TYPE = {
    0: "chi",
    1: "pon",
    2: "kan",
    3: "ankan",
    4: "kakan",
}

#: 协议绝对座位 -> 相对座位（actor）
#: actor 0=我方 1=下家 2=对家 3=上家
RELATIVE_ACTOR = {0: "self", 1: "right", 2: "away", 3: "left"}


def _id37_to_name(tile_id: int) -> str:
    """37 索引 -> 协议牌名（`0m` / `5mr` / `1z`）。"""
    from liqi_proto import id37_to_tile
    return id37_to_tile(tile_id)


def to_relative_seat(seat: int, my_seat: int, seat_delta: int | None = None) -> Seat:
    """协议绝对座位 -> 相对我方的 `Seat`。

    **D-129：座位映射（实测确认，勿改）**
        从参考流量里直接读出的打牌顺序是：
        ```
        seat2(我) -> seat3 -> seat0 -> seat1 -> seat2(我) ...
        ```
        即 **座位号递增 = 逆时针 = 我的下家方向**。
        所以 `my_seat + 1` 就是**下家（右侧）**。

        MJAI actor 约定：`0=我方 1=下家 2=对家 3=上家`（顺时针）。
        因此：
        ```
        delta = (seat - my_seat) % 4
        0 -> self   1 -> right   2 -> away   3 -> left
        ```
        （**旧版本用了取负号，把左右搞反了**，已修正。）
    """
    if seat_delta is None:
        delta = (seat - my_seat) % 4
    else:
        delta = seat_delta
    return Seat(RELATIVE_ACTOR[delta % 4])


def to_game_state(proto: ProtoState,
                  seat_delta: int | None = None,
                  phase: Phase = Phase.PLAYING) -> GameState:
    """协议状态 -> 通用局面。"""
    gs = GameState()
    gs.phase = phase
    gs.dora_indicators = list(proto.dora_indicators)
    gs.turn = Seat.SELF
    gs.chang = int(proto.chang)
    gs.ju = int(proto.ju)
    gs.ben = int(proto.ben)
    gs.dealer = (proto.ju - proto.my_seat) % 4
    gs.kyotaku = proto.liqibang

    my_seat = proto.my_seat
    for seat, ps in proto.players.items():
        if seat < 0 or seat > 3:
            continue
        rel = to_relative_seat(seat, my_seat, seat_delta)
        gs.rivers.setdefault(rel, [])
        gs.melds.setdefault(rel, [])
        gs.riichi[rel] = bool(ps.riichi)
        gs.scores[rel] = int(ps.score)

        # 牌河
        gs.rivers[rel] = [_id37_to_name(t) for t in ps.river]

        # 副露
        melds: list[Meld] = []
        for md in ps.melds:
            tiles = [_id37_to_name(t) for t in md.get("tiles", [])]
            if not tiles:
                continue
            mtype = MELD_TYPE.get(int(md.get("type", 0)), "pon")
            # 鸣来的那张 = 组内多出来的那张
            called = ""
            try:
                called = md.get("from_tile") or ""
                if not called:
                    called = md.get("called_tile") or ""
            except Exception:  # noqa: BLE001
                called = ""
            if not called:
                # 吃/碰：最后一组重复里的那张；杠：被杠的牌
                called = tiles[-1]
            melds.append(Meld(type=mtype, tiles=tiles,
                              called_tile=_id37_to_name(called)
                              if isinstance(called, int) else called,
                              seat=rel))
        gs.melds[rel] = melds

    # 我方手牌
    my = proto.players.get(my_seat)
    if my is not None:
        hand = [_id37_to_name(t) for t in my.hand]
        # Opening dealer tiles are displayed as one sorted deal. Keep the
        # observed draw separately for the rules engine; only reorder display.
        gs.opening_deal = proto.last_event == 'ActionNewRound' and len(hand) == 14
        if gs.opening_deal:
            from liqi_proto import _display_tile_key
            hand = [_id37_to_name(t) for t in sorted(my.hand, key=_display_tile_key)]
        gs.hand = hand
        gs.drawn = _id37_to_name(proto.drawn_tile) if proto.drawn_tile >= 0 else ""

    return gs


def hand_tile_ids(gs: GameState) -> list[int]:
    """局面里的我方手牌 -> 37 索引（AI 引擎用）。"""
    from liqi_proto import TILE_TO_ID37, ID37_INDEX
    out = []
    for t in gs.hand:
        tid = ID37_INDEX.get(t, TILE_TO_ID37.get(t))
        if tid is not None:
            out.append(tid)
    return out


def main():
    """自测：从参考流量构建状态并打印。"""
    import pickle

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "runtime" / "proto"))
    from liqi_proto import LiqiParser, StateBuilder

    pkl = r"D:\CapJongData\ws_dump_ref.pkl"
    if not Path(pkl).exists():
        print("!! 没有参考流量")
        return 1
    d = pickle.load(open(pkl, "rb"))
    p = LiqiParser()
    sb = StateBuilder()
    for f in d:
        msg = p.parse(f.content, f.from_client)
        if msg is None:
            continue
        sb.feed(msg)

    gs = to_game_state(sb.state)
    print(f"我方手牌 ({len(gs.hand)}): {' '.join(gs.hand)}")
    print(f"宝牌指示: {gs.dora_indicators}")
    for s in (Seat.SELF, Seat.RIGHT, Seat.AWAY, Seat.LEFT):
        r = gs.rivers.get(s, [])
        m = gs.melds.get(s, [])
        print(f"  {s.value:5s} river({len(r)}) melds({len(m)}) "
              f"riichi={gs.riichi.get(s)} score={gs.scores.get(s)}")
        for mm in m:
            print(f"        {mm.type}: {mm.tiles} (叫 {mm.called_tile})")
    print(f"手牌 37 索引: {hand_tile_ids(gs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
