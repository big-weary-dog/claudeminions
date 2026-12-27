# Battle rules

How a battle runs, for replaying one exactly. Battles are normally [recorded from the running game](../bot/findings.md#battle-replays),
so these rules matter for those that were not. They hold for game build 27060954. They were read from the installed
program, which was not changed. "Checked" means compared with logs of real fights.

## What the log can show

- `--vcrdebug` on the command line logs `batcrc <checksum> (<tick>)` before and after every action of every soldier. A step changes the
  checksum by exactly its cost in ticks plus the squares moved ahead and across. (Checked.)
- It slows hosting: 6.4 seconds instead of 1.5 for a month with one battle of 4,424 actions.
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

A lance hits harder on each soldier's first blow, whichever round that falls in. Measured over 1,988 logs: an Ice Lance or light lance does about 4
damage more, a heavy lance (a single charge) about 9.5 more than spears do. An Ice Spear stays the same from round to round. The log shows the
damage only for blows that land on a shield (`hitunit2: shielddmg`).

## Fliers

- Told to fly and attack, they take off at once and first land and strike at about tick 7,600 to 8,500, whatever the distance or formation.
  Told to hold and attack, they strike at about 23,000. Told to attack, they fly in box or skirmish and walk in line, double line or sparse line.
- The whole squad goes at one commander and comes down at the same tick in the 5 x 5 squares round him, two to a square, on random squares:
  8 to 16 of the 16 places next to him, then most of the rest one ring further out, and further only where the garrison holds the squares.
  Then they wait 250 to 500 ticks. (From 12 recorded fights.)
- Only about half to two thirds strike in the round they land, the rest in the next. Why is not settled; probably those in the outer ring,
  or whose target is already dead, have used up the round.
- Garrison soldiers turn on fliers that have landed.

## Independent commanders

- All start at (76, 25), the middle of their side, with their soldiers round them. (From recordings.)
- They first step at about tick 2,000 to 2,900, then follow their advancing soldiers at an ordinary pace, just behind or among a squad,
  reaching about 68 to 73 along the field by tick 7,000 to 8,000. Casters stay where they started.

## Crewed mounts

The rider, the mount and any others riding it are separate soldiers in one group. Mammoth riders and elephant riders have such crews.

- Each square trampled costs a delay of 1,805 ticks straight, mostly a step and 0.625 of one.
- While trampling, once a round the rider, both crew and the mount each strike a neighbour. The crew also shoots while the beast moves.
- Of the blows a mammoth group received, 93% hit the mammoth, 4.5% the crew and 2.8% the rider.
- If the mount dies, the rider and crew fight on foot in that square. If the rider dies, the crew and mount fight on.

## Morale and rout

The formula was measured in 360 staged fights, whose logs hold 1,879 checks of squads; every one came out this way. Each round the log prints
`Squad N (kind) has P morale problems (ss left/started, limit L, sm M) round r`.

- P is 100 for each soldier who died this round and 1 for each one wounded. L is half the number left, rounded down. M is the squad's morale.
- A squad with more than four left is checked only if P is above L and it has lost enough of its starting men: 5% for each point of M above 5,
  at least 10% and at most 40% (morale 7 or less 10%, 10 gives 25%, 13 or more 40%).
- A squad of four or fewer is checked when P reaches L, or 1 if L is nothing. A single commander is likewise checked whenever hurt.
- The check: M, plus 5 x the share of its men still there (rounded, halves up), plus dice, against 14 plus dice. It breaks only if it is lower.
  The dice are two open-ended sixes.

A squad's morale M starts from that of its unit type, give or take 1:

| Commander's leadership | By the number of squads |
|---|---|
| 10 | -1, and -1 more for each squad beyond one |
| 50 | 0 for up to two, then -1 for each more |
| 100 | +1 for up to three, then -1 for each above three |
| 150 | +2 for up to four, -1 for all with a fifth |
| 200 | +3 for all five |

Sparse line and skirmish take 1 more. Undisciplined units always count as skirmish, and one of them makes the whole squad undisciplined.

A squad of several types has one morale: the average of those still standing, rounded, anew at each check. So the brave break with the timid:
8 Sobek Warriors (13) among 22 Runners (8) are checked at 9 or 10 (480 real fights of C'tis). Every type of a garrison of independents stands in
a squad of its own; not one of theirs was mixed. The rule is the same for both sides.
Friendly dominion and the home province add 1 each, a standard or an inspiring commander adds its own bonus. Independent garrisons run about
half a point above their type's morale with one or two kinds in them, 0.5 to 1 below with three, 1.2 to 1.5 below with four, and undisciplined
ones about 1.5 to 2 lower still. Commanders have their type's morale or 1 more.

The army as a whole:

- The log's `teamhp X max Y` counts the health of those still fighting. Those who fled count as lost, and mounts count 25%.
- Under half its health, everyone checks every round (`autobreak`), commanders too. A man alone who fails runs: at morale 10, about 40% of
  the time.
- With less than a quarter left, the whole army runs.
- When the last leader is dead or has run, the army runs at once. Of the independents who lost, 113 ran after losing their leaders and 87
  after falling below a quarter.

## Arrows

From 14,595 logged shots, at about 25 foes.

| Squares to the target | Shots that land on a square with a foe |
|---|---|
| up to 6 | 0.47 at precision 8, 0.56 at 10 and 12, 0.67 at 13 |
| 6 to 12 | about 0.20 to 0.34 |
| 12 to 36 | about 0.15 to 0.30 |
| 36 and more | 0.05 |

- Whether a squad shoots is a matter of its order, for javelins as for bows. On "attack" nobody throws (40 fights, 0 javelins). On "fire" they throw
  as soon as somebody is in reach, until nothing is left. On "hold and attack" nobody throws while they hold or walk; from about tick 30,000,
  twice the time they hold, those who have met nobody yet are given the order to fire (13 javelins a fight from 20 men, or none if the foe was
  there before). Why at that tick is not known; the logs show it, the manual does not say. Garrisons with javelins act as if told to fire.
- "Hold and attack" holds until about tick 14,300, two rounds. A line at x 5 then meets the garrison at about 22,600, against 17,400 when told to
  attack; at x 14 it is 19,700 against 14,100 (averages of 259 armies). What it changes for the fight is in [findings.md](../bot/findings.md).
- Everybody who shoots takes the enemy nearest to him, not one of the squad that his own squad goes for (C'tis: 186 shots a fight at the
  Runners in front; 175 when reckoned so, 81 when the whole squad aims at one squad).
- An arrow that lands does about the damage that weapon and protection say on paper.
- Ranges come from the game's weapon table: Long Bow 45, Crossbow 40, Short Bow 35, Sling 30, Blow Pipe 8.

## How far this is

Followed action by action, 981 of 1,037 actions were predicted exactly over the first four rounds of three simple fights. In
25 mixed fights it was 2,571 of 3,089 in the first round, and another 4,803 were not matched to a soldier. Known gaps: a
squad's target before its first logged order, telling similar squads apart, blows, routs, spells and fliers. The sections
on fliers, commanders, mounts, lances and morale come from logs and recordings, not from this step-by-step check.
