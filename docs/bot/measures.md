# Measures

```
python scripts/score_parts.py --before OLDER_RUN      each part, beside an older run from the same starts
python scripts/score_parts.py --against last          and what changed since the last time
```

This plays nothing. It reads `out/drills` (staged fights) and `out/expansion` (whole games) and works odds, losses and guesses out afresh with today's code. Moves and purchases were made by the bot of that day, so to score a change to those, play new games first. Runs are kept in `out/scores`.

**Reading the table.** *Unsure* is two standard errors; fights that share an enemy or a start (map and seed) are counted together. `*`: something was fitted to these cases, so the score is flattered. `?` behind a target: our own proposal. `!`: clearly short of the target.

The headings below are the table's parts. Each [swappable part](trying-changes.md) names the one that measures it.

## Odds, staged

- **Skill**, the main score: how much smaller the squared miss of the stated odds is than that of always stating the average. 1 is perfect, 0 is no use, below 0 is worse than not looking. Log-likelihood says the same but punishes false certainty harder.
- **Said against won**: of fights called 66%, were 66% won? The average gap should be near 0, but errors for different troops can [go both ways](findings.md#is-the-stated-chance-honest). Look at each troop type too.
- **One-sided** means one side gets 90% or more. **Toss-ups** (30 to 70%) may go either way. The share called one-sided should grow while the gap stays small.
- **Went both ways**: the same soldiers against the same enemy under five or more orders won some and lost some. It is the nearest we have to a true toss-up.

## Odds, real attacks

The same scores on attacks in recorded games. **The bot's chance** is what the default forecast acts on; the other rows hold the last weights out by enemy or start. The bot only chose attacks it liked, about 90% of them easy, so there is less to foretell and skill is lower than in staged fights. A stated chance that fits here says nothing about [attacks that the bot refused](findings.md#attacks-that-the-bot-refused).

### For whom the chance is wrong

```
python scripts/score_parts.py --said taught                                what the bot's forecast said of recorded attacks, against what was won
python scripts/score_parts.py --said known --garrison true --fights 2000   another forecaster, told who really stood there, on so many attacks
```

An average that fits can hide a type that is always marked down. So this sorts the same attacks by our main type of soldier (the one with most of the gold), the size of our army in heads and in health (beasts and crews included, leaders not), the garrison's main type, nation, nation against garrison, and nation with the chance said.

- Within each, those come first whose gap is greatest **beyond its margin**. The margin is two standard errors by start, and never less than dice would give. `!`: beyond it.
- Every chance is reckoned anew with today's code, not read from the record. The garrison is, by default, the one scouts let the bot expect. What the bot adds for a throne's guard, or for those who beat it before, is not in it.
- Under 30 attacks or 5 starts it judges nothing, and only names who is missing. **Read that line too**: a type nobody has fought with is one the forecast knows nothing about.
- Many lines are looked at, so some are beyond their margin by luck. The table says about how many. One that stands out is a lead, to be tested on other attacks.
- `taught` learned from the older games. There its gaps are flattered, above all by type and by nation. Attacks played since are the honest test.
- `FORECASTERS` in `part_scores/said_against_won.py` lists who can be judged; a new forecaster gets a line there.

## Odds, against nations

Skill, and wins foretold for each one won. There are few such fights.

## Is the stated chance right? Fight and see

```
python scripts/check_forecast.py fight --seed 2 --book out/forecast_check/seed_2.jsonl      4,000 fights in the real game; again: goes on where it stopped
python scripts/check_forecast.py judge --book out/forecast_check/seed_2.jsonl               the same fights with today's forecast, plays nothing
```

**Run it before merging any change to the forecast**, with a new seed and book, and **after every update of Dominions**. Attacks in recorded games cannot replace it: the bot picks easy ones.

Armies come from what nations can hire, garrisons from those met in games, half of them in other numbers. Every tenth of stated chance gets 400 pairs, spread evenly over heavy infantry, light infantry, archers, riders and big units, and over kinds of garrison. Both sides are known to a man, so this judges `KNOWN` in `battle_forecast.py` and not the scouting. `Stage` refuses a fight that strangers joined or that somebody missed, and stages it again.

**The rule** fails the forecast if one of these is true:

- A tenth of stated chance (100 fights or more), a type of soldier of ours, or a sort of ours against a sort of garrison (20 or more) is off by more than 10 points beyond the margin of two standard errors.
- The typical error beyond luck is 5 points or more, by type or by matchup. Luck is taken away as the variance that dice give to so many fights.

Broad sorts have no say: errors of single types cancel in them. In throws of dice, a perfect forecast passes the part on types 9 times in 10, one that is typically 10 points off 1 time in 100. Garrisons with a mage or priest (`--casters`) are listed apart and have no say. Whoever changes the forecast after a look at a book judges it with `--after` so many fights, on those nobody had seen.

Known limit: of 147 Moose Riders under three leaders only 99 or 124 come, and nobody knows why; 98 under two leaders all come. `Stage` refuses such fights.

Not covered: flyers, mages of ours, terrain, armies of several sorts, fights against nations.

How much of a fight is luck: `python scripts/repeat_fights.py fights.json` stages each fight of a list 50 times and keeps every single result.

### The bot's own armies, and the attacks it refused

```
python scripts/check_real_armies.py draw out/expansion/some_games.json      1,000 fights from recorded games, half of them attacks that the bot passed over
python scripts/check_real_armies.py fight --now 300                         so many of them in the real game; again: goes on where it stopped
python scripts/check_real_armies.py judge                                   plays nothing
python scripts/check_real_armies.py again out/expansion/some_games.json     as the bot draws them up, with our dominion in the land and without: made, refused, and stopped by the 80% bar
python scripts/check_real_armies.py lands --turns out/real_armies/turns     which lands had our dominion, from saved turns. Plays nothing
python scripts/check_real_armies.py weigh out/expansion/some_games.json     each counted by how often such lands had our dominion. Plays nothing
```

The check above asks `KNOWN` about armies of one or two types. This one takes armies as the bot had them and keeps two chances apart: **the bot's chance**, which it saw from its scout report, and **the true-garrison chance**, which `KNOWN` gives and the bot never saw. `bot_lab/real_armies.py` has the rule and says how an army and a garrison are known. Records don't say whether a land had our dominion. `lands` reads it from saved turns (`bot_lab/dominion_of_lands.py`), for 882 attacks made or refused. It asks the bot once more what it attacks, so it needs the version that played the records: here that of commit b189755. Two armies from different lands could not attack together then; with the bot since, 61 of the 882 change sides. Lands that nobody ever attacked are missing, and so are lands across rivers and passes, thrones, and commanders' experience and items.

## Losses, staged

How far the foretold share of gold lost is from the real one.

## Scouting

The garrison the bot reckons with, beside what stood there. It looks worse than it is, because the bot attacks lands that look weaker than they are.

## Orders

Wins with the orders the bot uses, beside other orders tried with the same soldiers.

## Recruiting

Of two armies of one price, is the better one rated higher? And what do soldiers cost for each land gained, and how much gold is left unspent?

## Choosing moves

Attacks won, and months in which an army stood still. A high share won says that the bot picks easy fights, not that it fights well.

## Whole bot

Lands after twelve months. **The headline is the top half of nations**. The groups are `LEADERS` and `HARD` in `claudeminions/bot_lab/measured_game.py`.

## The scoreboard

```
python scripts/score_parts.py --board --bot TAG --before OLDER      ten topics; --deep adds the tables under them
python scripts/score_parts.py --page out/board.html --bot TAG       both depths on one page
```

It reads runs played with `--trace`. A case is a start: margins are two standard errors, "?" under five starts, and the change is paired start by start.

| Line | Better | Target | Counted as |
|---|---|---|---|
| Lands after 6 and 12 months, top half and all | higher | 12 least, 20 strong (guides); at 6 months 6 and 9 `?` | a wiped-out nation has 0 |
| Nations with 20+ lands after 12 months | higher | | |
| Lands won a month, months 2 to 6 | higher | 1.0 `?` | net gain |
| Month of the first and second attack | lower | | 13 for never; two lands in one month count as two |
| Attacks won, all year and first six months | higher | 90% | on independents |
| Gold of soldiers lost per land won | lower | | dead of attacks, without mounts and commanders |
| Commanders lost per nation in the year | lower | | in attack and defence |
| Soldiers' gold in no attack, and without a commander | lower | | once orders are given, all soldiers of the year. Attacks and sieges count as use, guards and marches do not. Runs recorded before the gold was noted show a dash |
| Forts finished, mages, research | higher | | as month 12 begins |
| Gold unspent, capital's resources and recruitment points unused | lower | gold 10% `?` | share of the month's |
| Lands next to the capital that are ours, after 6 and 12 months | higher | | those armies can walk to |

Under each line are tables by nation, month, size and kind of enemy, and the module that answers for it.

## Be careful

- Three games cannot tell two bots apart. Check the unsure column before believing a change.
- With [the same dice](trying-changes.md#test-it) the same start goes the same way until the first other order. From there luck parts two games: before the dice were fixed, one nation ended seven lands apart with the same bot.
- The table ends with what is not measured.
