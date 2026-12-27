# Playing from a program

A script or a language model can play a game one month at a time. The game is kept in a folder, so take as long as you like.
First see [what you need](README.md#what-you-need).

## The loop

```
python scripts/play_without_window.py new out/mygame out/Forge_Test --nation 73
python scripts/play_without_window.py show out/mygame
python scripts/play_without_window.py act out/mygame orders.json
python scripts/play_without_window.py end out/mygame
```

`out/Forge_Test` stands for a map folder made by the map maker. Repeat `show`, `act` and `end` each month.

| Step | What it does | Options |
|---|---|---|
| `new` | Starts a game against the computer. `out/mygame` must be new or empty | `--nation ID` (default 60, Middle Age Ulm; repeat to play several), `--level`, `--goal conquest` or `thrones` |
| `show` | Prints what you know, as Markdown | `--json` for `{"state": ..., "options": ...}`, `--nation ID` |
| `act` | Gives orders from a file, or from standard input with `-` | `--nation ID` |
| `end` | Hosts the month. Prints battles and refused orders | `--rounds` for battles round by round |

`options` lists what each commander `can` do, with targets and prices, and under `cannot` why not.

## Orders

Orders are a JSON list. `do` names the order:

```json
[{"do": "move", "who": 45, "to": 12},
 {"do": "hire", "at": 44, "troops": {"67": 10}},
 {"do": "study", "schools": ["Evocation"]}]
```

- `who` is a commander's id or name. `to` and `at` are a province's number or name. `troops` maps unit type ids to counts.
- Each order is answered on its own. One that fails changes nothing, says why, and does not stop the others. `act` then exits with code 1.
- You can add orders until `end`.

`help` lists every order. `help --json` gives a JSON Schema, and `help --tool` a tool definition for a language model.

```
python scripts/play_without_window.py help
```

## Whole games in Python

A player is any object with `turn(view)`, and optionally `learn(me, battles, refused)`.
Pass it to `play` in [`play_without_window.py`](../../claudeminions/dominions/play_without_window.py).
[`simple_player.py`](../../claudeminions/bot/simple_player.py) is a small example that knows Middle Age Ulm.

To seat scripted rivals, use `Match.create(..., bots=[...])` in [`hosted_game.py`](../../claudeminions/dominions/hosted_game.py),
with names from [`temperament.py`](../../claudeminions/bot/decisions/temperament.py).

The same script runs the example player and prints any battle blow by blow:

```
python scripts/play_without_window.py play out/Forge_Test --turns 20 --out out/games
python scripts/play_without_window.py battles out/games --turn 12
```
