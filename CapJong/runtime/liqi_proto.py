"""雀魂 WebSocket 协议解析器（明文 protobuf）。

**核心事实（D-088 / D-090，实测自 majsoul_wrapper 与小苏菲二进制）**
    雀魂客户端的 WebSocket 载荷**没有应用层加密**：
    ```
    [0]      MsgType: 1=Notify, 2=Req, 3=Res
    Notify:  [1:] protobuf{ 1: ".lq.<MsgName>", 2: <bytes> }
    Req:     [1:3] uint16 LE = msg_id
             [3:]  protobuf{ 1: ".lq.<Service>.<Rpc>", 2: <bytes> }
    Res:     [1:3] uint16 LE = msg_id
             [3:]  protobuf{ 1: "", 2: <bytes> }
    ```
    外层为标准 protobuf；实时 ActionPrototype.data 另有长度 / 位置 XOR。
    解码公式经 2026-12-09 本地 1703 条动作验证；不保证协议版本永久不变。

**牌名编码（D-091，权威来源 majsoul_wrapper/sdk.py）**
    ```
    all_tiles = { "0m".."9m", "0p".."9p", "0s".."9s", "1z".."7z" }
    ```
    * 数牌 **0-indexed**：`0m` 是**赤 5m**（aka），`1m`..`9m` 是普通 1-9
    * 字牌：`1z`=东 E, `2z`=南 S, `3z`=西 W, `4z`=北 N,
      `5z`=白 P, `6z`=发 F, `7z`=中 C

    → 转换为 libriichi / mjai **37 制**：
    `1m`=0, `2m`=1, ..., `9m`=8, `1p`=9, ..., `9s`=26,
    `E`=27, `S`=28, `W`=29, `N`=30, `P`=31, `F`=32, `C`=33,
    `5mr`=34, `5pr`=35, `5sr`=36

**纯本地，只读。**
"""
from __future__ import annotations

import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from google.protobuf.json_format import MessageToDict

#: `liqi_pb2.py` 在 `runtime/proto/` 下 —— 自动加入搜索路径，
#: 这样任何调用方 `import liqi_proto` 都能直接用，不必手工拼 sys.path。
_PROTO_DIR = str(Path(__file__).resolve().parent / "proto")
if _PROTO_DIR not in sys.path:
    sys.path.insert(0, _PROTO_DIR)

import liqi_pb2 as pb  # noqa: E402

# ---------------------------------------------------------------- 牌编码

#: mjai 37 制牌序（libriichi `MJAI_PAI_STRINGS`，D-084 确认）
MJAI_TILES_37 = [
    "1m", "2m", "3m", "4m", "5m", "6m", "7m", "8m", "9m",
    "1p", "2p", "3p", "4p", "5p", "6p", "7p", "8p", "9p",
    "1s", "2s", "3s", "4s", "5s", "6s", "7s", "8s", "9s",
    "E", "S", "W", "N", "P", "F", "C",
    "5mr", "5pr", "5sr",
]
ID37_TO_TILE = {i: t for i, t in enumerate(MJAI_TILES_37)}
ID37_INDEX = {t: i for i, t in enumerate(MJAI_TILES_37)}

#: 协议字牌名 -> mjai 牌名
Z_MAP = {"1z": "E", "2z": "S", "3z": "W", "4z": "N",
         "5z": "P", "6z": "F", "7z": "C"}


def _build_tiles() -> dict[str, int]:
    m: dict[str, int] = {}
    for suit in ("m", "p", "s"):
        for n in range(1, 10):
            m[f"{n}{suit}"] = (0 if suit == "m" else 9 if suit == "p" else 18) + n - 1
    # 数牌 0 = 赤（aka）
    m["0m"] = 34   # 5mr
    m["0p"] = 35   # 5pr
    m["0s"] = 36   # 5sr
    for z, t in Z_MAP.items():
        m[z] = ID37_INDEX[t]
    return m


TILE_TO_ID37 = _build_tiles()


def tile_to_id37(name: str) -> int:
    """协议牌名 -> mjai 37 制 id。未知返回 -1。"""
    return TILE_TO_ID37.get(name, -1)


def id37_to_tile(i: int) -> str:
    return ID37_TO_TILE.get(i, "?")


def tiles_to_ids(names) -> list[int]:
    return [i for i in (tile_to_id37(t) for t in names) if i >= 0]


def ids_to_tiles(ids) -> list[str]:
    return [id37_to_tile(i) for i in ids]


def _display_tile_key(tile_id: int) -> tuple[int, int]:
    """雀魂理牌顺序：万筒索字，赤五与普通五相邻。"""
    base = {34: 4, 35: 13, 36: 22}.get(tile_id, tile_id)
    return base, 0 if tile_id >= 34 else 1


# ---------------------------------------------------------------- 协议解析

MSG_NOTIFY = 1
MSG_REQ = 2
MSG_RES = 3

_ACTION_XOR_KEYS = bytes.fromhex("845e4e4239a21f601c")


def decode_live_action(data: bytes) -> bytes:
    """仅解码实时 ActionPrototype；恢复 / 回放动作保持原始 protobuf。

    参考 shinkuan/Akagi parser.rs 的 wtf_decode；本地 1703 条动作验证。
    """
    base = 23 ^ len(data)
    return bytes(
        value ^ ((base + 5 * pos + _ACTION_XOR_KEYS[pos % 9]) & 0xFF)
        for pos, value in enumerate(data)
    )


def _parse_varint(buf: bytes, p: int) -> tuple[int, int]:
    data = 0
    base = 0
    while p < len(buf):
        data += (buf[p] & 0x7F) << base
        base += 7
        p += 1
        if buf[p - 1] >> 7 == 0:
            break
    return data, p


def _protobuf_fields(buf: bytes) -> list[tuple[int, int, Any]]:
    """protobuf -> [(field_id, wire_type, value), ...]"""
    out = []
    p = 0
    while p < len(buf):
        key, p = _parse_varint(buf, p)
        fid, wt = key >> 3, key & 7
        if wt == 0:
            v, p = _parse_varint(buf, p)
            out.append((fid, wt, v))
        elif wt == 2:
            ln, p = _parse_varint(buf, p)
            out.append((fid, wt, buf[p:p + ln]))
            p += ln
        elif wt == 5:
            out.append((fid, wt, buf[p:p + 4]))
            p += 4
        elif wt == 1:
            out.append((fid, wt, buf[p:p + 8]))
            p += 8
        else:
            break
    return out


def _get_field(fields, fid: int):
    for f_id, _wt, val in fields:
        if f_id == fid:
            return val
    return None


@dataclass
class ParsedMessage:
    """一帧 WS 消息的解析结果。"""
    kind: str                       # notify / req / res
    method: str = ""                # ".lq.<Msg>" 或 ".lq.<Svc>.<Rpc>"
    msg_id: int = -1
    payload: dict = field(default_factory=dict)
    action_name: str = ""           # Notify 时的具体动作名
    action_payload: dict = field(default_factory=dict)

    @property
    def is_game_event(self) -> bool:
        return bool(self.action_name)


class LiqiParser:
    """增量 WS 帧解析器。"""

    def __init__(self):
        self._res_types: dict[int, tuple[str, str]] = {}
        self._req_cache: dict[str, Any] = {}
        self._res_cache: dict[str, Any] = {}

    def reset(self):
        self._res_types.clear()

    # ---------------------------------------------------------- 帧解析
    def parse(self, payload: bytes, from_client: bool) -> ParsedMessage | None:
        if not payload:
            return None
        mt = payload[0]
        if mt not in (MSG_NOTIFY, MSG_REQ, MSG_RES):
            return None
        try:
            if mt == MSG_NOTIFY:
                return self._parse_notify(payload)
            if mt == MSG_REQ:
                return self._parse_req(payload)
            return self._parse_res(payload)
        except Exception:
            return None

    # ---------------------------------------------------------- Notify
    def _parse_notify(self, buf: bytes) -> ParsedMessage:
        fields = _protobuf_fields(buf[1:])
        name = _get_field(fields, 1)
        data = _get_field(fields, 2)
        method = name.decode("utf-8", "replace") if isinstance(name, bytes) else ""
        msg_name = method.rsplit(".", 1)[-1]
        out = ParsedMessage(kind="notify", method=method)
        if data:
            proto_cls = getattr(pb, msg_name, None)
            if proto_cls is not None:
                d = MessageToDict(proto_cls.FromString(data))
                out.payload = d
                if "name" in d and "data" in d:
                    import base64
                    out.action_name = d["name"]
                    try:
                        inner_cls = getattr(pb, d["name"], None)
                        if inner_cls is not None:
                            inner_bytes = base64.b64decode(d["data"])
                            if msg_name == "ActionPrototype":
                                inner_bytes = decode_live_action(inner_bytes)
                            inner = inner_cls.FromString(inner_bytes)
                            out.action_payload = MessageToDict(inner)
                    except Exception:
                        pass
        return out

    # ---------------------------------------------------------- Req
    def _parse_req(self, buf: bytes) -> ParsedMessage:
        msg_id = struct.unpack_from("<H", buf, 1)[0]
        fields = _protobuf_fields(buf[3:])
        name = _get_field(fields, 1)
        data = _get_field(fields, 2)
        method = name.decode("utf-8", "replace") if isinstance(name, bytes) else ""
        out = ParsedMessage(kind="req", method=method, msg_id=msg_id)
        try:
            _, _lq, service, rpc = method.split(".")
            self._res_types[msg_id] = (service, rpc)
        except ValueError:
            pass
        if data:
            cls = self._find_req_cls(method)
            if cls is not None:
                out.payload = MessageToDict(cls.FromString(data))
        return out

    # ---------------------------------------------------------- Res
    def _parse_res(self, buf: bytes) -> ParsedMessage:
        msg_id = struct.unpack_from("<H", buf, 1)[0]
        fields = _protobuf_fields(buf[3:])
        data = _get_field(fields, 2)
        out = ParsedMessage(kind="res", msg_id=msg_id)
        info = self._res_types.pop(msg_id, None)
        if info:
            out.method = f".lq.{info[0]}.{info[1]}"
        if info and data:
            cls = self._find_res_cls(info[0], info[1])
            if cls is not None:
                out.payload = MessageToDict(cls.FromString(data))
        return out

    # ---------------------------------------------------------- 类型查找
    @staticmethod
    def _match_cls(prefix: str, rpc: str):
        """在 pb 里找 `prefix...<rpc>` 的消息类（大小写不敏感）。"""
        low = rpc.lower()
        best = None
        for nm in dir(pb):
            if not nm.startswith(prefix):
                continue
            tail = nm[len(prefix):]
            if tail.lower() == low or tail.lower().endswith(low):
                # 优先完全匹配，其次最短
                if best is None or len(nm) < len(best[0]):
                    best = (nm, getattr(pb, nm))
        return best[1] if best else None

    def _find_req_cls(self, method: str):
        if method in self._req_cache:
            return self._req_cache[method]
        try:
            _, _lq, service, rpc = method.split(".")
        except ValueError:
            return None
        c = self._match_cls("Req", rpc)
        self._req_cache[method] = c
        return c

    def _find_res_cls(self, service: str, rpc: str):
        key = f"{service}.{rpc}"
        if key in self._res_cache:
            return self._res_cache[key]
        c = self._match_cls("Res", rpc)
        self._res_cache[key] = c
        return c


# ---------------------------------------------------------------- 对局状态

#: ActionChiPengGang / ActionAnGangAddGang 的 type
MELD_CHI = 0
MELD_PON = 1
MELD_MINGGANG = 2
MELD_ANKAN = 3
MELD_ADDGANG = 2


@dataclass
class PlayerState:
    seat: int = -1
    hand: list[int] = field(default_factory=list)     # mjai 37 制 id
    melds: list[dict] = field(default_factory=list)   # {"type","tiles"}
    river: list[int] = field(default_factory=list)
    riichi: bool = False
    score: int = 0
    has_meld_at_start: bool = False
    score_known: bool = False
    draw_count: int = 0
    discard_count: int = 0
    turn_count: int = 0  # 弃牌回合；补杠摸牌仍属同一回合，吃碰开启新回合。


@dataclass
class GameState:
    """完整对局状态。"""
    players: dict[int, PlayerState] = field(default_factory=dict)
    my_seat: int = -1
    chang: int = 0            # 0=东 1=南 2=西 3=北
    ju: int = 0               # 0..3
    ben: int = 0
    liqibang: int = 0
    dora_indicators: list[str] = field(default_factory=list)
    ura_dora: list[str] = field(default_factory=list)
    left_tile_count: int = 0
    current_action: dict = field(default_factory=dict)
    my_tingpais: list = field(default_factory=list)
    my_operations: list = field(default_factory=list)
    last_event: str = ""
    round_active: bool = False
    drawn_tile: int = -1
    round_known: bool = False

    def my_hand_ids(self) -> list[int]:
        p = self.players.get(self.my_seat)
        return list(p.hand) if p else []

    def hand_tiles(self) -> list[str]:
        return ids_to_tiles(self.my_hand_ids())

    def my_melds(self) -> list[dict]:
        p = self.players.get(self.my_seat)
        return p.melds if p else []

    def dora_tiles(self) -> list[str]:
        """当前明宝牌（从指示牌推）。"""
        out = []
        for ind in self.dora_indicators:
            t = _dora_from_indicator(ind)
            if t:
                out.append(t)
        return out

    def ura_tiles(self) -> list[str]:
        return [_dora_from_indicator(i) for i in self.ura_dora
                if _dora_from_indicator(i)]


def _dora_from_indicator(ind: str) -> str | None:
    """宝牌指示 -> 宝牌；风牌与三元牌分别循环，赤五视作五。"""
    if not isinstance(ind, str) or ind not in TILE_TO_ID37:
        return None
    n, suit = int(ind[0]), ind[1]
    if suit == "z":
        return f"{n % 4 + 1 if n <= 4 else (n - 4) % 3 + 5}z"
    n = 5 if n == 0 else n
    return f"{n % 9 + 1}{suit}"


class StateBuilder:
    """把解析出的事件累积成 GameState。"""

    def __init__(self):
        self.state = GameState()
        self._my_seat_known = False
        self.last_error = ""

    # -------------------------------------------------- 事件入口
    def feed(self, msg: ParsedMessage):
        if msg.kind == "notify":
            self._on_notify(msg)
        elif msg.kind == "res":
            self._on_res(msg)
        elif msg.kind == "req":
            self._on_req(msg)

    # -------------------------------------------------- 会话
    def _on_req(self, msg: ParsedMessage):
        if msg.method.endswith(".authGame"):
            # A new connection must identify the new game's seat afresh.
            self.state.my_seat = -1
            self._my_seat_known = False
            acct = msg.payload.get("accountId")
            if acct is not None:
                self._account_id = acct

    def _on_res(self, msg: ParsedMessage):
        if msg.method.endswith(".authGame"):
            d = msg.payload
            seat_list = d.get("seatList") or []
            acct = d.get("accountId")
            if acct is None:
                acct = getattr(self, "_account_id", None)
            if acct is not None and seat_list:
                try:
                    self.state.my_seat = list(seat_list).index(acct)
                except ValueError:
                    pass  # No match is not evidence for seat zero.
            # A response without our account id cannot identify our seat.
            # In particular, never overwrite an observed seat with a fallback 0.
            self._my_seat_known = self.state.my_seat >= 0

    # -------------------------------------------------- Notify
    def _on_notify(self, msg: ParsedMessage):
        name = msg.action_name
        if not name:
            return
        # 空字典也可能是合法的全默认值动作，不能回退到 ActionPrototype 外壳。
        d = msg.action_payload
        self.state.last_event = name
        fn = getattr(self, f"_ev_{name}", None)
        if fn:
            try:
                liqi = d.get("liqi")
                if liqi is not None:
                    seat = int(liqi.get("seat", 0))
                    player = self.state.players.setdefault(seat, PlayerState(seat=seat))
                    player.score = int(liqi.get("score", player.score))
                    if "score" in liqi:
                        player.score_known = True
                    self.state.liqibang = int(liqi.get("liqibang", self.state.liqibang))
                fn(d)
                # 摸牌、弃牌及杠动作均可能携带更新后的公开指示牌。
                if "doras" in d:
                    self.state.dora_indicators = list(d["doras"])
            except Exception as exc:
                self.last_error = f"{name}: {type(exc).__name__}: {exc}"
                self.state.round_active = False
                self.state.my_operations = []

    # -------------------------------------------------- 具体事件
    def _ev_ActionNewRound(self, d: dict):
        self.last_error = ""
        st = self.state
        st.round_known = True
        st.chang = int(d.get("chang", 0))
        st.ju = int(d.get("ju", 0))
        st.ben = int(d.get("ben", 0))
        st.liqibang = int(d.get("liqibang", 0))
        st.left_tile_count = int(d.get("leftTileCount", 0))
        st.dora_indicators = list(d.get("doras", []))
        st.ura_dora = []
        st.my_tingpais = []
        st.my_operations = []
        scores = list(d.get("scores", []))
        # 新一局：**清空**所有玩家的上一局残留
        for i in range(4):
            p = st.players.setdefault(i, PlayerState(seat=i))
            p.hand = []
            p.river = []
            p.melds = []
            p.riichi = False
            p.has_meld_at_start = False
            p.score = int(scores[i]) if i < len(scores) else p.score
            p.score_known = i < len(scores)
            p.draw_count = 1 if i == st.ju else 0  # 庄家起手的第十四张。
            p.discard_count = 0
            p.turn_count = p.draw_count
        # 丢弃 seat 不在 0..3 的残留（座次识别中途纠正会留下垃圾）
        for s in [s for s in st.players if s < 0 or s > 3]:
            st.players.pop(s, None)
        # 新的一局：**只有我自己**的 13/14 张手牌（其余玩家看不见）
        tiles = list(d.get("tiles", []))
        me = st.players.setdefault(st.my_seat, PlayerState(seat=st.my_seat))
        if st.my_seat < 0 and tiles:
            # 起手操作中的 seat 是本机可见操作归属；否则等待首个自家摸牌确认。
            operation = d.get("operation", {})
            op_seat = int(operation.get("seat", 0)) if operation.get("operationList") else None
            if op_seat is not None:
                st.my_seat = int(op_seat)
                st.players.pop(-1, None)
                me = st.players.setdefault(st.my_seat, PlayerState(seat=st.my_seat))
        me.hand = tiles_to_ids(tiles)
        st.drawn_tile = me.hand[-1] if len(me.hand) == 14 else -1
        if st.drawn_tile >= 0:
            me.hand = sorted(me.hand[:-1], key=_display_tile_key) + [st.drawn_tile]
        else:
            me.hand.sort(key=_display_tile_key)
        st.current_action = d
        st.my_operations = list(d.get("operation", {}).get("operationList", []) or [])

        # **D-161：大厅界面也会发 `ActionNewRound`**（牌桌预览动画），
        #   但**不带手牌**（`tiles` 为空）。
        #   真对局的 `ActionNewRound` **一定带我们自己的 13 张**。
        #   -> 用「有没有手牌」区分大厅与真对局，
        #      否则大厅阶段就会误判成「在牌局中」。
        st.round_active = bool(tiles)
        # 起手的副露：协议里 `opens` 只给「有没有副露」，**不含牌面**，
        # 真正的牌面在随后的 ActionChiPengGang 里。
        # opens 的顺序 = 座位顺序（0..3），空 dict = 无副露。
        opens = d.get("opens", []) or []
        for idx, op in enumerate(opens):
            if not op:
                continue
            seat = int(op.get("seat", idx))
            if 0 <= seat <= 3:
                st.players.setdefault(seat, PlayerState(seat=seat)).\
                    has_meld_at_start = True

    def _ev_ActionDealTile(self, d: dict):
        """摸牌。

        权威规则（D-091，来自 majsoul_wrapper/sdk.py）：
            `if 'tile' in data:  # 自家摸牌`
            `else:               # 他家摸牌（服务端不下发牌面）`
        → 只有**带 tile 的**才是我的摸牌，且它**总是**是我的。
        → 这是识别自己座次最可靠的信号（比 authGame 更早、更稳）。
        """
        st = self.state
        if "tile" in d:
            # 自家摸牌
            if st.my_seat < 0:
                seat = d.get("seat")
                st.my_seat = int(seat) if seat is not None else 0
                pending = st.players.pop(-1, None)
                if pending is not None:
                    target = st.players.setdefault(st.my_seat, PlayerState(seat=st.my_seat))
                    target.hand = pending.hand
            p = st.players.setdefault(st.my_seat, PlayerState(seat=st.my_seat))
            tid = tile_to_id37(d["tile"])
            if tid >= 0:
                p.hand.sort(key=_display_tile_key)
                p.hand.append(tid)
                st.drawn_tile = tid
            st.my_operations = list(d.get("operation", {}).get(
                "operationList", []) or [])
            st.my_tingpais = list(d.get("tingpais", []) or [])
        else:
            # 他家摸牌：只知道剩余牌数
            seat = d.get("seat")
            if seat is not None:
                st.players.setdefault(int(seat), PlayerState(seat=int(seat)))
        # 只累计实际摸牌事件；补杠摸牌不虚增弃牌回合，不使用剩余牌山估巡。
        seat = int(d.get("seat", 0))
        p = st.players.setdefault(seat, PlayerState(seat=seat))
        p.draw_count += 1
        p.turn_count = max(p.turn_count, p.discard_count + 1)
        st.left_tile_count = int(d.get("leftTileCount", st.left_tile_count))
        if "doras" in d:
            st.dora_indicators = list(d["doras"])
        st.current_action = d

    def _ev_ActionDiscardTile(self, d: dict):
        """打牌。

        权威规则（D-091，来自 majsoul_wrapper/sdk.py）：
            `tile = data['tile']` —— **每家的打牌都会下发牌面**。
        → 所以「他家打出的牌」是可见的（这与「摸牌不可见」不同）。
        """
        seat = int(d.get("seat", 0))
        st = self.state
        p = st.players.setdefault(seat, PlayerState(seat=seat))
        p.discard_count += 1
        p.turn_count = max(p.turn_count, p.discard_count)
        tid = tile_to_id37(d.get("tile", ""))
        if tid >= 0:
            p.river.append(tid)
            if seat == st.my_seat and tid in p.hand:
                p.hand.remove(tid)
                p.hand.sort(key=_display_tile_key)
                st.drawn_tile = -1
        if d.get("isLiqi"):
            p.riichi = True
        st.current_action = d
        # 对手弃牌也会携带我的吃碰杠 / 荣和操作。
        st.my_operations = list(d.get("operation", {}).get(
            "operationList", []) or [])
        st.my_tingpais = list(d.get("tingpais", []) or [])

    def _ev_ActionChiPengGang(self, d: dict):
        """吃/碰/杠。

        权威规则（D-091，来自 majsoul_wrapper/sdk.py）：
            `type_`: 0=吃, 1=碰, 2=明杠（**type 可能缺失，缺失即 0=吃**）
            `tiles`: 吃3张 / 碰3张 / 明杠4张
            `froms`: 每张牌来自哪个玩家
        → 副露牌面**总是**下发（所以能知道别人副露了什么）。
        """
        seat = int(d.get("seat", 0))
        st = self.state
        kind = int(d.get("type") or 0)
        tiles = tiles_to_ids(d.get("tiles", []))
        if seat is None:
            # 罕见：seat 缺失时用 froms 推断（froms 里出现次数最多的自方=0）
            froms = d.get("froms", []) or []
            seat = 0
        seat = int(seat)
        p = st.players.setdefault(seat, PlayerState(seat=seat))
        froms = list(d.get("froms", []))
        called_idx = next((i for i, src in enumerate(froms) if int(src) != seat), -1)
        called = tiles[called_idx] if 0 <= called_idx < len(tiles) else tiles[-1]
        p.melds.append({"type": kind, "tiles": tiles, "called_tile": called})
        p.turn_count = max(p.turn_count, p.discard_count + 1)
        # 鸣来的牌不在自己手中；不能按牌值把三张都删除。
        if seat == st.my_seat:
            if called_idx < 0:
                raise ValueError("副露缺少来源，无法可靠扣除手牌")
            consumed = [t for i, t in enumerate(tiles) if i != called_idx]
            for t in consumed:
                p.hand.remove(t)
            p.hand.sort(key=_display_tile_key)
            st.drawn_tile = -1
        st.current_action = d
        if seat == st.my_seat:
            st.my_operations = list(d.get("operation", {}).get(
                "operationList", []) or [])

    def _ev_ActionAnGangAddGang(self, d: dict):
        seat = int(d.get("seat", 0))
        st = self.state
        p = st.players.setdefault(seat, PlayerState(seat=seat))
        kind = int(d.get("type", 0))
        raw = d.get("tiles", "")
        if isinstance(raw, str):
            raw = [raw]
        tiles = tiles_to_ids(raw)
        if not tiles:
            raise ValueError("杠牌缺少牌面")
        tile = tiles[0]
        base = _display_tile_key(tile)[0]
        if kind == MELD_ADDGANG:
            meld = next((m for m in p.melds if m["type"] == 1
                         and _display_tile_key(m["tiles"][0])[0] == base), None)
            if meld is None:
                raise ValueError("加杠缺少原碰牌")
            meld["type"] = 4  # 内部统一类型：4=加杠，3=暗杠
            meld["tiles"].append(tile)
            consumed = [tile]
        else:
            consumed = [t for t in p.hand if _display_tile_key(t)[0] == base] if seat == st.my_seat else tiles
            p.melds.append({"type": kind, "tiles": list(consumed) if seat == st.my_seat else [tile] * 4})
        if seat == st.my_seat:
            for t in consumed:
                p.hand.remove(t)
            p.hand.sort(key=_display_tile_key)
            st.drawn_tile = -1
        st.my_operations = list(d.get("operation", {}).get("operationList", []) or [])
        st.current_action = d

    def _ev_ActionBaBei(self, d: dict):
        """王牌宣言 -> 新增明宝牌指示。"""
        st = self.state
        st.dora_indicators = list(d.get("doras", st.dora_indicators))

    def _ev_ActionNewDora(self, d: dict):
        st = self.state
        st.dora_indicators = list(d.get("doras", st.dora_indicators))

    def _set_scores(self, scores):
        """只接受四家公开点数，不从暗手/牌山推断。"""
        if isinstance(scores, list) and len(scores) == 4:
            for seat, score in enumerate(scores):
                p = self.state.players.setdefault(seat, PlayerState(seat=seat))
                p.score = int(score)
                p.score_known = True

    def _ev_ActionHule(self, d: dict):
        st = self.state
        self._set_scores(d.get("scores"))
        self._set_scores(d.get("gameend", {}).get("scores"))
        st.current_action = d
        st.my_tingpais = []
        st.my_operations = []
        # **D-160**：和了 = 本局结束。
        #   原先这里没置 False，导致「和了之后」本局仍算进行中 ->
        #   覆盖层会**一直留着**最后的决策（如「听 5p」），
        #   看起来像工具还在给建议。
        st.round_active = False

    def _ev_ActionNoTile(self, d: dict):
        st = self.state
        payments = d.get("scores", [])
        if payments and len(payments[0].get("oldScores", [])) == 4:
            # 每项为一笔公开结算；流局满贯可能有多笔支付。
            scores = list(payments[0]["oldScores"])
            for payment in payments:
                delta = payment.get("deltaScores", [])
                if len(delta) != 4:
                    break
                scores = [s + int(change) for s, change in zip(scores, delta)]
            else:
                self._set_scores(scores)
        st.current_action = d
        st.my_tingpais = []
        st.my_operations = []
        # **D-160**：流局（荒牌流局）同样结束本局
        st.round_active = False

    def _ev_ActionLiuJu(self, d: dict):
        st = self.state
        self._set_scores(d.get("gameend", {}).get("scores"))
        st.round_active = False
        st.my_operations = []
