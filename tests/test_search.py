import random

import pytest

from conftest import reachable, reference_values
from noughts.position import Mark, Position
from noughts.search import MATE, WIN, Evaluation, GameOver, Outcome, Searcher
from noughts.variant import Variant


def exact_scores(evaluation: Evaluation) -> dict[int, int]:
    return {cell: outcome.score for cell, outcome in evaluation.scores.items()}


def test_classic_board_is_a_draw():
    evaluation = Searcher(Variant()).evaluate(Position.empty())
    assert evaluation.outcome.kind == "draw"
    assert evaluation.exact
    assert evaluation.complete
    assert evaluation.best == tuple(Variant().in_reading_order(range(9)))


def test_classic_misere_is_a_draw_only_through_the_centre():
    evaluation = Searcher(Variant(misere=True)).analyze(Position.empty(Variant(misere=True)))
    assert evaluation.outcome.kind == "draw"
    assert evaluation.best == (4,)
    assert all(outcome.kind == "loss" for cell, outcome in evaluation.scores.items() if cell != 4)


def test_four_by_four_three_in_a_row_is_a_quick_first_player_win():
    variant = Variant(4, 4, 3)
    evaluation = Searcher(variant).evaluate(Position.empty(variant))
    assert evaluation.outcome.kind == "win"
    assert evaluation.outcome.plies == 5
    assert set(variant.names(evaluation.best)) == {"b2", "b3", "c2", "c3"}


def test_four_by_three_misere_is_lost_for_the_first_player():
    variant = Variant(4, 3, 3, True)
    evaluation = Searcher(variant).evaluate(Position.empty(variant))
    assert evaluation.outcome.kind == "loss"
    assert evaluation.outcome.plies == 11


@pytest.mark.parametrize("misere", [False, True])
def test_analysis_matches_plain_minimax_on_every_classic_position(misere):
    variant = Variant(misere=misere)
    reference = reference_values(variant)
    searcher = Searcher(variant)
    for position in reachable(variant):
        if position.is_over:
            continue
        evaluation = searcher.analyze(position)
        assert exact_scores(evaluation) == reference(position), position.text
        assert all(outcome.exact for outcome in evaluation.scores.values())


@pytest.mark.parametrize("misere", [False, True])
def test_evaluation_matches_plain_minimax_on_every_classic_position(misere):
    variant = Variant(misere=misere)
    reference = reference_values(variant)
    searcher = Searcher(variant)
    for position in reachable(variant, Mark.O):
        if position.is_over:
            continue
        expected = reference(position)
        top = max(expected.values())
        evaluation = searcher.evaluate(position)
        assert evaluation.outcome.score == top, position.text
        assert set(evaluation.best) == {cell for cell, value in expected.items() if value == top}
        assert evaluation.exact


@pytest.mark.parametrize("variant", [Variant(4, 3, 3), Variant(3, 4, 3, True), Variant(4, 3, 4)])
def test_search_matches_plain_minimax_on_sampled_rectangular_positions(variant):
    reference = reference_values(variant)
    shared = Searcher(variant)
    plain = Searcher(variant, symmetry=False)
    sampler = random.Random(7)
    checked = 0
    while checked < 150:
        position = Position.empty(variant)
        for _ in range(sampler.randint(2, 4)):
            position = position.play(sampler.choice(position.moves()))
        while not position.is_over and checked < 150:
            expected = reference(position)
            assert exact_scores(shared.analyze(position)) == expected, position.text
            assert plain.evaluate(position).outcome.score == max(expected.values()), position.text
            checked += 1
            position = position.play(sampler.choice(position.moves()))


def test_reused_searcher_gives_the_same_answers_as_fresh_ones(classic_positions):
    variant = Variant()
    shared = Searcher(variant)
    sampler = random.Random(11)
    live = [position for position in classic_positions if not position.is_over]
    for position in sampler.sample(live, 300):
        fresh = Searcher(variant).analyze(position)
        assert exact_scores(shared.analyze(position)) == exact_scores(fresh)


def test_immediate_win_is_preferred_over_slower_wins():
    position = Position.parse("XX./OO./...")
    evaluation = Searcher(Variant()).evaluate(position)
    assert evaluation.best == (Variant().parse_cell("c3"),)
    assert evaluation.outcome.label == "W1"


def test_forced_block():
    position = Position.parse("XX./O../...")
    evaluation = Searcher(Variant()).analyze(position)
    assert evaluation.best == (Variant().parse_cell("c3"),)
    assert evaluation.scores[Variant().parse_cell("c3")].kind in ("draw", "loss", "win")
    for cell, outcome in evaluation.scores.items():
        if cell != Variant().parse_cell("c3"):
            assert outcome.kind == "loss"
            assert outcome.plies == 2


def test_fork_is_found():
    position = Position.parse("X../.O./..X")
    evaluation = Searcher(Variant()).analyze(position)
    corners = {Variant().parse_cell(name) for name in ("a1", "c3")}
    for cell in corners:
        assert evaluation.scores[cell].kind == "loss"


def test_finished_position_cannot_be_searched():
    with pytest.raises(GameOver):
        Searcher(Variant()).evaluate(Position.parse("XXX/OO./..."))


def test_searcher_refuses_other_boards():
    with pytest.raises(ValueError, match="this searcher plays"):
        Searcher(Variant()).evaluate(Position.empty(Variant(4, 4, 4)))


@pytest.mark.parametrize("kwargs", [{"depth": 0}, {"think": 0}, {"think": -1}, {"max_nodes": 0}])
def test_searcher_rejects_bad_limits(kwargs):
    with pytest.raises(ValueError):
        Searcher(Variant(), **kwargs)


def test_depth_limited_search_without_heuristic_sees_only_short_threats():
    searcher = Searcher(Variant(), depth=2, heuristic=False)
    evaluation = searcher.evaluate(Position.empty())
    assert not evaluation.exact
    assert evaluation.outcome.kind == "unclear"
    assert evaluation.outcome.label == "~"
    assert len(evaluation.best) == 9


def test_depth_limited_search_still_finds_short_wins():
    searcher = Searcher(Variant(), depth=1, heuristic=False)
    evaluation = searcher.evaluate(Position.parse("XX./OO./..."))
    assert evaluation.outcome.label == "W1"
    assert evaluation.exact


def test_node_budget_stops_iterative_deepening():
    variant = Variant(5, 5, 4)
    evaluation = Searcher(variant, max_nodes=500).evaluate(Position.empty(variant))
    assert not evaluation.exact
    assert evaluation.depth >= 1
    assert evaluation.best


def test_time_budget_on_a_big_board():
    variant = Variant(9, 9, 5)
    evaluation = Searcher(variant, think=0.2).evaluate(Position.empty(variant))
    assert evaluation.seconds < 3
    assert variant.parse_cell("e5") in evaluation.best


def test_heuristic_favours_own_open_lines():
    variant = Variant(5, 5, 4)
    searcher = Searcher(variant)
    position = Position.parse("...../..X../...../...../O....")
    cells = list(position.cells)
    assert searcher.estimate(cells, "X") > 0
    assert searcher.estimate(cells, "O") < 0
    misere = Searcher(Variant(5, 5, 4, True))
    assert misere.estimate(cells, "X") < 0
    assert Searcher(variant, heuristic=False).estimate(cells, "X") == 0


def test_search_blocks_a_closed_three_on_a_big_board():
    variant = Variant(6, 6, 4)
    position = Position.parse("....../....../OXXX../....../...O../......", variant)
    evaluation = Searcher(variant, depth=3).analyze(position)
    assert variant.names(evaluation.best) == ["e4"]
    others = [outcome for cell, outcome in evaluation.scores.items() if variant.name(cell) != "e4"]
    assert all(outcome.label == "L2" for outcome in others)


def test_open_three_cannot_be_stopped():
    variant = Variant(6, 6, 4)
    position = Position.parse("....../....../.XXX../....../...O../...O..", variant)
    evaluation = Searcher(variant, depth=3).analyze(position)
    assert evaluation.outcome.kind == "loss"
    assert all(outcome.label == "L2" for outcome in evaluation.scores.values())


def test_winning_side_on_a_big_board_finds_the_mate():
    variant = Variant(6, 6, 4)
    position = Position.parse("....../....../.XXX../....../...O../..OO..", variant)
    evaluation = Searcher(variant, think=2).evaluate(position)
    assert evaluation.outcome.kind == "win"
    assert evaluation.outcome.plies == 1
    assert set(variant.names(evaluation.best)) == {"a4", "e4"}


def test_table_is_reused_and_can_be_cleared():
    searcher = Searcher(Variant())
    searcher.evaluate(Position.empty())
    assert searcher.table
    first_nodes = searcher.nodes
    searcher.evaluate(Position.empty())
    assert searcher.nodes < first_nodes
    searcher.clear()
    assert not searcher.table


def test_symmetry_shrinks_the_table():
    with_symmetry = Searcher(Variant())
    without = Searcher(Variant(), symmetry=False)
    with_symmetry.analyze(Position.empty())
    without.analyze(Position.empty())
    assert len(with_symmetry.table) < len(without.table)


def test_outcome_labels_and_descriptions():
    win = Outcome(WIN - 3, True)
    loss = Outcome(-(WIN - 2), True)
    draw = Outcome(0, True)
    assert (win.kind, win.plies, win.label, win.describe()) == ("win", 3, "W3", "win in 3 moves")
    assert (loss.kind, loss.plies, loss.label, loss.describe()) == ("loss", 2, "L2", "loss in 2 moves")
    assert Outcome(WIN - 1, True).describe() == "win in 1 move"
    assert (draw.kind, draw.plies, draw.label, draw.describe()) == ("draw", None, "=", "draw")
    assert Outcome(50, False).label == "+"
    assert Outcome(-50, False).label == "-"
    assert Outcome(0, False).label == "~"
    assert Outcome(50, False).describe() == "unclear, looks better"
    assert Outcome(-5, False).describe() == "unclear, looks worse"
    assert Outcome(0, False).describe() == "unclear, looks even"
    assert win.rank > draw.rank > loss.rank
    assert win.to_dict() == {"result": "win", "moves": 3, "label": "W3", "score": WIN - 3}


def test_mate_scores_stay_far_from_heuristic_scores():
    variant = Variant(9, 9, 5)
    searcher = Searcher(variant)
    crowded = list(Position.parse("XXXX...../" * 4 + "........./" + "OOOO...../" * 4, variant).cells)
    assert abs(searcher.estimate(crowded, "X")) < MATE
