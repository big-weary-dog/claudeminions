# The modules of the bot

Read this before the code. It says which module answers what, and which may use which, so nobody has to read all of them.

## Four layers

| Layer | Folder | What it does | May use |
|---|---|---|---|
| Game | `pforge/players/*.py` | reads turn files, writes orders, knows the units and the rules of battle | itself |
| Questions | `pforge/players/ask/` | answers one plain question about the game | game, other questions |
| Decisions | `pforge/players/brain/` | chooses, by what the questions say and what this player values | game, questions, other decisions |
| Lab | `pforge/lab/` | plays test games, measures, reviews | everything |

`tests/test_modules.py` checks who uses whom, and that every question module is in the list below.

**A question** takes a `view` or plain values and returns an answer. It gives no orders, keeps no memory, rolls no dice, and does not know the
`Month`, the temper or the dials. If the answer depends on what somebody likes, it is a decision. Anybody can ask: the bot, the adventure, the
court, a test.

**A decision** is a `Part` with versions, so another one can be put in its place (docs/PLAYERS.md). It gets the `Month` and gives orders only
through `Month.do`.

## The questions

| Question | Module |
|---|---|
| Where do our forts stand, which are unfinished, and where could a fort or laboratory go? | `ask/buildings.py` |
| Who is good at what among commanders, and who leads whom? | `ask/captains.py` |
| What does a mage bring, in research and paths? | `ask/scholars.py` |
| What can a land raise in a month, and what is still free of it? | `ask/means.py` |
| Which of our lands are exposed, quiet, or next to rivals? | `ask/borders.py` |
| What is a soldier worth in battle, whoever they meet? | `ask/strength.py` |
| How many stand in a land, and who, from what scouts and battles have told? | `ask/garrisons.py` |
| Who wins a fight against whoever stands in a land, and what does it cost? | `ask/fights.py` |
| Which soldiers have no leader, and who could lead them? | `ask/companies.py` |
| Which spells and items could our mages reach, and which spells can one of them cast? | `ask/spells.py` |
| Whom can a province of ours recruit, and for how much? | `ask/hiring.py` |
| What can we do this month, commander by commander and land by land? | `ask/options.py` |
| How do things stand this month, as data? | `ask/situation.py` |
| How does the month read, for a language model? | `ask/report.py` |

## How to work on it

- One change to one module at a time. A module over about 200 lines probably answers two questions.
- No behaviour by the name of a temper. A temper has settings and versions of parts, and those say what it does.
- To move code without changing the bot: `python scripts/same.py check COMMIT` has to find every order the same.
- To change what the bot does: a new version of a part, tried against the old one with `scripts/growth.py ab`.
