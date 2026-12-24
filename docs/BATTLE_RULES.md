# How a battle runs, from the game itself

Notes for an exact replay. The replay in the browser walks by these rules, but does not
know the dice, so it is a battle that could have been and not the exact one. Build 27060954. The rules were read from the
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

## How far this is

Followed action by action, 981 of 1,037 actions were predicted exactly over the first four rounds of three simple fights. In 25 mixed
fights it was 2,571 of 3,089 in the first round, and another 4,803 were not matched to a soldier. Known gaps: the target a squad has before its first logged order, telling similar
squads apart, blows, routs, spells and flyers.
