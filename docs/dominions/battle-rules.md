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

## Setting off

The log gives the distance of every squad of the attacker from the enemy it goes for, about every 1,250 ticks. Read from that:

- "Hold and attack" stands still for two rounds, 15,000 ticks, and then goes: half of 527 squads set off within 14,500 to 15,250 by the log, whose
  ticks are rounded down to a thousand, and the pace of the squad made no difference. A line at x 5 then meets the garrison at about 22,600,
  against 17,400 when told to attack; at x 14 it is 19,700 against 14,100 (259 armies). What it changes for the fight is in
  [findings.md](../bot/findings.md).
- The undisciplined do not hold. They go at once, at their full pace: 75 of 82 such squads, against 52 of 1,783 others. So a few Salamanders or
  Revelers in an army meet the garrison alone, while the others still stand. The manual says it too: they take no orders and always
  skirmish, unless the leader has `undisleader`, and one of them in a mixed squad makes the whole squad so. (The formation, the exception and the
  mixed squad are from the manual, not measured.) Those told to fire do shoot; the simulator lets them keep both orders to fire.
- Garrisons go at once, at the pace of their type.
- A squad goes for the enemy closest to its first soldier, and all of it for that one. It is told anew about every 1,250 ticks, in the fight too.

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

## Where a blow lands

From the manual ("Hit locations", "Hitting mounted units", "Limb cap"); the armour of each place is in the game's table of armour, which gives for every
piece the places it covers (1 head, 2 chest, 3 arms, 4 legs, 6 all of them). `Kind.cover_by_place` reads it.

Each rule says whether it was measured or is only from the manual.

- Chest 50, arms 20, legs 20, head 10 in a hundred. From somebody two sizes larger, or on a mount so much larger: head 20, legs 10. (Manual only: the log does
  not say where a blow lands.)
- Size and length of the weapon, 1 more from size 6 on, are its reach. The head needs a reach of the foe's size, the chest 1 less, the arms 2 less.
  (Manual.) **The logs speak against this limit.** `nextw ..., q N` in the log is the damage of the blow before it. How many of 6,300 such blows did harm, about 3,600
  of them at men with uneven armour, fits at log-likelihood -2207 with the limit and -2116 without; -2089 if the arms also count with the armour of the chest. Only one
  row speaks for the limit: the Jotun Spearman, 0.13 of the blows at him did harm and 0.07 are said without it. The simulator still has it.
- A blow at an arm or leg takes at most half of the full health. (Manual only.)
- A cut to the head can behead, which kills whatever health is left. (Seen: 7 men died with 5 to 9 health left, all by a Broad Sword.) That it takes half of the
  full health is a guess that fits them.
- The armour gives way, and counts a quarter less, on a protection roll of 2; of 3 from 50 fatigue on, of 4 from 100. (Manual only.)
- A shield hit by 3 times its protection keeps 80%, by 5 times 50%. (Manual; the log shows 16 become 12.) One already
  damaged breaks 1 time in 4 when it is damaged again. A weapon that can cut does half more damage to shields, a blunt one a quarter, with every blow, even
  if it can also stab. Measured on 45,438 hits at shields: weapons that stab and cut do 39.9 on average, where half more is 40.3 and a sort drawn for each
  blow would be 33.6.
- (Manual, and roughly seen.) At a rider the mount is met with 30 + 10 x its size - 10 x the reach in a hundred, at least 10, always if it is 2 above the reach; and before that
  25, 50 or 75 in a hundred if it is 3, 4 or 5 sizes above its rider. In the log 27 in a hundred at horses with reach 4, 18 with 6, 3 with 8; the rule says 40, 20, 10.
- **A rider is harder to hit than his defence says, by about 3.** (Measured. Not in the manual; what rule it is, is not known.) It shows in how many blows meet the shield, which
  depends on defence and not on armour: 10,354 blows at 14 mounted types in 3,894 logs fit best with 3 more, where 54,717 blows at 35 types on foot, reckoned
  the same way, fit with none. Longer weapons are not the reason. How crowded a rider is was assumed, not measured: it moves the 3 by a point or so either
  way. Nor is it the same for all: Horse Tribe Cavalry and Red Guard fit 3 to 4, Black Knights none.

How far this is checked:

- The values are right: hide, armour of each place, own encumbrance and that of armour are the same as in the community's Dom6 Inspector for all 4,066
  types compared. It too lets what has no encumbrance of its own never tire. The armour of shields agrees with the logs.
- All rules of a blow together: men on foot lose 0.96 +- 0.05 times the health per blow that they lose in the logs (390 fights, 14,770 blows, only rounds
  without shots or trampling, before anybody ran).
- NOT CHECKED: that blows go by place and not by one average. Without the reach limit both fit the damage of single blows equally well (-2089, above), and the losses of
  whole fights too; only for the most uneven armour (chest 6 or more above the limbs, 35 fights) do places come nearer, 0.99 against 1.10, within the error of
  0.16. The log does not say where a blow lands.
- The blows of a square go at one man until he falls, then at the next. (Not seen as such, the log names no single man among many: it fits the kills
  per blow better than a man at random, see [matchup-core](../bot/matchup-core.md).)
- NOT CHECKED: that a round of blows tires by exactly the encumbrance. This is from the manual. The logs do not print fatigue; `battle_recorder.py`
  reads it (`tired`), but only on Windows, and no recording is kept.

## Rage, poison and trampling

- Who tramples walks over each man in his square 1.6 to 2.4 times a round, and strikes himself about every second round. (Measured, 31 staged duels.)
- Rage (`berserk`): once wounded, whoever passes a check of his morale against 12 adds the number to strength and attack and loses it in defence. (Manual. With it the
  kills of Gigantes fit 30 staged fights, without it the game shows 1.25 times the kills reckoned.) It also costs encumbrance; how much is not known.
- Poison does its damage bit by bit after the blow. (Seen once cleanly: a hoplite of 11 health, hit for 6 by a coral spear, died of exactly 5 more within four rounds.)

## What the simulator keeps to

`soldier_battle.py` under `GAME`. The bot still decides under `RULES`, without what is marked *.

| Rule | In it? |
|---|---|
| Attack, defence, parry, fatigue on both, dice | yes |
| Harassment, for rider and mount apart* | yes; how fast it wears off is a guess, a half each round |
| Places of the body, reach, limb cap, failing armour, broken shields* | yes. Not: heads carried low, beasts without arms, limbs and heads cut off |
| Stab, cut, crush; piercing and negating armour; two hands; several weapons | yes. A weapon of several sorts draws one for each blow, but not for what it does to shields* |
| Who is met, rider or mount* | yes |
| Two-handed weapons on a mount, -3 attack* | yes |
| Repel | yes, with the point of damage and the wear on who repels* |
| Encumbrance of its own and of armour* | yes; before, 1 for everybody and the armour. Mounts share the fatigue of the rider: different |
| Lances | yes, measured |
| Fliers sent at the commanders go for the closest enemy once they have landed* | yes, see [Fliers](#fliers) |
| Attacks of one soldier at several foes | no: all at one |
| Missiles | yes, landing at once and straying too far*, see [Arrows](#arrows). Before contact they do 0.62 times (0.54 to 0.74) the logged harm. With the time in the air and the limit found in the log it is 1.25 times, but 3.8 times for giants of size 6 where it was 1.26; the cause was not found, so that is left out (pull request 69) |
| Trampling, displacing of the small by the large | yes; no |
| Squads tested, the check itself, army below half and a quarter | yes*; before, only those alone and commanders were tested below half |
| Morale by leader, squads, standard, mounts, ground* | yes, from `squad_morale.py`. Fear, rage, blessings, experience: no |
| Slaves and province defence count for less of the army's health | no |
| Those who run | vanish at once; really they flee past the foe with -4 defence |
| Fallen riders | the mount is gone; really some fight on, and riders who lose their mount are hurt by the fall |
| Marching and arriving* | yes, see [Setting off](#setting-off). In the round of contact still 27 blows a fight where the log has 19, mostly by fliers (49 for 29; on foot and mounted 23 for 17). In the next four rounds 30, 29, 22, 16 for 30, 29, 24, 20 (302 fights) |
| Fear, awe, berserk, regeneration, poison and other effects, area weapons, magic weapons on the ethereal, formation fighters, skilled riders | no |
| Spells | no |

## Fliers

- Told to fly and attack, they take off at once and first land and strike at about tick 7,600 to 8,500, whatever the distance or formation.
  Told to hold and attack, they strike at about 23,000. Told to attack, they fly in box or skirmish and walk in line, double line or sparse line.
- The whole squad goes at one commander and comes down at the same tick in the 5 x 5 squares round him, two to a square, on random squares:
  8 to 16 of the 16 places next to him, then most of the rest one ring further out, and further only where the garrison holds the squares.
  Then they wait 250 to 500 ticks. (From 12 recorded fights.)
- Only about half to two thirds strike in the round they land, the rest in the next. Why is not settled; probably those in the outer ring,
  or whose target is already dead, have used up the round.
- Once they have landed and strike, the order is gone, and with it the commanders: the log says "Removing flyatt order", and from then on they go for the
  closest enemy. In 163 of 168 logged fights with fliers the order was dropped, in 134 of them within 2,000 ticks of their first blow. Of 640 searches
  for a new foe after that, 25 ended at a commander. So they do not fly on to the next one, and a garrison with a chief left fights on.
  Seen only for fliers sent at the commanders. The simulator takes the same for other targets, and for a whole mixed squad once one flier has landed: not checked.
- Garrison soldiers turn on fliers that have landed.

## Independent commanders

- All start at (76, 25), the middle of their side, with their soldiers round them. (From recordings.)
- They first step at about tick 2,000 to 2,900, then follow their advancing soldiers at an ordinary pace, just behind or among a squad,
  reaching about 68 to 73 along the field by tick 7,000 to 8,000. Casters stay where they started.
- How often blows and arrows reach commanders and wound them: see [findings.md](../bot/findings.md#a-commander-can-fall-in-the-forecast).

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

### What a squad's morale M is

`battles/squad_morale.py` works M out; nothing else should. It takes the mean morale of all members, adds what follows and rounds halves up. In about 80 staged
fights it gives the first logged M of 352 of 369 squads exactly, where the rules written here before gave 275. In 38 fights drawn at random afterwards
it was right for 100 of our 108 squads (99 before Moose Riders were put right), the old rules for 79. Most misses are one point where the mean ends in .5.

| What | Effect on M | Known from |
|---|---|---|
| Several types in a squad | the mean of all still alive, so the brave break with the timid. 8 Sobek Warriors (13) among 22 Runners (8) have 9 or 10 | measured, 480 real fights |
| Mounts and others on a beast's back | they are members with a morale of their own: a Knight (13) on his horse (11) makes 12, Light Cavalry (10 on 7) 8.5. Both Moose Riders (7) on one moose (9) count: 7.67 | measured |
| `skilledrider` | its value to the mount | measured |
| Leadership 10, 50, 100, 150, 200 | -1, 0, +1, +2, +3 | measured |
| More squads than 1, 2, 3, 4, 5, in that order | -1 for all of his squads for each one more | measured |
| `inspirational` | its value to all his squads. Some chiefs have -1 | measured |
| `taskmaster` | its value to each slave, nothing to others | measured |
| `beastmaster` | its value to each animal, nothing to others | measured |
| `standard` | its value to its own squad only. On a leader it does nothing | measured |
| Sparse line, skirmish | -1, but not with `skirmisher` | measured. How a squad counts in which only some have it: unknown |
| Line, double line, box, `formationfighter` | nothing | measured |
| `undisciplined` | nothing by itself, and nothing to the others in a mixed squad, 1 or 8 of 16. The manual says -1 for a mixed one; the log does not show it | measured |
| Garrisons of undisciplined independents | -1, as if they stood in skirmish | measured on 12 types: Barbarians and tribes; the manual says that the undisciplined always do |
| Undisciplined troops take no orders and no formation, unless the leader has `undisleader` | not a matter of M | manual |
| `bodyguard` | its value while told to guard the commander, otherwise nothing | measured |
| Undead beside the living, demons beside others | -1 | measured. `tolerateund` prevents it: manual |
| The province of their own nation, garrisons of independents too | +1 | measured |
| Friendly dominion, a foe's dominion | +1, -1 | measured |
| `berserk` | a squad in rage rises by several points: Maenads (15) to 20 and more | measured, not in the function |
| Fear | not in the function: about -1 near mummies or beasts with fear 5. More with stronger fear, and it wears off by 1 in about 2 rounds | first part measured in few fights, the rest manual |
| Blessing +1; Sermon of Courage and similar spells | not in the function: they raise it | manual. Three priests left to choose showed no clear effect |
| Experience | not in the function: none after 4 months of waiting. The manual gives more with stars | beyond that unknown |
| A leader of the wrong kind, or more men than he can lead | nobody loses morale; those he cannot lead stay at home | measured |

A commander has his type's morale (`alone`) and gets only the province and the dominion. His own leadership and standard do nothing for him, and his mounts
check each for itself: a Mallqui has 30, his four bearers 6. No soldiers have several mounts.
Every type of a garrison of independents stands in a squad of its own; not one was mixed. So a garrison of four kinds under one chief loses heart sooner:
they run about half a point above their types' morale with one or two kinds, 0.5 to 1 below with three, 1.2 to 1.5 below with four.

The army as a whole:

- The log's `teamhp X max Y` counts the health of those still fighting. Those who fled count as lost, and mounts count 25%.
- Under half its health (`autobreak 25`, `Break tests for everyone`) everybody has 1 morale problem more each round, under a quarter (`autobreak 50`) 2.
  For a lone man or a leader that is enough to be checked every round, even unhurt. A squad of more than four is still checked only if its
  problems are above its limit: of 1,307 such squads with fewer, none was. A man alone who fails runs: at morale 10, about 40% of the time.
- The army runs in the second round that it starts under a quarter, whoever still leads it. In 240 logged fights, with a leader standing and the foe
  still fighting, it ran in none of 116 first rounds and in all 45 second ones.
- None of this happens to a side whose foe has already run. In 9 more rounds under half it did not happen either; the foe was then at a quarter or
  less himself. Why is not known.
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
- Everybody who shoots takes the enemy nearest to him, not one of the squad that his own squad goes for (C'tis: 186 shots a fight at the
  Runners in front; 175 when reckoned so, 81 when the whole squad aims at one squad).
- A missile strays at most 1.25 squares times distance / precision (above 10 precision counts double), each way. Mostly it is less: at targets of
  one single unit the usual deviation is 0.46 of that limit (31 volleys), about what two dice give (0.41). The simulator takes the limit for the
  usual deviation.
- It is in the air for a while: 5% of a round from weapons that reach up to 10 squares, 10% from those that reach 11 to 15, 25% from 21 squares
  on (nothing seen in between). It comes down where the target stood when it was shot, not where it has gone since (449 logged groups of shots).
- In the log the horse of a mounted archer repeats each shot of its rider as "fired 0". That is no missile.
- An arrow that lands does about the damage that weapon and protection say on paper.
- Ranges come from the game's weapon table: Long Bow 45, Crossbow 40, Short Bow 35, Sling 30, Blow Pipe 8.

## How far this is

Followed action by action, 981 of 1,037 actions were predicted exactly over the first four rounds of three simple fights. In
25 mixed fights it was 2,571 of 3,089 in the first round, and another 4,803 were not matched to a soldier. Known gaps: a
squad's target before its first logged order, telling similar squads apart, blows, routs, spells and fliers. The sections
on fliers, commanders, mounts, lances and morale come from logs and recordings, not from this step-by-step check.
