# The campaign on paper

One nation's first year of expansion, played without the game. A year takes about a hundredth of a second, so ways of sending soldiers can be
compared over hundreds of years in seconds.

| File | What it does |
|---|---|
| `pforge/players/paper.py` | The world: map, garrisons, money, marches, fights. All measured numbers stand in `Facts` |
| `pforge/players/paper_plans.py` | Who goes where. `Rules` does what the bot does, with the bot's own parts, and has knobs to turn |
| `scripts/paper.py` | `arms` compares rules, `check` compares paper with recorded games |

```
python scripts/paper.py arms --maps nuke_a nuke_b nuke_c --runs 648 today blood=1 locals_lands=8,locals_lot=4 levy=8/85/.7:locals_lands=8,locals_lot=4
python scripts/paper.py check --maps nuke_a nuke_b nuke_c --games val_new.json --rules today
```

An arm is a list of knobs: every dial of the bot (`dials.py`) and every field of `Rules`. Facts go before a colon. All arms meet the same maps, garrisons and luck, and the second column is the difference to
the first arm. With `--fit` each arm gets the win curve that suits it, as a bot would that has learned from its own fights. Use multiples of 18 runs: 18 seeds see every start of three maps and every nation once.

`today` has the dials and the win curve of the bot. The `val_new` recordings were played with `curve=.8/2.3/.2`.

## Where the numbers come from

- Fights: 4,940 recorded attacks on independents. Strength is counted in our own soldiers, so odds are men / need.
- Losses, scouting errors, incomes, spending and the pace of the rivals: the same recordings.
- What could not be measured was fitted to `indies_old`, `indies_new` and `indies_tailor0`, `forge` and `ring` also to `val_new`: `need`, `hidden`,
  `forge`, `ring`, `stray`.
- `men` (30, not 41) was set by hand so that the first month's attacks come out about right. That used `val_new`.
- A conquered land raises 8 men for 85 gold, worth 0.4 of the capital's gold (`levy`). How much each nation's capital can arm comes from what the 18
  nations spent in months 2 and 3. Ten are short of resources, not gold.
- Each further fort arms 130 gold's worth of soldiers a month: 180 games, same nation, month, lands and gold.

### How much of a fight is luck

9,779 recorded attacks and 3,773 staged fights. Skill is the share of the scatter that a forecast explains, tested on games it was not fitted to.

| Forecast | What we scouted | True armies |
|---|---|---|
| `campaign.chance` | 0.11 | 0.18 |
| with `clash` mixed in | 0.14 | 0.25 |
| both, weights fitted | 0.14 | 0.29 |
| the same after the rules were read again | 0.16 | 0.31 |
| with the kinds of soldiers and leaders fitted too (`lessons.py`) | 0.24 | 0.37 |
| everything known but luck | | about 0.48 (0.4 to 0.55) |

The last line comes from fights that were almost the same in different games. They ended differently 0.7 times as often as the best forecast expects.
Pairs with the same forecast but different armies: 0.92 times. So about 70% of what is left is luck. The steepest win curve that luck allows is about 3.5 to 4
(it is 2.4 to 2.9 with true armies and 1.7 with scouted ones). A curve of 10 is impossible.

From 0.14 to 0.48: wrong counts 0.05, wrong idea of the mix of kinds 0.10, the rest 0.19. In staged fights the rest is 60% who beats whom, 40% orders and
places. In `Facts` these are `blur`, `hidden`, `matchup` and `orders`.

### Which kinds the fight model gets wrong

Fitted corrections for our kinds lift 0.29 to 0.34, for leaders to 0.33, for the enemy's kinds only to 0.30. Won / foretold with true armies, only where the
gap is more than two standard errors. About 280 kinds were looked at, so a few of the small ones are chance.

| | |
|---|---|
| Ours, overrated | Hydra 39/84%, Spider Warrior 62/79, Sobek Sacred Guard 70/85, Sobek Warrior 73/85, Bekryde 74/83, Bandar Warrior 77/86, Gladiator 80/90, Dai Bakemono 82/88, Elephant Rider 78/86 |
| Ours, underrated | Gileadite 93/78, Knight of Man 89/76, Warden of Avalon 95/82, Jotun Spearman 91/79, Longbowman 87/76, Abysian Infantry 88/78, Infantry of Ulm 91/82, Knight of Avalon 89/81 |
| Garrisons, underrated | Bloodhenge Druid 59/84, six leaders or more 23/52, five 67/73, Zotz 75/86, Lion Tribe 84/89, Heavy Cavalry 76/80 |
| Garrisons, overrated | Woodsman 98/89, Bear Tribe 92/85, Militia 85/82, Archer 87/84, Heavy Infantry 86/84 |

## How well it matches

648 years on paper. The percentages are the average gap in a month.

| Games | Lands after a year, game | paper | Lands | Attacks | Won |
|---|---|---|---|---|---|
| fitted to these (324 years) | 10.7 | 10.2 | 4% | 19% | 4% |
| `indies_tailor1` (108), never used | 11.1 | 10.2 | 5% | 19% | 4% |
| `val_new` and `val_noplay` (72), partly used | 11.0 | 10.8 | 4% | 15% | 9% |
| `val_old` (36) | 10.5 | 10.2 | 7% | 19% | 7% |
| `val_chance` (36) | 10.3 | 11.1 | 11% | 12% | 11% |

- It puts `val_old` below `val_new`, as the games do. The games' own difference (0.5 ± 0.7) is too small to prove either.
- **It gets `val_chance` wrong.** Paper says the bolder curve wins 0.3 lands, the games say it loses 0.7 ± 0.8. On paper the bold bot attacks 1.4 times
  a month, in the games 1.1. So do not trust paper on how much risk to take.
- It cannot tell `val_new` from `val_noplay`: they differ in how a fight is judged, and paper has no units.
- Soldiers without a leader are a third too few late in the year.
- Armies are counted in soldiers from the capital, so a paper army is smaller than a real one with many locals.
- At the end of the year more gold lies unspent on paper than in the games. So paper makes local troops look too good, and forts too cheap.

## What it says

Against `today` (11.2 lands), 1,296 paired years, standard error 0.07 or less, with the curve .44/1.25/.42. With the steeper curve of today `today` gets 11.1.

| Change | Lands |
|---|---|
| Six early commanders (`captains=6`) | 0.0 |
| Only single parties (`groups=alone`) | -0.1 |
| One stack (`groups=one`) | -5.8 |
| No marching to meet (`gather=0`) | -0.2 |
| Count what a land opens up (`opens=200`) | +0.3 |
| Dislike waiting more (`hurry=2`) | +0.1 |
| Accept more risk (`blood=.5`; see the warning above) | -0.1 |
| No troops from conquered lands (`locals_lands=0`) | -1.0 |
| No second fort (`forts=0`) | +0.6 |

Three ideas were tried and taken out again, because they gained nothing: any grouping of parties with an almost exact search (0.0), leaders who share
soldiers anew each month (+0.1), and trying whole plans out on imagined worlds. Taking the best play first without a search cost 0.4.

### Better forecasts

With `--fit`, 1,296 years, ± 0.08.

| Known | Lands |
|---|---|
| Exact garrisons (`exact=1`) | +0.7 |
| Who beats whom (`knows=1`) | +0.6 |
| Everything about a fight but luck (`knows=2`) | +1.0 |
| Exact garrisons and who beats whom | +1.5 |
| Exact garrisons and everything but luck | +2.0 |

With the steeper curve (4.0) these are 0.9, 1.1 for `knows=2`, and 2.1 for both.

### Troops from conquered lands

The dials are `locals_lands`, `locals_lot`, `locals_iron` and `locals_spare`. Eight lands, four at a time:

| Gold there is worth, against the capital's | Lands |
|---|---|
| 0.25 | +0.3 |
| 0.4, as the study of hiring found | +0.35 |
| 0.7 | +0.55 |
| 0.4, and no gold kept back (`locals_spare=0`) | +0.7 |

### The second fort

It costs 1,400 with temple and laboratory, and is ready four months after the order. Against no second fort within the year:

| Saved for from month | Ordered in about | Lands after a year | Nations short of resources | short of gold | Soldiers a month in month 12, all together |
|---|---|---|---|---|---|
| 3 | 5 to 6 | -1.5 | -1.2 | -1.9 | +6 |
| 5 | 6 to 7 | -0.9 | -0.7 | -1.3 | +7 |
| 7 | 7 to 8 | -0.5 | -0.3 | -0.8 | +5 |
| 8 | 8 | -0.3 | -0.2 | -0.5 | +3 |

Saving costs about 10 soldiers a month for three to four months. The fort itself then arms 8 a month. What its mages are worth is not in here.

## What it leaves out

Kinds of soldiers and who beats whom, gods, magic and research, thrones, rivals who attack, unrest, supplies, mercenaries, priests, the cost of
scouts, and whatever forts and mages are worth after the first year.
