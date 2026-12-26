# How a battle runs, from the game itself

Notes for an exact replay. Battles are now recorded from the running game (see PLAYERS.md), so the
replay needs these rules only for battles that were not. Build 27060954. The rules were read from the
installed program, which was not changed. "Checked" means compared with logs of real fights.

## What the log can show

- `--vcrdebug` on the command line logs `batcrc <checksum> (<tick>)` before and after every action of every soldier. A step changes the
  checksum by exactly its cost in ticks plus the squares moved ahead and across. (Checked.)
- It makes hosting slower: 6.4 seconds instead of 1.5 for a month with one battle of 4,424 actions.
- Without it there is still one checksum every 1,000 ticks. It is a dice value below 10,000 plus the sum of about 60 fields of every soldier.

## Dice

A fixed table of 500 numbers, started from the battle's seed, which is in the log (`createvcr ... seedN`). Checked: it gives the "rand"
value in the log of 63 battles out of 63. Not found yet: where the starting delays of the squads are rolled.

## Time

- A round is 7,500 ticks. The clock moves 10 ticks at a time, and a soldier acts when their delay has run out.
- The defenders act first, then the attackers. Within a side it goes row by row, those nearest the foe first.
- A squad shares one starting delay, so it moves together. (Checked.)

## A step

- It costs 10,000 divided by speed, at least 10, and one and a half times that slantwise. (Checked.)
- Everyone walks by themselves towards the square of the unit that the log names as the target.
- They go slantwise when the target is more than a third as far across as it is ahead. If that square is taken, they try slantwise, ahead,
  across, and slantwise the other way, in that order. After that come dice, and then a search for a way around.
- A square has room for ten points of size, of one side only. Whoever is more than two sizes larger ignores smaller friends and pushes them
  aside. Bushes seem to take room too. (Not checked.)

- Speed is what the unit type has, less the burden of all its armour. A rider has the speed of the mount. (Checked on seven types on foot, not on riders.)

## A blow

A soldier strikes once in 7,500 ticks, with every weapon at once; claws and the like strike twice. Checked on soldiers who were the only one
of their type: of 159 gaps between their blows, 2 were shorter than 7 moments.

Read in the game program:

- A hide of N under armour of A protects by N + A x (40 - N) / 40, not by the sum.
- Both hands on a weapon add a quarter of the strength. Bows and slings add half of the strength, crossbows a third.
- A stab takes 15% off the armour. A blunt hit to the head does a quarter more.
- Several weapons lose attack by the sum of their lengths, less the skill with two hands. Extra ones such as claws and bites do not count.
- Weapons without magic miss the ethereal three times in four.

## Morale and rout

Measured in 360 staged fights, whose logs hold 1,879 checks of squads.

- A squad's check: its morale, plus 5 x the share of its men still there (rounded, halves up), plus dice, against 14 plus dice. It breaks only if it
  is lower. The dice are two open-ended sixes. (Checked: all 1,879 came out this way.)
- The squad's morale is on average 0.8 under that of its unit type, and about 2 under for undisciplined independents.
- Checks begin once at least 20% of the squad's starting men are gone, and nearly always come in rounds when someone died. Groups of four or fewer check whenever they are hit.
- An army with less than half its health left: everyone checks every round, commanders too. With less than a quarter, the whole army runs.
- When the last leader is dead or has run, the army runs as well. Of the independents who lost, 113 ran after losing their leaders and 87 after falling below a quarter.

## Arrows

From 14,595 logged shots, at about 25 foes.

| Squares to the target | Shots that land on a square with a foe |
|---|---|
| up to 6 | 0.47 at precision 8, 0.56 at 10 and 12, 0.67 at 13 |
| 6 to 12 | about 0.20 to 0.34 |
| 12 to 36 | about 0.15 to 0.30 |
| 36 and more | 0.05 |

- An arrow that lands does about the damage that weapon and protection say on paper.
- Ranges come from the game's weapon table: Long Bow 45, Crossbow 40, Short Bow 35, Sling 30, Blow Pipe 8.

## How far this is

Followed action by action, 981 of 1,037 actions were predicted exactly over the first four rounds of three simple fights. In 25 mixed
fights it was 2,571 of 3,089 in the first round, and another 4,803 were not matched to a soldier. Known gaps: the target a squad has before its first logged order, telling similar
squads apart, blows, routs, spells and flyers.
