from __future__ import annotations

from dataclasses import dataclass, field

from noughts.position import EMPTY, Mark
from noughts.variant import Variant

MAX_CELLS = 12


class TooBig(ValueError):
    pass


@dataclass
class Census:
    variant: Variant
    first: Mark
    positions: int = 0
    distinct: int = 0
    by_ply: list[int] = field(default_factory=list)
    finished: dict[str, int] = field(default_factory=lambda: {"X": 0, "O": 0, "draw": 0})
    games: dict[str, int] = field(default_factory=lambda: {"X": 0, "O": 0, "draw": 0})
    shortest: int = 0
    longest: int = 0

    @property
    def finished_total(self) -> int:
        return sum(self.finished.values())

    @property
    def games_total(self) -> int:
        return sum(self.games.values())

    def to_dict(self) -> dict[str, object]:
        return {
            "variant": self.variant.to_dict(),
            "first": self.first.value,
            "positions": self.positions,
            "distinct_positions": self.distinct,
            "positions_by_move": self.by_ply,
            "finished_positions": dict(self.finished),
            "games": dict(self.games),
            "games_total": self.games_total,
            "shortest_game": self.shortest,
            "longest_game": self.longest,
        }


def count(variant: Variant, first: Mark = Mark.X, limit: int = MAX_CELLS) -> Census:
    if variant.size > limit:
        raise TooBig(
            f"a {variant.dimensions} board has {variant.size} cells; counting is limited to {limit} cells "
            "because the number of positions grows about three times with every cell"
        )
    lines_through = variant.lines_through
    misere = variant.misere
    maps = variant.symmetries
    tallies: dict[str, tuple[int, int, int, int, int]] = {}
    census = Census(variant, first, by_ply=[0] * (variant.size + 1))
    seen_canonical: set[str] = set()

    def visit(cells: list[str], mover: str, other: str, empties: int, ply: int) -> tuple[int, int, int, int, int]:
        key = "".join(cells)
        stored = tallies.get(key)
        if stored is not None:
            return stored
        x_games = o_games = draws = 0
        quickest = variant.size + 1
        slowest = 0
        for cell in range(len(cells)):
            if cells[cell] != EMPTY:
                continue
            cells[cell] = mover
            finished = None
            if any(all(cells[index] == mover for index in line) for line in lines_through[cell]):
                winner = other if misere else mover
                finished = winner
            elif empties == 1:
                finished = "draw"
            if finished is not None:
                _note_final("".join(cells), finished, ply + 1)
                x_games += finished == "X"
                o_games += finished == "O"
                draws += finished == "draw"
                quickest = min(quickest, ply + 1)
                slowest = max(slowest, ply + 1)
            else:
                child = visit(cells, other, mover, empties - 1, ply + 1)
                x_games += child[0]
                o_games += child[1]
                draws += child[2]
                quickest = min(quickest, child[3])
                slowest = max(slowest, child[4])
            cells[cell] = EMPTY
        result = (x_games, o_games, draws, quickest, slowest)
        tallies[key] = result
        _note_position(key, ply)
        return result

    finals: dict[str, str] = {}

    def _note_final(key: str, winner: str, ply: int) -> None:
        if key not in finals:
            finals[key] = winner
            _note_position(key, ply)

    def _note_position(key: str, ply: int) -> None:
        census.by_ply[ply] += 1
        pick = key.__getitem__
        seen_canonical.add(min("".join(map(pick, mapping)) for mapping in maps))

    totals = visit([EMPTY] * variant.size, first.value, first.other.value, variant.size, 0)
    census.games = {"X": totals[0], "O": totals[1], "draw": totals[2]}
    census.shortest = totals[3]
    census.longest = totals[4]
    census.positions = sum(census.by_ply)
    census.distinct = len(seen_canonical)
    for winner in finals.values():
        census.finished[winner] += 1
    return census
