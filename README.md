# claudeminions

Programs for [Dominions 6](https://www.illwinter.com/dom6/index.html), the fantasy strategy game by Illwinter: a bot that plays it, a map maker, and new ways to play along.

![A world made by the map maker](docs/images/world.jpg)

| | What it does | Read |
| --- | --- | --- |
| **The bot** | Plays a nation by writing real turn files. The work now goes into its first year: taking land quickly without wasting soldiers. | [docs/bot](docs/bot/README.md) |
| **The map maker** | Makes a world to your settings, and checks on paper that no start is much worse than the others. | [docs/map-maker](docs/map-maker/README.md) |
| **Ways to play** | Dominions as a text adventure, a nation shared by several people, wars between AIs, or a program of your own at the controls. | [docs/playing](docs/playing/README.md) |
| **How the game works** | Battle rules, orders and file formats, as far as we could check them. | [docs/dominions](docs/dominions/README.md) |

Everything runs on your own computer. The map maker works by itself; the rest needs your own copy of Dominions 6 and was written for Windows. It runs on Linux too, except that battles cannot be recorded there; `scripts/set_up_tree.sh` sets it up with [uv](https://docs.astral.sh/uv/).

## Start

1. Install [Python](https://www.python.org/downloads/) 3.11 or newer.
2. Double-click `setup.bat` once. It downloads three libraries, about 70 MB.
3. Double-click `map-maker.bat`. The map maker opens in your browser.

For the text adventure, run `map-maker.bat adventure`.

## What is where

```
claudeminions/
  bot/             the bot: questions it asks about a turn, decisions it takes
  bot_lab/         measuring the bot, and trying out changes
  battles/         reading, replaying, staging and forecasting battles
  dominions/       the game itself: running it, its files, its rules
  map_maker/       building, judging and painting worlds
  text_adventure/  Dominions told as a story
  court/           several people, one nation
  ai_wars/         the game's own AIs against each other
  recap/           a page that retells a game you played
scripts/           commands to run; each explains itself with --help
plugins/           examples of adding to the map maker
tests/             in the same folders as the code
docs/              start at any README
```

## Work on it

```
pip install -e ".[dev]"
python -m pytest -m "not game"
```

Tests marked `game` start the installed copy of Dominions 6.

This is a fan project. It is not connected to Illwinter, and contains none of the game's files.
