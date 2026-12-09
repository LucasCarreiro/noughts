from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TextIO

from noughts import __version__
from noughts.census import TooBig, count
from noughts.console import Session, Setup, hint_text, player_summary
from noughts.game import RecordError, load_record
from noughts.match import MatchResult, play_match
from noughts.players import DEFAULT_THINK, PlayerError, resolve_kind
from noughts.position import IllegalMove, Mark, Position, PositionError, looks_like_board, parse_board
from noughts.render import Style, describe_cells, draw_board, wants_color
from noughts.search import GameOver, Outcome, Searcher
from noughts.variant import CellError, Variant, VariantError, default_k, parse_size

EMPTY_WORDS = {"", "-", "empty", "start", "new"}
POSITION_HELP = (
    "a board such as 'X.O/.X./...' (rows from top to bottom, / between rows), "
    "a list of moves such as 'b2 a1 c3', or 'empty'"
)


class UserError(Exception):
    pass


def _seconds(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of seconds") from None
    if not value > 0 or value != value or value == float("inf"):
        raise argparse.ArgumentTypeError("must be more than 0 seconds")
    return value


def _delay(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of seconds") from None
    if not 0 <= value <= 10:
        raise argparse.ArgumentTypeError("must be between 0 and 10 seconds")
    return value


def _whole(minimum: int) -> Callable[[str], int]:
    def convert(text: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
        if value < minimum:
            raise argparse.ArgumentTypeError(f"must be at least {minimum}")
        return value

    return convert


def _mark(text: str) -> Mark:
    try:
        return Mark.parse(text)
    except PositionError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def _kind(text: str) -> str:
    try:
        return resolve_kind(text)
    except PlayerError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def _size(text: str) -> str:
    try:
        parse_size(text)
    except VariantError as error:
        raise argparse.ArgumentTypeError(str(error)) from None
    return text


def plural(number: int, word: str, many: str | None = None) -> str:
    return f"{number:,} {word if number == 1 else (many or word + 's')}"


def add_variant_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("board")
    group.add_argument(
        "--size", type=_size, metavar="WxH", help="board width and height, from 3x3 to 9x9 (default 3x3)"
    )
    group.add_argument(
        "-k",
        "--line",
        type=_whole(3),
        metavar="K",
        dest="k",
        help="marks in a row needed to finish the game (default: the shorter side, at most 4)",
    )
    group.add_argument("--misere", action="store_true", help="misère rules: whoever completes a line loses")
    group.add_argument(
        "--first", type=_mark, default=Mark.X, metavar="MARK", help="mark that moves first, X or O (default X)"
    )


def add_display_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("display")
    group.add_argument("--ascii", action="store_true", help="draw the board with plain ASCII characters")
    group.add_argument(
        "--color",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="force colours on or off (default: on in a terminal, off when NO_COLOR is set or output is piped)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="noughts",
        description="Noughts and crosses on boards from 3x3 to 9x9, with computer players from random to perfect.",
    )
    parser.add_argument("--version", action="version", version=f"noughts {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    play = commands.add_parser("play", help="play a game in the terminal (the default command)")
    play.add_argument("-x", "-X", dest="x", type=_kind, metavar="PLAYER", help="who plays X (default human)")
    play.add_argument("-o", "-O", dest="o", type=_kind, metavar="PLAYER", help="who plays O (default hard)")
    play.add_argument("--start", metavar="POSITION", help=f"start from a position: {POSITION_HELP}")
    play.add_argument("--resume", type=Path, metavar="FILE", help="carry on with a game saved by --save")
    play.add_argument("--save", type=Path, metavar="FILE", help="write the game to FILE when it ends or is stopped")
    play.add_argument(
        "--think",
        type=_seconds,
        default=DEFAULT_THINK,
        metavar="SECONDS",
        help="time limit per computer move (default 1)",
    )
    play.add_argument("--delay", type=_delay, metavar="SECONDS", help="pause before each computer move")
    play.add_argument("--seed", type=int, help="seed for the computer players, for repeatable games")
    add_variant_options(play)
    add_display_options(play)

    hint = commands.add_parser("hint", aliases=["analyze"], help="show what every free cell leads to with best play")
    hint.add_argument("position", metavar="POSITION", help=POSITION_HELP)
    hint.add_argument("--think", type=_seconds, default=5.0, metavar="SECONDS", help="time limit (default 5)")
    hint.add_argument("--json", action="store_true", help="print the analysis as JSON")
    add_variant_options(hint)
    add_display_options(hint)

    show = commands.add_parser("show", help="draw a position and say whose turn it is or who won")
    show.add_argument("position", metavar="POSITION", help=POSITION_HELP)
    show.add_argument("--json", action="store_true", help="print the position as JSON")
    add_variant_options(show)
    add_display_options(show)

    solve = commands.add_parser("solve", help="work out who wins a board with perfect play")
    solve.add_argument("position", nargs="?", default="empty", metavar="POSITION", help=f"{POSITION_HELP} (default)")
    solve.add_argument("--think", type=_seconds, default=60.0, metavar="SECONDS", help="time limit (default 60)")
    solve.add_argument("--json", action="store_true", help="print the result as JSON")
    add_variant_options(solve)

    census = commands.add_parser("count", help="count every reachable position and every possible game")
    census.add_argument("--json", action="store_true", help="print the counts as JSON")
    add_variant_options(census)

    match = commands.add_parser("match", help="let two computer players play many games against each other")
    match.add_argument("player_a", type=_kind, metavar="PLAYER", help="first computer player")
    match.add_argument("player_b", type=_kind, metavar="PLAYER", help="second computer player")
    match.add_argument("-n", "--games", type=_whole(1), default=100, metavar="N", help="number of games (default 100)")
    match.add_argument("--seed", type=int, help="seed for repeatable matches")
    match.add_argument("--no-swap", dest="swap", action="store_false", help="keep the first player on X for every game")
    match.add_argument(
        "--think", type=_seconds, default=0.2, metavar="SECONDS", help="time limit per move (default 0.2)"
    )
    match.add_argument("--json", action="store_true", help="print the result as JSON")
    add_variant_options(match)

    replay = commands.add_parser("replay", help="go through a saved game move by move")
    replay.add_argument("file", type=Path, metavar="FILE", help="game saved with play --save")
    replay.add_argument("--analyze", action="store_true", help="mark the best moves, slips and mistakes")
    replay.add_argument("--boards", action="store_true", help="draw the board after every move")
    replay.add_argument(
        "--think", type=_seconds, default=5.0, metavar="SECONDS", help="time limit per move with --analyze"
    )
    replay.add_argument("--json", action="store_true", help="print the moves (and analysis) as JSON")
    add_display_options(replay)

    commands.add_parser("players", help="list the kinds of player")
    return parser


def make_variant(args: argparse.Namespace, cols: int | None = None, rows: int | None = None) -> Variant:
    try:
        if args.size:
            given_cols, given_rows = parse_size(args.size)
            if cols is not None and (given_cols, given_rows) != (cols, rows):
                raise UserError(f"the position is {cols}x{rows} but --size says {given_cols}x{given_rows}")
            cols, rows = given_cols, given_rows
        if cols is None:
            cols, rows = 3, 3
        k = args.k if args.k is not None else default_k(cols, rows)
        return Variant(cols, rows, k, args.misere)
    except VariantError as error:
        raise UserError(str(error)) from None


def read_position(text: str, args: argparse.Namespace) -> Position:
    cleaned = text.strip()
    first = args.first
    try:
        if cleaned.lower() in EMPTY_WORDS:
            return Position.empty(make_variant(args), first)
        if looks_like_board(cleaned):
            size_hint = None
            if args.size:
                size_hint = Variant.make(args.size)
            cells, shape = parse_board(cleaned, size_hint)
            variant = make_variant(args, shape.cols, shape.rows)
            return Position(variant, cells, first)
        variant = make_variant(args)
        moves = [item for item in cleaned.replace(",", " ").split() if item]
        return Position.from_moves(moves, variant, first)
    except (PositionError, VariantError, CellError, IllegalMove) as error:
        raise UserError(str(error)) from None


def make_style(args: argparse.Namespace, out: TextIO) -> Style:
    return Style(color=wants_color(out, getattr(args, "color", None)), ascii=getattr(args, "ascii", False))


def outcome_for(mark: Mark, outcome: Outcome) -> str:
    kind = outcome.kind
    if kind == "draw":
        return "draw"
    if kind == "unclear":
        return "no forced result found"
    plies = outcome.plies
    winner = mark if kind == "win" else mark.other
    return f"{winner} wins in {plies} move{'s' if plies != 1 else ''}"


def cmd_play(args: argparse.Namespace, out: TextIO, read_line) -> int:
    style = make_style(args, out)
    kinds = {Mark.X: args.x or "human", Mark.O: args.o or "hard"}
    moves: list[int] = []
    played = None
    start = None
    if args.resume and args.start:
        raise UserError("use either --start or --resume, not both")
    if args.resume:
        try:
            record = load_record(args.resume)
        except RecordError as error:
            raise UserError(f"cannot resume {args.resume}: {error}") from None
        if record.final.is_over:
            raise UserError(f"the game in {args.resume} is already over ({record.final.status()})")
        variant = record.variant
        start = record.start
        moves = list(record.moves)
        played = record.played or None
        kinds = {
            Mark.X: args.x or record.players[Mark.X],
            Mark.O: args.o or record.players[Mark.O],
        }
        first = record.start.first
    else:
        if args.start:
            start = read_position(args.start, args)
            if start.is_over:
                raise UserError(f"that position is already finished ({start.status()})")
            variant = start.variant
        else:
            variant = make_variant(args)
        first = args.first
    has_human = "human" in kinds.values()
    delay = args.delay
    if delay is None:
        delay = 0.4 if has_human and getattr(out, "isatty", lambda: False)() else 0.0
    setup = Setup(
        variant=variant,
        kinds=kinds,
        first=first,
        start=start,
        moves=moves,
        think=args.think,
        seed=args.seed,
        played=played,
        save=args.save if args.save else (args.resume if args.resume else None),
        delay=delay,
    )
    session = Session(out, read_line, style)
    return session.run(setup)


def cmd_hint(args: argparse.Namespace, out: TextIO) -> int:
    position = read_position(args.position, args)
    style = make_style(args, out)
    if position.is_over:
        if args.json:
            out.write(
                json.dumps({"position": position.text, "status": position.status(), "moves": {}}, indent=2) + "\n"
            )
        else:
            out.write(draw_board(position, style) + "\n")
            out.write(f"{position.status()}. There is nothing left to play.\n")
        return 0
    searcher = Searcher(position.variant, think=args.think)
    evaluation = searcher.analyze(position)
    mark = position.turn
    if args.json:
        data = {
            "position": position.text,
            "variant": position.variant.to_dict(),
            "turn": mark.value,
            "outcome": evaluation.outcome.to_dict(),
            "verdict": outcome_for(mark, evaluation.outcome),
            "best": position.variant.names(evaluation.best),
            "moves": {position.variant.name(cell): item.to_dict() for cell, item in evaluation.scores.items()},
            "depth": evaluation.depth,
            "nodes": evaluation.nodes,
            "exact": all(item.exact for item in evaluation.scores.values()),
        }
        out.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        return 0
    out.write(hint_text(position, evaluation, style) + "\n")
    return 0


def cmd_show(args: argparse.Namespace, out: TextIO) -> int:
    position = read_position(args.position, args)
    if args.json:
        data = {
            "position": position.text,
            "variant": position.variant.to_dict(),
            "first": position.first.value,
            "moves_played": position.ply,
            "turn": None if position.is_over else position.turn.value,
            "over": position.is_over,
            "result": position.result,
            "line": position.variant.names(position.line_cells),
            "status": position.status(),
        }
        out.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        return 0
    style = make_style(args, out)
    out.write(draw_board(position, style) + "\n")
    out.write(f"{position.variant.describe()}; {position.first} moved first.\n")
    out.write(f"{position.status()}.\n")
    return 0


def cmd_solve(args: argparse.Namespace, out: TextIO) -> int:
    position = read_position(args.position, args)
    variant = position.variant
    if position.is_over:
        raise UserError(f"that position is already finished ({position.status()})")
    searcher = Searcher(variant, think=args.think)
    evaluation = searcher.evaluate(position)
    mark = position.turn
    verdict = outcome_for(mark, evaluation.outcome)
    if args.json:
        data = {
            "variant": variant.to_dict(),
            "position": position.text,
            "turn": mark.value,
            "exact": evaluation.exact,
            "verdict": verdict,
            "outcome": evaluation.outcome.to_dict(),
            "best": variant.names(evaluation.best),
            "depth": evaluation.depth,
            "nodes": evaluation.nodes,
            "seconds": round(evaluation.seconds, 3),
        }
        out.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        return 0
    if position.ply:
        out.write(f"{variant.describe()}; from {position.text} with {mark} to move.\n")
    else:
        out.write(f"{variant.describe()}; {mark} moves first.\n")
    outcome = evaluation.outcome
    names = describe_cells(variant.names(evaluation.best))
    if outcome.kind == "draw":
        out.write("With perfect play the game is a draw.\n")
        out.write(f"Moves that keep the draw: {names}\n")
    elif outcome.kind in ("win", "loss"):
        out.write(f"With perfect play {verdict}.\n")
        label = "Winning moves" if outcome.kind == "win" else "Moves that hold out longest"
        out.write(f"{label}: {names}\n")
    else:
        lean = {"+": f"{mark} looks better", "-": f"{mark.other} looks better", "~": "it looks even"}[outcome.label]
        out.write(f"No forced result found within {args.think:g} s; {lean}.\n")
        out.write(f"Most promising moves: {names}\n")
    out.write(
        f"Searched {plural(evaluation.nodes, 'position')} to depth {evaluation.depth} in {evaluation.seconds:.2f} s.\n"
    )
    return 0


def cmd_count(args: argparse.Namespace, out: TextIO) -> int:
    variant = make_variant(args)
    try:
        census = count(variant, args.first)
    except TooBig as error:
        raise UserError(str(error)) from None
    if args.json:
        out.write(json.dumps(census.to_dict(), indent=2) + "\n")
        return 0
    first = args.first
    second = first.other
    out.write(f"{variant.describe()}; {first} moves first.\n\n")
    out.write(f"Reachable positions  {census.positions:>12,}  ({census.distinct:,} up to rotation and reflection)\n")
    for ply, number in enumerate(census.by_ply):
        if number:
            label = f"after {plural(ply, 'move')}".replace(f"{ply:,} ", f"{ply} ")
            out.write(f"  {label:<18} {number:>12,}\n")
    finished = census.finished
    games = census.games
    out.write(
        f"Finished positions   {census.finished_total:>12,}  {first} wins {finished[first.value]:,}, "
        f"{second} wins {finished[second.value]:,}, draws {finished['draw']:,}\n"
    )
    out.write(
        f"Possible games       {census.games_total:>12,}  {first} wins {games[first.value]:,}, "
        f"{second} wins {games[second.value]:,}, draws {games['draw']:,}\n"
    )
    length = f"{census.shortest} to {census.longest} moves"
    out.write(f"Game length          {length:>12}\n")
    return 0


def match_table(result: MatchResult) -> str:
    rows = [("player", "wins", "draws", "losses", "points", "score")]
    for side in result.sides:
        rows.append(
            (side.name, str(side.wins), str(side.draws), str(side.losses), f"{side.points:g}", f"{side.score_rate:.1%}")
        )
    widths = [max(len(row[index]) for row in rows) for index in range(len(rows[0]))]
    lines = []
    for row in rows:
        cells = [row[0].ljust(widths[0])] + [value.rjust(widths[index]) for index, value in enumerate(row) if index]
        lines.append("  ".join(cells))
    return "\n".join(lines)


def cmd_match(args: argparse.Namespace, out: TextIO) -> int:
    variant = make_variant(args)
    try:
        result = play_match(
            variant,
            args.player_a,
            args.player_b,
            games=args.games,
            seed=args.seed,
            first=args.first,
            swap=args.swap,
            think=args.think,
        )
    except PlayerError as error:
        raise UserError(str(error)) from None
    if args.json:
        out.write(json.dumps(result.to_dict(), indent=2, ensure_ascii=False) + "\n")
        return 0
    swap = "sides swap every game" if args.swap else f"{result.sides[0].name} always plays X"
    out.write(f"{variant.describe()}: {plural(result.games, 'game')}, {swap}, {args.first} moves first.\n\n")
    out.write(match_table(result) + "\n\n")
    for side in result.sides:
        if side.wins:
            out.write(f"{side.name} won {side.wins_as['X']} as X and {side.wins_as['O']} as O.\n")
    out.write(f"Average game: {result.average_length:.1f} moves. Took {result.seconds:.1f} s.\n")
    return 0


def classify(best: Outcome, played: Outcome) -> str:
    if not (best.exact and played.exact):
        return "unclear"
    if played.score == best.score:
        return "best"
    if played.rank < best.rank:
        return "blunder" if best.kind == "win" and played.kind == "loss" else "mistake"
    return "slip"


def _moves(number: int | None) -> str:
    return f"{number} move{'s' if number != 1 else ''}"


def explain(tag: str, best: Outcome, played: Outcome, alternatives: list[str]) -> str:
    if tag == "best":
        return f"best, {played.describe()}"
    if tag == "unclear":
        return f"no forced result in sight ({played.label})"
    better = describe_cells(alternatives)
    if tag == "slip":
        if played.kind == "win":
            return f"slip: still wins, but in {_moves(played.plies)} instead of {best.plies} with {better}"
        return f"slip: loses in {_moves(played.plies)}; {better} would have held out for {_moves(best.plies)}"
    now = "only draws" if played.kind == "draw" else f"loses in {_moves(played.plies)}"
    then = "would have kept the draw" if best.kind == "draw" else f"would have won in {_moves(best.plies)}"
    return f"{tag}: {now}; {better} {then}"


def cmd_replay(args: argparse.Namespace, out: TextIO) -> int:
    try:
        record = load_record(args.file)
    except RecordError as error:
        raise UserError(f"cannot read {args.file}: {error}") from None
    style = make_style(args, out)
    variant = record.variant
    positions = record.positions()
    searcher = Searcher(variant, think=args.think) if args.analyze else None
    entries = []
    tags = {"X": {}, "O": {}}
    for number, cell in enumerate(record.moves, start=1):
        before = positions[number - 1]
        mark = before.turn
        entry: dict[str, object] = {"number": number, "mark": mark.value, "move": variant.name(cell)}
        if searcher is not None:
            evaluation = searcher.analyze(before)
            played = evaluation.scores[cell]
            best = evaluation.outcome
            tag = classify(best, played)
            alternatives = variant.names(evaluation.best)
            entry.update(
                tag=tag, played=played.to_dict(), best=alternatives, note=explain(tag, best, played, alternatives)
            )
            tags[mark.value][tag] = tags[mark.value].get(tag, 0) + 1
        entries.append(entry)
    final = positions[-1]
    if args.json:
        data = record.to_dict()
        data["status"] = final.status()
        data["timeline"] = entries
        out.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        return 0
    players = ", ".join(f"{mark}: {record.players[mark]}" for mark in (Mark.X, Mark.O))
    out.write(f"{variant.describe()}; {record.start.first} moved first. {players}.\n")
    if record.played:
        out.write(f"Played {record.played.replace('T', ' ').replace('+00:00', ' UTC')}.\n")
    if record.start.ply:
        out.write("Started from this position:\n" + draw_board(record.start, style) + "\n")
    out.write("\n")
    width = len(str(len(record.moves)))
    for index, entry in enumerate(entries, start=1):
        line = f"{str(entry['number']).rjust(width)}. {style.mark(entry['mark'])} {entry['move']:<3}"
        if "note" in entry:
            tag = entry["tag"]
            colour = {"best": "win", "slip": "draw", "mistake": "loss", "blunder": "loss"}.get(tag, "dim")
            line += "  " + style.paint(entry["note"], colour)
        out.write(line.rstrip() + "\n")
        if args.boards:
            out.write(draw_board(positions[index], style, last=record.moves[index - 1]) + "\n")
    if not args.boards:
        out.write("\n" + draw_board(final, style, last=record.moves[-1] if record.moves else None) + "\n")
    out.write((final.status() if final.is_over else f"Unfinished: {final.status()}") + "\n")
    if searcher is not None:
        for mark in ("X", "O"):
            counted = tags[mark]
            if not counted:
                continue
            parts = [
                f"{counted[tag]} {tag}" for tag in ("best", "slip", "mistake", "blunder", "unclear") if counted.get(tag)
            ]
            out.write(f"{mark}: {', '.join(parts)}\n")
    return 0


def cmd_players(out: TextIO) -> int:
    for name, text in player_summary():
        out.write(f"{name:<8}{text}\n")
    out.write("Also accepted: minimax or perfect for hard.\n")
    return 0


def _terminal_reader(stream: TextIO, out: TextIO):
    def read(prompt: str) -> str | None:
        if stream is sys.stdin and sys.stdin.isatty() and out is sys.stdout:
            try:
                return input(prompt)
            except EOFError:
                return None
        out.write(prompt)
        out.flush()
        line = stream.readline()
        if not line:
            return None
        if not (getattr(stream, "isatty", None) and stream.isatty()):
            out.write(line if line.endswith("\n") else line + "\n")
        return line.rstrip("\n")

    return read


def main(
    argv: Sequence[str] | None = None, out: TextIO | None = None, err: TextIO | None = None, stdin: TextIO | None = None
) -> int:
    out = out or sys.stdout
    err = err or sys.stderr
    stdin = stdin or sys.stdin
    arguments = list(sys.argv[1:] if argv is None else argv)
    known = {"play", "hint", "analyze", "show", "solve", "count", "match", "replay", "players"}
    if not arguments or (arguments[0] not in known and arguments[0] not in ("-h", "--help", "--version")):
        arguments = ["play", *arguments]
    parser = build_parser()
    args = parser.parse_args(arguments)
    try:
        if args.command == "play":
            return cmd_play(args, out, _terminal_reader(stdin, out))
        if args.command in ("hint", "analyze"):
            return cmd_hint(args, out)
        if args.command == "show":
            return cmd_show(args, out)
        if args.command == "solve":
            return cmd_solve(args, out)
        if args.command == "count":
            return cmd_count(args, out)
        if args.command == "match":
            return cmd_match(args, out)
        if args.command == "replay":
            return cmd_replay(args, out)
        return cmd_players(out)
    except UserError as error:
        err.write(f"noughts: {error}\n")
        return 1
    except GameOver as error:
        err.write(f"noughts: {error}\n")
        return 1
    except KeyboardInterrupt:
        out.write("\nStopped.\n")
        return 130


def run() -> None:
    try:
        code = main()
        sys.stdout.flush()
    except BrokenPipeError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        code = 0
    sys.exit(code)
