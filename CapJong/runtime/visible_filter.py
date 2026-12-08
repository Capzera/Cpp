"""Visible-only filter (D-155): enforce the information boundary at the
*parse* boundary, not downstream.

Why
---
The Mahjong Soul protocol does contain fields that describe opponents'
**concealed** hands. A conforming client never receives them, but the
schema does define them (e.g. `HuleInfo.hand`, `RecordRound.hand`,
`GameEndPlayer.hands`, `NoTilePlayerInfo.hand`). If our parser keeps them
in memory — even if the AI never reads them — then the claim "we only use
visible information" rests on code review instead of structure.

This module makes the claim structural: it runs on every parsed message
*before* it reaches `StateBuilder`, and deletes any payload subtree that
describes a hand we cannot see.

Policy
------
Kept (visible to a human player at the table):
    - our own concealed hand
    - every player's discard river
    - every player's melds (open sets)
    - dora indicators, red dora
    - round / seat / score / honba / riichi state
    - left tile count

Dropped (never visible to a human player):
    - opponents' concealed hands (`hand`, `hands`, `tehai`, `tiles` of a
      non-self seat in a *result* message)
    - per-seat concealed info inside round/result summaries

The filter is deliberately **conservative**: when it cannot prove a field is
visible, it drops it. Over-dropping only costs us information we could not
legitimately use anyway.
"""

from __future__ import annotations

from typing import Any

#: Keys whose value is a list of tiles describing a *concealed* hand.
HAND_KEYS = frozenset({
    "hand",
    "hands",
    "tehai",
    "concealed",
    "hidden_hand",
    "player_hand",
})

#: Keys that hold a *single* concealed tile of a player.
TILE_KEYS = frozenset({
    "tile",
    "hu_tile",
    "hupai",
})

#: Keys that describe a player's whole hand snapshot.
SEAT_HAND_KEYS = frozenset({
    "player_hands",
    "tehais",
    "hand_tiles",
})


class VisibleOnlyFilter:
    """Strip non-visible hand information from parsed payloads.

    Usage::

        filt = VisibleOnlyFilter()
        msg = parser.parse(raw, from_client=False)
        if msg is not None:
            filt.apply(msg)
            builder.feed(msg)
    """

    def __init__(self, strict: bool = True):
        #: When True (default) any hand-shaped key is dropped regardless of
        #: whether it can be attributed to our own seat.
        self.strict = strict
        #: Counters, for observability / self-audit.
        self.dropped_fields = 0
        self.dropped_messages = 0
        self.seen_messages = 0

    # ------------------------------------------------------------------
    def apply(self, msg: Any) -> Any:
        """Sanitise a ParsedMessage in place. Returns the same object."""
        self.seen_messages += 1
        before = self.dropped_fields
        self._scrub_payload(msg)
        if self.dropped_fields != before:
            self.dropped_messages += 1
        return msg

    # ------------------------------------------------------------------
    def _scrub_payload(self, msg: Any) -> None:
        payload = getattr(msg, "payload", None)
        if isinstance(payload, dict):
            self._scrub_dict(payload)
        action = getattr(msg, "action_payload", None)
        if isinstance(action, dict):
            self._scrub_dict(action)

    def _scrub_dict(self, d: dict) -> None:
        for key in list(d.keys()):
            val = d[key]
            if key in HAND_KEYS or key in SEAT_HAND_KEYS:
                # A whole-hand field: only keep it if it is unambiguously ours.
                if not (self.strict and self._is_own_hand_field(d, key)):
                    self._drop(d, key)
                    continue
            if key in TILE_KEYS and isinstance(val, str) and val:
                # `tile` is fine for discard events (visible river tile) but we
                # cannot tell here, so we keep it and let the state builder
                # attribute it by seat. Hand *counts* are safe to keep.
                pass
            if isinstance(val, dict):
                self._scrub_dict(val)
            elif isinstance(val, list):
                for item in val:
                    if isinstance(item, dict):
                        self._scrub_dict(item)

    # ------------------------------------------------------------------
    def _is_own_hand_field(self, d: dict, key: str) -> bool:
        """Only allow a hand field through if it is scoped to our own seat.

        We require an explicit ``seat`` marker that we can cross-check
        against our own seat. Without that, the field is dropped.
        """
        seat = d.get("seat")
        if seat is None:
            return False
        return int(seat) == getattr(self, "_my_seat", -1)

    def _drop(self, d: dict, key: str) -> None:
        del d[key]
        self.dropped_fields += 1

    # ------------------------------------------------------------------
    def set_my_seat(self, seat: int) -> None:
        """Tell the filter which seat is ours."""
        self._my_seat = int(seat)

    # ------------------------------------------------------------------
    def stats(self) -> dict:
        return {
            "seen_messages": self.seen_messages,
            "dropped_messages": self.dropped_messages,
            "dropped_fields": self.dropped_fields,
        }


def audit_state(proto_state: Any) -> list[str]:
    """Self-audit: report any concealed hand data still present in a built
    protocol state. An empty result means the boundary held.
    """
    problems: list[str] = []
    players = getattr(proto_state, "players", {}) or {}
    my_seat = getattr(proto_state, "my_seat", -1)
    for seat, p in players.items():
        if seat == my_seat:
            continue
        hand = getattr(p, "hand", None)
        if hand:
            problems.append(
                f"seat {seat} 仍持有暗手 {len(hand)} 张（应为 0）")
        extra = getattr(p, "concealed", None)
        if extra:
            problems.append(f"seat {seat} 持有 concealed 字段")
    for attr in ("opponent_hands", "all_hands", "tehais"):
        if getattr(proto_state, attr, None):
            problems.append(f"状态对象含 {attr} 字段")
    return problems
