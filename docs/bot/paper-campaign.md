# The campaign on paper

One nation's first year of expansion, played without the game. A year takes about a hundredth of a second, so ways of sending soldiers can be compared over hundreds of years.

`claudeminions/bot_lab/paper_campaign.py` is the world, with all measured numbers in `Facts`. `claudeminions/bot_lab/paper_campaign_plans.py` says who goes where; `Rules` does what the bot does, with knobs to turn, but its armies wait for recruits only at home, while the bot waits for them in every land that raises them.

```
python scripts/paper_campaign.py arms --maps out/mapnuke/nuke_? --runs 648 today blood=1 locals_lands=8,locals_lot=4
python scripts/paper_campaign.py check --maps out/mapnuke/nuke_? --games out/expansion/val_*.json --rules today
```

An arm is a list of knobs: every number in `bot_settings.py` and every field of `Rules`. Facts go before a colon. All arms meet the same maps, garrisons and luck. `--fit` gives each arm the win curve that suits it. Use multiples of 18 runs so that every nation and start appears.

The numbers come from recorded games, among them 4,940 attacks on independents. What could not be measured was fitted.

## How well it matches

648 years on paper. Percentages are the average gap in a month.

| Games | Lands, game | paper | Lands | Attacks | Won |
|---|---|---|---|---|---|
| fitted to (324 years) | 10.7 | 10.2 | 4% | 19% | 4% |
| never used (108) | 11.1 | 10.2 | 5% | 19% | 4% |

**Do not trust it on how much risk to take.** It said a bolder win curve gains 0.3 lands; games said it loses 0.7 ± 0.8. It also cannot tell apart bots that differ in how they judge a fight, since paper has no units. Leaderless soldiers are a third too few late in the year, and more gold lies unspent than in games, so local troops look too good and forts too cheap.

## What it says

Against the usual rules (11.2 lands), 1,296 paired years, standard error 0.07 or less:

| Change | Lands |
|---|---|
| Six early commanders (`captains=6`) | 0.0 |
| Only single parties (`groups=alone`) | -0.1 |
| One stack (`groups=one`) | -5.8 |
| No marching to meet (`gather=0`) | -0.2 |
| Count what a land opens up (`opens=200`) | +0.3 |
| Dislike waiting more (`hurry=2`) | +0.1 |
| Accept more risk (`blood=.5`, see the warning above) | -0.1 |
| No troops from conquered lands (`locals_lands=0`) | -1.0 |
| No second fort (`forts=0`) | +0.6 |

No gain: an almost exact search over groupings (0.0), leaders sharing soldiers anew each month (+0.1), trying whole plans on imagined worlds. Taking the best play first without a search cost 0.4.

**Better knowledge** (1,296 years, ± 0.08): exact garrisons +0.7, knowing who beats whom +0.6, everything about a fight but luck +1.0, exact garrisons and everything but luck +2.0.

**Troops from conquered lands**, eight lands and four at a time: +0.3 to +0.55 as local gold is worth 0.25 to 0.7 of the capital's, and +0.7 with no gold kept back.

**The second fort** costs 1,400 with temple and laboratory and is ready four months after the order. Against none within the year:

| Saved for from month | Lands | Soldiers a month in month 12 |
|---|---|---|
| 3 | -1.5 | +6 |
| 5 | -0.9 | +7 |
| 7 | -0.5 | +5 |
| 8 | -0.3 | +3 |

The value of its mages is not counted.

## What it leaves out

Unit types and matchups, gods, magic, research, thrones, attacking rivals, unrest, supplies, mercenaries, priests, scouting costs, and anything forts or mages are worth after the first year.
