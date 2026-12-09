from __future__ import annotations

import os
from typing import TextIO

from noughts.position import EMPTY, Position
from noughts.search import Outcome
from noughts.variant import COLUMN_LETTERS

RESET = "\033[0m"
CODES = {
    "X": "1;36",
    "O": "1;33",
    "line": "1;7",
    "last": "4",
    "win": "32",
    "draw": "33",
    "loss": "31",
    "unclear": "2",
    "dim": "2",
    "bold": "1",
}

UNICODE_FRAME = {"top": "┌┬┐", "middle": "├┼┤", "bottom": "└┴┘", "across": "─", "side": "│"}
ASCII_FRAME = {"top": "+++", "middle": "+++", "bottom": "+++", "across": "-", "side": "|"}


def wants_color(stream: TextIO, requested: bool | None = None) -> bool:
    if requested is not None:
        return requested
    if os.environ.get("NO_COLOR"):
        return False
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty())


class Style:
    def __init__(self, color: bool = False, ascii: bool = False) -> None:
        self.color = color
        self.ascii = ascii

    def paint(self, text: str, *names: str) -> str:
        if not self.color or not names:
            return text
        codes = ";".join(CODES[name] for name in names if name in CODES)
        return f"\033[{codes}m{text}{RESET}" if codes else text

    def mark(self, mark: str, *extra: str) -> str:
        return self.paint(mark, mark, *extra)

    def outcome(self, outcome: Outcome, text: str | None = None) -> str:
        return self.paint(outcome.label if text is None else text, outcome.kind)


def _frame_line(kind: str, cols: int, frame: dict[str, str]) -> str:
    left, middle, right = frame[kind]
    return "  " + left + middle.join(frame["across"] * 3 for _ in range(cols)) + right


def draw_board(
    position: Position,
    style: Style | None = None,
    notes: dict[int, Outcome] | None = None,
    last: int | None = None,
    highlight: bool = True,
) -> str:
    style = style or Style()
    variant = position.variant
    frame = ASCII_FRAME if style.ascii else UNICODE_FRAME
    marked = set(position.line_cells) if highlight else set()
    notes = notes or {}
    lines = ["    " + "   ".join(COLUMN_LETTERS[: variant.cols])]
    lines.append(_frame_line("top", variant.cols, frame))
    for row in range(variant.rows):
        parts = []
        for col in range(variant.cols):
            cell = row * variant.cols + col
            value = position.cells[cell]
            if value == EMPTY:
                outcome = notes.get(cell)
                parts.append(style.outcome(outcome, outcome.label.center(3)) if outcome else "   ")
            elif cell in marked:
                parts.append(style.paint(f" {value} ", value, "line") if style.color else f"[{value}]")
            elif cell == last and style.color:
                parts.append(" " + style.mark(value, "last") + " ")
            else:
                parts.append(f" {style.mark(value)} ")
        side = frame["side"]
        lines.append(f"{variant.rows - row} {side}" + side.join(parts) + side)
        if row < variant.rows - 1:
            lines.append(_frame_line("middle", variant.cols, frame))
    lines.append(_frame_line("bottom", variant.cols, frame))
    return "\n".join(lines)


def legend() -> str:
    return "Wn: win, Ln: loss, =: draw (n counts the moves left in the game, this one included)."


def describe_cells(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " or " + names[-1]
