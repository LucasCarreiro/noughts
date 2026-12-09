import pytest

from noughts.variant import CellError, Variant, VariantError, default_k, parse_size


def test_default_variant_is_classic():
    variant = Variant()
    assert (variant.cols, variant.rows, variant.k, variant.misere) == (3, 3, 3, False)
    assert variant.size == 9
    assert variant.label == "3x3"
    assert variant.describe() == "3x3 board, three in a row"


def test_classic_board_has_eight_lines():
    lines = Variant().lines
    assert len(lines) == 8
    assert (0, 1, 2) in lines
    assert (0, 4, 8) in lines
    assert (2, 4, 6) in lines
    assert (0, 3, 6) in lines


@pytest.mark.parametrize(
    "cols, rows, k, expected",
    [
        (4, 4, 4, 10),
        (4, 4, 3, 24),
        (4, 3, 3, 14),
        (5, 5, 4, 2 * 5 * 2 + 2 * 4),
        (7, 6, 4, 69),
        (5, 3, 5, 3),
    ],
)
def test_line_counts(cols, rows, k, expected):
    assert len(Variant(cols, rows, k).lines) == expected


def test_lines_have_k_cells_inside_the_board():
    variant = Variant(6, 4, 4)
    for line in variant.lines:
        assert len(line) == 4
        assert all(0 <= cell < variant.size for cell in line)
        assert len(set(line)) == 4


def test_lines_through_each_cell():
    variant = Variant()
    counts = [len(variant.lines_through[cell]) for cell in range(9)]
    assert counts == [3, 2, 3, 2, 4, 2, 3, 2, 3]
    for cell in range(9):
        for line in variant.lines_through[cell]:
            assert cell in line


def test_move_order_starts_in_the_middle_then_corners():
    order = Variant().move_order
    assert order[0] == 4
    assert set(order[1:5]) == {0, 2, 6, 8}
    assert sorted(order) == list(range(9))


def test_symmetries_of_square_and_rectangle():
    assert len(Variant().symmetries) == 8
    assert len(Variant(4, 3, 3).symmetries) == 4
    for variant in (Variant(), Variant(5, 5, 4), Variant(4, 3, 3), Variant(3, 5, 3)):
        lines = {frozenset(line) for line in variant.lines}
        for mapping in variant.symmetries:
            assert sorted(mapping) == list(range(variant.size))
            mapped = {frozenset(mapping.index(cell) for cell in line) for line in variant.lines}
            assert mapped == lines


@pytest.mark.parametrize(
    "text, expected",
    [("a1", 6), ("A1", 6), ("1a", 6), ("b2", 4), ("c3", 2), ("a3", 0), ("c1", 8), (" b 2 ", 4), ("2B", 4)],
)
def test_parse_cell(text, expected):
    assert Variant().parse_cell(text) == expected


@pytest.mark.parametrize("digit, name", [("1", "a1"), ("3", "c1"), ("5", "b2"), ("7", "a3"), ("9", "c3"), ("8", "b3")])
def test_number_pad_digits_on_classic_board(digit, name):
    variant = Variant()
    assert variant.name(variant.parse_cell(digit)) == name


def test_number_pad_digits_only_on_three_by_three():
    with pytest.raises(CellError, match="not a cell"):
        Variant(4, 4, 4).parse_cell("5")


@pytest.mark.parametrize("text", ["d1", "a4", "a0", "z9", "c10"])
def test_parse_cell_off_the_board(text):
    with pytest.raises(CellError, match="off the board"):
        Variant().parse_cell(text)


@pytest.mark.parametrize("text", ["", "hello", "b", "22", "b2c", "-1"])
def test_parse_cell_rejects_nonsense(text):
    with pytest.raises(CellError, match="not a cell"):
        Variant().parse_cell(text)


def test_names_round_trip_on_every_board():
    for variant in (Variant(), Variant(9, 9, 5), Variant(4, 7, 4), Variant(9, 3, 3)):
        for cell in range(variant.size):
            assert variant.parse_cell(variant.name(cell)) == cell


def test_name_rejects_bad_index():
    with pytest.raises(CellError):
        Variant().name(9)


def test_reading_order_goes_column_by_column_from_the_bottom():
    variant = Variant()
    assert variant.names(variant.in_reading_order(range(9))) == [
        "a1",
        "a2",
        "a3",
        "b1",
        "b2",
        "b3",
        "c1",
        "c2",
        "c3",
    ]


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"cols": 2}, "width"),
        ({"rows": 10}, "height"),
        ({"k": 2}, "line length"),
        ({"cols": 3, "rows": 3, "k": 4}, "between 3 and 3"),
        ({"cols": "3"}, "whole number"),
        ({"k": True}, "whole number"),
        ({"misere": "yes"}, "misere"),
    ],
)
def test_invalid_variants(kwargs, message):
    with pytest.raises(VariantError, match=message):
        Variant(**kwargs)


def test_long_side_allows_longer_lines():
    variant = Variant(5, 3, 5)
    assert all(len(line) == 5 for line in variant.lines)


@pytest.mark.parametrize(
    "text, expected", [("3x3", (3, 3)), ("5x4", (5, 4)), ("4", (4, 4)), (" 7 X 6 ", (7, 6)), ("9×9", (9, 9))]
)
def test_parse_size(text, expected):
    assert parse_size(text) == expected


@pytest.mark.parametrize("text", ["", "x3", "3x", "big", "3x3x3"])
def test_parse_size_rejects(text):
    with pytest.raises(VariantError):
        parse_size(text)


def test_make_uses_default_line_length():
    assert Variant.make("3x3").k == 3
    assert Variant.make("4x4").k == 4
    assert Variant.make("7x6").k == 4
    assert Variant.make("5x3").k == 3
    assert Variant.make("5x5", k=3).k == 3
    assert default_k(9, 9) == 4


def test_make_rejects_out_of_range_sizes():
    with pytest.raises(VariantError):
        Variant.make("10x3")


def test_labels_and_descriptions():
    assert Variant(5, 5, 3).label == "5x5 k=3"
    assert Variant(misere=True).label == "3x3 misère"
    assert Variant(4, 4, 4, True).describe() == "4x4 board, four in a row loses (misère)"


def test_dict_round_trip():
    variant = Variant(6, 5, 4, True)
    assert Variant.from_dict(variant.to_dict()) == variant


def test_from_dict_errors():
    with pytest.raises(VariantError, match="missing"):
        Variant.from_dict({"width": 3})
    with pytest.raises(VariantError, match="object"):
        Variant.from_dict([3, 3])


def test_variants_are_hashable_and_comparable():
    assert Variant() == Variant(3, 3, 3, False)
    assert len({Variant(), Variant(), Variant(misere=True)}) == 2
