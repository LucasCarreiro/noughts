from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property

MIN_SIDE = 3
MAX_SIDE = 9
MIN_K = 3
COLUMN_LETTERS = "abcdefghi"
NUMBER_WORDS = {3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))

_SIZE = re.compile(r"^\s*(\d+)\s*(?:[xX×*]\s*(\d+))?\s*$")
_LETTER_FIRST = re.compile(r"^([a-z])(\d+)$")
_NUMBER_FIRST = re.compile(r"^(\d+)([a-z])$")


class VariantError(ValueError):
    pass


class CellError(ValueError):
    pass


def default_k(cols: int, rows: int) -> int:
    return max(MIN_K, min(cols, rows, 4))


def parse_size(text: str) -> tuple[int, int]:
    match = _SIZE.match(text)
    if not match:
        raise VariantError(f"{text!r} is not a board size; write it as WIDTHxHEIGHT, like 3x3 or 5x4")
    cols = int(match.group(1))
    rows = int(match.group(2) or match.group(1))
    return cols, rows


def _is_whole(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True)
class Variant:
    cols: int = 3
    rows: int = 3
    k: int = 3
    misere: bool = False

    def __post_init__(self) -> None:
        for label, value in (("width", self.cols), ("height", self.rows)):
            if not _is_whole(value):
                raise VariantError(f"board {label} must be a whole number, got {value!r}")
            if not MIN_SIDE <= value <= MAX_SIDE:
                raise VariantError(f"board {label} must be between {MIN_SIDE} and {MAX_SIDE}, got {value}")
        if not _is_whole(self.k):
            raise VariantError(f"line length must be a whole number, got {self.k!r}")
        longest = max(self.cols, self.rows)
        if not MIN_K <= self.k <= longest:
            raise VariantError(
                f"line length must be between {MIN_K} and {longest} on a {self.cols}x{self.rows} board, got {self.k}"
            )
        if not isinstance(self.misere, bool):
            raise VariantError(f"misere must be True or False, got {self.misere!r}")

    @classmethod
    def make(cls, size: str = "3x3", k: int | None = None, misere: bool = False) -> Variant:
        cols, rows = parse_size(size)
        if not (MIN_SIDE <= cols <= MAX_SIDE and MIN_SIDE <= rows <= MAX_SIDE):
            raise VariantError(f"each side must be between {MIN_SIDE} and {MAX_SIDE}, got {cols}x{rows}")
        return cls(cols, rows, default_k(cols, rows) if k is None else k, misere)

    @property
    def size(self) -> int:
        return self.cols * self.rows

    @property
    def is_square(self) -> bool:
        return self.cols == self.rows

    @property
    def dimensions(self) -> str:
        return f"{self.cols}x{self.rows}"

    @property
    def label(self) -> str:
        text = self.dimensions
        if self.k != default_k(self.cols, self.rows):
            text += f" k={self.k}"
        if self.misere:
            text += " misère"
        return text

    def describe(self) -> str:
        text = f"{self.dimensions} board, {NUMBER_WORDS.get(self.k, str(self.k))} in a row"
        if self.misere:
            text += " loses (misère)"
        return text

    def to_dict(self) -> dict[str, object]:
        return {"width": self.cols, "height": self.rows, "k": self.k, "misere": self.misere}

    @classmethod
    def from_dict(cls, data: object) -> Variant:
        if not isinstance(data, dict):
            raise VariantError("variant must be an object with width, height, k and misere")
        try:
            return cls(data["width"], data["height"], data["k"], data.get("misere", False))
        except KeyError as missing:
            raise VariantError(f"variant is missing {missing.args[0]!r}") from None

    @cached_property
    def lines(self) -> tuple[tuple[int, ...], ...]:
        found = []
        for row in range(self.rows):
            for col in range(self.cols):
                for down, right in DIRECTIONS:
                    last_row = row + down * (self.k - 1)
                    last_col = col + right * (self.k - 1)
                    if 0 <= last_row < self.rows and 0 <= last_col < self.cols:
                        found.append(
                            tuple((row + down * step) * self.cols + col + right * step for step in range(self.k))
                        )
        return tuple(found)

    @cached_property
    def lines_through(self) -> tuple[tuple[tuple[int, ...], ...], ...]:
        buckets: list[list[tuple[int, ...]]] = [[] for _ in range(self.size)]
        for line in self.lines:
            for cell in line:
                buckets[cell].append(line)
        return tuple(tuple(bucket) for bucket in buckets)

    @cached_property
    def move_order(self) -> tuple[int, ...]:
        middle_row = (self.rows - 1) / 2
        middle_col = (self.cols - 1) / 2

        def weight(cell: int) -> tuple[int, float, int]:
            row, col = divmod(cell, self.cols)
            spread = abs(row - middle_row) + abs(col - middle_col)
            return (-len(self.lines_through[cell]), spread, cell)

        return tuple(sorted(range(self.size), key=weight))

    @cached_property
    def symmetries(self) -> tuple[tuple[int, ...], ...]:
        rows, cols = self.rows, self.cols

        def build(source) -> tuple[int, ...]:
            return tuple(source(row, col) for row in range(rows) for col in range(cols))

        maps = [
            build(lambda r, c: r * cols + c),
            build(lambda r, c: r * cols + (cols - 1 - c)),
            build(lambda r, c: (rows - 1 - r) * cols + c),
            build(lambda r, c: (rows - 1 - r) * cols + (cols - 1 - c)),
        ]
        if self.is_square:
            maps += [
                build(lambda r, c: c * cols + r),
                build(lambda r, c: (cols - 1 - c) * cols + (rows - 1 - r)),
                build(lambda r, c: c * cols + (rows - 1 - r)),
                build(lambda r, c: (cols - 1 - c) * cols + r),
            ]
        unique: list[tuple[int, ...]] = []
        for item in maps:
            if item not in unique:
                unique.append(item)
        return tuple(unique)

    def name(self, cell: int) -> str:
        if not 0 <= cell < self.size:
            raise CellError(f"cell index {cell} is outside a {self.dimensions} board")
        row, col = divmod(cell, self.cols)
        return f"{COLUMN_LETTERS[col]}{self.rows - row}"

    def names(self, cells) -> list[str]:
        return [self.name(cell) for cell in cells]

    def reading_key(self, cell: int) -> tuple[int, int]:
        row, col = divmod(cell, self.cols)
        return (col, self.rows - row)

    def in_reading_order(self, cells) -> tuple[int, ...]:
        return tuple(sorted(cells, key=self.reading_key))

    @property
    def last_cell_name(self) -> str:
        return f"{COLUMN_LETTERS[self.cols - 1]}{self.rows}"

    def cell(self, col: int, row: int) -> int:
        return (self.rows - row) * self.cols + col

    def parse_cell(self, text: str) -> int:
        cleaned = "".join(str(text).split()).lower()
        if self.cols == 3 and self.rows == 3 and len(cleaned) == 1 and cleaned in "123456789":
            number = int(cleaned) - 1
            return self.cell(number % 3, number // 3 + 1)
        match = _LETTER_FIRST.match(cleaned) or _NUMBER_FIRST.match(cleaned)
        if not match:
            raise CellError(f"{text!r} is not a cell; write a column letter and a row number, like b2")
        letter, number = match.groups() if match.re is _LETTER_FIRST else reversed(match.groups())
        col = COLUMN_LETTERS.find(letter)
        row = int(number)
        if col < 0 or col >= self.cols or not 1 <= row <= self.rows:
            raise CellError(
                f"{text!r} is off the board; columns run from a to {COLUMN_LETTERS[self.cols - 1]}"
                f" and rows from 1 to {self.rows}"
            )
        return self.cell(col, row)
