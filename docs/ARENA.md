# The arena

The real Dominions 6 plays our maps, computer against computer, with no window. We use it for two things:
watching a war spread over a painted map, and checking whether the starts are fair in practice.

```
python scripts/arena.py war  --seed 7 --turns 30 --out wars/seven     # replay.json, replay.gif, the story
python scripts/arena.py fair --seed 7 --games 12 --out wars/seven     # are the starts equal?
python scripts/arena.py score wars/seven wars/eight                   # does our balance score predict the games?
```

Checked with game version 6.40 on this PC (16 cores, 15 GB).

## How a game is run

- Each game lives in a throwaway profile. The user's own saves are only read, never written.
- **The game will not host turns without a human seat.** An all-computer game is created, then every turn ends in
  "Game Over!". So one seat is a copy of a pretender the user made (Middle Age Ulm). It never gives orders.
- That seat is parked on an extra five-province plane with no way in or out, and left out of all results.
  So Ulm itself cannot be tested, and only Middle Age nations can.
- `#specstart` lines fix who starts where. The game honours them, and every run checks that it did.
- Winning by thrones is switched off, so games run their full length. Random events are set to rare.
- `--noundercaves` stops the game from adding its own cave plane under ours.
- The game has no switch for its dice, so the same setup gives a different war each time.
- We host one turn per run of the game. The alternative, its network server, was not tried: it opens a port and
  could raise a firewall prompt.

## Where the numbers come from

| What | Source | Trust |
|---|---|---|
| Provinces, income, army, forts, gems, research, dominion, throne points | `scores.html`, written by `--scoredump` | The game's own count |
| Battles, throne claims | The `-d` debug log | The game's own report |
| Who owns each province | The arena's own save (`pforge/arena/save.py`) | Read directly, then checked against the score page every turn |
| The same, if the save cannot be read | Rebuilt from the battles in the log | Labelled "reconstructed" |

**The save reader** works on numbers that are stored plainly. Text in saves is masked, so it is left alone. The layout
is undocumented and was worked out by comparing our own games with the log. The reader opens only the host's save of a
game the arena made, only version stamp 641, and gives nothing back if a single province does not match our map.
Forts, armies and claimed thrones per province are not read.

**Rebuilding from battles alone** misses land that changes hands without a fight, and the error stays until the next
battle there. That is why it is only the fallback.

## The replay

`pforge.arena.replay.war(world, progress)` plays a war and returns this. `build` does the same for a finished game.

| Key | Meaning |
|---|---|
| `source`, `exact`, `note` | `exact` is true only if every turn's owners were read from the save and match the score page |
| `players` | `id`, `nation`, `colour`, `start: [plane, province]` |
| `turns[].turn`, `season`, `summary` | The first entry is turn 1, with only capitals. The season assumes turn 1 is Early Spring |
| `turns[].owners` | `[plane, province, player id]`, changes only; -1 is nobody |
| `turns[].stats` | Player id to the score page numbers |
| `turns[].events` | `kind` (battle, throne, throne_lost, eliminated), `plane`, `province`, `players`, `text` |
| `turns[].mismatch` | Player id to the difference from the game's count; empty when all is well |
| `story` | Sentences filled in from the numbers above |

Planes and provinces are 0-based positions in `world.planes[plane].provinces`.
`save_gif(replay, world, path)` draws the war over the map.

## Measuring fairness

With four players, each set of four games is a Latin square: every nation plays every start once, which cancels nation
strength out. A start's result is its owner's income, averaged over the last five turns, as a percentage above or
below that game's average player. The interval covers all starts at once with 95% confidence. When it is too wide the
answer is "not enough games to tell", with a rough guess at how many would be.

### What we measured (22 December 2026)

This was the first, small round. The larger planned test, on the maps people really get, is in
[BALANCE_TEST.md](BALANCE_TEST.md): there the starts came out nearly even.

Eight worlds, four Middle Age nations (Man, Arcoscephale, Abysia, Pythium), 25 turns, 12 games each, normal AI, one
candidate map per world. Effects are income compared with the average player, in start order.

| World | Effects (%) | Interval | Verdict |
|---|---|---|---|
| 7 (old set) | +1, -2, -23, +24 | ±24 | start 4 stronger |
| 14 (old set) | -3, -1, +5, -1 | ±19 | not enough games to tell |
| 3 (old set) | +11, -1, +9, -18 | ±25 | not enough games to tell |
| 10 (old set) | -12, +37, -46, +20 | ±29 | start 2 stronger, start 3 weaker |
| 24 | +31, -24, -11, +4 | ±26 | start 1 stronger (8 games counted) |
| 5 | -22, +28, -20, +13 | ±26 | start 2 stronger |
| 12 | +21, -27, +9, -3 | ±26 | start 2 weaker |
| 9 | +1, +11, +25, -37 | ±20 | start 3 stronger, start 4 weaker |

- **The test can find an unfair start.** On a world sabotaged on purpose (start 1 scored 0.41 by the forge) the arena
  called start 1 weaker, at -37% ±30, from 11 finished games.
- **Our balance score did not predict the games.** On the second set r = -0.30 (95% interval -0.73 to +0.30, 16 starts).
  The forge had already evened out what it measures (scores 0.94 to 1.07), so there was little left to correlate.
  This does not show that the score is useless. It shows that maps it calls even can still play unevenly.
- **Distance to rivals is a lead, not a finding.** We noticed it in the first set, then tested it on the second.
  By income r = +0.38 (-0.22 to +0.77): not confirmed. By provinces r = +0.58 (+0.04 to +0.86).
- **Only the second set can be compared with the forge's numbers.** The generator changed while the first set was being
  played, so the predictions rebuilt afterwards belong to different maps. The first set's own results still stand.
- **Do not read this as "most maps are unfair".** The second set was picked for its uneven distances between capitals,
  and all eight worlds were made without choosing the best of several candidates.
- Computer players, four nations and 25 turns only. People may play the same starts differently.

About 12 games find a gap of 25% or so. Smaller gaps need many more: the arena guessed 44 to 80 for the undecided worlds.
Use 25 turns or so. Very short games look fair only because nothing has happened yet.

**Speed.** Three games at once: about 2 seconds a turn at the start, 5 by turn 25, 99 seconds a game, and 7 to 9
minutes for 12 games. Each game peaks at about 350 to 460 MB.

**Save reader.** In the second set 46 of 47 finished games had every turn's owners read from the save and matching the
score page. In the other, one save was refused as unclear and that turn was rebuilt from battles.

**Early endings.** A game can declare itself over early. In the two cases with full logs, a random event had wiped out the
dominion in the parked seat's only province, its god died, and no human was left. The seat now has five provinces to
spread to. One older game stopped with an error at turn 16 instead, and that is still unexplained. The arena reports the
game's last lines, leaves the incomplete set out, and fills the gap if you run it again.

## Scripted moves

- **Order files (`.2h`): not possible within our rules.** Changing any single byte of one makes the game reject it as
  corrupted. Its closing check matches none of the usual checksums. The game also has a "CD key violation" message for
  order files. We cannot show that this is only an accident check, so we stopped there and wrote no orders.
- **No official command gives a unit a move order.** The event command `#order` only offers choices to a player.
- **Starting positions work.** `#setland`, `#owner`, `#commander` and `#units` in the map file set who holds what, and
  with which army, on turn 1. Tested headless.
- **Scripted invasions work.** An event in a mod can make a nation's troops appear in a province on a chosen turn; they
  fight, and take it. Tested headless. `#req_land` did not limit our test event to one province, so aiming needs
  another marker, which has not been built.
- Both stage a scenario in advance. Neither lets a bot react to the game turn by turn.
