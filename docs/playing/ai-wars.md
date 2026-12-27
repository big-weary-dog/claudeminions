# AI wars

The real Dominions 6 plays a generated map, computer against computer, with no window. Use it to watch a war spread over a painted map,
or to check whether the starts are fair in practice. See [what you need](README.md#what-you-need) first.

```
python scripts/play_ai_war.py war  --seed 7 --turns 30 --out out/wars/seven
python scripts/play_ai_war.py fair --seed 7 --games 12 --out out/wars/seven
python scripts/play_ai_war.py score out/wars/seven out/wars/eight
```

| Command | What it does |
|---|---|
| `war` | Plays one war and writes `replay.json`, `replay.gif` and the story |
| `fair` | Plays every nation from every start and says whether the starts are equal. Run it again with the same `--out` to carry on |
| `score` | Checks whether the map maker's balance numbers predict finished `fair` runs |

`war` and `fair` take `--seed`, `--players` (4), `--provinces` per player (12), `--turns` and `--underworld`.
`fair` also takes `--games` and `--at-once` (at most 3). `score` takes `--metric`: `income`, `provinces` or `army`.

The map maker's app can also play one war on the map in front of you.

## How a game is run

- Only Middle Age nations can play.
- The game will not host turns without a human player. So one seat is a copy of your Ulm pretender, which gives no orders.
  It sits on a small extra plane that nobody can reach, and is left out of the results. So Ulm itself cannot be tested.
- Winning by thrones is off, so games run their full length. Random events are rare.
- The game has no switch for its dice. The same setup gives a different war each time.

## Where the numbers come from

- Province counts, income, army and the other totals come from the game's own score page.
- Battles and throne claims come from the game's debug log.
- Who owns each province is read from the save of the hosted game, and checked against the score page every turn.
  The reader knows game version 6.40 only.
- If a save cannot be read, owners are rebuilt from the battles, and the replay says so. That misses land that changes hands without a fight.

## The replay

`war(world, progress)` in [`war_replay.py`](../../claudeminions/ai_wars/war_replay.py) plays a war and returns this. `build` does the same for a finished game.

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

Games come in sets. In each set every nation plays every start once, which cancels out how strong the nations are.
A start's result is its income over the last five turns, compared with the average player of that game.
When the games are too few to tell, it says so and guesses how many are needed.

About 12 games find a gap of 25% or so. Use 25 turns or more. These are computer players: people may play the same starts differently.

What we measured is in [how fair the maps are](../map-maker/fairness.md).
