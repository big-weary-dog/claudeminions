# The bot

A Python player for Dominions 6. It runs without the game's window: it reads its turn file, writes an order file, and the game checks and hosts the month.

## One month

1. **Read.** `claudeminions/dominions/month_view.py` builds a `View`: only what a person at the screen could know ([what a player has](../dominions/turn-checklist.md)).
2. **Ask.** [Questions](modules.md#questions) answer plain things about that view: who stands there, how far an army gets, whether we would win.
3. **Decide.** [Decisions](modules.md#decisions) choose, one module each, by those answers and by the bot's temperament.
4. **Order.** `claudeminions/bot/bot_player.py` runs the decisions in a fixed order: garrisons, research, talk, prophets and thrones, mercenaries, leaders, merging small armies, buildings, magic, attacks, the prophet of month 1, idle commanders, recruiting. Every order goes through `Month.do`.
5. **Learn.** After the month is hosted, the bot reads the battles and remembers who stood where and who beat whom.

```
turn file -> View -> questions -> decisions -> Month.do -> order file
                                     ^                        |
                                     +-- memory <- battles <--+
```

A layer uses only the layers below it. A question gives no orders and remembers nothing. A decision is a part that can be [swapped for another version](trying-changes.md).

## Temperaments

`claudeminions/bot/decisions/temperament.py` has six rivals: raider, turtle, sage, schemer, zealot and reveller. Two bots of one temperament still differ a little. A seventh, the steward, runs a person's own nation: it writes to nobody and starts no war by itself.

## Your own player

To play a month at a time from any program, or to write a player of your own, see [Playing from a program](../playing/from-a-program.md).

## Read on

| Page | What is in it |
|---|---|
| [modules.md](modules.md) | Which module answers what |
| [trying-changes.md](trying-changes.md) | The swappable parts, and how to test a change |
| [measures.md](measures.md) | How we tell whether the bot plays well |
| [findings.md](findings.md) | What experiments taught |
| [baseline.md](baseline.md) | Where the bot loses lands, and what to try next |
| [paper-campaign.md](paper-campaign.md) | A year of expansion without the game |
| [How Dominions works](../dominions/README.md) | Game files, battle rules, the turn checklist |
