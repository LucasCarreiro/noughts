from __future__ import annotations

import enum
from dataclasses import dataclass
from functools import cached_property

from noughts.variant import Variant, VariantError

EMPTY = "."
BOARD_CHARACTERS = set("xXoO.-_")
SEPARATORS = set("/|\n\r")


class Mark(enum.Enum):
    X = "X"
    O = "O"

    @property
    def other(self) -> Mark:
        return Mark.O if self is Mark.X else Mark.X

    def __str__(self) -> str:
        return self.value

    @classmethod
    def parse(cls, text: str | Mark) -> Mark:
        if isinstance(text, Mark):
            return text
        cleaned = str(text).strip().upper()
        if cleaned == "0":
            cleaned = "O"
        try:
            return cls(cleaned)
        except ValueError:
            raise PositionError(f"{text!r} is not a mark; use X or O") from None


class PositionError(ValueError):
    pass


class IllegalMove(ValueError):
    pass


def looks_like_board(text: str) -> bool:
    stripped = text.strip()
    return bool(stripped) and all(char in BOARD_CHARACTERS or char in SEPARATORS or char == " " for char in stripped)


def _normalise(char: str) -> str:
    upper = char.upper()
    return upper if upper in ("X", "O") else EMPTY


def parse_board(text: str, variant: Variant | None = None) -> tuple[str, Variant]:
    stripped = text.strip()
    if not looks_like_board(stripped):
        raise PositionError(f"{text!r} is not a board; use X, O and . for empty cells, with / between rows")
    rows = [row.replace(" ", "") for row in stripped.replace("|", "/").replace("\r", "").replace("\n", "/").split("/")]
    rows = [row for row in rows if row]
    if not rows:
        raise PositionError("the board is empty; use X, O and . for empty cells")
    if len(rows) == 1:
        flat = rows[0]
        if variant is None:
            side = int(len(flat) ** 0.5)
            if side * side != len(flat):
                raise PositionError(
                    f"a board written on one line needs a square number of cells, got {len(flat)}; "
                    "separate the rows with /"
                )
            try:
                variant = Variant.make(f"{side}x{side}")
            except VariantError as error:
                raise PositionError(str(error)) from None
        if len(flat) != variant.size:
            raise PositionError(f"a {variant.dimensions} board has {variant.size} cells, got {len(flat)}")
        return "".join(_normalise(char) for char in flat), variant
    widths = {len(row) for row in rows}
    if len(widths) != 1:
        raise PositionError("every row of the board must have the same number of cells")
    width = widths.pop()
    if variant is None:
        try:
            variant = Variant.make(f"{width}x{len(rows)}")
        except VariantError as error:
            raise PositionError(str(error)) from None
    if width != variant.cols or len(rows) != variant.rows:
        raise PositionError(f"expected a {variant.dimensions} board, got {width}x{len(rows)}")
    return "".join(_normalise(char) for row in rows for char in row), variant


@dataclass(frozen=True)
class Position:
    variant: Variant
    cells: str
    first: Mark = Mark.X

    def __post_init__(self) -> None:
        if not isinstance(self.variant, Variant):
            raise PositionError("variant must be a Variant")
        if not isinstance(self.first, Mark):
            raise PositionError("first must be Mark.X or Mark.O")
        if not isinstance(self.cells, str) or len(self.cells) != self.variant.size:
            raise PositionError(f"a {self.variant.dimensions} board needs exactly {self.variant.size} cells")
        stray = set(self.cells) - {"X", "O", EMPTY}
        if stray:
            raise PositionError(f"unexpected characters on the board: {''.join(sorted(stray))!r}")
        self._check_counts()
        self._check_lines()

    def _check_counts(self) -> None:
        first_count = self.cells.count(self.first.value)
        second_count = self.cells.count(self.first.other.value)
        if first_count - second_count not in (0, 1):
            raise PositionError(
                f"{self.first} moves first, so it must have the same number of marks as {self.first.other} "
                f"or one more; got {self.first}={first_count} and {self.first.other}={second_count}"
            )

    def _check_lines(self) -> None:
        x_lines = self._lines_of("X")
        o_lines = self._lines_of("O")
        if x_lines and o_lines:
            raise PositionError("both X and O have a line; the game stops at the first line")
        lines = x_lines or o_lines
        if not lines:
            return
        maker = Mark.X if x_lines else Mark.O
        if maker is not self.last_mover:
            raise PositionError(
                f"{maker} has a line but {self.last_mover} made the last move; the game stops at the first line"
            )
        shared = set(lines[0]).intersection(*lines[1:])
        if not shared:
            raise PositionError(f"{maker} has lines that no single move could finish together")

    def _lines_of(self, mark: str) -> list[tuple[int, ...]]:
        cells = self.cells
        return [line for line in self.variant.lines if all(cells[index] == mark for index in line)]

    @classmethod
    def empty(cls, variant: Variant | None = None, first: Mark = Mark.X) -> Position:
        variant = variant or Variant()
        return cls(variant, EMPTY * variant.size, first)

    @classmethod
    def parse(cls, text: str, variant: Variant | None = None, first: Mark = Mark.X) -> Position:
        cells, variant = parse_board(text, variant)
        return cls(variant, cells, first)

    @classmethod
    def from_moves(cls, moves, variant: Variant | None = None, first: Mark = Mark.X) -> Position:
        position = cls.empty(variant, first)
        for move in moves:
            cell = move if isinstance(move, int) else position.variant.parse_cell(move)
            position = position.play(cell)
        return position

    @property
    def text(self) -> str:
        cols = self.variant.cols
        return "/".join(self.cells[start : start + cols] for start in range(0, len(self.cells), cols))

    @property
    def ply(self) -> int:
        return len(self.cells) - self.cells.count(EMPTY)

    @property
    def turn(self) -> Mark:
        return self.first if self.ply % 2 == 0 else self.first.other

    @property
    def last_mover(self) -> Mark | None:
        if self.ply == 0:
            return None
        return self.turn.other

    @cached_property
    def lines(self) -> tuple[tuple[int, ...], ...]:
        return tuple(self._lines_of("X") or self._lines_of("O"))

    @property
    def line_maker(self) -> Mark | None:
        if not self.lines:
            return None
        return Mark(self.cells[self.lines[0][0]])

    @property
    def winner(self) -> Mark | None:
        maker = self.line_maker
        if maker is None:
            return None
        return maker.other if self.variant.misere else maker

    @property
    def loser(self) -> Mark | None:
        winner = self.winner
        return winner.other if winner else None

    @property
    def line_cells(self) -> tuple[int, ...]:
        return tuple(sorted({cell for line in self.lines for cell in line}))

    @property
    def is_full(self) -> bool:
        return EMPTY not in self.cells

    @property
    def is_over(self) -> bool:
        return bool(self.lines) or self.is_full

    @property
    def is_draw(self) -> bool:
        return self.is_full and not self.lines

    @property
    def result(self) -> str | None:
        if self.winner:
            return self.winner.value
        if self.is_draw:
            return "draw"
        return None

    def mark_at(self, cell: int) -> Mark | None:
        value = self.cells[cell]
        return None if value == EMPTY else Mark(value)

    def moves(self) -> tuple[int, ...]:
        if self.is_over:
            return ()
        return tuple(index for index, value in enumerate(self.cells) if value == EMPTY)

    def play(self, cell: int | str) -> Position:
        if isinstance(cell, str):
            cell = self.variant.parse_cell(cell)
        if not isinstance(cell, int) or isinstance(cell, bool) or not 0 <= cell < self.variant.size:
            raise IllegalMove(f"{cell!r} is not a cell on a {self.variant.dimensions} board")
        name = self.variant.name(cell)
        if self.is_over:
            raise IllegalMove(f"the game is already over, so {name} cannot be played")
        if self.cells[cell] != EMPTY:
            raise IllegalMove(f"{name} is already taken by {self.cells[cell]}")
        cells = self.cells[:cell] + self.turn.value + self.cells[cell + 1 :]
        return Position(self.variant, cells, self.first)

    def status(self) -> str:
        names = self.variant.names
        if self.lines:
            drawn = ", ".join("-".join(names(self.variant.in_reading_order(line))) for line in self.lines)
            maker = self.line_maker
            if self.variant.misere:
                return f"{maker} completed {drawn}, so {maker.other} wins"
            return f"{maker} wins with {drawn}"
        if self.is_full:
            return "Draw: the board is full"
        return f"{self.turn} to move"
