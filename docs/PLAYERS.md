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

- `view.orders` is the order file. To look: `commanders`, `units`, `provinces`, `gold`, `gems`, `research`, `treasury`,
  `rituals`, `spells`, `levels(c)`, `worn(c)`, `afflictions(unit)`. To act: `order(c, what, target)`, `hire`, `defend`,
  `build`, `study(first, next, ...)`, `cast(c, spell, target)`, `forge(c, item)`, `empower`, `equip`, `give_gems`, `bid`,
  `message`, `offer_peace`, and `do(c, what, target)` for special orders such as `CLAIM_THRONE` or `ASSASSINATE`.
- `view.orders.why_not(c, what)` says in words why a commander may not do something, or nothing if they may.
- For battle: `join(c, troops, squad)`, `deploy(c, squad, "hold and attack", "cavalry", "line", x=5)`, `stand(c, ...)` and
  `script(c, ["hold", spell_number, "cast"])`.
- `view.reports[province]` is everything the player may know about a province, with `scouted` for the enemy units the game
  reports there. `view.holders` is just the owners.
- `view.news` holds the month's messages, `view.scores` the income and score graphs, `view.companies` the mercenaries,
  `view.treaties` and `view.enchantments` the rest.
- `view.links`, `view.borders`, `view.names` and `view.mine` are the map, and `view.near(province)` the neighbours an army can
  walk to this month. Rivers and mountain passes are closed for much of the year.

It knows only what a person at the screen could know. That takes care, because a turn file holds more than the game
shows. **[TURN_CHECKLIST.md](TURN_CHECKLIST.md) lists every piece of information and every order a player has, what we
cover, and what must stay hidden.** Use `view`, and do not read the turn file yourself.

## The example player

It offers peace to everyone it meets, names a prophet and claims thrones, hires infantry and mercenaries, has its smiths build
clockwork soldiers and lead them, attacks what the scouting reports say it can beat, guards its border and builds forts.

In eight test games of 16 turns on one map against normal computer players it ended with 8 to 16 provinces, 12.5 on average.
The version before it averaged 9.8 over five games. So few games on one map show a direction, not an exact gain. It is still a
beginner: it leaves 1,000 to 3,600 gold unspent.

## Fair play

- **Where the rules come from.** Prices, spells, items and who may do what are read from the installed `Dominions6.exe`
  (`pforge/players/gamedata.py`, read only), so any nation can be played and a game update brings its own numbers. If
  an update moves the tables, reading stops with an error instead of guessing.
- The game drops moves that are not legal and orders the commander may not do. It does **not** check every price: it
  believes the order file. So every paid order takes the real price from the treasury in the same step.
- The game has its own cheat check, which reports gold that appears from nowhere. It stays on, and every report is
  kept in the diary. There were none in the test games.
- The number in each file that says which copy of the game wrote it is never changed.
- Whole games have only been played as Middle Age Ulm, because that is the only saved pretender here.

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
