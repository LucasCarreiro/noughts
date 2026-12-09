from __future__ import annotations

import time
from dataclasses import dataclass, field

from noughts.position import EMPTY, Position
from noughts.variant import Variant

WIN = 1_000_000_000
MATE = WIN - 10_000
INFINITY = 10**12
EXACT, LOWER, UPPER = 0, 1, 2
SOLVED_DEPTH = 10_000
CHECK_EVERY = 1024
TABLE_LIMIT = 3_000_000
LINE_WEIGHTS = tuple(3**count for count in range(10))


class OutOfBudget(Exception):
    pass


class GameOver(ValueError):
    pass


@dataclass(frozen=True)
class Outcome:
    score: int
    exact: bool

    @property
    def kind(self) -> str:
        if self.score >= MATE:
            return "win"
        if self.score <= -MATE:
            return "loss"
        if self.exact:
            return "draw"
        return "unclear"

    @property
    def plies(self) -> int | None:
        if self.score >= MATE:
            return WIN - self.score
        if self.score <= -MATE:
            return WIN + self.score
        return None

    @property
    def rank(self) -> int:
        return {"win": 2, "draw": 1, "unclear": 1, "loss": 0}[self.kind]

    @property
    def label(self) -> str:
        kind = self.kind
        if kind == "win":
            return f"W{self.plies}"
        if kind == "loss":
            return f"L{self.plies}"
        if kind == "draw":
            return "="
        if self.score > 0:
            return "+"
        if self.score < 0:
            return "-"
        return "~"

    def describe(self) -> str:
        kind = self.kind
        if kind in ("win", "loss"):
            plies = self.plies
            return f"{kind} in {plies} move{'s' if plies != 1 else ''}"
        if kind == "draw":
            return "draw"
        if self.score > 0:
            return "unclear, looks better"
        if self.score < 0:
            return "unclear, looks worse"
        return "unclear, looks even"

    def to_dict(self) -> dict[str, object]:
        return {"result": self.kind, "moves": self.plies, "label": self.label, "score": self.score}


@dataclass(frozen=True)
class Evaluation:
    outcome: Outcome
    best: tuple[int, ...]
    scores: dict[int, Outcome] = field(compare=False)
    depth: int = 0
    nodes: int = 0
    seconds: float = 0.0
    complete: bool = False

    @property
    def exact(self) -> bool:
        return self.outcome.exact


def _settled(value: int, done: bool, depth: int) -> bool:
    if done:
        return True
    if value >= MATE:
        return WIN - value <= depth
    if value <= -MATE:
        return WIN + value <= depth
    return False


def _to_table(value: int, ply: int) -> int:
    if value >= MATE:
        return value + ply
    if value <= -MATE:
        return value - ply
    return value


def _from_table(value: int, ply: int) -> int:
    if value >= MATE:
        return value - ply
    if value <= -MATE:
        return value + ply
    return value


class Searcher:
    def __init__(
        self,
        variant: Variant,
        *,
        depth: int | None = None,
        think: float | None = None,
        max_nodes: int | None = None,
        heuristic: bool = True,
        symmetry: bool = True,
    ) -> None:
        if depth is not None and depth < 1:
            raise ValueError("search depth must be at least 1")
        if think is not None and think <= 0:
            raise ValueError("thinking time must be more than 0 seconds")
        if max_nodes is not None and max_nodes < 1:
            raise ValueError("node budget must be at least 1")
        self.variant = variant
        self.depth = depth
        self.think = think
        self.max_nodes = max_nodes
        self.heuristic = heuristic
        self.symmetry = symmetry
        self.table: dict[str, tuple[int, int, int, bool]] = {}
        self.nodes = 0
        self._deadline: float | None = None
        self._node_cap: int | None = None
        self._lines = variant.lines
        self._lines_through = variant.lines_through
        self._order = variant.move_order
        self._maps = variant.symmetries if symmetry else ()
        self._misere = variant.misere

    def clear(self) -> None:
        self.table.clear()

    def _key(self, cells: list[str], mover: str) -> str:
        if self._maps:
            pick = cells.__getitem__
            return min("".join(map(pick, mapping)) for mapping in self._maps) + mover
        return "".join(cells) + mover

    def _completes_line(self, cells: list[str], cell: int, mark: str) -> bool:
        for line in self._lines_through[cell]:
            for index in line:
                if cells[index] != mark:
                    break
            else:
                return True
        return False

    def estimate(self, cells, mover: str) -> int:
        if not self.heuristic:
            return 0
        score = 0
        for line in self._lines:
            mine = theirs = 0
            for index in line:
                value = cells[index]
                if value == mover:
                    mine += 1
                elif value != EMPTY:
                    theirs += 1
            if theirs == 0:
                if mine:
                    score += LINE_WEIGHTS[mine]
            elif mine == 0:
                score -= LINE_WEIGHTS[theirs]
        return -score if self._misere else score

    def _tick(self) -> None:
        self.nodes += 1
        if self._node_cap is not None and self.nodes > self._node_cap:
            raise OutOfBudget
        if self._deadline is not None and self.nodes % CHECK_EVERY == 0 and time.perf_counter() > self._deadline:
            raise OutOfBudget

    def _negamax(
        self, cells: list[str], mover: str, other: str, empties: int, depth: int, alpha: int, beta: int, ply: int
    ) -> tuple[int, bool]:
        self._tick()
        ceiling = WIN - ply - 1
        if alpha >= ceiling:
            return alpha, True
        if beta <= -ceiling:
            return beta, True
        key = self._key(cells, mover)
        entry = self.table.get(key)
        if entry is not None:
            stored_depth, flag, stored, solved = entry
            if solved or stored_depth == depth:
                value = _from_table(stored, ply)
                if flag == EXACT or (flag == LOWER and value >= beta) or (flag == UPPER and value <= alpha):
                    return value, solved
        if depth <= 0:
            return self.estimate(cells, mover), False
        start_alpha = alpha
        best = -INFINITY
        complete = True
        line_value = -ceiling if self._misere else ceiling
        for cell in self._order:
            if cells[cell] != EMPTY:
                continue
            cells[cell] = mover
            if self._completes_line(cells, cell, mover):
                value, done = line_value, True
            elif empties == 1:
                value, done = 0, True
            else:
                value, done = self._negamax(cells, other, mover, empties - 1, depth - 1, -beta, -alpha, ply + 1)
                value = -value
            cells[cell] = EMPTY
            complete = complete and done
            if value > best:
                best = value
                if value > alpha:
                    alpha = value
                if alpha >= beta or best >= ceiling:
                    break
        if best <= start_alpha:
            flag = UPPER
        elif best >= beta:
            flag = LOWER
        else:
            flag = EXACT
        self.table[key] = (SOLVED_DEPTH if complete else depth, flag, _to_table(best, ply), complete)
        return best, complete

    def _root(
        self, cells: list[str], mover: str, other: str, empties: int, depth: int, every_move: bool
    ) -> tuple[dict[int, tuple[int, bool]], bool]:
        results: dict[int, tuple[int, bool]] = {}
        complete = True
        best = -INFINITY
        line_value = -(WIN - 1) if self._misere else WIN - 1
        for cell in self._order:
            if cells[cell] != EMPTY:
                continue
            cells[cell] = mover
            if self._completes_line(cells, cell, mover):
                value, done = line_value, True
            elif empties == 1:
                value, done = 0, True
            else:
                floor = -INFINITY if every_move or best == -INFINITY else best - 1
                value, done = self._negamax(cells, other, mover, empties - 1, depth - 1, -INFINITY, -floor, 1)
                value = -value
            cells[cell] = EMPTY
            results[cell] = (value, done)
            complete = complete and done
            best = max(best, value)
        return results, complete

    def _run(self, position: Position, every_move: bool) -> Evaluation:
        if position.variant != self.variant:
            raise ValueError(f"this searcher plays {self.variant.label}, not {position.variant.label}")
        if position.is_over:
            raise GameOver("the game is already over")
        if len(self.table) > TABLE_LIMIT:
            self.table.clear()
        mover = position.turn.value
        other = position.turn.other.value
        empties = position.cells.count(EMPTY)
        limit = empties if self.depth is None else min(self.depth, empties)
        started = time.perf_counter()
        self.nodes = 0
        found: tuple[int, dict[int, tuple[int, bool]], bool] | None = None
        try:
            for depth in range(1, limit + 1):
                guarded = depth > 1
                self._deadline = started + self.think if (guarded and self.think) else None
                self._node_cap = self.max_nodes if (guarded and self.max_nodes) else None
                try:
                    results, complete = self._root(list(position.cells), mover, other, empties, depth, every_move)
                except OutOfBudget:
                    break
                found = (depth, results, complete)
                top = max(value for value, _ in results.values())
                if complete or (not every_move and _settled(top, False, depth)):
                    break
                if every_move and all(_settled(value, done, depth) for value, done in results.values()):
                    break
        finally:
            self._deadline = None
            self._node_cap = None
        assert found is not None
        depth, results, complete = found
        top = max(value for value, _ in results.values())
        best = self.variant.in_reading_order(cell for cell, (value, _) in results.items() if value == top)
        scores = {
            cell: Outcome(value, _settled(value, done, depth))
            for cell, (value, done) in results.items()
            if every_move or value == top
        }
        if every_move:
            settled = all(outcome.exact for outcome in scores.values())
        else:
            settled = complete or _settled(top, False, depth)
        outcome = Outcome(top, settled)
        return Evaluation(
            outcome=outcome,
            best=best,
            scores={cell: scores[cell] for cell in self.variant.in_reading_order(scores)},
            depth=depth,
            nodes=self.nodes,
            seconds=time.perf_counter() - started,
            complete=complete,
        )

    def evaluate(self, position: Position) -> Evaluation:
        return self._run(position, every_move=False)

    def analyze(self, position: Position) -> Evaluation:
        return self._run(position, every_move=True)
