import io
import json
import subprocess
import sys

import pytest

from noughts import __version__
from noughts.cli import classify, explain, main, match_table, read_position
from noughts.match import play_match
from noughts.position import Mark
from noughts.search import WIN, Outcome
from noughts.variant import Variant


def run(*argv, stdin=""):
    out = io.StringIO()
    err = io.StringIO()
    code = main(list(argv), out=out, err=err, stdin=io.StringIO(stdin))
    return code, out.getvalue(), err.getvalue()


def test_version(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == f"noughts {__version__}"


def test_help_lists_commands(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    text = capsys.readouterr().out
    for command in ("play", "hint", "show", "solve", "count", "match", "replay", "players"):
        assert command in text


def test_players_command():
    code, out, _ = run("players")
    assert code == 0
    assert out.splitlines()[0].startswith("human")
    assert "hard" in out
    assert "minimax" in out


def test_show_command():
    code, out, _ = run("show", "X.O/.X./..O")
    assert code == 0
    assert "3 │ X │   │ O │" in out
    assert out.strip().endswith("X to move.")


def test_show_finished_game_and_json():
    code, out, _ = run("show", "XXX/OO./...", "--json")
    data = json.loads(out)
    assert code == 0
    assert data["result"] == "X"
    assert data["line"] == ["a3", "b3", "c3"]
    assert data["turn"] is None
    assert data["over"] is True


def test_show_from_moves_with_o_first():
    code, out, _ = run("show", "b2 a1", "--first", "o", "--json")
    data = json.loads(out)
    assert data["position"] == ".../.O./X.."
    assert data["turn"] == "O"


def test_show_ascii():
    code, out, _ = run("show", "empty", "--ascii", "--size", "4x3")
    assert "+---+---+---+---+" in out
    assert "4x3 board, three in a row" in out


def test_show_invalid_position():
    code, out, err = run("show", "XX./.../...")
    assert code == 1
    assert out == ""
    assert err.startswith("noughts: X moves first")


def test_show_size_mismatch():
    code, _, err = run("show", "X../.../...", "--size", "4x4")
    assert code == 1
    assert "expected a 4x4 board" in err


def test_hint_command():
    code, out, _ = run("hint", "X../.O./..X")
    assert code == 0
    assert "Best for O: a2, b1, b3 or c2 (draw)" in out
    assert "│ L4│" in out


def test_hint_json():
    code, out, _ = run("hint", "XX./OO./...", "--json")
    data = json.loads(out)
    assert data["turn"] == "X"
    assert data["best"] == ["c3"]
    assert data["moves"]["c3"]["label"] == "W1"
    assert data["verdict"] == "X wins in 1 move"
    assert data["exact"] is True


def test_hint_on_finished_game():
    code, out, _ = run("hint", "XXX/OO./...")
    assert code == 0
    assert "X wins with a3-b3-c3. There is nothing left to play." in out
    code, out, _ = run("hint", "XXX/OO./...", "--json")
    assert json.loads(out)["moves"] == {}


def test_hint_with_colour():
    code, out, _ = run("analyze", "b2", "--color")
    assert "\033[" in out


def test_solve_classic_and_misere():
    code, out, _ = run("solve")
    assert code == 0
    assert "With perfect play the game is a draw." in out
    code, out, _ = run("solve", "--misere")
    assert "Moves that keep the draw: b2" in out


def test_solve_win_and_loss():
    code, out, _ = run("solve", "--size", "4x4", "-k", "3")
    assert "With perfect play X wins in 5 moves." in out
    assert "Winning moves: b2, b3, c2 or c3" in out
    code, out, _ = run("solve", "X../.O./..X", "--json")
    data = json.loads(out)
    assert data["verdict"] == "draw"
    code, out, _ = run("solve", "X../.O./X..", "--json")
    data = json.loads(out)
    assert data["outcome"]["result"] == "draw"


def test_solve_lost_position():
    code, out, _ = run("solve", "XO./.X./...")
    assert "from XO./.X./... with O to move" in out
    assert "With perfect play X wins in 4 moves." in out
    assert "Moves that hold out longest: c1" in out


def test_solve_unclear_big_board():
    code, out, _ = run("solve", "--size", "9x9", "--think", "0.1")
    assert code == 0
    assert "9x9 board, four in a row" in out
    assert "No forced result found within 0.1 s" in out
    promising = next(line for line in out.splitlines() if line.startswith("Most promising moves: "))
    assert "e5" in promising


def test_solve_finished_position():
    code, _, err = run("solve", "XXX/OO./...")
    assert code == 1
    assert "already finished" in err


def test_count_command():
    code, out, _ = run("count")
    assert code == 0
    assert "Reachable positions         5,478  (765 up to rotation and reflection)" in out
    assert "after 1 move                  9" in out
    assert "Possible games            255,168  X wins 131,184, O wins 77,904, draws 46,080" in out
    assert "Game length          5 to 9 moves" in out


def test_count_json_and_too_big():
    code, out, _ = run("count", "--json", "--misere")
    assert json.loads(out)["games"]["O"] == 131184
    code, _, err = run("count", "--size", "5x5")
    assert code == 1
    assert "limited to 12 cells" in err


def test_match_command():
    code, out, _ = run("match", "random", "hard", "--games", "20", "--seed", "3")
    assert code == 0
    assert "20 games, sides swap every game, X moves first" in out
    assert "player" in out and "points" in out
    lines = out.splitlines()
    hard_row = next(line for line in lines if line.startswith("hard"))
    assert hard_row.split()[3] == "0"


def test_match_json_and_errors():
    code, out, _ = run("match", "easy", "easy", "-n", "6", "--seed", "1", "--no-swap", "--json")
    data = json.loads(out)
    assert data["games"] == 6
    assert data["swap_sides"] is False
    assert [side["name"] for side in data["players"]] == ["easy 1", "easy 2"]
    code, _, err = run("match", "human", "hard")
    assert code == 1
    assert "computer players" in err


def test_match_table_alignment():
    result = play_match(Variant(), "hard", "hard", games=2, seed=1)
    table = match_table(result).splitlines()
    assert table[0].split() == ["player", "wins", "draws", "losses", "points", "score"]
    assert len({len(line) for line in table}) == 1


def test_play_through_piped_input():
    code, out, _ = run("play", "--seed", "1", stdin="b2\nquit\n")
    assert code == 0
    assert "X to move: b2" in out
    assert "O plays" in out
    assert "Game stopped." in out


def test_play_is_the_default_command():
    code, out, _ = run("--seed", "1", stdin="quit\n")
    assert code == 0
    assert "noughts: 3x3 board" in out


def test_play_save_and_resume(tmp_path):
    path = tmp_path / "game.json"
    run("play", "--seed", "4", "--save", str(path), stdin="b2\nquit\n")
    saved = json.loads(path.read_text())
    assert len(saved["moves"]) == 2
    code, out, _ = run("play", "--resume", str(path), "--seed", "4", stdin="quit\n")
    assert code == 0
    assert "Saved the game to" in out
    again = json.loads(path.read_text())
    assert again["moves"] == saved["moves"]
    assert again["played"] == saved["played"]


def test_resume_can_swap_a_player(tmp_path):
    path = tmp_path / "game.json"
    run("play", "-o", "easy", "--seed", "2", "--save", str(path), stdin="b2\nquit\n")
    run("play", "--resume", str(path), "-o", "human", stdin="a1\nquit\n")
    data = json.loads(path.read_text())
    assert data["players"] == {"X": "human", "O": "human"}
    assert data["moves"][-1] == "a1"


def test_resume_errors(tmp_path):
    code, _, err = run("play", "--resume", str(tmp_path / "nope.json"))
    assert code == 1
    assert "cannot resume" in err
    finished = tmp_path / "done.json"
    run("play", "--start", "XX./OO./...", "--save", str(finished), stdin="c3\nn\n")
    code, _, err = run("play", "--resume", str(finished))
    assert code == 1
    assert "already over" in err
    code, _, err = run("play", "--resume", str(finished), "--start", "empty")
    assert "either --start or --resume" in err


def test_play_from_a_start_position():
    code, out, _ = run("play", "--start", "XX./OO./...", stdin="c3\nno\n")
    assert "X wins with a3-b3-c3" in out
    code, _, err = run("play", "--start", "XXX/OO./...")
    assert code == 1
    assert "already finished" in err


def test_play_two_bots_on_a_bigger_board():
    code, out, _ = run("play", "-x", "easy", "-o", "medium", "--size", "4x4", "--seed", "5", "--think", "0.2")
    assert code == 0
    assert out.count("plays") >= 7
    assert "    a   b   c   d" in out


def test_play_misere_announces_rule():
    code, out, _ = run("play", "--misere", stdin="quit\n")
    assert "three in a row loses (misère)" in out


def test_bad_player_name_is_an_argument_error(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["play", "-x", "wizard"])
    assert stop.value.code == 2
    assert "not a player" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv, message",
    [
        (["play", "--think", "0"], "more than 0"),
        (["play", "--delay", "11"], "between 0 and 10"),
        (["play", "--size", "big"], "not a board size"),
        (["play", "-k", "2"], "at least 3"),
        (["play", "--first", "z"], "not a mark"),
        (["match", "easy", "hard", "--games", "0"], "at least 1"),
        (["solve", "--think", "soon"], "not a number"),
    ],
)
def test_argument_errors(capsys, argv, message):
    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 2
    assert message in capsys.readouterr().err


def test_variant_errors_are_reported():
    code, _, err = run("solve", "--size", "12x3")
    assert code == 1
    assert "between 3 and 9" in err
    code, _, err = run("solve", "--size", "3x3", "-k", "5")
    assert code == 1
    assert "line length" in err


def test_read_position_variants():
    class Args:
        size = None
        k = None
        misere = False
        first = Mark.X

    assert read_position("empty", Args()).ply == 0
    assert read_position("b2, a1", Args()).ply == 2
    assert read_position("..../..../....", Args()).variant == Variant(4, 3, 3)
    Args.misere = True
    assert read_position("-", Args()).variant.misere is True


def test_replay_command(tmp_path):
    path = tmp_path / "game.json"
    run("play", "--seed", "1", "--save", str(path), stdin="b2\na1\nquit\n")
    code, out, _ = run("replay", str(path))
    assert code == 0
    assert "1. X b2" in out
    assert "Unfinished: X to move" in out


def test_replay_with_analysis(tmp_path):
    path = tmp_path / "game.json"
    run("play", "-o", "human", "--save", str(path), stdin="b2\na2\nc3\nc1\na3\nb3\na1\n")
    code, out, _ = run("replay", str(path), "--analyze")
    assert code == 0
    lines = out.splitlines()
    assert "1. X b2   best, draw" in lines
    assert "2. O a2   mistake: loses in 6 moves; a1, a3, c1 or c3 would have kept the draw" in lines
    assert "4. O c1   slip: loses in 2 moves; a1 would have held out for 4 moves" in lines
    assert "5. X a3   slip: still wins, but in 3 moves instead of 1 with a1" in lines
    assert "7. X a1   best, win in 1 move" in lines
    assert "X wins with a1-b2-c3" in lines
    assert lines[-2:] == ["X: 3 best, 1 slip", "O: 1 best, 1 slip, 1 mistake"]
    code, out, _ = run("replay", str(path), "--analyze", "--json")
    data = json.loads(out)
    assert [entry["tag"] for entry in data["timeline"]] == ["best", "mistake", "best", "slip", "slip", "best", "best"]
    assert data["result"] == "X"


def test_replay_boards(tmp_path):
    path = tmp_path / "game.json"
    run("play", "--seed", "1", "--save", str(path), stdin="b2\nquit\n")
    code, out, _ = run("replay", str(path), "--boards")
    assert out.count("    a   b   c") == 2


def test_replay_errors(tmp_path):
    code, _, err = run("replay", str(tmp_path / "missing.json"))
    assert code == 1
    assert "cannot read" in err


def test_classify_and_explain():
    win1 = Outcome(WIN - 1, True)
    win3 = Outcome(WIN - 3, True)
    draw = Outcome(0, True)
    loss2 = Outcome(-(WIN - 2), True)
    loss4 = Outcome(-(WIN - 4), True)
    assert classify(win1, win1) == "best"
    assert classify(win1, win3) == "slip"
    assert classify(win1, draw) == "mistake"
    assert classify(win1, loss2) == "blunder"
    assert classify(draw, loss2) == "mistake"
    assert classify(loss4, loss2) == "slip"
    assert classify(draw, Outcome(0, False)) == "unclear"
    assert explain("slip", win1, win3, ["c3"]) == "slip: still wins, but in 3 moves instead of 1 with c3"
    assert explain("slip", loss4, loss2, ["a1"]) == "slip: loses in 2 moves; a1 would have held out for 4 moves"
    assert explain("blunder", win1, loss2, ["c3"]) == "blunder: loses in 2 moves; c3 would have won in 1 move"
    assert explain("mistake", win1, draw, ["c3", "a1"]) == "mistake: only draws; c3 or a1 would have won in 1 move"


def test_module_entry_point():
    result = subprocess.run(
        [sys.executable, "-m", "noughts", "show", "b2", "--no-color"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0
    assert "O to move." in result.stdout


def test_module_entry_point_piped_play():
    result = subprocess.run(
        [sys.executable, "-m", "noughts", "--seed", "3", "--no-color"],
        input="5\nhint\nquit\n",
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0
    assert "X to move: 5" in result.stdout
    assert "Best for X" in result.stdout
