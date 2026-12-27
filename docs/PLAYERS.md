# Scripted players and battle breakdowns

A Python player can play Dominions 6 with no window: it reads its turn file, writes an order file, and the game's own
text mode checks and hosts it. A turn takes 2 to 4 seconds. Every battle can then be read blow by blow.

```
python scripts/players.py play out/Forge_Test --turns 20 --out out/headless
python scripts/players.py battles out/headless --turn 12
python scripts/players.py battles some/log.txt --short
```

`play` starts a new game against the computer in a throwaway profile. Your own saves are never touched. It needs one
saved Middle Age Ulm pretender, like the arena. `--out` keeps each turn's files, log and a diary.

## Dominions, Text Adventure Edition

```
forge.bat adventure
```

This opens a terminal in your browser, with a map beside it. On a new PC, `forge.bat` first sets itself up (about 70 MB from pypi.org).
The first start makes a world for four players; `--map` uses one of yours.

A steward runs your realm: it recruits, builds, researches and leads the armies. People come to you when something needs a god: a captain who
wants to attack too early, a neighbour's herald, a treasurer with too much gold, families from a town you lost. Some months bring two or three
of them, and quiet months pass by themselves. The game itself hosts every month.

- A matter comes up only when the turn file says it is so, and the same one rests for some months. They are in `pforge/adventure/scenes.py`,
  one short function each, so new ones are easy to add.
- An answer gives real orders, or changes for some months what the steward does. A place you pick is attacked at the odds you were told.
- `first X` sets what comes first for good, `end` leaves the rest of the month to the steward, and `wait N` lets several months pass.
- The map shows only what your nation knows. Click a neighbouring province to aim for it.
- Only news that matters is told. `news` has every message, and `battles` the last battles blow by blow.
- `help` lists what else you can type. `attack`, `hire` and `study` give an order yourself, and the steward works around it. `orders` shows what was written.
- The steward starts no war with another god unless you choose it, but it fights back.

Beside the story there are three more views:

- **Orders** shows everything the steward will send this month, with the odds of each attack and what the next fort is waiting for.
  Cancel, change or add any order. The month ends with exactly what is shown.
- **Armies** groups everyone who stands in one place with one order, however many commanders lead them. Add mages or others to an army and they
  follow its leader until they leave it. Drag squads on the field, set orders for one squad or all of them, and write each commander's
  Scripted Orders. A script can be copied to the other mages. Your battle plan stays until you give it back to the steward.
- **Battles** has a 3D replay, and how every type of unit did, with the province defence counted apart. The last 36 months with battles are kept.

Battles are **recorded** while the game works them out. `pforge/players/recorder.py` opens the game that we started, with the rights to read and
to ask about it and no others, and reads the record of every unit on the field over and over: its square, health, and how long it has to wait
until it can act again. `replay.py` makes the film from that and the log. The recording of the last month is kept as `record.npz` in the game's folder.

Checked on seven months played with a copy of a game: all 28 battles were recorded; all 394 squares that the log prints were the recorded ones; of
282,000 moves, 89 were longer than one square, so a step was missed there or a spell moved someone; all 18,182 shots and 98 of 100 blows were tied to
the soldier who made them. Deaths differ from the log by 2 a battle on average. Months take no longer. The places in memory are those of build 27060954. With any other build there is no recording, and the
replay is worked out as described next. The players do not see recordings.

### Battles that were not recorded

A saved battle is the two armies and a seed, and the game's own replay fights it again, which it can only do in its 3D window. So the replay
here is worked out. Who fought, who struck whom, who broke and who died, and when, are in the log that the game writes while it hosts, and so
is the soldier that each squad goes for. Where both armies lined up is in the turn file. The squares after that are hardly ever told.

So the battle is played through again by the game's rules ([BATTLE_RULES.md](BATTLE_RULES.md)), and the blows and deaths in the log are
appointments to keep. This is a guess, and the page says so. It is wrong in places: soldiers who throw but are not known as shooters, like
Cyclops Hurlers, walk into melee. The rules that it does keep:

- A soldier only ever steps to one of the eight squares around, and takes as long for it as in the game. Only fliers leap.
- A square holds ten points of size, of one side. Friends can change places.
- A blow needs two who stand side by side, and a soldier strikes once a round, with each weapon.
- Summoned creatures come where and when the log has their spell. How many is a guess from how many fell and struck. A few types with no spell
  in the log are there from the start.
- A rider and the mount are one soldier. Someone whose horse has died still moves at the horse's speed.

`pforge/lab/referee.py` checks finished replays against these rules, and shares no code with what makes them. In 245 battles, 119 of them
from played games and the rest staged, it found no breach. What does not fit is left out and counted, and the page says how many: 11 blows of 100 in the
played games had nobody free to strike them, and 3 or 4 deaths of 100 have no foe beside them.

How soldiers line up and walk was measured in the real game, with staged fights (see below):

- The middle of the attacker's ground is square 24, 25 and of the defender's 76, 25. Commanders stand exactly where they are told, several to a
  square if need be. Province defence starts in boxes two squares ahead of its commander.
- A square holds ten points of size, of one side only. Each formation fills squares in a fixed order, soldier by soldier in the order of their
  numbers: a box winds outward from its middle and is six squares deep at most; a line is one square deep, and fills left and right in turn;
  a sparse line and skirmishers leave every other square free. A squad whose spot is taken starts from a free square beside it.
- A squad goes at one soldier, whom the log names, and everyone in it steps by themselves. Those who hold set off after two rounds.
- The distance that the game reckons with is the squares ahead plus half the squares sideways, plus 0, 1 or 2 by chance.

Soldiers are this far from their real square, in 25 staged fights that also helped to find mistakes in the rules:

| Moment (about 8 a round) | middle case | four of five within |
|---|---|---|
| up to 8 | 0 squares | 2.2 |
| 8 to 20 | 1.4 | 3.6 |
| 20 to 30 | 2.0 | 3.6 |
| 30 to 40 | 3.2 | 5.7 |
| after 40 | 3.6 | 5.4 |

In other staged fights, looked at only at moments 55 and 56, the middle case was 4.0 squares.
Unit pictures are read from the installed game and never copied into this project.

The steward is a script. No language model is involved. Tales are kept in `out/adventures`.

It listens on this PC only. Peoples who live under the sea cannot be played, because armies are only sent over land.

## Playing one month at a time, from any program

```
python scripts/players.py new out/mygame out/Forge_Test --nation 73
python scripts/players.py show out/mygame               # Markdown, made for a language model
python scripts/players.py show out/mygame --json        # {"state": what you know, "options": what you can do}
python scripts/players.py act out/mygame orders.json    # or - for standard input
python scripts/players.py end out/mygame                # host the month; prints battles and refused orders
python scripts/players.py help                          # every order; --json for a JSON Schema, --tool for a tool definition
```

Orders are a list of small objects, and every one is answered on its own:

```json
[{"do": "move", "who": 45, "to": 12},
 {"do": "hire", "at": 44, "troops": {"67": 10}},
 {"do": "study", "schools": ["Evocation"]}]
```

- An order that fails changes nothing, says why in words, and does not stop the others.
- `options` lists, for each commander, what they `can` do with targets and prices, and under `cannot` the reason for everything else.
- Orders can be added until `end`. Tables, schema, help and the code that carries orders out come from one list, `ACTIONS` in
  `pforge/players/brief.py`, so they cannot disagree.
- Name several nations with `--nation` to play them against each other. In Python, use `Match` in `pforge/players/match.py`.

Any land nation can be played. The god is a copy of your saved pretender, in a form that nation may take and with only that form's own
magic. The game checks it, and a form it objects to is swapped for another. Every Middle Age nation we tried was accepted; games of 5 to 14 months were played with 10 of them.

## Scripted rivals

`pforge/players/brain/temper.py` has six temperaments. `Match.create(..., bots=["raider", None, "sage"])` seats them; `None` leaves a seat to the game's
own AI. The adventure always mixes both. They get the same view and the same orders as anyone else.

| | |
|---|---|
| raider | attacks early, spreads out, breaks treaties |
| turtle | walls, forts and peace; attacks only at good odds, and does not split an army |
| sage | many mages, summons creatures, does not mind the neighbours |
| schemer | spies, mercenaries, peace with everyone until you look weak |
| zealot | priests and temples, sends unfriendly letters |
| reveller | a bit of everything, by chance |

Each also gets its own courage and taste in soldiers from a seed, so two raiders are not the same.

### The parts of the brain

`pforge/players/bots.py` only puts the parts in order. Each decision has a module in `pforge/players/brain`, and most have a name under which another
version can be put in its place. `python scripts/growth.py parts` prints them. Who says nothing else gets each part's usual version, which is not always the
first one in this table: `tests/test_brain.py` lists the usual version of every part that has more than one.

| Part | What it decides | Versions | Module |
|---|---|---|---|
| `garrisons` | how many stand in a land, from all reports so far | `narrowed` | `garrisons.py` |
| `forecast` | the odds of an army against a garrison, how often such odds win, what they cost | `played` types against types, then played through; `summed` strengths only; `raw` the same rules with a curve fitted anew; `taught` also with lessons from recorded fights; `parted` scouting and battle apart (see "Two doubts"), and none of the dials for doubt | `forecast.py` |
| `unseen` | the odds against a land that no scout has looked at this month | `average` like any land, one garrison of `unknown` (48) units, and `unseen_care` (1.25) against the odds; `spread` the chance averaged over 12 garrisons that stand for those recorded games met (`unseen.json`), and neither dial | `forecast.py` |
| `credit` | what the odds gain by how our soldiers will stand | `none`; `squads` more for 20 or more flyers alone against independents, by the squads that `formation=shared` makes of them. Meant to go with that version, but it does not look | `forecast.py` |
| `prize` | what a land is worth, 0 for one we must not touch | `income` taxes of `months`, and `ring` (1.5) gold for each resource of a land beside a fort; `levy` instead of `ring`, the soldiers that those resources would really buy at our forts with the gold there is | `prizes.py` |
| `plan` | which parties could take which land, alone or together, now or later | `together`; `alone` no meeting up; `careful` up to month `early` (3) only attacks won with a chance of `sure` (0.8), with `forecast=taught`; `ahead` the same, and each attack also counts for what its armies could take in the `ahead` (4) months from now with those who are left | `war.py`, `ahead.py` |
| `groups` | which parties the plan considers together | `nearest` each alone, or the nearest two, three and so on; `choosy` also any two or three of the nearest six, and a crowd without one of its members | `war.py` |
| `dealing` | whether soldiers change hands before the armies leave | `stand` everybody keeps theirs; `weighed` in each land of ours a few other deals among the captains there are tried, and the one whose war plan is worth most is made: all with one, even shares, or two or three to one; `tested` the same deals, each played through on paper for the `ahead` months beside leaving things alone, with the same luck for both, and made only if it brings more by over two standard errors, counting the dead, lost battles and captains | `war.py`, `dealing.py`, `playout.py` |
| `follow` | who goes after a garrison whose leaders all fell when it beat us | `none` nobody in particular; `scout` any scout, captain without soldiers or army in reach may take the land alone, and the war plan picks whom it costs least | `war.py`, `follow.py` |
| `waiting` | whether an army that could win now may wait for recruits or others | `planned` if the war plan is worth more that way; `go` an army with a chance of `sure` for an attack alone goes, and the plan is made again without its waiting, unless waiting is worth twice as much or others take its land | `war.py`, `waiting.py` |
| `marching` | how far an army gets in a month, for every part that sends somebody somewhere | `step` one land; `full` as far as the slowest of commander and soldiers can go | `marching.py` |
| `watch` | which armies stay with a threatened fort | `enough` | `marches.py` |
| `onward` | where an army goes that has nothing to attack | `nearest` | `marches.py` |
| `leading` | who leads whom, and when a captain is hired | `muster`; `fetch` leaders walk to soldiers next door and are hired outside forts too; `bands` big armies are also shared out among the captains at hand; `paced` like `fetch`, but captains who stand together sort their soldiers so that slow ones do not hold up fast ones | `leading.py`, `paced.py` |
| `officers` | whether a fort hires another captain before its next mage | `crowd` for 8 soldiers without a leader, and until there are two captains; `winning` also for fewer, if they would likely win a land that no army of ours goes for, every other month at most | `commanders.py` |
| `formation` | squads, places and orders | `sorted` each part of `lineup.py` in one squad; `shared` the same, but flyers sent at the commanders go in up to 3 squads of at least 5 from the same place, as far as the others leave places that the leader can lead without the men losing heart | `formations.py` |
| `recruiting` | everything the gold is spent on, except buildings | `rules` one land after another; `hire` all lands in one plan, same soldiers; `monthly` all lands in one plan, and the party that does best against the garrisons ahead | `recruiting.py`, `shopping.py` |
| `buyer` | which soldiers one land raises for so much gold, for `rules` | `greedy` one by one, whoever adds the most; `best` the best basket there is, in whole numbers, unless one much like it takes clearly more land for the gold and iron of its dead; `party` this month's share of the party that takes the most land, whole parties being fought out beforehand | `buying.py`, `ask/spending.py`, `ask/parties.py` |
| `mercenaries` | which companies are hired, for how much, and whether before or after our own soldiers | `leftover` last of all, now and then, for what such soldiers cost elsewhere; `worth` first of all, whoever is likely to win more land in three months than the price they ask, compared with the soldiers it would have bought, and such a company gets none of our own soldiers, so it is one more party for the war plan, and may be kept for half the price | `mercenaries.py`, `ask/hired.py` |
| `build` | forts, laboratories, who builds and what to save | `circles` | `building.py` |
| `study` | which spell or item the research is for | `liked` | `study.py` |
| `magic` | rituals, forging, searching for sites | `eager` | `magic.py` |
| `errands` | scouts, priests, and leaders left behind | `household` | `errands.py` |
| `faith` | the prophet, and thrones | `nearest`; `free` but nobody with an army, and not the builder of forts | `faith.py` |
| `talk` | letters, peace and war | `moody`; `silent` writes nothing, offers and answers no peace and declares no war | `talk.py` |

A plain bot has its extras set aside by settings, not by name: `talk=silent` leaves out diplomacy, `only_provoked` starts no war, and `steady`
takes away what makes two bots of one temperament differ. The steward has all three.

What else sets temperaments apart are settings too: `line_shape` (how the front line stands), `casts` (how often a free mage tries to summon) and `whim`
(how many of the best research goals are picked between).

Every version gets the `Month` (`month.py`): the view, the temper with its numbers, the memory, and what was decided so far this month. Orders go
through `Month.do`, nowhere else. `Part.keeps` names what a part writes into the memory between months.

**To add a version**, write one function beside the others and put its name above it. Nothing else has to change:

    @PLAN.version("bold")
    def bold(m, parties, worth_of): ...

**To test it**, play it against today's bot. Both play in the same games, half the nations each, and swap in the second game from the same start:

    python scripts/growth.py ab --maps out/mapnuke/nuke_? --seeds 3 4 --tag bold --b plan=bold
    python scripts/growth.py ab --maps out/mapnuke/nuke_? --seeds 3 4 --tag both --a forecast=raw --b forecast=taught nerve=1.4

It prints the difference in lands for all nations and for the top half, give or take two standard errors, and the measures of [SCORES.md](SCORES.md) that
belong to the part. `versus both_a both_b` prints that again. Nations of the two sides may meet late in a game, so a version that changes how we treat
rivals needs whole games: `play --tag x --set plan=bold`, the same without `--set`, then `versus`. A temper can have versions of its own too (`Temper.parts`).

**To change code and nothing else**, `python scripts/same.py check COMMIT` compares every order and memory with the bot of that commit over recorded months.

### What the scripts know about playing well

The steward and the rivals share these habits. The numbers were measured by hosting games.

- **Recruiting.** Gold, resources and recruitment points all run out separately, and the levy is planned around whichever goes first.
  Resources are what the province shows, times 1.15 for each step of productivity and 1.03 for order. Points come from population and are multiplied
  by a fort. What each kind of fort multiplies, draws from the lands next door and has places for is read from the game's own table (`forts.py`):
  15% of their resources to a palisade, 30% to a fortress, 45% to a castle and 60% to a citadel. Commanders in the queue and the crews of mammoths
  and chariots take resources too: counted so, 127 of 176 recorded deliveries come out right, and 58 without them. The game equips the queue in order,
  commanders first, and stops at the first soldier for whom something lacks (48 of 48 first months). So whoever has to wait is put behind those who
  need not. What a fort can spend is what these rules say, without a share learned from month to month.
- **Commanders.** A palisade has one place a month, a fortress or castle two, a citadel three. Plain leaders, scouts and small priests take
  one place, mages, high priests and leaders of 150 take two, and those who are slow to recruit four. What does not fit waits for the next month. The dial
  `heads` says how many a fort may hire in a month, one unless it is changed.
- **Gear.** Gear costs double for giants. What a unit costs in points is an estimate, off by 14% on average over 104 types.
- **Odds.** Scouts name the types they see, and our army is judged against exactly those: see [Who beats whom](#who-beats-whom). What
  reports say about numbers is put together over the months: see [What scouts are worth](#what-scouts-are-worth). Then the fight is [played through](#playing-a-fight-through) to correct the odds.
- **Moves.** All armies are planned together, for what each move is expected to gain: see [Choosing moves](#choosing-moves).
- **Forts.** The second starts as soon as there is land for it, and more follow with land, income and the number of mages wanted.
  One commander, hired among conquered people where possible, builds and leads no soldiers. Forts go where their circles do not share
  provinces, or next to each other when there is no better place. Each gets a laboratory.
- **Gold.** What is not being saved for a fort is spent every month, on mages first, then soldiers and the border guard.
  The capital calls up its sacred troops first.
- **Mages.** One a month from each fort or laboratory unless something else is needed, local mages included. They stay in and study, except for up to two with a big army.
- **Research goals.** One spell or item at a time, chosen for what our mages can cast. `study Falling Fires` in the adventure sets it yourself.
- **Formations.** Each sort of soldier has its own squad, place and orders: see [Formations](#formations).
- **Lost battles.** A place that beat us is not attacked again with as few. That fear fades each month scouts look again, and ends when it changes hands.
  Who is left there is known to a man, from the battle itself: independents who ran away do not come back.
- **Defence.** Armies come back when a rival stands next to a fort.

Compared with the version before, from 15 identical starts with 8 nations on one map with about 20 provinces a player: 8.7 provinces by month 12 instead
of 6.4, and 6.9 mages instead of 4.1. Nations differ a lot: from 5 provinces to 12.

A later version builds forts sooner. From 16 identical starts with the same 8 nations, against the one above: the second fort is seen around
month 7 or 8 instead of 11, and by month 15 there are 2.8 forts instead of 1.8 and 7.9 mages instead of 7.3. Provinces at month 12 are the
same, 7.8. Research is a little behind at that point, 8.8 levels instead of 10.1: the forts have to pay for themselves first.

### What scouts are worth

`ask/garrisons.py` says what is known about each land, and `brain/garrisons.py` remembers it from month to month. Measured in two games against the truth in the host's own file, on all 1,281 inexact reports:

- The percentage in a report is a margin, not an accuracy: 50 from next door, 30 with a scout inside, 10 with a spy. The truth was always
  within it, anywhere in it, and one month's error says nothing about the next. There is no steady bias.
- Independents change in 3 of 100 months, mostly because somebody fought them. A report that contradicts the older ones starts afresh.
- So reports narrow the number down: 12 soldiers off on average after one report instead of 17, and 5 instead of 9 after six and more.
- A land beside ours is reported every month without any scout. For an army that is about to attack, a scout inside is worth a few gold.
  So scouts are hired where no fort is, if the people there offer any, and a fort hires one only when there is none at all.
- A battle shows everyone who took part. After 28 attacks that independents beat off, 25 counts were exact, and three were one to three men too high.
- A lone scout or commander can attack with orders to retreat from the rear, and learns the same: 98 of 98 were exact, and 33 of 35 lived.
  It pays only where the decision hangs on it, up to about 40 gold. In two games that came up three times, so the bot does not do it.

In six pairs of games, the guess at a garrison before an attack was off by 7.8 soldiers on average, against 18.1 for the last report alone.
That won no land that these games could show: -0.1 lands, give or take 1.5.

### Who beats whom

`pforge/players/matchup.py` works out how one army fares against another, and it decides both which provinces to attack and which soldiers to raise for them.
It follows the rules of a blow ([to hit](https://illwiki.com/dom5/melee-roll), [damage](https://illwiki.com/dom5/damage-roll),
[repelling](https://illwiki.com/dom5/repel), [arrows](https://illwiki.com/dom5/precision-roll)) with weapons and armour from the game's own tables:

- **A shield is armour in the way, not a miss.** It stops most arrows. A great sword goes through it.
- **Barbarians** swing great swords and mauls for 21 damage, but wear 8 armour and no shield. In a round a barbarian deals 5.8 damage to heavy infantry and
  7.6 to militia, so armour hardly helps. An archer deals 5.3 to a barbarian, but only 1.0 to heavy infantry. So they are shot, with a line in front.
- **Archers** have 5 armour, no shield and poor morale. Shields and mail make them harmless, and riders who reach them win.
- **Javelins** are thrown twice, a **lance** counts once, **bows** and slings add half of the strength, crossbows a third.
- **A longer weapon** can repel a blow. **Two weapons** get in each other's way. **Heat and cold** around a soldier tire and hurt whoever is next to them. Weapons without
  magic mostly pass through the **ethereal**. **Berserkers** fight on.
- **Poison and spells** are not worked out.

The weights were fitted to 622 staged fights and 652 from recorded games. How well the higher number goes with the winner, where 0.5 is guessing and 1 is always:

| | One number for each unit | Who meets whom |
|---|---|---|
| 1,514 fights in games recorded afterwards | 0.75 | 0.83 |

**Asking for a forecast.** `forecast.py` is the one entry: both sides with their orders, and the ground, go in. The chance to win, the losses and the odds come out.
`FORECASTS` lists those we can swap. `raw` is the rules alone. `taught` adds what recorded attacks have shown about each type of soldier (`lessons.py`, with its table in
`lessons.json`). `python scripts/lessons.py ../*/out --write` makes the table again. Judged on 13,466 real attacks as they were scouted, each without its own start or nation:

| | Skill, new start | Skill, new nation | One-sided calls | of these wrong |
|---|---|---|---|---|
| Before | 0.17 | 0.17 | 30% | 4.7% |
| `raw` | 0.19 | 0.19 | 41% | 5.7% |
| `taught` | 0.28 | 0.22 | 50% | 4.0% (new nation 4.9%) |

Below odds of 1, `taught` says 56% and 54% are won. Against nations there are only 64 fights with both armies noted, too few to trust.

The bot's part `forecast` has them all as versions, and `taught` is the default. `played` is the bot from before: the new rules, but the old blend and curve and the hand-made list below. Over 1,308
armies and lands in the recorded months the new rules alone move its chance to win by 4 points either way, from 41% to 42% on average.

Then 2,166 real fights showed where the equipment misleads. Each of these held in both halves of the games. Barbarians, Wolf Tribe and Deer Tribe count as 0.7, 0.75 and
0.8 of what they look like, and Woodsman blowpipes as 1.6. A mage among them makes 1.12 times as much, not 1.6 as we had assumed.

**Two doubts.** Who stands there, and who wins if we know that, are two questions. `ask/scouting.py` answers the first and knows no armies. `KNOWN` in `forecast.py`
answers the second, fitted only on true garrisons (`known.json`). `ask/chances.py` averages the second over the first and says how much of the doubt comes from each.
`python scripts/odds.py "25 Heavy Infantry" "about 50, 60: Militia, Archer" --sizes 10 20 40` works out any fight, and `python scripts/odds_learn.py ../*/out --write` makes both
tables again and judges them. What reports tell, from 10,883 monthly looks in nine starts, against the garrisons that lands began with, where nobody has fought since:

| Looks | Off by | Within a quarter | 90% range holds | Width of that range, against the number |
|---|---|---|---|---|
| 1 | 19% | 72% | 89% | 0.86 |
| 2 | 14% | 85% | 87% | 0.60 |
| 3 | 11% | 92% | 89% | 0.49 |
| 4 to 6 | 9% | 95% | 89% | 0.38 |
| 7 or more | 6% | 99% | 92% | 0.26 |

Errors of two months have nothing to do with each other. The two names given never change unless the garrison does, so looking again says nothing about the make-up, and
make-up is the larger doubt: garrisons reported as "Militia, Archer" mostly have some ten Heavy Infantry that nobody mentions. Lands where others have fought since are off by more.

On 16,974 attacks, each judged without its start, `parted` is a little better than `taught`: skill 0.245 and 0.236, log-likelihood of a fight +0.0039 ± 0.0013. Knowing the garrison to
a man would give 0.32. The rest is the dice of the battle, or what the forecast does not know: terrain, the shape of a formation and scripts are not in it. The doubt it puts down
to scouting is about three quarters of what it really is. A month takes the bot 0.47 seconds with `parted` and 0.08 with `taught`. No game has been played with it yet.

**Known miss:** in staged fights at even strength, heavy infantry alone lost to barbarians far more clearly than this expects.

Orders were compared in 960 staged fights with the same soldiers. The result runs from -1, we are wiped out, to +1, they are, averaged over eight sorts of enemy, give or take 0.07:

| Army | Orders | Result |
|---|---|---|
| Infantry and cavalry | cavalry charges the rearmost | +0.35 |
| | cavalry charges archers | +0.18, but +0.67 where there are archers |
| | cavalry waits, then takes the closest | -0.04 |
| Infantry | in front, hold and attack | +0.16 |
| | in front, attack at once | +0.19 |
| | far back | -0.06 |
| Militia and infantry | side by side | -0.02 |
| | militia as a screen in front | -0.35 |

After these fights only the cavalry changed its orders. Attacking at once and aiming bows at archers made no clear difference, and the screen that guides suggest did harm.

A later test at equal gold agrees. A small militia wall in front, paid for with fewer infantry, mostly did not pay:

| Against | Infantry only | Infantry behind a militia wall |
|---|---|---|
| 14 Heavy Cavalry | 32 infantry won 12 of 12 | 24 infantry behind 11 militia won 3 of 12 |
| 9 Knights | won 1 of 12 | won 3 of 12 |

Only one arrangement was tried, and the militia replaced infantry. Adding militia to an army that stays the same was not tested.

### Formations

`pforge/players/lineup.py` gives every soldier one of five parts, read from the game's unit tables. The bots, the odds and the army tester all use the same list.

| Part | Who | Where | Orders | Fewest |
|---|---|---|---|---|
| line | everyone else on foot | 5 squares ahead | hold and attack the closest | |
| shoot | bows, slings and the like on foot, flying or not | 3 back | fire at the closest | 4 |
| ride | anyone mounted, with or without a bow | 3 ahead, on one flank | attack the rearmost, or the archers where scouts have seen some | 4 |
| fly | flyers who do not shoot | 5 ahead, on the other flank | fly and attack the commanders | 8 |
| trample | whoever tramples, or rides something that does | 14 ahead, since they walk over friends as well | attack the closest | 2 |

- A squad smaller than the last column joins the line, if there is one.
- **Flyers** with these orders count 1.9 times in the odds and when choosing recruits. An army without its leaders runs.
- **Flyers in several squads** find several commanders at once. In staged fights against 74 garrisons, 40 Spire Horn Warriors won 0.66 in one squad, 0.83 in two and 0.86
  in three, 23 of them 0.46, 0.60 and 0.69. A fourth squad added nothing, one spot did as well as three, and there was no harm against a lone
  commander, though only two garrisons had just one. `formation=shared` does it, `credit=squads` lets the odds know. Neither is on by default, and
  no game has been played with them. Tramplers get worse when divided.
- **Tramplers** get extra damage in the odds against anyone smaller than they are, and none against others.
- The shape of the line depends on the temperament. Raiders use skirmishers and turtles a double line. With fewer than 6 archers to wait for, the
  line follows the temperament's stance, which for some is to attack at once.
- Squads of fewer than 12, and those of commanders who cannot lead 80, stand in a box instead. Commanders stand 10 squares back.

### Playing a fight through

Adding up both armies says nothing about distance, time or panic. `pforge/players/clash.py` plays the fight round by round, with averages instead of dice: soldiers walk up, shoot,
use their lances once, tire, lose heart and run, by the rules in [BATTLE_RULES.md](BATTLE_RULES.md). What is left of both armies corrects the odds from `matchup.py`. The knob `play` says how
much: 0 is not at all, 1 is the correction as it was fitted. It is only used where scouts have named the troops.

| | Old odds | Fight played through | Both |
|---|---|---|---|
| 3,773 staged fights, right about the winner | 67.4% | 70.5% | 70.8% |
| 8,829 recorded attacks on independents, right about the winner | 83.7% | | 84.1% |
| the same attacks, log-likelihood (nearer 0 is better) | -0.424 | | -0.408 |

The staged fights were held out: the model was fitted eight times, each time without some of the enemies, and judged on those. The recorded attacks were not: the last two rows
are measured on the same attacks that the mix was fitted to. 84% of those were won, so calling every one a win would be right as often. The gain there is in how sure to be, not in who wins.

- Mages, spells and poison are left out, and so is everything sideways: flanks are only a share of men who get past the line.
- A fight takes about 0.3 to 0.5 milliseconds. Answers are kept, so the same fight is not played twice. In a made-up realm with 8 armies, a month's plan took 0.1 seconds.

### Soldier by soldier

`pforge/players/fray.py` fights a battle out with a square, a foe and nerves for every soldier, some twenty times over, and counts who wins. Only the buyer `party` uses it. On the
fights it was built with it is right about the winner in 81% of 878 random ones and 77% of 1,790 of first parties against garrisons. Independents start at random: each of their squads
anywhere within 10 squares of the commanders, archers 10 further back (150 recorded battles).

Three rules of the game are known better by now and wait behind switches in `fraymen.Rules`, **off until somebody turns them on**, because the forecasts were fitted without them:

- `mixed`: our army stands as `ask/parties.py` draws it up, a squad for each leader with a share of every type in it. `judge(…, joined=…)` says which entries stand
  in one squad. They keep their own bodies and weapons, but have one place, one order and one morale, the average of those still standing.
- `ordered`: the order says who shoots, javelins too (`docs/BATTLE_RULES.md`, "Arrows").
- `own`: everybody shoots at the enemy nearest to him. The logs show it, but the forecasts did not get better.

`fray.GAME` has the first two. `parties.Trials(…, rules=fray.GAME)` tries parties with them; no part of the brain does so yet.

`arrange.py` searches with it for a better way to stand, and **that does not help yet**. In 77 match-ups, fought up to three times each in the real game, the usual way won 52% and the found
one 50%: a difference of -2 points, give or take 10, where the model had promised +17. Gold lost went from 141 to 155, give or take 18. An earlier search over 93 match-ups found nothing either
(-1, give or take 7). `lab/sparring.py` draws and fights such match-ups.

### Choosing moves

`pforge/players/brain/war.py` plans all armies at once. A move is a land, the armies that take it, the place next to it where they meet, and how many months that takes.

- **What a move is worth**: the chance to win times what the land is worth, less the gold in soldiers it is expected to cost, divided by the months it keeps them busy.
- **The chance** comes from the odds, by the curve of the `forecast` in use. For `played` it was fitted to 8,829 attacks on independents: half are won at odds of 0.44. For `raw` it was fitted to
  13,466: half are won at 0.62. Fewer than 30 soldiers win less often at the same odds, and against another nation the same odds count about a third (64 attacks).
- **The cost** is 24% of the army for a battle won at even odds, 10% at odds of 2 and 6% at 3 (1,437 won attacks, `growth.py losses`), and 62% for a lost one (281 attacks, and 636 staged fights). `blood` says how much a gold piece of soldiers counts against one of land.
- **A land** is worth 400 gold and 8 months of its income, more for a throne or beside one of our forts. A rival's land counts by temperament.
- **No gambles early**: with `careful` and `ahead`, only attacks won with a chance of 80% are made in the first three months.
- **Looking further**: with `ahead`, the default, a move also counts for the lands its armies could take afterwards, with fewer soldiers after each fight (`ahead.py`).
- **Meeting up**: armies up to 4 months of marching away can be part of a move. Next month's recruits count as an army that has not left yet.
- There is no smallest army. Nerve divides the odds, so a careful bot sees a worse chance.
- The best set of moves is searched for with no army used twice and no land taken twice. It keeps the best 40 half-made plans at each step, so it can miss the very best.
- Whoever has no move worth making goes towards a place they can take, to a stronger army, or to the border.

### How far armies march

`ask/travel.py` says how far an army gets in a month. What the ground costs is in the manual of Dominions 6 (chapter 5.1), how far each type marches comes from the
game's own program (`Kind.march`). `scripts/travel.py play` gives random marching orders in real games and `check` compares: of 5902 marches
in five games 98% went as forecast.

- The slowest of commander and soldiers decides. One order for the far land is enough.
- **Land of others can be crossed**, it only costs more, for leaving and entering alike: 4 points on foot, 3 if everybody in the army is
  stealthy, 1 if everybody flies. All 1096 marches of fliers went by this rule, 577 of them over foreign land. Without the discount for the
  stealthy, 14 of 20 of their marches that were 1 or 2 points short arrived; with it, none of 49 that were short did.
- The first step is always allowed, even if it costs more than a whole month has.
- **Armour slows an army on the map**: up to 6 points for mail, nothing for shields and helmets. A commander goes 2 points farther than a
  soldier of the same type, and riders go as their mounts do. The map move in the unit's table leaves all of that out.
- Snow makes each half step a point dearer. It lies where the cold of the dominion and the season add up to 1 or more: a degree colder in
  months 9 to 11 of each twelve, warmer in 3 to 5, never in caves. Rivers can be crossed under the same condition, passes at -1 or less.
  The turn file tells the dominion's cold in our own lands only; others are taken for mild.
- Marches on foot of two steps or more: in the two games not used to find the rule for armour, 119 of the 121 it promises arrived, and 43
  that it does not promise arrived as well. Fliers: 54 of 55 in all five games.
- In two games of the bot with `marching=full`, played before armour was counted, 104 of 199 far marches arrived, and some armies tried the
  same one for months. The troops of 125 are roughly known: this rule would have ordered 42 of them, of which 41 arrived.
- Not explained: of the marches on foot that the rule calls 1 or 2 points too dear, about one in ten arrives all the same. Some of those
  cross land that is cold by exactly one degree, where 22 of 76 went as if there were no snow. Leaving snow out would be wrong more often.
  So the rule errs towards too short. How old a commander is (the old are slower) is not known either.

### Expansion, measured against good players

Beating the game's own AI says little. The guides ask for [12 provinces by turn 12 and call 15 to 20 good](https://illwiki.com/dom5/expansion).
`scripts/growth.py` plays our bot in every seat and holds it against that:

    python scripts/growth.py play --maps out/mapnuke/nuke_? --seeds 3 4 --tag mine
    python scripts/growth.py show before mine

The base is always the same [MapNuke](https://github.com/nuke-haus/mapnuke) maps (6 players; three with 16 provinces each, three with 24) and 18 Middle Age nations. Each
god has an ordinary build and stays at home: with an awake fighter expansion is too easy to tell us anything. The build is order 3, production 2 or 3,
dominion 5 or 6, and growth or misfortune as far as the points go. `Match` asks the game what each god can afford.

| Provinces at the start of month | 4 | 7 | 10 | 13 |
|---|---|---|---|---|
| Guides, at least | 3 | 6 | 9 | 12 |
| Before | 2.2 | 4.3 | 6.8 | 9.6 |
| Now | 2.4 | 4.9 | 8.0 | 10.9 |

That is six games with six nations each, none of them used while tuning. The gain at the end is 1.3, give or take 1.3, and over the whole year 0.7, give or take 0.5.
So it is better, but still short of the guides, and nations differ from 4 to 19. What helped:

- **Prophet and second captain in month 1**, so that the first army marches in month 2.
- **Troops by what is scarce.** A capital has about 190 resources a month, enough for some 12 infantry, while recruitment points are left over.
- **The lands around the capital first**: a fort draws on their resources.
- **Horses count.** Scouts report riders only. Light cavalry beat us in half the fights that looked safe.
- **Always a captain at home.** Twelve to eighteen soldiers used to stand there each month with nobody to lead them.
- **Parties meet up** beside a place that none of them can take alone.
- **The second fort starts around month 8 or 9**, after the armies. By month 20 there are as many forts as before (1.9 and 2.1), with a quarter more gold (three games).

More caution (odds of 1.6 instead of 1.2) made no difference. An army still walks one province a month: two through our own plains would work for most, but not an
attack two provinces away.

The table above is from before the armies planned together. Since then each change was tried against the bot without it, in the same games, 54 nations each time.
Lands after twelve months:

| Change | Maps | Before | After | Difference |
|---|---|---|---|---|
| Odds that learned from recorded fights (`forecast=taught`) | 16 lands for each nation | 11.2 | 12.4 | +1.2 ± 0.5 |
| Only safe attacks in the first three months (`plan=careful`) | 16 | 11.6 | 12.1 | +0.6 ± 0.5 |
| Leaders walk to soldiers who have none (`leading=fetch`) | 24 | 13.2 | 15.0 | +1.8 ± 1.1 |
| Looking four months ahead (`plan=ahead`) | 24 | 15.0 | 15.0 | 0.0 ± 1.3 |

The ±0.5 in the first two rows is one standard error. The 95% margin is about twice that: ±1.0.

Then captains shared out big armies, soldiers went on being hired while a fort was saved for, and nobody with an army became the prophet: 15.1 and 15.3 lands (+0.2 ± 1.1).
Gold left over fell from 27 % to 12 % of what there was, so the last two are the default. Sharing out is not (`leading=bands`): our parties have 20 soldiers on average,
and a typical land asks for 45.

Looking ahead took no more land, but it lost 104 armies instead of 165 for the same. That is why it is the default.

All of it together, against the bot as it was before (commit cb3c3db), on the three big maps with three seeds each: 15.5 lands instead of 12.0 (+3.5 ± 1.5), and 89 % of
the attacks won instead of 83 %. These were separate games, in which all six players used the same bot.

### Searching for better numbers

`scripts/tune.py` plays for hours by itself and sums up what it learnt on one page:

    python scripts/tune.py run --name first --hours 8
    python scripts/tune.py report --name first
    python scripts/tune.py stop --name first

- **What it tunes.** The 41 knobs in `pforge/players/dials.py`, such as the odds needed before attacking or the month to start saving for a fort.
- **How.** Each nation in a game plays its own settings: one as we play now, two with random changes, three with what looks best so far.
  A statistical model keeps apart what the nation, the map, each knob and luck did (`pforge/lab/tuning.py`).
- **What counts.** Lands in the second half of the year, plus 1 for each fort and 0.2 for each mage. Otherwise it would win land by never building a fort.
- **The check.** The last 30% of the time goes to fresh games: everyone plays the winner, then the same games as we play now.
- **The report.** What each knob does, and where the bot is weak whatever its numbers: nations, months without an attack, enemies who are harder than they look.

It looks at each knob on its own, not at pairs that only work together. It starts a game only while enough memory is free, runs below normal priority, and goes on where it stopped.

### Older comparisons

In six mixed games on the same map, after 13 months, the scripted rivals held 10.0 provinces on average and the game's normal AI 6.4. These are small tests. In an earlier one, one game was stopped by an error in one of Dominions' own random events. The same month passed
when it was hosted again, so `Match` now restores the month and tries up to three times.

## Writing your own player

`pforge/players/captain.py` is a small example. A player is any object with `turn(view)`, and optionally
`learn(me, battles, refused)` to hear what happened. Pass it to `pforge.players.headless.play(..., player=...)`.

- `view.orders` is the order file. To look: `commanders`, `units`, `provinces`, `gold`, `gems`, `research`, `treasury`,
  `rituals`, `spells`, `levels(c)`, `worn(c)`, `afflictions(unit)`. To act: `order(c, what, target)`, `hire`, `defend`,
  `build`, `study(first, next, ...)`, `cast(c, spell, target)`, `forge(c, item)`, `empower`, `equip`, `give_gems`, `bid`,
  `message`, `offer_peace`, and `do(c, what, target)` for special orders such as `CLAIM_THRONE` or `ASSASSINATE`.
- `view.orders.why_not(c, what)` says in words why a commander may not do something, or nothing if they may.
- For battle: `join(c, troops, squad)`, `deploy(c, squad, "hold and attack", "cavalry", "line", x=5)`, `stand(c, ...)` and
  `script(c, ["hold", spell_number, "cast"])`.
- `view.reports[province]` is everything the player may know about a province, with `scouted` for the enemy units the game
  reports there. `view.holders` is just the owners.
- `view.news` holds the month's messages, `view.scores` the income and score graphs, `view.companies` the mercenaries,
  `view.treaties` and `view.enchantments` the rest.
- `view.links`, `view.borders`, `view.names` and `view.mine` are the map, and `view.near(province)` the neighbours an army can
  walk to this month. Rivers and mountain passes are closed for much of the year.

It knows only what a person at the screen could know. That takes care, because a turn file holds more than the game
shows. **[TURN_CHECKLIST.md](TURN_CHECKLIST.md) lists every piece of information and every order a player has, what we
cover, and what must stay hidden.** Use `view`, and do not read the turn file yourself.

## The example player

It offers peace to everyone it meets, names a prophet and claims thrones, hires infantry and mercenaries, has its smiths build
clockwork soldiers and lead them, attacks what the scouting reports say it can beat, guards its border and builds forts.

In eight test games of 16 turns on one map against normal computer players it ended with 8 to 16 provinces, 12.5 on average.
The version before it averaged 9.8 over five games. So few games on one map show a direction, not an exact gain. It is still a
beginner: it leaves 1,000 to 3,600 gold unspent.

## Fair play

- **Where the rules come from.** Prices, spells, items and who may do what are read from the installed `Dominions6.exe`
  (`pforge/players/gamedata.py`, read only), so any nation can be played and a game update brings its own numbers. If
  an update moves the tables, reading stops with an error instead of guessing.
- The game drops moves that are not legal and orders the commander may not do. It does **not** check every price: it
  believes the order file. So every paid order takes the real price from the treasury in the same step.
- The game has its own cheat check, which reports gold that appears from nowhere. It stays on, and every report is
  kept in the diary. There were none in the test games.
- The number in each file that says which copy of the game wrote it is never changed.
- The example player only knows Middle Age Ulm. The scripted rivals and the adventure play any land nation.

## Battle breakdowns

From the log the game writes with `-d`: both sides' health each round, who struck whom with what, volleys, spells,
every death with what killed it, squads that broke, armies that routed, and who fled. The game names a unit as it dies on
the line after the blow, so kills are exact.

With the turn file from the same hosting, sides and starting numbers of the player's own battles are exact too. With a
log alone, sides are worked out from who hits whom and which side lost health. We checked that against five new
games where the truth was known: 2,043 deaths on the right side, none on the wrong one, and 393 (16%) left open because
the clues were not clear enough. Those are listed as unclear.

- Hit rolls, damage rolls and hit places are **not** in this log. Only the game window's battle replay shows them.
- Battles hosted without a kept log cannot be broken down afterwards. That includes the first 19 turns of `forgewar`.
- A monster type shows as "monster 50" until one of them has been named in a log of the same game.

## Staged fights

To find out how the game behaves, let it fight. `scripts/staged.py` puts two armies of your choice next to each other on a bare copy of a map
and hosts the month without a window. Your own games and the installed game are not touched.

```
python scripts/staged.py "40 Militia" "15 Heavy Infantry" --times 20          # who wins, and how often
python scripts/staged.py "20 Warden of Avalon line, 8 Crosswielder skirmish -4 6" "8 Jotun Herse box 5 0" --bless 1
```

The second one prints where everyone stood after one round. That needs sacred troops: priests bless them, and the game then writes down the
square of each. Twenty fights take about 15 seconds. From Python, `Stage.fight` in `pforge/players/staged.py` also gives the whole battle, every
square and every distance. The map needs neighbouring provinces without guards of their own; `out/Forge_Test` has five pairs.

Until 27 December 2026 the copy lost the pictures of the cave planes, and the game laid the ground of the caves over the low-numbered lands above.
Moves into the rock walls among them were refused. Fights staged before that on a map with caves may have stood on such ground.

### The army tester

`scripts/drill.py` tries whole armies against the same 191 garrisons that our bots met in recorded games, led by the commanders they really had.

```
python scripts/drill.py rank 71                  # a nation's troops, alone and in twos, for two months of what its capital brings in
python scripts/drill.py tactics 71 "25 Spire Horn Warrior, 20 Spire Horn Archer line -5 0 fire/closest"
python scripts/drill.py versus 71 "25 Spire Horn Warrior line 5 0 hold and attack/closest" "25 Spire Horn Warrior box 5 9 fly and attack/commanders"
python scripts/drill.py garrisons out/growth/some.json          # take the foes from other recorded games
```

- The first figure of each line is the share of its own gold that an army brought through, counting a lost battle as nothing.
- `rank` lets everyone fight a few times, and only the better half goes on to more. `tactics` tries every way to use the first squad.
- `versus` and `tactics` compare armies foe by foe, with two standard errors. A smaller difference is called no clear difference.
- Fights are kept in `out/drills/fights.jsonl`. Asking again costs nothing, and asking for more only fights the new ones. Each game side by side takes about 1.4 GB (`--workers`).
- **Commanders and troops** can be of the same type. So recorded games keep the types of the commanders, whom the turn file lists by themselves, and the tester sets them up as commanders.

## Looking over their shoulders

Averages hide blunders. `scripts/review.py` plays a real game and writes down what every nation saw and ordered each month:

    python scripts/review.py play --maps out/mapnuke/nuke_a --seed 620001 --months 12 --tag mine
    python scripts/review.py warn mine                                  # what looks like a blunder, how often, with examples
    python scripts/review.py compare before mine                        # the same per hundred nation-months, side by side
    python scripts/review.py read mine --nation 60 --months 3-8         # the board in words, for a language model or a person

`--keep` keeps the turn and order files. A page has about 600 words: lands, neighbours with the best odds
of the army beside them, commanders with orders and months without any, and last month's battles with the odds foretold. Each warning is a short function
in `pforge/lab/blunders.py`. Whoever finds a new kind of blunder by reading adds one, so that nobody has to read for it again.
A warning is a question, not a verdict: an army may stand still for a good reason.
