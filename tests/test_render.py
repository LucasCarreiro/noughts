import io

from noughts.position import Position
from noughts.render import Style, describe_cells, draw_board, legend, wants_color
from noughts.search import WIN, Outcome
from noughts.variant import Variant

CLASSIC = "\n".join(
    [
        "    a   b   c",
        "  ┌───┬───┬───┐",
        "3 │ X │   │ O │",
        "  ├───┼───┼───┤",
        "2 │   │ X │   │",
        "  ├───┼───┼───┤",
        "1 │   │   │ O │",
        "  └───┴───┴───┘",
    ]
)


def test_unicode_board():
    assert draw_board(Position.parse("X.O/.X./..O")) == CLASSIC


def test_ascii_board():
    drawn = draw_board(Position.parse("X.O/.X./..O"), Style(ascii=True))
    assert drawn.splitlines()[1] == "  +---+---+---+"
    assert drawn.splitlines()[2] == "3 | X |   | O |"
    assert "┌" not in drawn


def test_winning_line_is_bracketed_without_colour():
    drawn = draw_board(Position.parse("XXX/OO./..."))
    assert "3 │[X]│[X]│[X]│" in drawn
    plain = draw_board(Position.parse("XXX/OO./..."), highlight=False)
    assert "[X]" not in plain


def test_wide_board_labels():
    variant = Variant(9, 9, 5)
    drawn = draw_board(Position.empty(variant)).splitlines()
    assert drawn[0] == "    a   b   c   d   e   f   g   h   i"
    assert drawn[2].startswith("9 │")
    assert drawn[-2].startswith("1 │")
    assert len(drawn) == 2 + 9 * 2


def test_notes_fill_empty_cells():
    position = Position.parse("XX./OO./...")
    notes = {2: Outcome(WIN - 1, True), 5: Outcome(-(WIN - 2), True), 8: Outcome(0, True)}
    drawn = draw_board(position, notes=notes)
    assert "│ W1│" in drawn
    assert "│ L2│" in drawn
    assert "│ = │" in drawn


def test_colours():
    style = Style(color=True)
    drawn = draw_board(Position.parse("XXX/OO./..."), style, notes={8: Outcome(0, True)})
    assert "\033[1;36;1;7m X \033[0m" in drawn
    assert "\033[1;33mO\033[0m" in drawn
    assert "\033[33m = \033[0m" in drawn


def test_last_move_is_underlined_in_colour():
    style = Style(color=True)
    drawn = draw_board(Position.parse("X../.O./..."), style, last=4)
    assert "\033[1;33;4mO\033[0m" in drawn


def test_paint_without_colour_is_plain():
    style = Style()
    assert style.paint("hello", "bold") == "hello"
    assert Style(color=True).paint("hi") == "hi"
    assert Style(color=True).paint("hi", "nothing") == "hi"


def test_wants_color(monkeypatch):
    class Terminal(io.StringIO):
        def isatty(self):
            return True

    monkeypatch.delenv("NO_COLOR", raising=False)
    assert wants_color(Terminal()) is True
    assert wants_color(io.StringIO()) is False
    assert wants_color(io.StringIO(), True) is True
    assert wants_color(Terminal(), False) is False
    monkeypatch.setenv("NO_COLOR", "1")
    assert wants_color(Terminal()) is False


def test_describe_cells():
    assert describe_cells([]) == ""
    assert describe_cells(["b2"]) == "b2"
    assert describe_cells(["a1", "b2"]) == "a1 or b2"
    assert describe_cells(["a1", "b2", "c3"]) == "a1, b2 or c3"


def test_legend_mentions_all_labels():
    text = legend()
    assert "Wn" in text and "Ln" in text and "=" in text
