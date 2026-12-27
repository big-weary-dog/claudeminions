# Where the bot loses lands

Measured on 27 December 2026: 24 games of a year, six nations in each, all played by our bot. The measures are explained in [measures.md](measures.md).

**All of this is provisional.** The right yardstick is a MapNuke map with 24 lands for each player. Both kinds here are our own maps, and every figure names its kind:

- **bench**: 16 lands for each nation, 12 games.
- **roomy**: the same settings, nations and seeds with 24 lands, 12 games. Made with `python -m claudeminions make-map --config out/bench/bench_a.settings.json --name roomy_a --provinces-per-player 24 --out out/bench`, and the same for b and c.

## Lands by month

Lands at the start of the month; ± is two standard errors, by start.

| | 4 | 7 | 10 | 13 |
|---|---|---|---|---|
| Strong opening | 3 | 7 | 14 | 20 |
| bench, all | 2.4 | 5.4 ± 0.3 | 8.5 | 10.2 ± 0.4 |
| bench, top half | 2.5 | 5.5 ± 0.5 | 9.0 | 10.9 ± 0.7 |
| roomy, all | 2.4 | 5.4 ± 0.3 | 9.0 | 12.4 ± 0.5 |
| roomy, top half | 2.5 | 5.7 ± 0.3 | 9.8 | 13.5 ± 0.8 |

- About four fifths of the gap to a strong opening opens after month 6.
- The bot rarely loses: 92% of attacks on independents won on bench, 91% on roomy, and at most 0.1 lands a nation lost again. It attacks too seldom: 9.9 times a year on bench, 12.6 on roomy.

## Causes

"Seen" was counted in the games. "Guess" was worked out from them and not played. The sizes overlap, so they do not add up.

| Cause | Size | How sure | Module |
|---|---|---|---|
| 1. Bench maps run out of room | 2.2 ± 0.6 lands by month 13, all after month 9 | Fairly: seen, roomy against bench | none, it is the map |
| 2. Armies stand behind the front | Idle time seen; at most 3 to 4 lands, a guess | Idle time sure, lands unknown | `march_range.py`, `army_moves.py` |
| 3. Weak nations get little fighting strength for their gold | Goes with final lands: correlation 0.67 bench, 0.44 roomy, 18 nations | Medium: not a proof of cause | `choose_soldiers.py` |
| 4. Armies larger than needed | 0.5 to 1.5 lands, a guess | Weak | `choose_attacks.py` |
| 5. Gold saved for the second fort | Gold seen; at most 3 lands, probably far less | Lands unknown | `building.py`, `budget.py` |

**2. Behind the front.** Share of army-months with no free land next door: bench 22% in months 7 to 9 and 44% in 10 to 12; roomy 12% and 30%. Most stand one step from the front, a third to a half in the capital. An army marches one land a month, whoever is in it.
- bench_b seed 3, Arcoscephale, month 9: 111 men in land 31 march to meet others for land 10.
- roomy_c seed 3, Pythium, month 10: 103 men in land 102 march for land 133.

**3. Strength for the gold.** Fighting worth per gold of the soldiers sent, months 1 to 8, both kinds of map: Arcoscephale 1.7, Caelum 1.9, Bandar Log 2.5, against Ulm 8.1, C'tis 8.0, Jotunheim 7.6. Worth is our own measure and hardly counts flight.
- Arcoscephale buys Peltasts (worth 36, 10 gold, 5 iron) and Cardaces (20, 10, 8), hardly any Hoplites (88, 13, 31). Iron is short, and Peltasts do give the most for it; Cardaces do not.
- Caelum buys Spire Horn Warriors (19, 10, 7), hardly any Iceclads (101, 15, 40). It uses up its iron and both give the same for it, so a better buyer may not help here.
- Not every weak nation fits: Machaka's army is strong, but it spends about 170 gold a month on mages in months 1 to 6.

**4. Larger than needed.** Half the men would still have had a 70% chance in 88 of 333 attacks by one army on bench and 130 of 437 on roomy. Some of that is wanted safety.
- bench_b seed 2, Shinuyama, month 2: 96 men take land 65; half had a 94% chance.
- roomy_a seed 3, Nidavangr, month 8: 100 men take land 26; half had a 93% chance.

**5. The second fort.** In months 7 to 12 a nation spends about 1,990 gold on buildings on bench and 3,120 on soldiers; on roomy 1,890 and 3,420.
- bench_b seed 3, Arcoscephale, month 6: 1,000 of 1,288 gold on a building, 97 on soldiers, with 4 lands.
- roomy_a seed 1, Ulm, month 7: 1,000 of 1,190 gold, 90 on soldiers, with 3 lands.

**Lesser: the early pace.** In month 3 the only army goes home for recruits: 0.58 attacks, against 0.85 in month 2. About 0.3 lands, a guess. On bench_b seed 1, Mictlan's 70 men did so in month 3 beside a land they had a 90% chance to take.

**Not a cause: waiting for others.** `waiting=go` against today's bot, bench, 12 starts: -0.1 ± 0.6 lands. It cut waiting little, because most waiting armies are not strong enough alone.

## Nations

Lands after a year. Bench is 104 games but only 5 starts for each nation, roomy 4 starts, so a difference of one land says little.

| Nation | bench | roomy | Nation | bench | roomy |
|---|---|---|---|---|---|
| Ashdod | 12.6 | 13.2 | T'ien Ch'i | 9.8 | 13.0 |
| Jotunheim | 12.6 | 13.8 | Bandar Log | 9.6 | 10.8 |
| Ulm | 12.3 | 14.2 | C'tis | 9.6 | 14.2 |
| Man | 11.5 | 15.5 | Mictlan | 9.3 | 14.0 |
| Shinuyama | 11.1 | 12.5 | Marignon | 9.0 | 12.2 |
| Abysia | 11.0 | 13.5 | Machaka | 8.8 | 9.8 |
| Nidavangr | 10.9 | 14.8 | Caelum | 8.6 | 9.5 |
| Pythium | 10.3 | 9.5 | Pyrène | 8.5 | 11.2 |
| Pangaea | 10.1 | 14.2 | Arcoscephale | 7.1 | 7.5 |

## Caelum's flight

Months 2 to 12, four games of each kind. Reach is worked out, not played: every army counts as flying, and a likely win is 70%.

| Months | bench | roomy |
|---|---|---|
| In all | 44 | 44 |
| No attack, with 8 or more men idle | 16 | 16 |
| ... and a likely win in flying range | 11 | 11 |
| ... of these also next door | 6 | 8 |
| ... of these only by air | 5 | 3 |

So flight alone opens about one more attack a game. More often a likely win lay next door and was not taken. On bench_a seed 3, month 7, 57 men sat in land 82 with lands 54 and 72 in range, each needing about 55.

## What to try

Each against today's bot, 12 starts, on MapNuke maps with 24 lands for each player. The win rules are proposals, to be fixed before playing.

| Cause | Change | Win rule |
|---|---|---|
| 2 | `marching=full` | `--win top=1.0 --keep armies=0.3` |
| 3 | `buyer=party` | `--win lands=0.7 --keep armies=0.3` |
| 4 | `groups=choosy` | `--win lands=0.7 --keep armies=0.3` |
| 5 | `fort_month=10 fort_lands=12` | `--win lands=0.7 --keep mages=1` |
