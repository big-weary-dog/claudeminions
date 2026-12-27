# The Court: one nation, many players

Up to twelve people share one nation. Each plays a person in it. The steward, a bot, runs whatever nobody holds, and gives orders for those who do not.

## Play

```
python scripts/play_without_window.py court
```

It makes a world, lets the steward rule alone for three months so that there are commanders to go round, and opens a page.
See [what you need](README.md#what-you-need) first.

- Every browser tab is another player. A tab's address is that player's key: keep it to come back.
- The page is open to this PC only.
- A month passes when everyone is ready, or when a ready player ends it and at least half are ready.

| Option | What it does | Default |
|---|---|---|
| `--folder` | Where the court is kept. It goes on if one is there | `out/court` |
| `--map` | A map folder | A new world |
| `--nation`, `--level` | The nation's id, the AI's strength | 60 (Ulm), `normal` |
| `--alone` | Months the steward rules before anyone arrives | 3 |
| `--port`, `--no-browser` | Port of the page, keep the browser shut | 8780 |

## How it goes

1. **Captain.** You begin with a commander or two and hire soldiers where they stand. Deeds bring renown, and renown brings more commanders.
2. **Noble.** A noble needs a fort. A new fort goes to whoever took it, or else to the captain with the most renown.
   A noble gets the lands around it and most of their gold, and may give lands, gold and commanders to others.
3. **Claims.** Anyone may claim another's land, with a speech. The holder yields or stands, and others take sides.
   At the end of the month it is settled by the court, where voices count by renown, or by arms: the game fights it out with copies of both retinues.
   Nobody dies, but the loser loses renown, and the land if they held it. A settled land is left alone for six months.
4. **Calls to arms.** Anyone may call others to take a land that is not ours. All see who marches and the odds,
   and the crown's host joins when that makes the odds good.

The crown holds the capital, the gems, research and letters abroad.

## The code

It is in [`claudeminions/court`](../../claudeminions/court). A new way to quarrel or share power is a new file in `rules/` and a line in `table.py`.
[`test_court.py`](../../tests/court/test_court.py) checks which parts may use which.
