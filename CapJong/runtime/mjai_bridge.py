"""Translate visible state transitions into MJAI without inventing hand history.

Prefer ``sync_events`` for an ordered, visibility-filtered MJAI stream. Snapshot
sync is a fallback for consecutive snapshots starting at the deal; a mid-round
snapshot cannot recover event order, hidden draws, or riichi timing safely.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import json
import sys

_LIBRIICHI_PATH = r"D:\CapJongData\mortal-src\target\release"
if _LIBRIICHI_PATH not in sys.path:
    sys.path.insert(0, _LIBRIICHI_PATH)
from libriichi.state import PlayerState  # noqa: E402
from game_state import GameState, Meld, Seat  # noqa: E402

MJAI_TILE_MAP = dict(zip((f"{i}z" for i in range(1, 8)), ("E", "S", "W", "N", "P", "F", "C")))
RED_MAP = {"0m": "5mr", "0p": "5pr", "0s": "5sr"}
SEAT_TO_ACTOR = {Seat.SELF: 0, Seat.RIGHT: 1, Seat.AWAY: 2, Seat.LEFT: 3}
ACTOR_TO_SEAT = {v: k for k, v in SEAT_TO_ACTOR.items()}


def to_mjai_tile(name: str) -> str:
    return RED_MAP.get(name, MJAI_TILE_MAP.get(name, name))


def mjai_actor(seat: Seat) -> int:
    return SEAT_TO_ACTOR[seat]


@dataclass
class EventBuffer:
    events: list[dict] = field(default_factory=list)
    _last_self_hand: list[str] = field(default_factory=list)
    _seen_rivers: dict = field(default_factory=dict)
    _seen_melds: dict = field(default_factory=dict)
    _riichi: dict = field(default_factory=dict)
    _last_dora: int = 0
    _kyoku_started: bool = False
    _round_key: tuple = (-1, -1, -1)
    _self_tsumo: str = ""
    _last_discard_actor: int | None = None
    _last_discard_tile: str = ""

    def reset(self):
        fresh = type(self)()
        self.__dict__.update(fresh.__dict__)

    def _start_kyoku(self, state: GameState) -> dict:
        hand = list(state.hand)
        if len(hand) not in (13, 14) or not state.dora_indicators:
            raise ValueError("Waiting for a complete deal and visible dora indicator")
        if any(state.rivers.values()) or any(state.melds.values()) or any(state.riichi.values()):
            raise ValueError("Mid-round snapshot needs ordered visible event history; refusing fabricated replay")
        # Absolute dealer must be mapped by the adapter when our seat is not 0.
        dealer = getattr(state, "dealer", getattr(state, "oya", 0))
        dealer = mjai_actor(dealer) if isinstance(dealer, Seat) else int(dealer)
        if dealer not in range(4) or not all(s in state.scores for s in SEAT_TO_ACTOR):
            raise ValueError("Missing visible round scores/dealer")
        initial = hand.copy()
        if len(initial) == 14:
            drawn = state.drawn
            if not drawn or drawn not in initial:
                raise ValueError("14-tile deal requires the observed drawn tile")
            initial.remove(drawn)
        return {"type": "start_kyoku", "bakaze": ("E", "S", "W", "N")[state.chang],
                "dora_marker": to_mjai_tile(state.dora_indicators[0]), "kyoku": state.ju + 1,
                "honba": state.ben, "kyotaku": int(getattr(state, "kyotaku", 0)),
                "oya": dealer, "scores": [state.scores[s] for s in SEAT_TO_ACTOR],
                "tehais": [[to_mjai_tile(t) for t in initial]] + [["?"] * 13 for _ in range(3)]}

    def sync(self, state: GameState) -> list[dict]:
        if state.round_key != self._round_key:
            self.reset()
            self._round_key = state.round_key
        out = []
        hand = list(state.hand)
        if not self._kyoku_started:
            out.append(self._start_kyoku(state))
            if len(hand) == 14:
                out.append({"type": "tsumo", "actor": 0, "pai": to_mjai_tile(state.drawn)})
                self._self_tsumo = state.drawn
            self._kyoku_started = True
        else:
            deltas = []
            for seat in SEAT_TO_ACTOR:
                river = state.rivers.get(seat, [])
                old = self._seen_rivers.get(seat, [])
                if river[:len(old)] != old:
                    raise ValueError(
                        f"River history changed; actor={mjai_actor(seat)} "
                        f"old={old!r} new={river!r} round={state.round_key}; "
                        "ordered replay required")
                for tile in river[len(old):]:
                    deltas.append((seat, tile))
            meld_changes = [(s, m) for s in SEAT_TO_ACTOR for m in state.melds.get(s, [])[len(self._seen_melds.get(s, [])):]]
            if len(deltas) + len(meld_changes) > 1:
                raise ValueError("Multiple unordered snapshot actions; ordered replay required")
            added = list((Counter(hand) - Counter(self._last_self_hand)).elements())
            removed = list((Counter(self._last_self_hand) - Counter(hand)).elements())
            if len(added) == 1 and not removed:
                self._self_tsumo = added[0]
                out.append({"type": "tsumo", "actor": 0, "pai": to_mjai_tile(added[0])})
            elif added:
                raise ValueError("Unexplained hand additions; refusing inferred draws")
            for seat, tile in deltas:
                actor = mjai_actor(seat)
                if actor == 0 and removed != [tile]:
                    raise ValueError("Self discard does not match concealed hand change")
                if state.riichi.get(seat) and not self._riichi.get(seat):
                    out.append({"type": "reach", "actor": actor})
                out.append({"type": "dahai", "actor": actor, "pai": to_mjai_tile(tile),
                            "tsumogiri": actor == 0 and tile == self._self_tsumo})
                self._last_discard_actor, self._last_discard_tile = actor, tile
                if actor == 0:
                    self._self_tsumo = ""
            for seat, meld in meld_changes:
                out.append(self._meld_event(seat, meld))
            if removed and not any(s == Seat.SELF for s, _ in deltas + meld_changes):
                raise ValueError("Hand changed without a matching visible action")
            for i in range(self._last_dora, len(state.dora_indicators)):
                out.append({"type": "dora", "dora_marker": to_mjai_tile(state.dora_indicators[i])})
        self._last_self_hand = hand
        self._seen_rivers = {s: list(v) for s, v in state.rivers.items()}
        self._seen_melds = {s: list(v) for s, v in state.melds.items()}
        self._riichi = dict(state.riichi)
        self._last_dora = len(state.dora_indicators)
        self.events.extend(out)
        return out

    def _meld_event(self, seat: Seat, meld: Meld) -> dict:
        actor = mjai_actor(seat)
        kind = meld.type
        if kind == "ankan":
            return {"type": kind, "actor": actor, "consumed": [to_mjai_tile(t) for t in meld.tiles]}
        consumed = list(meld.tiles)
        if meld.called_tile not in consumed:
            raise ValueError("Meld has no observed called tile")
        consumed.remove(meld.called_tile)  # Remove ONE occurrence, not every matching tile.
        if kind == "kakan":
            return {"type": kind, "actor": actor, "pai": to_mjai_tile(meld.called_tile),
                    "consumed": [to_mjai_tile(t) for t in consumed]}
        if self._last_discard_actor is None or self._last_discard_actor == actor or self._last_discard_tile != meld.called_tile:
            raise ValueError("Missing observed meld source discard")
        return {"type": "daiminkan" if kind == "kan" else kind, "actor": actor,
                "target": self._last_discard_actor, "pai": to_mjai_tile(meld.called_tile),
                "consumed": [to_mjai_tile(t) for t in consumed]}


class LibriichiBridge:
    def __init__(self):
        self.reset()

    def reset(self):
        self.state = PlayerState(0)
        self.buffer = EventBuffer()
        self.last_error = ""
        self._round_key = (-1, -1, -1)
        self.ready = False
        self._failed = False
        self._observed_events: list[dict] = []

    def riichi_discard_state(self):
        """Replay only observed events into a separate state, then branch reach.

        The branch is advisory and never sent to the game or the live state.
        """
        if not self.ready or self._failed:
            raise RuntimeError("No synchronized state for riichi branch")
        branch = PlayerState(0)
        for event in self._observed_events:
            branch.update(json.dumps(event))
        branch.update(json.dumps({"type": "reach", "actor": 0}))
        return branch

    def sync_events(self, events: list[dict]) -> dict:
        """Consume NEW events, in server order, already mapped to relative seats.

        Opponent draws must use pai='?'. Call once per observed event, not on
        every rendering tick. After any rule failure, fail closed until a new
        start_kyoku; continuing a partially-mutated Rust state is unsafe.
        """
        applied = []
        for ev in events:
            if ev.get("type") == "start_kyoku":
                self.state = PlayerState(0)
                self._observed_events = []
                self._failed = False
                self.last_error = ""
                self.ready = False
            if self._failed:
                return {"events": applied, "error": self.last_error}
            try:
                if ev.get("type") == "tsumo" and ev.get("actor") != 0 and ev.get("pai") != "?":
                    raise ValueError("Opponent concealed draws must be unknown")
                self.state.update(json.dumps(ev))
                applied.append(ev)
                self._observed_events.append(dict(ev))
                if ev.get("type") == "start_kyoku":
                    self.ready = True
                elif ev.get("type") in ("end_kyoku", "end_game"):
                    self.ready = False
            except BaseException as exc:
                # PyO3 PanicException is not an Exception. Do not swallow exits.
                if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                    raise
                self.last_error = f"{type(exc).__name__}: {exc}"
                self._failed = True
                self.ready = False
                break
        return {"events": applied, "error": self.last_error}

    def sync(self, gs: GameState) -> dict:
        if gs.round_key != self._round_key:
            self.reset()
            self._round_key = gs.round_key
        if self._failed:
            return {"events": [], "error": self.last_error}
        try:
            events = self.buffer.sync(gs)
        except Exception as exc:
            self.last_error = str(exc)
            self.ready = False
            return {"events": [], "error": self.last_error}
        result = self.sync_events(events)
        if not result["error"] and self.ready:
            counts = Counter(to_mjai_tile(t) for t in gs.hand)
            actual = Counter()
            names = [f"{i}{s}" for s in "mps" for i in range(1, 10)] + list("ESWNPFC")
            for i, n in enumerate(self.state.tehai):
                actual[names[i]] = n
            for suit, red in enumerate(self.state.akas_in_hand):
                if red:
                    actual[f"5{'mps'[suit]}"] -= 1
                    actual[f"5{'mps'[suit]}r"] += 1
            if +actual != counts:
                self.last_error = "Concealed hand mismatch; suppressing stale inference"
                self.ready = False
                self._failed = True
                result["error"] = self.last_error
        return result

    def observe(self, gs: GameState | None = None, version: int = 3):
        if not self.ready or self._failed:
            return None
        return self.state.encode_obs(version, False)

    def my_state(self) -> PlayerState:
        if not self.ready or self._failed:
            raise RuntimeError(self.last_error or "Waiting for a complete visible deal")
        return self.state
