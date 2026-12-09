from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from noughts.players import Player, PlayerError, resolve_kind
from noughts.position import IllegalMove, Mark, Position, PositionError
from noughts.variant import CellError, Variant, VariantError

RECORD_FORMAT = "noughts-game"
RECORD_VERSION = 1


class RecordError(ValueError):
    pass


@dataclass
class GameRecord:
    start: Position
    players: dict[Mark, str]
    moves: list[int] = field(default_factory=list)
    played: str = ""

    @property
    def variant(self) -> Variant:
        return self.start.variant

    def positions(self) -> list[Position]:
        found = [self.start]
        for cell in self.moves:
            found.append(found[-1].play(cell))
        return found

    @property
    def final(self) -> Position:
        return self.positions()[-1]

    @property
    def result(self) -> str | None:
        return self.final.result

    def to_dict(self) -> dict[str, object]:
        data: dict[str, object] = {
            "format": RECORD_FORMAT,
            "version": RECORD_VERSION,
            "variant": self.variant.to_dict(),
            "first": self.start.first.value,
            "players": {mark.value: self.players[mark] for mark in (Mark.X, Mark.O)},
            "moves": self.variant.names(self.moves),
            "result": self.result,
            "played": self.played,
        }
        if self.start.ply:
            data["start"] = self.start.text
        return data

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"

    @classmethod
    def from_dict(cls, data: object) -> GameRecord:
        if not isinstance(data, dict) or data.get("format") != RECORD_FORMAT:
            raise RecordError("this is not a saved noughts game")
        if data.get("version") != RECORD_VERSION:
            raise RecordError(f"saved game version {data.get('version')!r} is not supported")
        try:
            variant = Variant.from_dict(data.get("variant"))
            first = Mark.parse(data.get("first", "X"))
            start_text = data.get("start")
            if start_text is None:
                start = Position.empty(variant, first)
            elif isinstance(start_text, str):
                start = Position.parse(start_text, variant, first)
            else:
                raise RecordError("start must be a board written as text")
            players_data = data.get("players", {})
            if not isinstance(players_data, dict):
                raise RecordError("players must map X and O to player types")
            players = {Mark.X: "human", Mark.O: "human"}
            for key, value in players_data.items():
                players[Mark.parse(key)] = resolve_kind(value)
            moves_data = data.get("moves", [])
            if not isinstance(moves_data, list) or not all(isinstance(item, str) for item in moves_data):
                raise RecordError('moves must be a list of cell names such as "b2"')
            position = start
            moves = []
            for number, name in enumerate(moves_data, start=1):
                try:
                    cell = variant.parse_cell(name)
                    position = position.play(cell)
                except (CellError, IllegalMove) as error:
                    raise RecordError(f"move {number} ({name}) cannot be played: {error}") from None
                moves.append(cell)
            played = data.get("played", "")
            return cls(start, players, moves, played if isinstance(played, str) else "")
        except (VariantError, PositionError, PlayerError) as error:
            raise RecordError(str(error)) from None

    @classmethod
    def from_json(cls, text: str) -> GameRecord:
        try:
            data = json.loads(text)
        except json.JSONDecodeError as error:
            raise RecordError(f"the file is not valid JSON ({error.msg} on line {error.lineno})") from None
        return cls.from_dict(data)


def save_record(record: GameRecord, path: str | Path) -> Path:
    target = Path(path)
    if target.parent and not target.parent.exists():
        raise RecordError(f"folder {str(target.parent)!r} does not exist")
    handle, temporary = tempfile.mkstemp(prefix=".noughts-", suffix=".tmp", dir=target.parent or Path("."))
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(record.to_json())
        os.replace(temporary, target)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise
    return target


def load_record(path: str | Path) -> GameRecord:
    source = Path(path)
    try:
        text = source.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise RecordError(f"{str(source)!r} does not exist") from None
    except IsADirectoryError:
        raise RecordError(f"{str(source)!r} is a folder, not a saved game") from None
    except UnicodeDecodeError:
        raise RecordError(f"{str(source)!r} is not a text file") from None
    return GameRecord.from_json(text)


def now_stamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Game:
    def __init__(self, players: dict[Mark, Player], start: Position | None = None, played: str | None = None) -> None:
        if set(players) != {Mark.X, Mark.O}:
            raise PlayerError("a game needs one player for X and one for O")
        if players[Mark.X] is players[Mark.O]:
            raise PlayerError("X and O need separate players")
        variant = players[Mark.X].variant
        if players[Mark.O].variant != variant:
            raise PlayerError("both players must play the same board")
        self.players = players
        self.start = start or Position.empty(variant)
        if self.start.variant != variant:
            raise PlayerError("the starting position is on a different board from the players")
        self.history: list[Position] = [self.start]
        self.moves: list[int] = []
        self.played = played or now_stamp()

    @property
    def variant(self) -> Variant:
        return self.start.variant

    @property
    def position(self) -> Position:
        return self.history[-1]

    @property
    def is_over(self) -> bool:
        return self.position.is_over

    @property
    def current(self) -> Player:
        return self.players[self.position.turn]

    @property
    def has_human(self) -> bool:
        return any(player.is_human for player in self.players.values())

    def play(self, cell: int | str) -> Position:
        if isinstance(cell, str):
            cell = self.variant.parse_cell(cell)
        position = self.position.play(cell)
        self.history.append(position)
        self.moves.append(cell)
        return position

    def step(self) -> int:
        if self.is_over:
            raise IllegalMove("the game is already over")
        player = self.current
        if player.is_human:
            raise PlayerError("it is a human player's turn; call play() with their move")
        cell = player.choose(self.position)
        self.play(cell)
        return cell

    def undo(self) -> list[int]:
        undone: list[int] = []
        if not self.moves:
            return undone
        self._pop(undone)
        if self.has_human:
            while self.moves and not self.current.is_human:
                self._pop(undone)
            if not self.current.is_human:
                self._redo(undone)
        return undone

    def _pop(self, undone: list[int]) -> None:
        self.history.pop()
        undone.append(self.moves.pop())

    def _redo(self, undone: list[int]) -> None:
        while undone and not self.current.is_human:
            self.play(undone.pop())

    def record(self) -> GameRecord:
        return GameRecord(
            start=self.start,
            players={mark: player.kind for mark, player in self.players.items()},
            moves=list(self.moves),
            played=self.played,
        )
