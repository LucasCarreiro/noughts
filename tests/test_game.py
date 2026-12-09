import json
import random

import pytest

from noughts.game import Game, GameRecord, RecordError, load_record, save_record
from noughts.players import PlayerError, make_player
from noughts.position import IllegalMove, Mark, Position
from noughts.variant import Variant


def players(x="human", o="hard", variant=None, seed=1):
    variant = variant or Variant()
    return {
        Mark.X: make_player(x, variant, random.Random(seed)),
        Mark.O: make_player(o, variant, random.Random(seed + 1)),
    }


def test_new_game_state():
    game = Game(players())
    assert game.position == Position.empty()
    assert game.current.kind == "human"
    assert game.has_human
    assert not game.is_over
    assert game.moves == []
    assert game.played


def test_play_and_step():
    game = Game(players())
    game.play("b2")
    assert game.current.kind == "hard"
    cell = game.step()
    assert game.moves == [4, cell]
    assert game.position.ply == 2


def test_step_refuses_human_turn():
    game = Game(players())
    with pytest.raises(PlayerError, match="human"):
        game.step()


def test_step_after_game_over():
    game = Game(players("easy", "easy"), Position.parse("XXX/OO./..."))
    with pytest.raises(IllegalMove):
        game.step()


def test_bots_play_a_whole_game():
    game = Game(players("random", "hard"))
    while not game.is_over:
        game.step()
    assert game.position.result in ("O", "draw")
    assert len(game.history) == len(game.moves) + 1


def test_game_needs_two_distinct_players():
    variant = Variant()
    bot = make_player("easy", variant)
    with pytest.raises(PlayerError, match="one player for X and one for O"):
        Game({Mark.X: bot})
    with pytest.raises(PlayerError, match="separate"):
        Game({Mark.X: bot, Mark.O: bot})


def test_players_must_share_the_board():
    with pytest.raises(PlayerError, match="same board"):
        Game({Mark.X: make_player("easy", Variant()), Mark.O: make_player("easy", Variant(4, 4, 4))})
    with pytest.raises(PlayerError, match="different board"):
        Game(players(), Position.empty(Variant(4, 4, 4)))


def test_undo_takes_back_human_move_and_computer_reply():
    game = Game(players())
    game.play("b2")
    reply = game.step()
    game.play("a1" if reply != Variant().parse_cell("a1") else "c1")
    second = game.step()
    undone = game.undo()
    assert len(undone) == 2
    assert undone[0] == second
    assert game.position.ply == 2
    assert game.current.is_human


def test_undo_after_human_wins():
    game = Game(players("human", "random"), Position.parse("XX./OO./..."))
    game.play("c3")
    assert game.is_over
    assert game.undo() == [Variant().parse_cell("c3")]
    assert game.position == Position.parse("XX./OO./...")


def test_undo_cannot_remove_the_computer_opening():
    game = Game(players("hard", "human"))
    opening = game.step()
    assert game.undo() == []
    assert game.moves == [opening]
    game.play(next(cell for cell in range(9) if cell != opening))
    assert len(game.undo()) == 1
    assert game.moves == [opening]


def test_undo_between_two_humans_goes_one_move_back():
    game = Game(players("human", "human"))
    game.play("a1")
    game.play("b2")
    assert game.undo() == [4]
    assert game.position.turn is Mark.O


def test_undo_between_bots_goes_one_move_back():
    game = Game(players("random", "random"))
    game.step()
    game.step()
    assert len(game.undo()) == 1


def test_undo_on_empty_game():
    assert Game(players()).undo() == []


def test_record_round_trip(tmp_path):
    game = Game(players("human", "hard"))
    game.play("b2")
    game.step()
    record = game.record()
    path = save_record(record, tmp_path / "game.json")
    loaded = load_record(path)
    assert loaded.moves == record.moves
    assert loaded.players == {Mark.X: "human", Mark.O: "hard"}
    assert loaded.variant == Variant()
    assert loaded.played == game.played
    assert loaded.result is None
    data = json.loads(path.read_text())
    assert data["format"] == "noughts-game"
    assert list(data["players"]) == ["X", "O"]
    assert "start" not in data
    assert not list(tmp_path.glob(".noughts-*"))


def test_record_keeps_custom_start_and_result():
    variant = Variant(4, 4, 4, True)
    start = Position.parse("X.../..../..../...O", variant, Mark.X)
    record = GameRecord(start, {Mark.X: "easy", Mark.O: "random"}, [variant.parse_cell("b2")])
    data = record.to_dict()
    assert data["start"] == "X.../..../..../...O"
    assert data["variant"]["misere"] is True
    again = GameRecord.from_dict(data)
    assert again.start == start
    assert again.final.cells.count("X") == 2


def test_record_result_of_finished_game():
    record = GameRecord(Position.empty(), {Mark.X: "human", Mark.O: "human"}, [4, 0, 2, 6, 3, 5, 1, 7, 8])
    assert record.result == "draw"
    assert record.final.is_draw


@pytest.mark.parametrize(
    "data, message",
    [
        ({"format": "chess"}, "not a saved noughts game"),
        ([], "not a saved noughts game"),
        ({"format": "noughts-game", "version": 9}, "version 9"),
        ({"format": "noughts-game", "version": 1, "variant": {"width": 3}}, "missing"),
        (
            {"format": "noughts-game", "version": 1, "variant": {"width": 3, "height": 3, "k": 3}, "moves": ["b2", "b2"]},
            "move 2 \\(b2\\) cannot be played",
        ),
        (
            {"format": "noughts-game", "version": 1, "variant": {"width": 3, "height": 3, "k": 3}, "moves": [4]},
            "list of cell names",
        ),
        (
            {"format": "noughts-game", "version": 1, "variant": {"width": 3, "height": 3, "k": 3}, "players": "x"},
            "players",
        ),
        (
            {"format": "noughts-game", "version": 1, "variant": {"width": 3, "height": 3, "k": 3},
             "players": {"X": "wizard"}},
            "not a player",
        ),
        (
            {"format": "noughts-game", "version": 1, "variant": {"width": 3, "height": 3, "k": 3}, "start": 5},
            "start must be",
        ),
        (
            {"format": "noughts-game", "version": 1, "variant": {"width": 3, "height": 3, "k": 3}, "start": "XX./.../..."},
            "X moves first",
        ),
    ],
)
def test_bad_records(data, message):
    with pytest.raises(RecordError, match=message):
        GameRecord.from_dict(data)


def test_load_record_errors(tmp_path):
    with pytest.raises(RecordError, match="does not exist"):
        load_record(tmp_path / "missing.json")
    with pytest.raises(RecordError, match="folder"):
        load_record(tmp_path)
    broken = tmp_path / "broken.json"
    broken.write_text("{nope")
    with pytest.raises(RecordError, match="not valid JSON"):
        load_record(broken)
    binary = tmp_path / "binary.json"
    binary.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(RecordError, match="not a text file"):
        load_record(binary)


def test_save_record_needs_existing_folder(tmp_path):
    record = Game(players()).record()
    with pytest.raises(RecordError, match="does not exist"):
        save_record(record, tmp_path / "nowhere" / "game.json")


def test_save_replaces_existing_file(tmp_path):
    path = tmp_path / "game.json"
    path.write_text("old")
    save_record(Game(players()).record(), path)
    assert json.loads(path.read_text())["moves"] == []
