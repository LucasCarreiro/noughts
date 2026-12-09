from __future__ import annotations

import random
from dataclasses import dataclass

from noughts.position import Position
from noughts.search import Evaluation, Searcher
from noughts.variant import Variant

DEFAULT_THINK = 1.0

KINDS = {
    "human": "you type the moves",
    "random": "any free cell, picked at random",
    "easy": "takes a win that is one move away and blocks a loss that is one move away, otherwise plays at random",
    "medium": "looks three moves ahead and favours open lines; it can still walk into a fork",
    "hard": "searches to the end of the game (or as deep as --think allows) and never misses a forced result",
}

ALIASES = {
    "minimax": "hard",
    "perfect": "hard",
    "computer": "hard",
    "cpu": "hard",
    "person": "human",
    "you": "human",
    "me": "human",
}


class PlayerError(ValueError):
    pass


def resolve_kind(text: str) -> str:
    cleaned = str(text).strip().lower()
    cleaned = ALIASES.get(cleaned, cleaned)
    if cleaned not in KINDS:
        choices = ", ".join(KINDS)
        raise PlayerError(f"{text!r} is not a player; choose one of {choices}")
    return cleaned


@dataclass
class Player:
    kind: str
    variant: Variant
    rng: random.Random

    @property
    def is_human(self) -> bool:
        return self.kind == "human"

    @property
    def description(self) -> str:
        return KINDS[self.kind]

    def choose(self, position: Position) -> int:
        raise NotImplementedError(f"a {self.kind} player cannot choose moves by itself")


class HumanPlayer(Player):
    pass


class RandomPlayer(Player):
    def choose(self, position: Position) -> int:
        moves = position.moves()
        if not moves:
            raise PlayerError("there are no moves left to choose from")
        return self.rng.choice(moves)


class SearchPlayer(Player):
    def __init__(self, kind: str, variant: Variant, rng: random.Random, searcher: Searcher) -> None:
        super().__init__(kind, variant, rng)
        self.searcher = searcher
        self.last: Evaluation | None = None

    def choose(self, position: Position) -> int:
        evaluation = self.searcher.evaluate(position)
        self.last = evaluation
        return self.rng.choice(evaluation.best)


def make_player(kind: str, variant: Variant, rng: random.Random | None = None, think: float = DEFAULT_THINK) -> Player:
    name = resolve_kind(kind)
    rng = rng or random.Random()
    if name == "human":
        return HumanPlayer(name, variant, rng)
    if name == "random":
        return RandomPlayer(name, variant, rng)
    if name == "easy":
        return SearchPlayer(name, variant, rng, Searcher(variant, depth=2, heuristic=False))
    if name == "medium":
        return SearchPlayer(name, variant, rng, Searcher(variant, depth=3, think=think))
    return SearchPlayer(name, variant, rng, Searcher(variant, think=think))
