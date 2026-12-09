import random

import pytest

from noughts.players import KINDS, HumanPlayer, PlayerError, RandomPlayer, SearchPlayer, make_player, resolve_kind
from noughts.position import Mark, Position
from noughts.search import Searcher
from noughts.variant import Variant


@pytest.mark.parametrize(
    "text, kind",
    [
        ("human", "human"),
        ("HARD", "hard"),
        (" easy ", "easy"),
        ("minimax", "hard"),
        ("perfect", "hard"),
        ("you", "human"),
        ("random", "random"),
        ("medium", "medium"),
    ],
)
def test_resolve_kind(text, kind):
    assert resolve_kind(text) == kind


def test_resolve_kind_rejects_unknown():
    with pytest.raises(PlayerError, match="not a player; choose one of human, random, easy, medium, hard"):
        resolve_kind("grandmaster")


def test_make_player_types():
    variant = Variant()
    assert isinstance(make_player("human", variant), HumanPlayer)
    assert isinstance(make_player("random", variant), RandomPlayer)
    for kind in ("easy", "medium", "hard"):
        player = make_player(kind, variant)
        assert isinstance(player, SearchPlayer)
        assert player.kind == kind
        assert player.description == KINDS[kind]


def test_human_cannot_choose_by_itself():
    player = make_player("human", Variant())
    assert player.is_human
    with pytest.raises(NotImplementedError):
        player.choose(Position.empty())


def test_random_player_only_picks_free_cells(rng):
    player = make_player("random", Variant(), rng)
    position = Position.parse("XO./.X./...")
    picks = {player.choose(position) for _ in range(200)}
    assert picks == set(position.moves())


def test_random_player_with_no_moves():
    player = RandomPlayer("random", Variant(), random.Random(1))
    with pytest.raises(PlayerError):
        player.choose(Position.parse("XXX/OO./..."))


@pytest.mark.parametrize("kind", ["easy", "medium", "hard"])
def test_bots_take_an_immediate_win(kind, rng):
    player = make_player(kind, Variant(), rng)
    position = Position.parse("XX./OO./...")
    assert Variant().name(player.choose(position)) == "c3"


@pytest.mark.parametrize("kind", ["easy", "medium", "hard"])
def test_bots_block_an_immediate_loss(kind, rng):
    player = make_player(kind, Variant(), rng)
    position = Position.parse("XX./O../...")
    for _ in range(20):
        assert Variant().name(player.choose(position)) == "c3"


def test_easy_player_walks_into_a_fork_sometimes():
    variant = Variant()
    position = Position.parse("X../.O./..X")
    corners = {variant.parse_cell("a1"), variant.parse_cell("c3")}
    player = make_player("easy", variant, random.Random(3))
    picks = {player.choose(position) for _ in range(60)}
    assert picks & corners


def test_hard_player_avoids_the_fork():
    variant = Variant()
    position = Position.parse("X../.O./..X")
    player = make_player("hard", variant, random.Random(3))
    edges = {variant.parse_cell(name) for name in ("a2", "b1", "b3", "c2")}
    for _ in range(30):
        assert player.choose(position) in edges


def test_hard_player_remembers_its_evaluation():
    player = make_player("hard", Variant(), random.Random(1))
    player.choose(Position.empty())
    assert player.last is not None
    assert player.last.outcome.kind == "draw"


def test_seeded_players_repeat_their_choices():
    variant = Variant(5, 5, 4)
    position = Position.parse("...../..X../...../...../.....", variant)
    first = make_player("easy", variant, random.Random("seed"))
    second = make_player("easy", variant, random.Random("seed"))
    assert [first.choose(position) for _ in range(5)] == [second.choose(position) for _ in range(5)]


def test_easy_player_uses_a_shallow_search_without_heuristic():
    player = make_player("easy", Variant())
    assert isinstance(player.searcher, Searcher)
    assert player.searcher.depth == 2
    assert player.searcher.heuristic is False


def test_think_time_is_passed_to_the_search():
    player = make_player("hard", Variant(7, 6, 4), think=0.25)
    assert player.searcher.think == 0.25


def test_hard_against_hard_is_always_a_draw():
    variant = Variant()
    for seed in range(6):
        players = {Mark.X: make_player("hard", variant, random.Random(seed)),
                   Mark.O: make_player("hard", variant, random.Random(seed + 100))}
        position = Position.empty(variant)
        while not position.is_over:
            position = position.play(players[position.turn].choose(position))
        assert position.is_draw


def test_hard_never_loses_to_random():
    variant = Variant()
    for seed in range(25):
        hard = make_player("hard", variant, random.Random(seed))
        chaos = make_player("random", variant, random.Random(seed + 1))
        players = {Mark.X: chaos, Mark.O: hard} if seed % 2 else {Mark.X: hard, Mark.O: chaos}
        position = Position.empty(variant)
        while not position.is_over:
            position = position.play(players[position.turn].choose(position))
        if position.winner is not None:
            assert players[position.winner] is hard
