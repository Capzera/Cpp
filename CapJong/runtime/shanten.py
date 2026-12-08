"""Exact visible-hand shanten, including 3n+2, without external dependencies."""
from functools import lru_cache


@lru_cache(maxsize=8192)
def _calculate(counts: tuple[int, ...], open_melds: int) -> int:
    tiles = list(counts)
    best = 8

    def visit(index: int, melds: int, taatsu: int, pair: int) -> None:
        nonlocal best
        while index < 34 and tiles[index] == 0:
            index += 1
        if index == 34:
            total = melds + open_melds
            best = min(best, 8 - 2 * total - min(taatsu, 4 - total) - pair)
            return
        if melds + open_melds > 4:
            return
        n = tiles[index]
        if n >= 3:
            tiles[index] -= 3
            visit(index, melds + 1, taatsu, pair)
            tiles[index] += 3
        suited = index < 27
        rank = index % 9
        if suited and rank <= 6 and tiles[index + 1] and tiles[index + 2]:
            for j in (index, index + 1, index + 2):
                tiles[j] -= 1
            visit(index, melds + 1, taatsu, pair)
            for j in (index, index + 1, index + 2):
                tiles[j] += 1
        if n >= 2:
            tiles[index] -= 2
            if not pair:
                visit(index, melds, taatsu, 1)
            if taatsu < 4:
                visit(index, melds, taatsu + 1, pair)
            tiles[index] += 2
        if suited and taatsu < 4:
            for gap in (1, 2):
                if rank + gap < 9 and tiles[index + gap]:
                    tiles[index] -= 1
                    tiles[index + gap] -= 1
                    visit(index, melds, taatsu + 1, pair)
                    tiles[index] += 1
                    tiles[index + gap] += 1
        tiles[index] -= 1
        visit(index, melds, taatsu, pair)
        tiles[index] += 1

    visit(0, 0, 0, 0)
    if open_melds == 0:
        pairs = sum(n >= 2 for n in counts)
        distinct = sum(n > 0 for n in counts)
        best = min(best, 6 - pairs + max(0, 7 - distinct))
        terminals = (0, 8, 9, 17, 18, 26, 27, 28, 29, 30, 31, 32, 33)
        unique = sum(counts[i] > 0 for i in terminals)
        pair = any(counts[i] >= 2 for i in terminals)
        best = min(best, 13 - unique - int(pair))
    return best


def calculate_shanten(tile_ids: list[int], open_melds: int = 0) -> int:
    """37-ID concealed hand plus declared meld count -> -1 complete, 0 tenpai."""
    if not 0 <= open_melds <= 4:
        raise ValueError("Invalid declared meld count")
    if len(tile_ids) + 3 * open_melds not in (13, 14):
        raise ValueError("Incomplete or inconsistent visible hand")
    counts = [0] * 34
    for tid in tile_ids:
        base = {34: 4, 35: 13, 36: 22}.get(tid, tid)
        if not 0 <= base < 34:
            raise ValueError("Invalid tile ID")
        counts[base] += 1
        if counts[base] > 4:
            raise ValueError("More than four identical tiles")
    return _calculate(tuple(counts), open_melds)
