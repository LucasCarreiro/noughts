import pytest

from noughts.census import MAX_CELLS, TooBig, count
from noughts.match import play_match, side_names
from noughts.players import PlayerError
from noughts.position import Mark
from noughts.variant import Variant


def test_classic_census_matches_the_known_numbers():
    census = count(Variant())
    assert census.positions == 5478
    assert census.distinct == 765
    assert census.by_ply == [1, 9, 72, 252, 756, 1260, 1520, 1140, 390, 78]
    assert census.finished == {"X": 626, "O": 316, "draw": 16}
    assert census.finished_total == 958
    assert census.games == {"X": 131184, "O": 77904, "draw": 46080}
    assert census.games_total == 255168
    assert (census.shortest, census.longest) == (5, 9)


def test_misere_census_swaps_the_winners():
    census = count(Variant(misere=True))
    assert census.games == {"X": 77904, "O": 131184, "draw": 46080}
    assert census.finished == {"X": 316, "O": 626, "draw": 16}


def test_o_first_mirrors_x_first():
    census = count(Variant(), Mark.O)
    assert census.games == {"X": 77904, "O": 131184, "draw": 46080}
    assert census.positions == 5478


def test_census_by_ply_adds_up(classic_positions):
    census = count(Variant())
    for ply, number in enumerate(census.by_ply):
        assert number == sum(position.ply == ply for position in classic_positions)


def test_rectangular_census():
    census = count(Variant(4, 3, 3))
    assert census.positions == sum(census.by_ply)
    assert census.games_total == 151188768
    assert census.longest == 12


def test_census_refuses_big_boards():
    with pytest.raises(TooBig, match="limited to 12 cells"):
        count(Variant(4, 4, 4))
    assert MAX_CELLS == 12


def test_census_to_dict():
    data = count(Variant()).to_dict()
    assert data["positions"] == 5478
    assert data["games_total"] == 255168
    assert data["finished_positions"]["draw"] == 16
    assert data["variant"] == {"width": 3, "height": 3, "k": 3, "misere": False}


def test_side_names():
    assert side_names("easy", "hard") == ("easy", "hard")
    assert side_names("hard", "hard") == ("hard 1", "hard 2")


def test_hard_never_loses_a_match():
    result = play_match(Variant(), "random", "hard", games=40, seed=5)
    random_side, hard_side = result.sides
    assert hard_side.losses == 0
    assert random_side.wins == 0
    assert hard_side.wins + hard_side.draws == 40
    assert result.games == 40
    assert len(result.lengths) == 40
    assert all(5 <= length <= 9 for length in result.lengths)


def test_hard_mirror_match_is_all_draws():
    result = play_match(Variant(), "hard", "hard", games=10, seed=2)
    assert result.draws == 10
    assert [side.name for side in result.sides] == ["hard 1", "hard 2"]
    assert result.results == ["draw"] * 10


def test_matches_are_repeatable_with_a_seed():
    first = play_match(Variant(), "random", "easy", games=30, seed=9)
    second = play_match(Variant(), "random", "easy", games=30, seed=9)
    assert first.results == second.results
    assert first.lengths == second.lengths


def test_sides_swap_by_default():
    result = play_match(Variant(), "easy", "random", games=60, seed=4)
    easy = result.sides[0]
    assert easy.wins_as["X"] > 0 and easy.wins_as["O"] > 0
    fixed = play_match(Variant(), "easy", "random", games=30, seed=4, swap=False)
    assert fixed.sides[0].wins_as["O"] == 0
    assert fixed.sides[1].wins_as["X"] == 0


def test_points_and_score_rate():
    result = play_match(Variant(), "hard", "hard", games=4, seed=1)
    side = result.sides[0]
    assert side.points == 2
    assert side.score_rate == 0.5


def test_progress_callback():
    seen = []
    play_match(Variant(), "random", "random", games=5, seed=3, progress=lambda number, outcome: seen.append(number))
    assert seen == [1, 2, 3, 4, 5]


def test_match_rejects_humans_and_empty_matches():
    with pytest.raises(PlayerError, match="computer players"):
        play_match(Variant(), "human", "hard", games=2)
    with pytest.raises(ValueError, match="at least one game"):
        play_match(Variant(), "easy", "hard", games=0)


def test_match_on_a_bigger_board_with_o_first():
    result = play_match(Variant(4, 4, 3), "easy", "hard", games=4, seed=1, first=Mark.O, think=0.2)
    assert result.games == 4
    assert result.first is Mark.O
    data = result.to_dict()
    assert data["first"] == "O"
    assert data["players"][0]["player"] == "easy"
    assert data["games"] == 4
