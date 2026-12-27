# Where the bot loses lands

Measured on 27 December 2026: 24 games of a year, six nations in each, all played by our bot. The measures are explained in [measures.md](measures.md).

**Nothing here decides anything yet.** Both kinds of map are our own, and the owner says our own maps are unusually hard. The yardstick is MapNuke maps made with our standard settings, 24 lands for each player. Until the figures are repeated there, they are only leads.

- **bench**: 16 lands for each nation. Maps bench_a, b and c.
- **roomy**: the same with 24 lands. Maps roomy_a, b and c.

Each map was played with game seeds 1 to 4, so 12 games of each kind, with the same nations in the same games. Below, "seed" is the game seed. This makes bench_a again:

`python -m claudeminions make-map --name bench_a --seed 1 --players 6 --provinces-per-player 16 --candidates 2 --province-px 90 --no-winter --out out/bench`

Maps b and c have map seeds 2 and 3; roomy has `--provinces-per-player 24`.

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
- The bot picks easy fights: it won 92% of its attacks on independents on bench and 91% on roomy. That does not say that it fights well, or that it was right about the attacks it refused. A nation lost at most 0.1 lands again. It attacks too seldom: 9.9 times a year on bench, 12.6 on roomy.

## Causes

"Seen" was counted in the games. "Guess" was worked out from them and not played. The sizes overlap, so they do not add up. Every chance to win is what the bot believed. That is [right on average for the attacks it chooses](findings.md#is-the-stated-chance-honest) and untested for the others, such as attacks with half the men.

| Cause | Size | How sure | Module |
|---|---|---|---|
| 1. Bench maps run out of room | 0.5 lands by month 10, 2.2 ± 0.6 by month 13; nothing up to month 9 | Fairly: seen, roomy against bench | none, it is the map |
| 2. Armies stand behind the front | Idle time seen; at most 3 to 4 lands, a guess | Idle time sure, lands unknown | `march_range.py`, `army_moves.py` |
| 3. Weak nations get little fighting strength for their gold | Goes with final lands: correlation 0.43 bench, 0.38 roomy, 18 nations | Weak: chance could give as much | `choose_soldiers.py` |
| 4. Armies larger than needed | 0.5 to 1.5 lands, a guess | Weak | `choose_attacks.py` |
| 5. Gold saved for the second fort | Gold seen; at most 3 lands, probably far less | Lands unknown | `building.py`, `budget.py` |

**2. Behind the front.** Share of army-months with no free land next door: bench 22% in months 7 to 9 and 44% in 10 to 12; roomy 12% and 30%. Most stand one step from the front, a third to a half in the capital. An army marches one land a month, whoever is in it.
- bench_b seed 3, Arcoscephale, month 9: 111 men in land 31 march to meet others for land 10.
- roomy_c seed 3, Pythium, month 10: 103 men in land 102 march for land 133.

**3. Strength for the gold.** Fighting worth per gold of the soldiers sent, months 1 to 8, both kinds of map: Caelum 2.0, Arcoscephale 2.4, Mictlan 3.0, against Ulm 9.3, C'tis 8.0, Jotunheim and Pythium 7.6. A rider or a crew counts as one buy together with its mount; leaders are left out. Worth is our own measure and hardly counts flight or trampling.
- Arcoscephale sends mostly Peltasts (worth 36 for 10 gold) and Cardaces (20 for 10). Elephants (107 for 100) and chariots (52 for 40) pull its figure down; the measure may be unfair to both. It sends hardly any Hoplites (88 for 13), which take 31 iron each against 5 for a Peltast, and iron is short.
- Caelum buys Spire Horn Warriors (worth 19, 10 gold, 7 iron), hardly any Iceclads (101, 15, 40). It uses up its iron and both give the same for it, so a better buyer may not help here.
- Not every weak nation fits: Machaka's army is strong, but it spends about 170 gold a month on mages in months 1 to 6.

**4. Larger than needed.** Half the men would still have had a 70% chance in 88 of 333 attacks by one army on bench and 130 of 437 on roomy. Some of that is wanted safety.
- bench_b seed 2, Shinuyama, month 2: 96 men take land 65; half had a 94% chance.
- roomy_a seed 3, Nidavangr, month 8: 100 men take land 26; half had a 93% chance.

**5. The second fort.** In months 7 to 12 a nation spends about 1,990 gold on buildings on bench and 3,120 on soldiers; on roomy 1,890 and 3,420.
- bench_b seed 3, Arcoscephale, month 6: 1,000 of 1,288 gold on a building, 97 on soldiers, with 4 lands.
- roomy_a seed 1, Ulm, month 7: 1,000 of 1,190 gold, 90 on soldiers, with 3 lands.
- With more than 1,200 gold in hand the bot wants one more fort, whatever `fort_month` and `fort_lands` say (`fort_gold`). A nation had that much in the month it paid for 90 of 113 forts on bench and 95 of 107 on roomy.

**Lesser: the early pace.** In month 3 the only army goes home for recruits: 0.58 attacks, against 0.85 in month 2. About 0.3 lands, a guess. On bench_b seed 1, Mictlan's 70 men did so in month 3 beside a land they had a 90% chance to take.

**Not shown either way: waiting for others.** `waiting=go` against today's bot, bench, 12 starts: -0.1 ± 0.6 lands. That cannot exclude a gain of half a land. It cut waiting little, because most waiting armies are not strong enough alone.

## Nations

Lands after a year in the same 24 games: four games for each nation on each kind of map, so a difference of one or two lands says little.

| Nation | bench | roomy | Nation | bench | roomy |
|---|---|---|---|---|---|
| Jotunheim | 14.3 | 13.8 | Pangaea | 10.3 | 14.3 |
| Ashdod | 12.0 | 13.3 | Bandar Log | 10.0 | 10.8 |
| Man | 11.8 | 15.5 | T'ien Ch'i | 9.5 | 13.0 |
| Shinuyama | 11.5 | 12.5 | Marignon | 9.0 | 12.3 |
| Pythium | 11.0 | 9.5 | C'tis | 8.8 | 14.3 |
| Mictlan | 11.0 | 14.0 | Machaka | 8.5 | 9.8 |
| Ulm | 10.8 | 14.3 | Caelum | 8.3 | 9.5 |
| Nidavangr | 10.8 | 14.8 | Pyrène | 8.0 | 11.3 |
| Abysia | 10.5 | 13.5 | Arcoscephale | 7.3 | 7.5 |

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

Each against today's bot, 12 starts, on MapNuke maps made with our standard settings. The win rules are proposals, to be fixed before playing.

| Cause | Change | Win rule |
|---|---|---|
| 2 | `marching=full` | `--win top=1.0 --keep armies=0.3` |
| 3 | `buyer=party` | `--win lands=0.7 --keep armies=0.3` |
| 4 | `groups=choosy` | `--win lands=0.7 --keep armies=0.3` |
| 5 | `fort_gold=2500 fort_month=10 fort_lands=12` | `--win lands=0.7 --keep mages=1` |

### Two trials about gold

Written down before the first game. In recorded games 15 to 21% of the gold of months 2 to 6 went into mages and 21 to 37% of months 8 to 12 into buildings, while attacks lacked men. That may be chance or a third cause, so it is played.

| Trial | Settings |
|---|---|
| No mage is hired before month 7 | `mage_month=7` |
| No second fort in the first year | `fort_month=99 fort_lands=99 fort_pace=99 fort_gold=1000000` |

- Each alone against today's bot: nuke_a to nuke_f, seeds 1 to 8, 48 starts of twelve months. Both versions play in the same games, so they have the same home lands.
- **MET** if the lands of all nations after 12 months gain at least 0.7, and more than the margin of two standard errors. A trial stops early once that is out of reach (chance under 5%), and is then not met.
- The first start of each, two games, shows whether the gold goes to soldiers. If it lies unspent, the trial does not go on as it is. Its lands do not count for that.
- Shown besides, without deciding: lands after 6 and 9 months, unspent gold, every nation, and what is lost: mages, research, forts.

### A trial that catches up on mages

Written down before the first game. Without mages before month 7 the bot had 0.7 lands more after 12 months, but 3 mages fewer. In months 7 to 11 it seldom lacked the gold for a mage: a fort hires one commander a month, and a captain went first. So here the mage goes first while a nation has fewer than one and 0.4 a month (5.8 in month 12). Today's bot had 5.4 then.

- `mage_month=7 mage_pace=0.4` against today's bot, played as above, on 48 other starts: nuke_a to nuke_f, seeds 9 to 16.
- **MET** if the lands of all nations after 12 months gain at least 0.7 and more than the margin, and a nation ends at most 1 mage behind, margin included (`--win lands=0.7 --keep mages=1`). It stops early as above.
- The first start, two games, shows whether the mages come back. If they do not, the trial does not go on as it is. Its lands do not count for that.
- Shown besides, without deciding: lands after 6 and 9 months, research, captains, unspent gold, every nation.
