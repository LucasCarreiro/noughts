from __future__ import annotations

import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from noughts.players import DEFAULT_THINK, PlayerError, make_player, resolve_kind
from noughts.position import Mark, Position
from noughts.variant import Variant


@dataclass
class Side:
    name: str
    kind: str
    wins: int = 0
    losses: int = 0
    draws: int = 0
    wins_as: dict[str, int] = field(default_factory=lambda: {"X": 0, "O": 0})

    @property
    def games(self) -> int:
        return self.wins + self.losses + self.draws

    @property
    def points(self) -> float:
        return self.wins + self.draws / 2

    @property
    def score_rate(self) -> float:
        return self.points / self.games if self.games else 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "player": self.kind,
            "wins": self.wins,
            "draws": self.draws,
            "losses": self.losses,
            "points": self.points,
            "wins_as": dict(self.wins_as),
        }


@dataclass
class MatchResult:
    variant: Variant
    sides: tuple[Side, Side]
    first: Mark
    swap: bool
    seed: int | None
    lengths: list[int] = field(default_factory=list)
    results: list[str] = field(default_factory=list)
    seconds: float = 0.0

    @property
    def games(self) -> int:
        return len(self.results)

    @property
    def draws(self) -> int:
        return self.sides[0].draws

    @property
    def average_length(self) -> float:
        return sum(self.lengths) / len(self.lengths) if self.lengths else 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            "variant": self.variant.to_dict(),
            "games": self.games,
            "first": self.first.value,
            "swap_sides": self.swap,
            "seed": self.seed,
            "players": [side.to_dict() for side in self.sides],
            "draws": self.draws,
            "average_length": round(self.average_length, 3),
            "results": self.results,
            "seconds": round(self.seconds, 3),
        }


def side_names(kind_a: str, kind_b: str) -> tuple[str, str]:
    if kind_a == kind_b:
        return f"{kind_a} 1", f"{kind_b} 2"
    return kind_a, kind_b


def play_match(
    variant: Variant,
    player_a: str,
    player_b: str,
    games: int = 100,
    seed: int | None = None,
    first: Mark = Mark.X,
    swap: bool = True,
    think: float = DEFAULT_THINK,
    progress: Callable[[int, str], None] | None = None,
) -> MatchResult:
    if games < 1:
        raise ValueError("a match needs at least one game")
    kind_a = resolve_kind(player_a)
    kind_b = resolve_kind(player_b)
    if "human" in (kind_a, kind_b):
        raise PlayerError("matches are for computer players; use 'play' to play yourself")
    name_a, name_b = side_names(kind_a, kind_b)
    rng_a = random.Random(f"{seed}:a") if seed is not None else random.Random()
    rng_b = random.Random(f"{seed}:b") if seed is not None else random.Random()
    bot_a = make_player(kind_a, variant, rng_a, think)
    bot_b = make_player(kind_b, variant, rng_b, think)
    side_a = Side(name_a, kind_a)
    side_b = Side(name_b, kind_b)
    result = MatchResult(variant, (side_a, side_b), first, swap, seed)
    started = time.perf_counter()
    for number in range(games):
        a_plays_x = not (swap and number % 2 == 1)
        seats = {Mark.X: (bot_a, side_a), Mark.O: (bot_b, side_b)}
        if not a_plays_x:
            seats = {Mark.X: (bot_b, side_b), Mark.O: (bot_a, side_a)}
        position = Position.empty(variant, first)
        while not position.is_over:
            bot, _ = seats[position.turn]
            position = position.play(bot.choose(position))
        winner = position.winner
        if winner is None:
            side_a.draws += 1
            side_b.draws += 1
            outcome = "draw"
        else:
            winning_side = seats[winner][1]
            losing_side = seats[winner.other][1]
            winning_side.wins += 1
            winning_side.wins_as[winner.value] += 1
            losing_side.losses += 1
            outcome = winning_side.name
        result.results.append(outcome)
        result.lengths.append(position.ply)
        if progress:
            progress(number + 1, outcome)
    result.seconds = time.perf_counter() - started
    return result
