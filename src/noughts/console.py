from __future__ import annotations

import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

from noughts.game import Game, RecordError, save_record
from noughts.players import DEFAULT_THINK, KINDS, Player, SearchPlayer, make_player
from noughts.position import IllegalMove, Mark, Position
from noughts.render import Style, describe_cells, draw_board, legend
from noughts.search import Evaluation, Outcome, Searcher
from noughts.variant import CellError, Variant

QUIT_WORDS = {"q", "quit", "exit", "stop", "resign"}
UNDO_WORDS = {"u", "undo", "back", "takeback"}
HINT_WORDS = {"h", "hint", "?", "help me", "suggest"}
HELP_WORDS = {"help", "commands", "/help"}
SHOW_WORDS = {"show", "board", "s"}
YES_WORDS = {"y", "yes", "sure", "again", "ok"}


def expectation(outcome: Outcome) -> str:
    if not outcome.exact:
        return ""
    if outcome.kind == "draw":
        return "expects a draw"
    remaining = (outcome.plies or 1) - 1
    if remaining < 1:
        return ""
    unit = "move" if remaining == 1 else "moves"
    verb = "win" if outcome.kind == "win" else "lose"
    return f"expects to {verb} in {remaining} more {unit}"


def best_line(evaluation: Evaluation, variant: Variant, mark: Mark) -> str:
    names = describe_cells(variant.names(evaluation.best))
    return f"Best for {mark}: {names} ({evaluation.outcome.describe()})"


def hint_text(position: Position, evaluation: Evaluation, style: Style) -> str:
    board = draw_board(position, style, notes=evaluation.scores)
    lines = [board, best_line(evaluation, position.variant, position.turn), legend()]
    if not evaluation.complete and not all(outcome.exact for outcome in evaluation.scores.values()):
        lines.append(
            f"Some moves have no forced result within the search (depth {evaluation.depth}): "
            "+ looks better, - looks worse, ~ looks even."
        )
    return "\n".join(lines)


@dataclass
class Setup:
    variant: Variant
    kinds: dict[Mark, str]
    first: Mark = Mark.X
    start: Position | None = None
    moves: list[int] = field(default_factory=list)
    think: float = DEFAULT_THINK
    hint_think: float = 3.0
    seed: int | None = None
    played: str | None = None
    save: Path | None = None
    delay: float = 0.0


class Session:
    def __init__(
        self,
        out: TextIO,
        read_line: Callable[[str], str | None],
        style: Style,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.out = out
        self.read_line = read_line
        self.style = style
        self.sleep = sleep
        self._shown: Position | None = None
        self._hints: Searcher | None = None
        self.hint_think = 3.0

    def say(self, text: str = "") -> None:
        self.out.write(text + "\n")
        self.out.flush()

    def _players(self, setup: Setup) -> dict[Mark, Player]:
        players = {}
        for mark in (Mark.X, Mark.O):
            rng = random.Random(f"{setup.seed}:{mark.value}") if setup.seed is not None else random.Random()
            players[mark] = make_player(setup.kinds[mark], setup.variant, rng, setup.think)
        return players

    def _introduce(self, setup: Setup, players: dict[Mark, Player]) -> None:
        style = self.style
        self.say(style.paint(f"noughts: {setup.variant.describe()}", "bold"))
        for mark in (Mark.X, Mark.O):
            player = players[mark]
            role = "you type the moves" if player.is_human else f"computer, {player.kind}"
            self.say(f"  {style.mark(mark.value)}: {role}")
        if any(player.is_human for player in players.values()):
            pad = " (or 1-9, laid out like a number pad)" if setup.variant.dimensions == "3x3" else ""
            self.say(f"Type a cell such as b2 to play{pad}. Other commands: hint, undo, show, help, quit.")
        self.say()

    def run(self, setup: Setup) -> int:
        players = self._players(setup)
        self.hint_think = setup.hint_think
        self._introduce(setup, players)
        score = {"X": 0, "O": 0, "draw": 0}
        first = setup.first
        start = setup.start or Position.empty(setup.variant, first)
        moves = list(setup.moves)
        rounds = 0
        while True:
            game = Game(players, start, setup.played if rounds == 0 else None)
            for cell in moves:
                game.play(cell)
            rounds += 1
            try:
                finished = self.play_one(game, setup.delay)
            except KeyboardInterrupt:
                self.say()
                finished = False
            if setup.save:
                self._save(game, setup.save)
            if not finished:
                self.say("Game stopped.")
                return 0
            result = game.position.result
            score[result] += 1
            if not game.has_human:
                return 0
            if rounds > 1:
                self.say(f"Score after {rounds} games: X {score['X']}, O {score['O']}, draws {score['draw']}")
            answer = self.read_line("Play again? [y/N] ")
            if answer is None or answer.strip().lower() not in YES_WORDS:
                return 0
            self.say()
            first = first.other
            start = Position.empty(setup.variant, first)
            moves = []
            self._shown = None

    def _save(self, game: Game, path: Path) -> None:
        try:
            save_record(game.record(), path)
            self.say(f"Saved the game to {path}")
        except (OSError, RecordError) as error:
            self.say(f"Could not save the game to {path}: {error}")

    def show(self, game: Game) -> None:
        last = game.moves[-1] if game.moves else None
        self.say(draw_board(game.position, self.style, last=last))
        self._shown = game.position

    def play_one(self, game: Game, delay: float = 0.0) -> bool:
        while True:
            position = game.position
            if position.is_over:
                if self._shown is not position:
                    self.show(game)
                self.say(self.style.paint(position.status(), "bold"))
                return True
            player = game.current
            if player.is_human:
                if self._shown is not position:
                    self.show(game)
                action = self.ask(game)
                if action == "quit":
                    return False
                continue
            if delay > 0 and game.has_human:
                self.sleep(delay)
            mark = position.turn
            cell = game.step()
            line = f"{self.style.mark(mark.value)} plays {game.variant.name(cell)}"
            if isinstance(player, SearchPlayer) and player.last and not game.is_over:
                note = expectation(player.last.outcome)
                if note:
                    line += f" and {note}"
            self.say(line)
            if not game.has_human:
                if delay > 0:
                    self.sleep(delay)
                self.show(game)

    def ask(self, game: Game) -> str:
        mark = game.position.turn
        while True:
            answer = self.read_line(f"{mark} to move: ")
            if answer is None:
                self.say()
                return "quit"
            command = " ".join(answer.strip().lower().split())
            if not command:
                continue
            if command in QUIT_WORDS:
                return "quit"
            if command in UNDO_WORDS:
                undone = game.undo()
                if not undone:
                    self.say("Nothing to undo.")
                    continue
                mark = game.position.turn
                taken = []
                for cell in reversed(undone):
                    taken.append(f"{mark} {game.variant.name(cell)}")
                    mark = mark.other
                self.say(f"Took back {', '.join(taken)}.")
                return "undo"
            if command in HELP_WORDS:
                self.say(self.help_text(game))
                continue
            if command in HINT_WORDS:
                self.say(self.hint(game))
                continue
            if command in SHOW_WORDS:
                self.show(game)
                continue
            try:
                game.play(command)
            except (CellError, IllegalMove) as error:
                self.say(f"{error}")
                continue
            return "moved"

    def hint(self, game: Game) -> str:
        if self._hints is None or self._hints.variant != game.variant:
            self._hints = Searcher(game.variant, think=self.hint_think)
        evaluation = self._hints.analyze(game.position)
        return hint_text(game.position, evaluation, self.style)

    def help_text(self, game: Game) -> str:
        variant = game.variant
        last = variant.last_cell_name
        lines = [
            f"Cells go from a1 (bottom left) to {last} (top right); 2b works as well as b2.",
        ]
        if variant.dimensions == "3x3":
            lines.append("Digits 1-9 follow a number pad: 7 8 9 on top, 1 2 3 at the bottom.")
        lines += [
            "hint   show what every free cell leads to with best play",
            "undo   take back your last move (and the computer's reply)",
            "show   draw the board again",
            "quit   stop the game",
        ]
        if variant.misere:
            lines.append("Misère rules: whoever completes a line loses.")
        return "\n".join(lines)


def player_summary() -> list[tuple[str, str]]:
    return list(KINDS.items())
