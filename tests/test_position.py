import pytest

from noughts.position import IllegalMove, Mark, Position, PositionError, looks_like_board, parse_board
from noughts.variant import CellError, Variant


def test_empty_position():
    position = Position.empty()
    assert position.cells == "." * 9
    assert position.turn is Mark.X
    assert position.last_mover is None
    assert position.ply == 0
    assert not position.is_over
    assert position.winner is None
    assert position.result is None
    assert len(position.moves()) == 9
    assert position.status() == "X to move"


def test_o_can_move_first():
    position = Position.empty(first=Mark.O)
    assert position.turn is Mark.O
    after = position.play("b2")
    assert after.cells[4] == "O"
    assert after.turn is Mark.X


def test_mark_helpers():
    assert Mark.X.other is Mark.O
    assert Mark.O.other is Mark.X
    assert str(Mark.X) == "X"
    assert Mark.parse("o") is Mark.O
    assert Mark.parse(" x ") is Mark.X
    assert Mark.parse("0") is Mark.O
    assert Mark.parse(Mark.X) is Mark.X
    with pytest.raises(PositionError, match="not a mark"):
        Mark.parse("z")


def test_play_returns_new_position_and_keeps_old_one():
    start = Position.empty()
    after = start.play(4)
    assert start.cells == "." * 9
    assert after.cells == "....X...."
    assert after.turn is Mark.O
    assert after.last_mover is Mark.X


def test_play_by_name():
    assert Position.empty().play("a1").cells == "......X.."


def test_play_occupied_cell():
    position = Position.empty().play("b2")
    with pytest.raises(IllegalMove, match="b2 is already taken by X"):
        position.play("b2")


def test_play_after_game_over():
    position = Position.parse("XXX/OO./...")
    with pytest.raises(IllegalMove, match="already over"):
        position.play("c2")


@pytest.mark.parametrize("cell", [-1, 9, 3.5, True, None])
def test_play_bad_index(cell):
    with pytest.raises(IllegalMove):
        Position.empty().play(cell)


def test_play_bad_name():
    with pytest.raises(CellError):
        Position.empty().play("z9")


def test_parse_with_separators_and_flat():
    a = Position.parse("X.O/.X./..O")
    b = Position.parse("x.o.x...o")
    c = Position.parse("X-O\n-X-\n--O")
    d = Position.parse("X_O|_X_|__O")
    assert a == b == c == d
    assert a.text == "X.O/.X./..O"


def test_parse_infers_rectangular_board():
    position = Position.parse("..../..../....")
    assert (position.variant.cols, position.variant.rows) == (4, 3)
    assert position.variant.k == 3


def test_parse_flat_non_square_needs_variant():
    with pytest.raises(PositionError, match="square number"):
        Position.parse("X.O.....")
    variant = Variant(4, 3, 3)
    position = Position.parse("X..........O", variant)
    assert position.cells[0] == "X"


@pytest.mark.parametrize(
    "text, message",
    [
        ("XO/X", "same number of cells"),
        ("hello", "not a board"),
        ("", "not a board"),
        ("//", "empty"),
        ("XX/OO", "between 3 and 9"),
    ],
)
def test_parse_errors(text, message):
    with pytest.raises(PositionError, match=message):
        Position.parse(text)


def test_parse_with_wrong_size_variant():
    with pytest.raises(PositionError, match="expected a 4x4 board"):
        Position.parse("X../.../...", Variant(4, 4, 4))
    with pytest.raises(PositionError, match="has 16 cells"):
        Position.parse(".........", Variant(4, 4, 4))


def test_looks_like_board():
    assert looks_like_board("X.O/.X./..O")
    assert looks_like_board("....")
    assert not looks_like_board("b2 a1")
    assert not looks_like_board("")


def test_parse_board_returns_cells_and_variant():
    cells, variant = parse_board("xo./.../...")
    assert cells == "XO......."
    assert variant == Variant()


@pytest.mark.parametrize(
    "text",
    [
        "XX./.../...",
        "O../.../...",
        "XXX/OOO/...",
        "XXX/O../O.O",
    ],
)
def test_impossible_positions_are_rejected(text):
    with pytest.raises(PositionError):
        Position.parse(text)


def test_counts_depend_on_who_moved_first():
    with pytest.raises(PositionError, match="O moves first"):
        Position.parse("X../.../...", first=Mark.O)
    position = Position.parse("O../.../...", first=Mark.O)
    assert position.turn is Mark.X


def test_line_must_belong_to_last_mover():
    with pytest.raises(PositionError, match="X has a line but O made the last move"):
        Position.parse("XXX/OO./O..")
    with pytest.raises(PositionError, match="O has a line"):
        Position.parse("OOO/XX./XX.")


def test_two_lines_that_share_a_cell_are_fine():
    position = Position.parse("XXX/OXO/XOO")
    assert position.winner is Mark.X
    assert len(position.lines) == 2
    assert position.line_cells == (0, 1, 2, 4, 6)
    assert position.status() == "X wins with a3-b3-c3, a1-b2-c3"


def test_two_separate_lines_are_impossible():
    variant = Variant(4, 4, 3)
    with pytest.raises(PositionError, match="no single move"):
        Position.parse("XXX./OO../XXX./OO.O", variant)


def test_winner_and_status():
    position = Position.parse("XXX/OO./...")
    assert position.is_over
    assert position.winner is Mark.X
    assert position.loser is Mark.O
    assert position.line_maker is Mark.X
    assert position.result == "X"
    assert position.line_cells == (0, 1, 2)
    assert position.moves() == ()
    assert position.status() == "X wins with a3-b3-c3"


def test_diagonal_line_is_named_in_reading_order():
    position = Position.parse("..X/OX./XO.")
    assert position.status() == "X wins with a1-b2-c3"


def test_draw():
    position = Position.parse("XOX/XOO/OXX")
    assert position.is_full
    assert position.is_draw
    assert position.is_over
    assert position.winner is None
    assert position.result == "draw"
    assert position.status() == "Draw: the board is full"


def test_win_on_the_last_cell_is_not_a_draw():
    position = Position.parse("XOX/OXO/OXX")
    assert position.is_full
    assert not position.is_draw
    assert position.winner is Mark.X


def test_misere_line_maker_loses():
    variant = Variant(misere=True)
    position = Position.parse("XXX/OO./...", variant)
    assert position.line_maker is Mark.X
    assert position.winner is Mark.O
    assert position.result == "O"
    assert position.status() == "X completed a3-b3-c3, so O wins"


def test_from_moves():
    position = Position.from_moves(["b2", "a1", "c3"])
    assert position.text == "..X/.X./O.."
    assert Position.from_moves([4, 6, 2]) == position


def test_from_moves_errors():
    with pytest.raises(IllegalMove):
        Position.from_moves(["b2", "b2"])


def test_mark_at():
    position = Position.parse("X../.O./...")
    assert position.mark_at(0) is Mark.X
    assert position.mark_at(4) is Mark.O
    assert position.mark_at(8) is None


def test_direct_construction_is_validated():
    with pytest.raises(PositionError, match="exactly 9 cells"):
        Position(Variant(), "X")
    with pytest.raises(PositionError, match="unexpected characters"):
        Position(Variant(), "X.......?")
    with pytest.raises(PositionError, match="Variant"):
        Position("3x3", "." * 9)
    with pytest.raises(PositionError, match="first"):
        Position(Variant(), "." * 9, "X")


def test_positions_are_hashable():
    assert len({Position.empty(), Position.empty(), Position.empty().play(0)}) == 2


def test_every_reachable_position_is_valid(classic_positions):
    assert len(classic_positions) == 5478
    finished = [position for position in classic_positions if position.is_over]
    assert len(finished) == 958
    assert sum(position.winner is Mark.X for position in finished) == 626
    assert sum(position.winner is Mark.O for position in finished) == 316
    assert sum(position.is_draw for position in finished) == 16
