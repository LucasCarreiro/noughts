# noughts

[![tests](https://github.com/LucasCarreiro/noughts/actions/workflows/tests.yml/badge.svg)](https://github.com/LucasCarreiro/noughts/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Noughts and crosses (tic-tac-toe) for the terminal, written in pure Python with no dependencies. The classic 3x3 game is only the start: `noughts` plays on any board from 3x3 to 9x9, with any line length, and with misère rules where making a line loses. It ships a reusable game engine, five kinds of player from "random" to a perfect searcher that never misses a forced result, and tools to look inside the game: what every move leads to, who wins a board with perfect play, how many games are possible, how two computer players fare over hundreds of games, and where a saved game went wrong.

```text
$ noughts -x hard -o human --seed 2
noughts: 3x3 board, three in a row
  X: computer, hard
  O: you type the moves
Type a cell such as b2 to play (or 1-9, laid out like a number pad). Other commands: hint, undo, show, help, quit.

X plays b2 and expects a draw
    a   b   c
  ┌───┬───┬───┐
3 │   │   │   │
  ├───┼───┼───┤
2 │   │ X │   │
  ├───┼───┼───┤
1 │   │   │   │
  └───┴───┴───┘
O to move: hint
    a   b   c
  ┌───┬───┬───┐
3 │ = │ L6│ = │
  ├───┼───┼───┤
2 │ L6│ X │ L6│
  ├───┼───┼───┤
1 │ = │ L6│ = │
  └───┴───┴───┘
Best for O: a1, a3, c1 or c3 (draw)
Wn: win, Ln: loss, =: draw (n counts the moves left in the game, this one included).
O to move: b3
X plays c2 and expects to win in 4 more moves
    a   b   c
  ┌───┬───┬───┐
3 │   │ O │   │
  ├───┼───┼───┤
2 │   │ X │ X │
  ├───┼───┼───┤
1 │   │   │   │
  └───┴───┴───┘
O to move: undo
Took back O b3, X c2.
    a   b   c
  ┌───┬───┬───┐
3 │   │   │   │
  ├───┼───┼───┤
2 │   │ X │   │
  ├───┼───┼───┤
1 │   │   │   │
  └───┴───┴───┘
O to move: a3
X plays a1 and expects a draw
```

In a terminal the marks are coloured, the last move is underlined and the winning line is highlighted; when the output is piped or `NO_COLOR` is set, the winning line is shown in brackets instead, like `[X]`.

## Features

- **Any board:** width and height from 3 to 9, any line length from 3 up to the longer side (`--size 7x6 -k 4`, `--size 9x9 -k 5`), and **misère rules** with `--misere`
- **Five kinds of player:** `human`, `random`, `easy` (wins and blocks one move ahead), `medium` (looks three moves ahead and can be caught by a fork) and `hard` (perfect on small boards, a strong time-limited searcher on big ones); any pairing works, including two humans or two computers
- **A computer that explains itself:** after each move it says what it expects ("expects a draw", "expects to win in 4 more moves")
- **Perfect play that is also fast play:** among equal results the computer prefers the quickest win and the slowest loss, and picks at random between equally good moves so games differ
- **Hints:** `hint` (in a game or as a command) labels every free cell with its result under best play, like `W3`, `=` or `L4`
- **Undo** during a game: takes back your move and the computer's reply together
- **Save and resume:** `--save` writes the game as JSON when it ends or is stopped (also on Ctrl+C), `--resume` carries on from that file, optionally with different players
- **Replay with analysis:** `replay --analyze` goes through a saved game and marks every move as best, slip (same result, but slower), mistake or blunder, with the moves that would have been better
- **Solver:** `solve` works out who wins a board with perfect play; 3x3 takes a hundredth of a second and 4x4 four-in-a-row (a draw) about nine seconds
- **Census:** `count` enumerates every reachable position and every possible game of a small board (5,478 positions and 255,168 games on 3x3)
- **Bot matches:** `match` plays two computer players against each other for as many games as you like, swapping sides, with a repeatable `--seed`
- **Any position as input:** a board such as `X.O/.X./...` or a list of moves such as `b2 a1 c3`; impossible positions (wrong mark counts, a line left on the board after play continued, two lines that no single move could finish together) are rejected with a clear reason
- **Number pad input** on 3x3 (`7 8 9` is the top row), and `b2` or `2b` in any case on every board
- **JSON output** for `hint`, `show`, `solve`, `count`, `match` and `replay`
- **A plain library:** immutable positions, a search object and a game engine you can use from your own code or another front end

## Installation

Python 3.10 or newer. There is nothing else to install.

```bash
git clone https://github.com/LucasCarreiro/noughts.git
cd noughts
python -m pip install -e .
```

That puts a `noughts` command on your path. `python -m noughts` works as well.

## Usage

| Command | What it does |
| --- | --- |
| `noughts play` | play a game in the terminal (the default, so plain `noughts` works) |
| `noughts hint POSITION` | show what every free cell leads to (alias `analyze`) |
| `noughts show POSITION` | draw a position and say whose turn it is or who won |
| `noughts solve [POSITION]` | work out who wins with perfect play |
| `noughts count` | count every reachable position and every possible game |
| `noughts match PLAYER PLAYER` | let two computer players play many games |
| `noughts replay FILE` | go through a saved game move by move |
| `noughts players` | list the kinds of player |

Every command has `--help`. The board options `--size WxH`, `-k K`, `--misere` and `--first X|O` work with every command that takes a board.

### Positions and cells

Columns are letters from the left (`a`, `b`, `c`, ...), rows are numbers from the bottom, so `a1` is the bottom-left corner. A position can be written as:

- a board, rows from top to bottom with `/` between them: `X.O/.X./..O` (`.`, `-` and `_` are empty cells; a square board can also be written on one line, `X.O.X...O`)
- a list of moves from the empty board: `"b2 a1 c3"`
- `empty` for the empty board

The board size comes from the position itself; add `--size` and `-k` to say more.

### Play

```bash
noughts                                   # you are X against the hard computer
noughts -x medium -o human                # the computer opens, you answer
noughts -x human -o human                 # two people on one keyboard
noughts -x easy -o hard --delay 0.5       # watch two computers play
noughts --size 7x6 -k 4 --think 2         # four in a row on a 7x6 board
noughts --misere                          # avoid making a line
noughts --start "XX./OO./..." --first X   # start from a position
noughts --save game.json                  # keep the game; resume with --resume game.json
```

During a game, type a cell to play it, or one of these commands: `hint` (or `?`), `undo`, `show`, `help` and `quit`. After a finished game with a human player you are asked whether to play again; the first move alternates between X and O and a running score is shown.

`--think` caps the time per computer move (1 second by default). On 3x3 and other small boards the `hard` player finishes its search long before that and plays perfectly. `--seed` makes the computer players repeatable.

### Hint

```text
$ noughts hint "X../.O./..X"
    a   b   c
  ┌───┬───┬───┐
3 │ X │ = │ L4│
  ├───┼───┼───┤
2 │ = │ O │ = │
  ├───┼───┼───┤
1 │ L4│ = │ X │
  └───┴───┴───┘
Best for O: a2, b1, b3 or c2 (draw)
Wn: win, Ln: loss, =: draw (n counts the moves left in the game, this one included).
```

Playing a corner here loses: X answers with a fork. On boards too big to search to the end within `--think` seconds (5 by default), cells without a forced result are marked `+`, `-` or `~` for "looks better", "looks worse" and "looks even".

### Solve

```text
$ noughts solve
3x3 board, three in a row; X moves first.
With perfect play the game is a draw.
Moves that keep the draw: a1, a2, a3, b1, b2, b3, c1, c2 or c3
Searched 1,778 positions to depth 9 in 0.01 s.

$ noughts solve --misere
3x3 board, three in a row loses (misère); X moves first.
With perfect play the game is a draw.
Moves that keep the draw: b2
Searched 5,913 positions to depth 9 in 0.02 s.

$ noughts solve --size 4x4 -k 3
4x4 board, three in a row; X moves first.
With perfect play X wins in 5 moves.
Winning moves: b2, b3, c2 or c3
Searched 1,459 positions to depth 5 in 0.01 s.

$ noughts solve --size 4x4
4x4 board, four in a row; X moves first.
With perfect play the game is a draw.
Moves that keep the draw: a1, a2, a3, a4, b1, b2, b3, b4, c1, c2, c3, c4, d1, d2, d3 or d4
Searched 1,690,291 positions to depth 16 in 8.67 s.

$ noughts solve --size 4x3 --misere
4x3 board, three in a row loses (misère); X moves first.
With perfect play O wins in 11 moves.
Moves that hold out longest: a1, a2, a3, b1, b2, b3, c1, c2, c3, d1, d2 or d3
Searched 406,564 positions to depth 11 in 1.42 s.

$ noughts solve --size 9x9 -k 5 --think 2
9x9 board, five in a row; X moves first.
No forced result found within 2 s; X looks better.
Most promising moves: e5
Searched 49,152 positions to depth 5 in 2.03 s.
```

With a time limit, the depth reached and the number of positions depend on the speed of the computer.

`solve` also takes a position, for example `noughts solve "XO./.X./..."` (X wins in 4 moves; O's only way to hold out that long is c1).

### Count

```text
$ noughts count
3x3 board, three in a row; X moves first.

Reachable positions         5,478  (765 up to rotation and reflection)
  after 0 moves                 1
  after 1 move                  9
  after 2 moves                72
  after 3 moves               252
  after 4 moves               756
  after 5 moves             1,260
  after 6 moves             1,520
  after 7 moves             1,140
  after 8 moves               390
  after 9 moves                78
Finished positions            958  X wins 626, O wins 316, draws 16
Possible games            255,168  X wins 131,184, O wins 77,904, draws 46,080
Game length          5 to 9 moves
```

Counting is limited to boards of up to 12 cells (3x3, 4x3 and 3x4), since the number of positions roughly triples with every cell.

### Match

```text
$ noughts match easy hard --games 200 --seed 7
3x3 board, three in a row: 200 games, sides swap every game, X moves first.

player  wins  draws  losses  points  score
easy       0    107      93    53.5  26.8%
hard      93    107       0   146.5  73.2%

hard won 78 as X and 15 as O.
Average game: 8.1 moves. Took 0.1 s.

$ noughts match medium hard --games 200 --seed 7
3x3 board, three in a row: 200 games, sides swap every game, X moves first.

player  wins  draws  losses  points  score
medium     0    190      10      95  47.5%
hard      10    190       0     105  52.5%

hard won 10 as X and 0 as O.
Average game: 8.9 moves. Took 0.2 s.
```

`--no-swap` keeps the first player on X, `--first O` lets O open, and `--think` sets the time per move (0.2 s by default, so matches on big boards stay quick).

### Replay

```text
$ noughts replay game.json --analyze
3x3 board, three in a row; X moved first. X: human, O: human.
Played 2026-12-09 03:25:56 UTC.

1. X b2   best, draw
2. O a2   mistake: loses in 6 moves; a1, a3, c1 or c3 would have kept the draw
3. X c3   best, win in 5 moves
4. O c1   slip: loses in 2 moves; a1 would have held out for 4 moves
5. X a3   slip: still wins, but in 3 moves instead of 1 with a1
6. O b3   best, loss in 2 moves
7. X a1   best, win in 1 move

    a   b   c
  ┌───┬───┬───┐
3 │ X │ O │[X]│
  ├───┼───┼───┤
2 │ O │[X]│   │
  ├───┼───┼───┤
1 │[X]│   │ O │
  └───┴───┴───┘
X wins with a1-b2-c3
X: 3 best, 1 slip
O: 1 best, 1 slip, 1 mistake
```

`--boards` draws the board after every move. A saved game is a small JSON file:

```json
{
  "format": "noughts-game",
  "version": 1,
  "variant": {
    "width": 3,
    "height": 3,
    "k": 3,
    "misere": false
  },
  "first": "X",
  "players": {
    "X": "human",
    "O": "human"
  },
  "moves": [
    "b2",
    "a2",
    "c3",
    "c1",
    "a3",
    "b3",
    "a1"
  ],
  "result": "X",
  "played": "2026-12-09T03:25:56+00:00"
}
```

Games that started from a custom position also store it as `"start"`. Every move is checked again when a file is loaded.

### Players

```text
$ noughts players
human   you type the moves
random  any free cell, picked at random
easy    takes a win that is one move away and blocks a loss that is one move away, otherwise plays at random
medium  looks three moves ahead and favours open lines; it can still walk into a fork
hard    searches to the end of the game (or as deep as --think allows) and never misses a forced result
Also accepted: minimax or perfect for hard.
```

## How the computer thinks

All computer players except `random` share one search:

- **Negamax with alpha-beta pruning.** Scores are always from the point of view of the side to move. A win is worth a large number minus the moves it takes, so a quick win beats a slow one and a slow loss beats a quick one; misère rules flip the sign of a completed line.
- **Transposition table with symmetry.** Positions are stored under the smallest of their rotations and reflections (8 on a square board, 4 on a rectangle), so a corner opening is solved once, not four times. Solved positions are kept between moves.
- **Iterative deepening.** The search goes one move deeper at a time until the game is solved or the time limit runs out, and then plays the best move of the last finished depth. Results that come from a depth-limited search are only reported as wins or losses when the line fits inside the searched depth.
- **Open-line heuristic.** When the search has to stop early, each position is scored by its lines that only one side can still complete, weighted by how full they are.
- **Ordering.** Cells that sit on more lines (the centre first, then corners) are tried first, and in normal play a move that completes a line ends the search of that position at once.

The tests check the search against a plain, unoptimised minimax on every reachable 3x3 position, normal and misère, and on samples of 4x3 and 3x4 games.

## Using the library

```python
from noughts import Position, Searcher

position = Position.parse("X../.O./..X")
evaluation = Searcher(position.variant).analyze(position)
print(position.status())
for cell, outcome in evaluation.scores.items():
    print(position.variant.name(cell), outcome.describe())
```

```text
O to move
a1 loss in 4 moves
a2 draw
b1 draw
b3 draw
c2 draw
c3 loss in 4 moves
```

`Position` is immutable: `play()` returns a new position and checks the move. `Game` keeps the history for undo and saving, `make_player()` builds any kind of player, `play_match()` runs matches and `count()` takes the census.

## Project structure

```text
noughts/
├── pyproject.toml
├── README.md
├── LICENSE
├── .github/workflows/tests.yml   tests on Python 3.10, 3.12 and 3.13
├── src/noughts/
│   ├── variant.py    board size, line length, misère, lines, symmetries, cell names
│   ├── position.py   immutable positions, validation, moves, winner and status
│   ├── search.py     negamax search, transposition table, outcomes
│   ├── players.py    human, random, easy, medium and hard players
│   ├── game.py       game engine with undo, saved games
│   ├── census.py     position and game counting
│   ├── match.py      computer against computer matches
│   ├── render.py     board drawing, colours
│   ├── console.py    the interactive terminal game
│   ├── cli.py        command-line interface
│   └── __main__.py   python -m noughts
└── tests/            pytest suite
```

## Running the tests

```bash
python -m pip install -e ".[dev]"
pytest
```

## License

MIT. See [LICENSE](LICENSE).
