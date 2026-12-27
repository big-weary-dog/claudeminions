# Dominions Text Adventure Edition

You are a god. A steward recruits, builds, researches and leads your armies. People come to you when something needs a god:
a captain who wants to attack too early, a neighbour's herald, a treasurer with too much gold.
You answer, and the real game hosts the month.

## Start

```
map-maker.bat adventure
```

A page opens in your browser, with a terminal and a map. See [what you need](README.md#what-you-need) first.

| Option | What it does | Default |
|---|---|---|
| `--map FOLDER` | Play on a map you made | A new world for four players |
| `--games FOLDER` | Where your tales are kept | `out/adventures` |
| `--port N` | Port of the page | 8770 |
| `--no-browser` | Do not open the browser | |

You pick a people and how fierce the other gods are. Some rivals are the game's own AI. Others are scripted, each with its own temperament.
Any Middle Age people that lives on land can be played.

## Each month

People bring matters that are true in your game. Answer with a number. An answer gives real orders, or changes what the steward does for some months.
You can also type:

| Command | Effect |
|---|---|
| `end` | Leave the rest to the steward and let the month pass |
| `wait N` | Let up to N months pass, unless something happens |
| `first X` | Set what comes first: `balance`, `expand`, `build`, `study`, `guard` or `war` |
| `take X` | Send the armies to take province X when they can win there |
| `attack X`, `hire N X`, `study X` | Give an order yourself. The steward works around it |
| `undo` | Forget what you ordered this month |
| `look`, `map`, `army`, `news`, `battles`, `orders` | See how things stand |
| `menu` | Leave the tale. It is kept |
| `help` | List the commands |

The steward starts no war with another god unless you choose it, but it fights back. The steward is a script, with no language model.

## Other views

- **Orders:** everything that will be sent this month, with the odds of each attack. Cancel, change or add any order.
- **Armies:** who stands where. Place squads on the field and write battle scripts.
- **Battles:** a 3D replay and how each type of unit did. The last 36 months with battles are kept.

On Windows with game build 27060954, battles are recorded while the game works them out, by reading the memory of the game it started.
Otherwise the replay is rebuilt from the battle log by the game's [battle rules](../dominions/battle-rules.md). That is a guess, and the page says so.

## Adding matters

Each matter is one short function in [`scenes.py`](../../claudeminions/text_adventure/scenes.py).
