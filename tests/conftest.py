from __future__ import annotations

import random
from functools import lru_cache

import pytest

from noughts.position import Mark, Position
from noughts.search import WIN
from noughts.variant import Variant


def reference_values(variant: Variant):
    @lru_cache(maxsize=None)
    def value(cells: str, mover: str) -> int:
        other = "O" if mover == "X" else "X"
        empties = cells.count(".")
        best = None
        for index, char in enumerate(cells):
            if char != ".":
                continue
            after = cells[:index] + mover + cells[index + 1 :]
            score = _score(after, index, mover, other, empties)
            best = score if best is None else max(best, score)
        return best

    def _score(after: str, index: int, mover: str, other: str, empties: int) -> int:
        if any(all(after[cell] == mover for cell in line) for line in variant.lines_through[index]):
            return -(WIN - 1) if variant.misere else WIN - 1
        if empties == 1:
            return 0
        score = -value(after, other)
        if score > 0:
            return score - 1
        if score < 0:
            return score + 1
        return 0

    def move_values(position: Position) -> dict[int, int]:
        mover = position.turn.value
        other = position.turn.other.value
        empties = position.cells.count(".")
        return {
            index: _score(position.cells[:index] + mover + position.cells[index + 1 :], index, mover, other, empties)
            for index in position.moves()
        }

    return move_values


def reachable(variant: Variant, first: Mark = Mark.X) -> list[Position]:
    seen: dict[str, Position] = {}
    stack = [Position.empty(variant, first)]
    while stack:
        position = stack.pop()
        if position.cells in seen:
            continue
        seen[position.cells] = position
        stack.extend(position.play(cell) for cell in position.moves())
    return sorted(seen.values(), key=lambda item: (item.ply, item.cells))


@pytest.fixture(scope="session")
def classic_positions() -> list[Position]:
    return reachable(Variant())


@pytest.fixture(scope="session")
def classic_reference():
    return reference_values(Variant())


@pytest.fixture
def rng() -> random.Random:
    return random.Random(2026)
