import io
import json

from noughts.console import Session, Setup, expectation, hint_text
from noughts.position import Mark, Position
from noughts.render import Style
from noughts.search import WIN, Outcome, Searcher
from noughts.variant import Variant


class Script:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        if not self.answers:
            return None
        return self.answers.pop(0)


def run_session(*answers, **setup_options):
    out = io.StringIO()
    script = Script(*answers)
    naps = []
    session = Session(out, script, Style(), sleep=naps.append)
    options = {"variant": Variant(), "kinds": {Mark.X: "human", Mark.O: "hard"}, "seed": 1}
    options.update(setup_options)
    code = session.run(Setup(**options))
    return code, out.getvalue(), script, naps


def test_expectation_phrases():
    assert expectation(Outcome(0, True)) == "expects a draw"
    assert expectation(Outcome(WIN - 3, True)) == "expects to win in 2 more moves"
    assert expectation(Outcome(-(WIN - 2), True)) == "expects to lose in 1 more move"
    assert expectation(Outcome(WIN - 1, True)) == ""
    assert expectation(Outcome(30, False)) == ""


def test_introduction_and_quit():
    code, text, script, _ = run_session("quit")
    assert code == 0
    assert "noughts: 3x3 board, three in a row" in text
    assert "X: you type the moves" in text
    assert "O: computer, hard" in text
    assert "number pad" in text
    assert "Game stopped." in text
    assert script.prompts == ["X to move: "]


def test_end_of_input_stops_the_game():
    code, text, _, _ = run_session()
    assert code == 0
    assert "Game stopped." in text


def test_moves_and_computer_replies():
    code, text, script, _ = run_session("b2", "quit")
    assert code == 0
    assert "O plays" in text
    assert "expects a draw" in text
    assert script.prompts == ["X to move: ", "X to move: "]


def test_bad_input_is_explained_and_asked_again():
    _, text, script, _ = run_session("", "zz", "d9", "b2", "b2", "quit")
    assert "'zz' is not a cell" in text
    assert "'d9' is off the board" in text
    assert "b2 is already taken by X" in text
    assert len(script.prompts) == 6


def test_number_pad_input():
    _, text, _, _ = run_session("5", "quit")
    assert "2 │   │ X │   │" in text


def test_hint_command():
    _, text, _, _ = run_session("hint", "quit")
    assert "Best for X: a1, a2, a3, b1, b2, b3, c1, c2 or c3 (draw)" in text
    assert "n counts the moves left" in text


def test_help_command():
    _, text, _, _ = run_session("help", "quit")
    assert "Cells go from a1 (bottom left) to c3 (top right)" in text
    assert "7 8 9 on top" in text


def test_show_command_redraws():
    _, text, _, _ = run_session("show", "quit")
    assert text.count("    a   b   c") == 2


def test_undo_command():
    _, text, _, _ = run_session("undo", "b2", "undo", "quit")
    assert "Nothing to undo." in text
    assert "Took back X b2, O " in text


def test_win_against_easy_and_decline_rematch():
    start = Position.parse("XX./OO./...")
    code, text, script, _ = run_session("c3", "n", kinds={Mark.X: "human", Mark.O: "easy"}, start=start)
    assert code == 0
    assert "X wins with a3-b3-c3" in text
    assert script.prompts[-1] == "Play again? [y/N] "


def test_rematch_alternates_the_first_player_and_keeps_score():
    start = Position.parse("XX./OO./...")
    _, text, script, _ = run_session(
        "c3", "y", "quit", kinds={Mark.X: "human", Mark.O: "hard"}, start=start
    )
    assert "X wins" in text
    second_game = text.split("X wins with a3-b3-c3")[1]
    assert second_game.lstrip().startswith("O plays")
    assert script.prompts == ["X to move: ", "Play again? [y/N] ", "X to move: "]


def test_score_is_shown_after_two_games():
    start = Position.parse("XX./OO./...")
    answers = ["c3", "yes", "a1", "a3", "b1", "b3", "c1"]
    code, text, script, _ = run_session(*answers, kinds={Mark.X: "human", Mark.O: "human"}, start=start)
    assert code == 0
    assert "O wins with a1-b1-c1" in text
    assert "Score after 2 games: X 1, O 1, draws 0" in text
    assert script.prompts[2] == "O to move: "


def test_two_bots_play_without_prompts():
    code, text, script, naps = run_session(kinds={Mark.X: "hard", Mark.O: "hard"}, delay=0.5)
    assert code == 0
    assert script.prompts == []
    assert "Draw: the board is full" in text
    assert text.count("plays") == 9
    assert naps == [0.5] * 9


def test_delay_before_computer_moves_with_a_human():
    _, _, _, naps = run_session("b2", "quit", delay=0.25)
    assert naps == [0.25]


def test_save_writes_unfinished_game(tmp_path):
    path = tmp_path / "game.json"
    _, text, _, _ = run_session("b2", "quit", save=path)
    data = json.loads(path.read_text())
    assert data["moves"][0] == "b2"
    assert len(data["moves"]) == 2
    assert data["result"] is None
    assert f"Saved the game to {path}" in text


def test_save_reports_problems(tmp_path):
    path = tmp_path / "missing" / "game.json"
    _, text, _, _ = run_session("quit", save=path)
    assert "Could not save the game" in text


def test_resume_replays_saved_moves():
    variant = Variant()
    moves = [variant.parse_cell(name) for name in ("b2", "a3", "c1")]
    _, text, _, _ = run_session("quit", kinds={Mark.X: "hard", Mark.O: "human"}, moves=moves)
    assert "3 │ O │   │   │" in text
    assert "1 │   │   │ X │" in text


def test_misere_help_mentions_the_rule():
    _, text, _, _ = run_session("help", "quit", variant=Variant(misere=True))
    assert "whoever completes a line loses" in text


def test_bigger_board_has_no_number_pad():
    _, text, _, _ = run_session("quit", variant=Variant(4, 4, 4))
    assert "number pad" not in text
    assert "    a   b   c   d" in text


def test_hint_text_with_unclear_moves():
    variant = Variant(5, 5, 4)
    position = Position.empty(variant)
    evaluation = Searcher(variant, depth=1).analyze(position)
    text = hint_text(position, evaluation, Style())
    assert "no forced result" in text
    assert "~" in text or "+" in text


def test_ctrl_c_stops_and_saves(tmp_path):
    path = tmp_path / "game.json"

    def interrupt(prompt):
        raise KeyboardInterrupt

    out = io.StringIO()
    session = Session(out, interrupt, Style())
    code = session.run(Setup(Variant(), {Mark.X: "human", Mark.O: "hard"}, save=path))
    assert code == 0
    assert "Game stopped." in out.getvalue()
    assert json.loads(path.read_text())["moves"] == []
