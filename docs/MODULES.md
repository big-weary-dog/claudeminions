# The modules of the bot

Read this before the code. It says which module answers what, and which may use which, so nobody has to read all of them.

## Four layers

| Layer | Folder | What it does | May use |
|---|---|---|---|
| Game | `pforge/players/*.py` | reads turn files, writes orders, knows the units and the rules of battle | itself |
| Questions | `pforge/players/ask/` | answers one plain question about the game | game, other questions |
| Decisions | `pforge/players/brain/` | chooses, by what the questions say and what this player values | game, questions, other decisions |
| Lab | `pforge/lab/` | plays test games, measures, reviews | everything |

`tests/test_modules.py` checks who uses whom, and that every module of the questions, the decisions and the lab is in the tables below.

**A question** takes a `view` or plain values and returns an answer. It gives no orders, keeps no memory, rolls no dice, and does not know the
`Month`, the temper or the dials. If the answer depends on what somebody likes, it is a decision. Anybody can ask: the bot, the adventure, the
court, a test.

**A decision** is a `Part` with versions, so another one can be put in its place (docs/PLAYERS.md). It gets the `Month` and gives orders only
through `Month.do`.

## The questions

| Question | Module |
|---|---|
| Where do our forts stand, which are unfinished, and where could a fort or laboratory go? | `ask/buildings.py` |
| What can a land raise in a month, soldiers and commanders, and what is still free of it? | `ask/means.py` |
| What does each kind of fort cost and do? | `forts.py` |
| How often does an army win, fought out soldier by soldier? | `fray.py` |
| What does one soldier bring to such a battle, and when does a squad lose heart? | `fraymen.py` |
| How does such a battle run, deed by deed? | `frayfield.py` |
| How could an army stand better against that foe? (an experiment, no part of the bot uses it) | `arrange.py` |
| What is a good party to take the independent lands around us, for this nation with these means? | `ask/parties.py` |
| Which of several lots of soldiers is worth most, when the dead have to be bought again? | `ask/spending.py` |
| What would a company of mercenaries bring us during its contract, and which can be had? | `ask/hired.py` |
| Which of our lands are exposed, quiet, or next to rivals? | `ask/borders.py` |
| Who is good at what among commanders, and who leads whom? | `ask/captains.py` |
| What does a mage bring, in research and paths? | `ask/scholars.py` |
| Which soldiers have no leader, and who could lead them? | `ask/companies.py` |
| How many places do riders, horses and crews take under a leader? | `counted` and `led` in `ask/situation.py`: only the rider |
| Whom can a province of ours recruit, and for how much? | `ask/hiring.py` |
| What is a soldier worth in battle, whoever they meet? | `ask/strength.py` |
| How many stand in a land, and who, from what scouts and battles have told? | `ask/garrisons.py` |
| Who wins a fight against whoever stands in a land, and what does it cost? | `ask/fights.py` |
| Who may stand in a land that nobody has looked at, and how likely do we win against them? | `ask/unseen.py` |
| Given what scouts told us about a land, who may stand there, and how likely is each? | `ask/scouting.py` |
| How likely do we win against all of those, is it scouting or battle that leaves us in doubt, and what would another look bring? | `ask/chances.py` |
| Which spells and items could our mages reach, and which spells can one of them cast? | `ask/spells.py` |
| How far does an army get in a month, by map move, ground, borders and skills? | `ask/travel.py` |
| What can we do this month, commander by commander and land by land? | `ask/options.py` |
| How do things stand this month, as data? | `ask/situation.py` |
| How does the month read, for a language model? | `ask/report.py` |

## The decisions

| What is decided | Module |
|---|---|
| The month as all parts share it, and the only way to give orders | `brain/month.py` |
| Which parts can be swapped, and for which versions | `brain/parts.py` |
| What a player is like: temperament, numbers and versions | `brain/temper.py` |
| What the gold is spent on, and in which order | `brain/recruiting.py` |
| The same, planned for all lands at once | `brain/shopping.py` |
| How much of the gold each kind of buying may have | `brain/purse.py` |
| Who is the one commander of the month, and where scouts are hired | `brain/commanders.py` |
| Which priest or mage a fort gets | `brain/mages.py` |
| Soldiers in the forts, and gold left over | `brain/soldiers.py` |
| Which mercenaries are hired, and for how much | `brain/mercenaries.py` |
| Which soldiers a land raises for so much gold | `brain/buying.py` |
| Soldiers raised among conquered people | `brain/villages.py` |
| Local guards | `brain/defences.py` |
| Forts and laboratories: where, when and who builds | `brain/building.py` |
| Who leads whom, and when a captain is hired | `brain/leading.py` |
| Which soldiers should march together, by how fast they are | `brain/paced.py` |
| How many we take to stand in a land, from month to month | `brain/garrisons.py` |
| Which forecast we go by, and the odds for lands in reach | `brain/forecast.py` |
| What a land is worth to us | `brain/prizes.py` |
| Which armies take which lands | `brain/war.py` |
| The same, looking some months further | `brain/ahead.py` |
| Whether the soldiers in a land are dealt out anew before that | `brain/dealing.py` |
| Who takes a land whose garrison has lost its leaders (optional) | `brain/follow.py` |
| Whether an army that could win now may wait for others (optional) | `brain/waiting.py` |
| Which of two ways to go on brings more, played through on paper | `brain/playout.py` |
| Where an army can be next month, and how many months it takes to a place | `brain/marching.py` |
| Where armies march, and which stay to guard a fort | `brain/marches.py` |
| How soldiers stand and fight | `brain/formations.py` |
| What the mages research | `brain/study.py` |
| Which rituals are cast, what is forged, where sites are searched | `brain/magic.py` |
| Prophets and thrones | `brain/faith.py` |
| What those with no other orders do | `brain/errands.py` |
| Letters, peace and war | `brain/talk.py` |
| What the month's battles teach | `brain/aftermath.py` |

## The lab

| What it is for | Module |
|---|---|
| Play one measured game with the bot in every seat | `lab/trial.py` |
| What one decision really brought, from a game played on twice from the same month | `lab/fork.py` |
| How good is each part of the bot, from recorded games | `lab/scores.py` |
| How sure is a score, when cases share their luck? | `lab/scores_stats.py` |
| Which armies met in a recorded fight? | `lab/scores_fights.py` |
| How good are the odds, the losses and the scouting? | `lab/scores_odds.py` |
| What do staged fights say of orders and purchases? | `lab/scores_drills.py` |
| How did whole games go, in the table of parts? | `lab/scores_games.py` |
| Which of two versions is better, and what changed? | `lab/scores_pairs.py` |
| How well does the bot play, in ten lines and the tables under them? | `lab/scores_board.py` |
| What are the ten lines, their targets and their modules? | `lab/scores_board_lines.py` |
| What does the scoreboard count in a game? | `lab/scores_board_obs.py` |
| What explains a line: by nation, month, size, enemy, cause? | `lab/scores_board_deep.py` |
| How sure is a line of the scoreboard, and how did it change? | `lab/scores_board_stats.py` |
| The scoreboard in a terminal | `lab/scores_board_text.py` |
| The scoreboard as a page | `lab/scores_board_page.py` |
| Which settings help, from many noisy games | `lab/tuning.py` |
| Why each soldier did what it did this month | `lab/trace.py` |
| What a player knows and owns in a month, as data | `lab/sight.py` |
| A page that shows a recorded game month by month: map, marches, battles | `lab/chronicle.py` |
| Write a game down month by month for a language model | `lab/review.py` |
| Find known blunders in such a game | `lab/blunders.py` |
| Try armies in many small staged battles | `lab/drill.py` |
| Random armies against random foes in the real game, to test a forecast on the unforeseen | `lab/sparring.py` |
| Learn from recorded attacks how good each soldier is | `lab/school.py` |
| Learn and judge scouting and battle, each by itself | `lab/odds.py` |
| Work out a fight under any conditions (`scripts/odds.py`) | `lab/calculator.py` |
| Play a year of expansion on paper, without the game | `lab/paper.py` |
| Who goes where in that paper year | `lab/paper_plans.py` |
| Does a replay film keep the game's rules | `lab/referee.py` |

## How to work on it

- One change to one module at a time. A module over about 200 lines probably answers two questions.
- No behaviour by the name of a temper. A temper has settings and versions of parts, and those say what it does.
- To move code without changing the bot: `python scripts/same.py check COMMIT` has to find every order the same.
- Whether the bot takes a land whose leaders fell, in three months of the real game: `python scripts/followup.py --world out/The_Dundan_Succession`. Ends with a verdict, or says that there is none.
- To change what the bot does: a new version of a part, tried against the old one with `scripts/growth.py ab`.
