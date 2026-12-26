# How good is each part of the bot?

    python scripts/scores.py --before indies_tailor1       today's bot, beside an older run from the same starts
    python scripts/scores.py --against last                and what changed since the last time

It takes half a minute and plays nothing. It reads `out/drills` (staged fights) and `out/growth` (whole games), and works the odds, losses and
guesses out afresh with today's code. So after a change to the fight model, run it again with `--against last`. Moves and purchases were made by the bot of
the day: to score a change to those, play new games first. Every run is kept in `out/scores` with its date and commit.

**Reading the table.** *Unsure* is two standard errors. Fights of one enemy, or of one start (a map and its seed), share their luck and are counted together. "?"
there means too few to say. `*`: something in it was fitted to these same cases, so the score is flattered. `?` behind a target: our own proposal; only the 12 and
20 lands come from the guides. `!`: clearly short of the target.

| Part | What is measured |
|---|---|
| Odds | **Skill** is the main score: how much smaller the squared miss of the stated odds is than that of always stating the average. 1 is perfect, 0 is no use, below 0 is worse than not looking. Log-likelihood says the same but punishes false certainty harder. |
| | **Said against won**: of the fights called 66%, were 66% won? The bands below the table show it, with a line for "about two in three". The average gap should be near 0. |
| | **One-sided** means that one side gets 90% or more. These should be right, and lost only as often as the odds say. **Toss-ups** (30 to 70%) may go either way, so 50% right is honest there. |
| | **Dares to call one-sided**: always saying 60% would be honest and useless, so this should grow while the gap stays small. |
| | **Went both ways**: the same soldiers against the same enemy under five or more orders won some and lost some. It is the nearest we have to a real toss-up, since no fight was repeated exactly. Those that always went one way but were called toss-ups are where the model is merely unsure. |
| | **the bot's chance** is the one that the default forecast, `played`, acts on. The rows above it fit the last weights without the fights they are scored on (by enemy, or by start), and show what the same two numbers could give. |
| Losses | How far the foretold share of gold lost is from the real one, in staged fights. |
| Scouting | The garrison that the bot reckons with, beside what stood there. |
| Orders | Wins with the orders the bot uses, beside the other orders tried with the same soldiers. |
| Recruiting | Of two armies of one price, is the one that does better also rated higher? And what soldiers cost for each land gained. |
| Choosing moves | Attacks won, and months in which an army stood still. |
| Whole bot | Lands after twelve months. **The headline is the top half of nations**; the groups are fixed in `trial.LEADERS` and `trial.HARD`. |

**What to be careful with**

- Real attacks are only those that the bot chose, and it wins most of them. That leaves little to foretell, so skill is lower there than in staged fights.
  It also picks lands that look weaker than they are, which makes scouting look worse.
- Only the last weights are held out. The pace of `clash`, the worth of troops in `matchup` and the orders in `lineup` were all fitted to these fights before.
- The bot puts several scout reports together. Older games noted only the last one, so there the bot's chance is scored on a poorer guess than the bot had.
  The row on noted odds has the real guess, but few fights.
- Three games cannot tell two bots apart. Look at the unsure column before believing a change in lands.
- The same start played twice does not go the same way: the game rolls its own dice. One nation ended seven lands apart, so pairs of games cancel out less luck than one would think.
- What is not measured is listed below the table, with what would have to be recorded.

**The same first turn.** The game draws homes, independents and sites anew each time it makes a game, whatever the map and seed. So the first turn of
each map and seed is made once and kept in `out/starts/`, and every version plays on from a copy (`trial.begin`). Later luck, such as battles and events, still differs.
Runs from before 26 December 2026 had a different draw for each version, which made their margins wider.

**Two versions side by side.** `python scripts/growth.py ab --maps out/mapnuke/* --seeds 1 2 --tag nerve --b nerve=1.0 --win top=1.0 --keep
mages=0.5 armies=0.2` plays every start twice and prints one table: lands at the end (all, top half), forts finished and under way, mages,
research levels, commanders and soldiers lost in battle, armies lost whole (not one of 4 or more soldiers left) and gold unspent. Each is
shown for both sides with their difference and its margin, always two standard errors of the difference paired game by game. A game is one
start, because the nations in it share their luck. Losses are counted in attack and defence; province defence is not counted. A dash means
that the record does not say (runs from before it was noted).

- A start is left out of both sides if a turn could not be read, the game ended early or it failed; the report says how many and why.
- The win rule is given before playing and kept with the run. `--win top=1.0`: the gain is at least 1 and larger than its margin. `--keep
  mages=0.5`: worse by 0.5 at most, margin included. The verdict is MET, NOT MET or CANNOT BE TOLD YET, with roughly how many games would
  settle it if they keep spreading as they did. Under 5 games nothing is told. With many measures in the table, one outside its margin can
  be chance: that is why the rule names the measure that decides beforehand.

**What one decision brought.** `python scripts/fork.py play --maps out/mapnuke/big_a --change dealing=weighed --tag deals` plays a game, and in each
month of `--at` plays a copy on in which everybody gives that month's orders with the change, and all further months as usual. `show deals` holds
the nations whose orders differed against what they owned `--after` months later without the change, with margins of two standard errors, and
beside them the nations that did nothing else, which show luck alone. Where a part says what it expects to gain (`Month.promised`), the lands won
are also shown by size of promise.

**What the soldiers did all year.** `python scripts/growth.py play --maps ... --tag before --trace`, then `python scripts/growth.py idle before`: soldiers by cause (attacking, marching to meet
others, waiting without a leader, and why), what each cause may have cost in lands, and what could have been attacked in the same months. `--nation 60` prints a diary, `--who 154` follows one
commander with the plans he passed over. The code is `pforge/lab/trace.py`. It changes no order. Two versions of parts came out of that work, both off by default: `leading=fetch` brings
captains and soldiers together, and `plan=careful` forbids unlikely attacks up to the month that `early` gives.

## The scoreboard: how well does the bot play?

    python scripts/scores.py --board --bot dealing_a --before dealing_b        ten topics; add --deep for the tables under them
    python scripts/scores.py --page out/board.html --bot dealing_a             both depths on one page, for a phone too

It reads runs of `scripts/growth.py` that were played with `--trace` (`ab --trace` too) and plays nothing. **A case is a start** (a map and
its seed): margins are two standard errors with each start as one case, "?" under five starts, and the change against `--before` is paired
start by start on the starts both runs played. "no clear difference" means the change is within its margin. `!` marks a line clearly short of
its target; `?` a target of our own. The code is `pforge/lab/scores_board*.py`.

| Line | Better | Target | Counted as |
|---|---|---|---|
| Lands after 6 and 12 months, top half and all | higher | 12 least, 20 strong (guides); at 6 months 6 and 9 `?` | a wiped-out nation has 0 |
| Nations with 20+ lands after 12 months | higher | | the user's yardstick: a good Jotunheim 20+, up to 30 undisturbed |
| Lands won a month, months 2 to 6 | higher | 1.0 `?` | net gain from the end of month 1 to the end of month 6 |
| Month of the first and second attack | lower | | 13 for never; two lands in one month count as two |
| Attacks won, all year and first six months | higher | 90% | on independents |
| Gold of soldiers lost per land won | lower | | dead of attacks only, mounts and commanders left out |
| Commanders lost per nation in the year | lower | | in attack and defence |
| Idle army-months | lower | | armies of 4 or more that neither attacked, besieged nor guarded; marching to meet counts |
| Forts finished, mages, research | higher | | as month 12 begins |
| Gold unspent, capital's resources and recruitment points unused | lower | gold 10% `?` | share of what the month had |
| The capital's circle owned after 6 and 12 months | higher | | neighbours of the capital that armies can walk to |

Under each line: by nation, month, size of party and kind of enemy, the causes of idle armies and soldiers, where the gold went, and said
against won by size of party. Every table names the module that answers for it, so a bad line leads to the code.

**Dashes.** Records made before this was added do not hold the capital's resources and points; the rows now do (`home arms`, `arms free`,
`home points`, `points free`, `circle`, `circle owned`, `end circle owned`). For older ones the circle comes from the trace and the map
(`--maps`); after 12 months it was off by one land for 5 of 54 nations in `dealing_a`. Not noted at all: the types of soldiers who fell
defending, and lands taken without a battle.
