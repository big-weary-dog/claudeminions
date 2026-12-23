# Scripted players and battle breakdowns

A Python player can play Dominions 6 with no window: it reads its turn file, writes an order file, and the game's own
text mode checks and hosts it. A turn takes 2 to 4 seconds. Every battle can then be read blow by blow.

```
python scripts/players.py play out/Forge_Test --turns 20 --out out/headless
python scripts/players.py battles out/headless --turn 12
python scripts/players.py battles some/log.txt --short
```

`play` starts a new game against the computer in a throwaway profile. Your own saves are never touched. It needs one
saved Middle Age Ulm pretender, like the arena. `--out` keeps each turn's files, log and a diary.

## Writing your own player

`pforge/players/captain.py` is a small example. A player is any object with `turn(view)`, and optionally
`learn(me, battles, refused)` to hear what happened. Pass it to `pforge.players.headless.play(..., player=...)`.

- `view.orders` is the order file: `commanders`, `units`, `provinces`, `gold`, `army(c)`, `assign(c, troops)`,
  `order(c, what, target)` and `hire(province, commanders, troops)`.
- `view.links`, `view.mine`, `view.holders` and `view.strangers` are the map and what the player can see.

It gets only its own turn file, never the host's, so it knows what a person at the screen would know.

## What can be ordered

| Works, tested by hosting | Not worked out yet |
|---|---|
| Move and attack, defend, research | Spells, rituals, forging, research goals |
| Put garrison troops under a commander | Moving troops between commanders, battle placement and orders |
| Hire commanders and troops | Province defence, building forts, temples and labs |

The example player is a beginner. It hires infantry, attacks what it thinks it can beat and remembers what beat it. In
thirteen test games of 16 or 18 turns on one map against normal computer players it ended with 6 to 11 provinces. It cannot
spend most of its gold, because infantry is limited by resources.

## Fair play

- The game drops moves and hires that are not legal. It does **not** check prices: it believes the price in the order
  file. So `hire` uses only prices the game wrote itself, takes them from the treasury, and refuses anything unknown.
- The game has its own cheat check, which reports gold that appears from nowhere. It stays on, and every report is
  kept in the diary. There were none in the test games.
- The number in each file that says which copy of the game wrote it is never changed.
- Only Middle Age Ulm's prices are known so far. Order files for other nations can be read, but not hire.

## Battle breakdowns

From the log the game writes with `-d`: both sides' health each round, who struck whom with what, volleys, spells,
every death with what killed it, squads that broke, armies that routed, and who fled. The game names a unit as it dies on
the line after the blow, so kills are exact.

With the turn file from the same hosting, sides and starting numbers of the player's own battles are exact too. With a
log alone, sides are worked out from who hits whom and which side lost health. We checked that against five new
games where the truth was known: 2,043 deaths on the right side, none on the wrong one, and 393 (16%) left open because
the clues were not clear enough. Those are listed as unclear.

- Hit rolls, damage rolls and hit places are **not** in this log. Only the game window's battle replay shows them.
- Battles hosted without a kept log cannot be broken down afterwards. That includes the first 19 turns of `forgewar`.
- A monster type shows as "monster 50" until one of them has been named in a log of the same game.
