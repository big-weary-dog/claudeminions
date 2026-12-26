# The campaign on paper

One nation's first year of expansion, played without the game. A year takes about a hundredth of a second, so ways of sending soldiers can be
compared over hundreds of years in seconds.

| File | What it does |
|---|---|
| `pforge/players/paper.py` | The world: map, garrisons, money, marches, fights. All measured numbers stand in `Facts` |
| `pforge/players/paper_plans.py` | Who goes where. `Rules` follows the bot, with knobs. `Older` is the bot before plays. `Ahead` tries plans out first |
| `scripts/paper.py` | `arms` compares rules, `check` compares paper with recorded games |

```
python scripts/paper.py arms --maps nuke_a nuke_b nuke_c --runs 648 today blood=1 locals=8,lot=4 muster=36:locals=8,lot=4
python scripts/paper.py check --maps nuke_a nuke_b nuke_c --games val_new.json --rules today
```

An arm is a list of knobs. Facts go before a colon. All arms meet the same maps, garrisons and luck, and the second column is the difference to
the first arm. Use multiples of 18 runs: 18 seeds see every start of three maps and every nation once.

`today` has the win curve of the `val_new` recordings. The curve in `campaign.py` now is `curve=.44/1.25/.42`.

## Where the numbers come from

- Fights: 4,940 recorded attacks on independents. Strength is counted in our own soldiers, so odds are men / need.
- Losses, scouting errors, incomes, spending and the pace of the rivals: the same recordings.
- What could not be measured was fitted to `indies_old`, `indies_new` and `indies_tailor0`: `need`, `hidden`, `forge`, `ring`, `muster`, `stray`.
- `men` (30, not 41) was set by hand so that the first month's attacks come out about right. That used `val_new`.

## How well it matches

648 years on paper. The percentages are the average gap in a month.

| Games | Lands after a year, game | paper | Lands | Army | Attacks | Won |
|---|---|---|---|---|---|---|
| fitted to these (324 years) | 10.7 | 10.6 | 3% | 8% | 14% | 3% |
| `indies_tailor1` (108), never used | 11.1 | 10.6 | 3% | 14% | 14% | 4% |
| `val_new` and `val_noplay` (72), partly used for spending and month 1 | 11.0 | 11.4 | 4% | 11% | 10% | 8% |
| `val_old` (36) | 10.5 | 10.6 | 7% | 17% | 15% | 7% |
| `val_chance` (36) | 10.3 | 12.1 | 16% | 9% | 21% | 11% |

- It puts `val_old` below `val_new`, as the games do. The games' own difference (0.5 ± 0.7) is too small to prove either.
- **It gets `val_chance` wrong.** Paper says the bolder curve wins 0.6 lands, the games say it loses 0.7 ± 0.8. On paper the bold bot attacks 1.4 times
  a month, in the games 1.1. So do not trust paper on how much risk to take.
- It cannot tell `val_new` from `val_noplay`: they differ in how a fight is judged, and paper has no units.
- Soldiers without a leader are a third too few late in the year.
- Conquered lands supply about 40% of new soldiers late on paper. In the games 18% to 40% of attackers were not the nation's own, so paper may
  overrate them. `muster=36` is the careful setting.

## What it says

Against `today` (11.4 lands), 648 paired years, standard error about 0.1.

| Change | Lands |
|---|---|
| Any grouping of parties (`groups=all`), and an almost exact search (`width=300`) | 0.0 |
| Leaders share soldiers anew each month (`regroup=1`) | 0.0 |
| Leaders never go back for recruits (`fetch=0`; they hardly do today) | 0.0 |
| Four or six early commanders (`captains`) | +0.2 |
| Only single parties | -0.2 |
| One stack | -6.1 |
| Best play first, no search (`width=1`) | -0.6 |
| No marching to meet (`gather=0`) | +0.4 |
| Count what a land opens up (`opens=200`) | +0.4 |
| Dislike waiting more (`hurry=2`) | +0.5 |
| Try plans out 1 to 4 months ahead (`Ahead`, 216 years) | +0.2 to +0.4 ± 0.2 |
| Accept more risk (`blood=.5`; see the warning above) | +1.1 |
| No troops from conquered lands (`locals=0`) | -2.0 |
| Troops from up to eight of them, four at a time (`locals=8,lot=4`) | +0.9 |
| No forts and mages in the first year | +1.0 |
| Both of the last two | +3.1 |
| Garrisons known exactly (`exact=1`) | +1.2 |

With the curve that the bot has now, `locals=8,lot=4` gains 1.3, no forts and mages 1.1, `exact=1` 0.7.

### How much there is to win

| Perfect in one thing | Lands more than `today` |
|---|---|
| Armies cross our lands in one month | +0.4 |
| Leaders never die | +0.6 |
| Twice the capital's gold | +1.1 |
| Nobody else on the map | +2.2 |
| No losses in fights | +3.1 |
| Who wins is certain and known (with bolder rules) | +6.5 |

Certain fights, exact garrisons, every land recruiting, no forts and no mages together give 24 lands. That is the bound for deciding better.
Part of a fight is real luck, so it cannot be reached. If a better forecast made the win curve one and a half times as steep (3.5 for 2.4),
with garrisons known, it would be +2.7.

### If the facts are wrong

Gain in lands from each change, when one fact is different.

| Fact | `locals=8,lot=4` | no forts, mages | `blood=.5,easy=1` |
|---|---|---|---|
| as fitted | 0.9 | 1.0 | 1.2 |
| conquered lands raise half as many (`muster=36`) | 1.1 | 0.2 | 0.8 |
| their soldiers cost half as much again (`farm=1.5`) | 0.6 | 1.0 | 1.1 |
| garrisons a third stronger | 0.6 | 0.9 | 1.0 |
| garrisons a quarter weaker | 1.6 | 1.2 | 1.4 |
| half as many losses again | 0.9 | 1.0 | 1.1 |
| capital arms 400 gold a month | 0.5 | 1.7 | 1.2 |

## What it leaves out

Kinds of soldiers and who beats whom, gods, magic and research, thrones, rivals who attack, unrest, supplies, mercenaries, priests, the cost of
scouts, and whatever forts and mages are worth after the first year.
