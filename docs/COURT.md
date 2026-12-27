# The Court: one nation, many players

Several people share one Dominions nation. Everyone plays a person in it. The steward, our own bot, runs whatever nobody holds or gives orders for.

## How it goes

1. **Captain.** You begin with one commander, or two when there are enough, and hire soldiers where they stand. Deeds bring renown, and
   renown brings more commanders. The crown hires for anyone who has none.
2. **Noble.** A noble needs a fort. When the nation has one besides the capital, it goes to whoever took it, or else to the captain with the most
   renown. The lands around it come with it. A noble gets most of their gold, recruits there, and may give lands, gold and commanders to others.
3. **Conflict.** Anyone may claim another's land, with a speech. The holder yields or stands. The others speak for one side. The claim is settled
   at the end of the month, by the court (voices count by renown) or by arms: then Dominions itself fights it out with copies of both retinues. Nobody
   dies in the real war of it, but the loser loses renown, and the land if it was theirs. A noble without a fort is a captain again.

A settled land is left alone for six months.

Anyone may also **call the court to arms** against a land that is not ours. Everybody sees who marches there and how the odds stand together, and the
crown's own host comes along when that makes them good. Soldiers you hired are yours; the others that wait in a place are shared out, half of them to the
crown if its marshal stands there.

The crown holds the capital, the gems, research and letters abroad.

## Playing

```
python scripts/players.py court
```

It makes a world, lets the steward rule alone for three months (`--alone`) so that there are commanders to go round, and opens a page. Every tab of the
browser is another player, and the address of a tab is that player's key: keep it to come back. The court listens to this PC only. A month passes when
everyone is ready, or when one of those who are ready ends it and at least half are. It is kept in `out/court`; `--folder` keeps several.

## The parts

| Part | What it knows | What it may use |
|---|---|---|
| `state.py` | people, holdings, claims, speeches, and how they are saved | nothing |
| `facts.py` | the nation this month in plain numbers | nothing |
| `rules/roles.py` | who gets commanders and lands, who rises and falls | state, facts |
| `rules/purse.py` | who gets how much gold | state, facts |
| `rules/claims.py` | claims, voices and how they are settled | state, facts |
| `rules/ranks.py` | whose the waiting soldiers are | state, facts |
| `rules/calls.py` | calls to arms, and who marches | state, facts |
| `rules/rights.py` | who may give which order | state, facts |
| `voice.py` | how the chronicle words things | nothing |
| `realm.py` | the only part that knows Dominions: reads facts, gives orders, hosts, stages private wars | `pforge.players`, state, facts |
| `table.py` | the order of a month, and what each player may see | rules, voice, realm, state |
| `server.py`, `static/` | seats and pages | table, realm, `pforge.web`, and the map and worlds of `pforge.adventure` |

A new sort of conflict or a new way to share out power is a new file in `rules/` and a line in `table.py`. `tests/test_court.py` fails when a part
uses one that it may not.
