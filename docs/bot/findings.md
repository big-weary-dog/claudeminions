# What experiments taught

Only what still holds and changes what somebody does. Numbers are from staged fights and recorded test games; ± is two standard errors. Older versions of this page, in the history of git, have every table and the trials that changed nothing.

## How to test without fooling yourself

- **Twelve starts decide nothing about month 13.** The same bot differed from itself by 2.9 lands there. Judge a start at month 7; half a land takes about 30 starts. A small war is no judge either: rounds of 24 swing by 2 to 4 wins.
- **With the same dice the game repeats a battle exactly**, so stage both sides of a comparison with the same dice.
- **Write the rule before the fights.** Of captains held back in battle the first trial said +5 points and the second +1. Rules loosened after a look prove nothing.
- **A forecast that picks the best of many overrates what it picks.** As a buyer of soldiers it promised 7 points and brought 1.5. A search for better formations promised 17 and brought -2.
- **What a forecast has never seen it gets wrong, although all tests on the stage look good.** Armies of a kind have to be staged on purpose. Many nets that agree can all be wrong.
- **The stage has to look like a game.** Garrisons stand where the game puts them (`garrison_lines.py`), everybody has served four months, our dominion is there, the climate is mild, and there are enough captains for the men. Each of these once bent results: wrong places alone made small armies of Caelum win 10 points too often. Books say on which stage they were fought, and unlike ones are refused. On the stage of today Caelum still wins about 2 points less than in games, Jotunheim is level, and its armies of up to 12 men win 4 points less than in games. Not explained.

## Expansion

The guides ask for [12 provinces by turn 12 and call 15 to 20 good](https://illwiki.com/dom5/expansion). The bot holds 18 to 20 lands in month 13. Beating the game's own AI says little.

- What helped early: a prophet and a second captain in month 1, troops by what is scarce, the lands around the capital first, always a captain at home, and armies from several lands that meet in the land they attack. The game fights that as one battle.
- **Attacking more in the first half year brought no clear gain**, neither two attacks in month 2 nor a plan that counts only the month itself.
- **Dealing the soldiers out anew among captains took no more land** and cost mages. What is missing is not captains but the chance of the smaller parts.
- **Joining small armies that go the same way** saves captains and costs no land (`merge_armies.py`). Flyers may leave walkers behind (`split_armies.py`): large promises of the plan come true there, small ones are worth nothing.
- **The bar of 80% in months 1 to 3 costs hardly anything:** the attacks it stopped were won 71 ± 5% of the time when staged. Whether 80% is the right bar only whole games can tell.
- **Two bots that march on the same free land** are how the first fights between nations begin: 11 of 14. The plan reckons with the tribe alone. Still open.

### Armies go as far as the game lets them

The game counts points, not lands: a flier often gets over two or three. Going as far as the slowest can brought Caelum +0.6 ± 0.5 lands over months 5 to 10 and cost Jotunheim nothing. Not tested with rivals, where an army far from home may be missed.

### The captain decides the fight

- **If the captain died, his army lost**, 553 of 571 times. He falls or runs while most of his men still stand.
- The same soldiers under a better captain win 15 to 29 points more: a Jotun Herse for a Chief +17 ± 6, a General for a Eunuch +19 ± 8, a Commander of C'tis for a Taskmaster +28 ± 9, a Machaka Commander for a Chief +29 ± 9.
- **Armour first**, up to about 20 resources' worth, and whether he leads 100 men or 50. Health adds little.
- **His place does not matter, nor do guards.** Under every order but "attack", "advance and cast", "retreat" and the script "hold" he stands for two rounds and then walks up to the line. With "retreat" his army runs in round 5 to 7.
- `commander_skills.py` hires by this, 500 gold for a won attack.

### A commander can fall in the forecast

The forecast works out round by round how likely the last leader is gone. Measured on 515 recorded attacks fought again with their logs:

- Blows at a commander, for each at one of his soldiers: none in the first two rounds of blows and 0.3 after, if he walks behind them. Independent commanders fight among theirs: 0.6 in every round.
- One of our captains is on the square where 1 arrow in about 60 comes down.
- 0.7 of the blows and 0.41 of the arrows that reach somebody wound him, against what dice and armour say on paper.
- A blow at a rider falls on his mount instead, the more often the larger it is: 0.4 for a horse, 0.1 for a wolf, 0.8 for a great spider. Arrows are nearly always at the rider.
- He still goes too seldom: 10% said and 19% seen. So hiring captains by the forecast would favour cheap ones too much.

### The first new fort has a date

It stands by month 13 with its laboratory (`first_fort`), so it is ordered by month 8. That costs about a land (-0.9 ± 0.8) and brings about a mage (+0.8 ± 0.3). A local commander builds it if one can be hired in time. New forts hire mages only. With no place for a fort nothing is kept for it.

### Buying soldiers

- **Gold is the only price of a soldier.** Resources, recruitment points and holy points lapse with the month, so they are limits. A gold piece goes to whichever land buys most for it; nothing is kept for better soldiers later.
- **The buyer asks what the whole force would win** over four months (`army_future.py`): 17 nations went from 16.9 to 18.7 lands (+1.7 ± 1.1). How careful it is hangs on how far it plans: the dead cost what they would have won after the plan's end (`Dials.mourned`).
- **Mages who add resources come first** until month 9: an Ice Crafter gives Caelum +4.3 ± 1.4 lands for 1.8 levels of research.
- **Use every place for commanders.** It buys 3 to 4 mages in the first year.
- **Local guards beside a rival are paid before the soldiers**, ten in each land. Whether they save lands is not known.

## The forecast

**`learned`** is the usual one: taught with some 49,000 staged match-ups, judged on 12,288 others (log loss 0.37, `taught` 0.52). It wins no more land that can be shown, but Caelum lost 0.9 attacks a game instead of 2.1.

### Is the stated chance honest?

On average yes. Of attacks promised 70% or more in months 11 and 12, Caelum won 97% where 95% were said, the others 94% where 93% were said. From 50 to 95% it is a little too careful. About 70% of what it misses is luck. Older forecasts were badly wrong for some attacks, so look at these first when something loses:

- garrisons with six or more leaders (said 85%, won 43%), and independent heroes with rich magic such as Bolivar Wise (said 81 to 83%, won 11%),
- land nobody had scouted,
- other nations, when it said 80% or more (said 95%, won 73%): nobody but a spy sees their province defence.

### Attacks that the bot refused

On the stage they were won about as often as the bot said: 52% against 51%. Our dominion in the land was worth 10 ± 5 points there.

### A forecast learned from staged fights

- Dominion and the mages of a garrison are in it. The dials `unseen_care`, `crowding`, `glance`, `mage_fear` and `play` do nothing against independents any more.
- Doubt about the garrison's number is in the chance already. Don't tell the forecast of more men than expected.
- Our mages other than gods have not fought in its lessons: `mage_strength.py` counts them. Armies of nations are left to `taught`.
- It gives the same chance for flyers in one squad and in several, which is wrong.

### Any god, not a list of gods

The forecast is told what a unit is like where it stands (`dominions/as_he_stands.py`): type, arms, health, spells on himself, blessings. On forms of gods it had never seen it is mostly right within 10 points.

- When the shape with less health dies, he goes on in the other: a frail wise man may be a dragon.
- A crowd lowers a lone giant's defence. Whoever tires by 6 points a round wins less than his arms promise, whoever brings beasts wins more.
- **The fights the bot chooses are those it overrates**: the first nets said 83% and won 74%. Four times as many lone gods in the lessons mended it.
- Still wrong: the spells of garrison mages by name, the Serpent of Heavenly Fires, the Great White Stag and a few others who win more than it says.

### A god behind his men

- **He stays behind them.** He wins as often there as in front and falls less (14.5% against 23.1%). Men alone won 50% of the same fights, with him 70%.
- **He falls where the battle is lost** (`fighting_god.dies`), so the danger is the chance to lose, times the chance that he falls then.
- **Arms that make him berserk are his death:** 30% fell in a Berserker Pelt, 6.5% bare, 1.4% in a Blacksteel Plate.
- **The attack plan asks for him first, magic after that**: +2.1 ± 2.0 lands for the Fire Dragon. More in [awake-gods.md](awake-gods.md).

## Battle orders

- **Cavalry charges archers where there are any, otherwise the rearmost.** Waiting and then taking the closest does badly.
- **For the foot, holding or attacking at once, near (x 5) or forward (x 14), makes no clear difference** against garrisons: 5,200 fights, all within 3 points. Far back is worse. Nor does it in even fights between nations (+1 ± 12 points against no order). **Open:** there the order of the archers, fire at the closest, won 12 ± 11 points less than no order at all (72 fights each, three armies with many archers). Why is unknown, and no whole war has tried it, so the order stays.
- **A militia screen in front does harm** (-0.35 on a scale from -1 to +1, side by side -0.02).

### Flyers in several squads

Flyers go at the commanders in up to 3 squads for each captain, 5 men each at least. That won 74% instead of 61% of 500 fresh pairs (+12.4 ± 4.6). A squad lands on one commander, then its order is gone and it fights [whoever is closest](../dominions/battle-rules.md#fliers). With all commanders dead by round 5 the fight was won in 97 of 100, otherwise in 32. **Barbarians** lead from the front, and there one squad is as good and costs fewer men (`unit_roles.LED_FROM_THE_FRONT`).

## Two doubts

Who stands there, and who wins if we know that, are separate questions.

- Reports are off by 19% after one look, 14% after two, 11% after three and 6% after seven or more.
- The percentage in a report is a margin: 50 from next door, 30 with a scout inside, 10 with a spy. The truth is always within it. There is no steady bias.
- **The two types named never change, and a third is never named**, so looking again teaches nothing about make-up, the larger doubt. The bot takes the usual make-up of garrisons met with these types (`scouting.shares`).
- **More scouts would not pay:** in 24 games exact numbers would have stopped 13 lost attacks and 16 won ones.
- **An independent land that looks empty is not:** illusionists hide 3 to 37 men. It counts as unseen.
- A battle shows everyone, leaders too. What it showed is better than any guess from our defeat. Without leaders a garrison gives way even to a lone scout: 14 of 14 taken. **Open:** only `war=plays` sends one (`follow_up_attack.py`), the usual plan does not.
- Independents change in 3 of 100 months. A land beside ours is reported every month without a scout.
- Where nobody has counted the leaders, two stays in the forecast, although they have 2.9 on average: the truer number made it worse.

## Storming a fort

About 5,000 storms staged in the real game. `battles/fort_sieges.py` answers with these numbers. The gold in soldiers that heavy foot needs to win four storms of five, no mages, walls down:

| Inside | Palisade | Fortress | Castle | Citadel |
| --- | --- | --- | --- | --- |
| nobody but the fort's own men | 800 | 1,800 | 4,000 | 4,800 |
| 1,000 gold of heavy foot | 2,800 | 3,900 | 6,100 | 6,900 |
| 1,000 gold of archers | 4,500 | 5,500 | 7,700 | 8,500 |

- The rule: 1.67 x (fort + k x gold inside) / q. The fort is worth 450, 1,050, 2,300, 2,750 gold. k: archers 2.1, fliers 1.5, foot 1.15, riders 1.1, tramplers 0.8. q: archers with foot 1.5, foot 0.95, fliers 0.75, riders and tramplers 0.55. An army of many types is worth half of what they promise.
- **A storm that failed says more than the rule does.** After a lost one 7% were won with under half of that army, 36% with as much, 58% with 2 to 4 times as much. So every failure makes it likelier that the fort holds more than we think.
- Gold lost where the rule says 70 to 90%: 18% when won, 57% when lost. In forts full of mages a storm costs 38% of the soldiers when won and 54% when lost.
- **Storming only by the odds** won 35 of 49 storms instead of 31 of 89. Waiting does not make the storm easier.
- **A mage inside is as good as one in the open**; mages who storm from the front count 1.6 times as much as one in the open behind the foot. Forts hold 0.7 mages in the twenties of a game and 5 in the sixties.
- **The siege.** Walls 200, 500, 1,000, 1,500. A month takes off strength² / 100 for each man outside, less half of that for each man inside, less 27, 53, 79, 105 for the fort's own men. A hundred men of strength 11 breach a palisade in 3 months and a castle in 24; 20 of them never breach a fortress. Cheap men and fliers bring walls down for the least gold: Spire Horn Militia 20 of pull for 100 gold, most soldiers 6 to 16.
- **A siege with too few men is worth nothing:** of 54 such none took the fort. Of 9 with enough to breach within two months 8 did.
- The game's words for the walls: hardly damaged, 95 to 98% left; lightly 86 to 94; moderately 52 to 83; severely 15 to 47; critically under 14. "We need more men to breach it" means that the walls lose nothing.
- The game's window offers no storm on standing walls, so the bot besieges until the breach. Province defence fights outside, before the siege.
- Our own besieged forts count as the rival's land during a siege. Whoever is inside has to be told to break out.

### One captain looks into a fort

A besieger is not shown who is inside. One captain who storms alone is, in 9 of 9 storms, and the siege goes on. With the order to retreat he lived in 6 of 6. `fort_probes.py` sends one before every storm of a fort into which nobody has looked for three months.

## Gods and dominion

- **A god nobody believes in is out of the game**, however many lands are left. 8 of 14 kept defeats against the computer probably ended so. Temples and preaching are not only for mages and blessings.
- **A dead god has to be called back.** Priests call him, one point for each level, about 50 points. A dead prophet is mourned for five months before a new one can be named.

## Many against few

Who lasts and strikes twice as well counts for about one and a half soldiers, not for two. `soldier_worth.py` has the powers, fitted to 4,797 staged fights: how long he lasts 0.32, what he deals 0.26, morale 0.43. A shield is armour in the way, not a miss. Barbarians hit hard and wear little: shoot them, with a line in front. Archers die to riders, and riders win more than the forecasts say.

## Battles of small wars

`campaign.py` reckons with these numbers.

- **The chance to win.** 1,066 battles: its logit is 3.0 times the logarithm of the odds in gold of soldiers, less 0.73 for whoever comes. A captain is as good as 32 gold, and a mage shows 0.75 of what he is worth in staged fights.
- **Province defence is seen by nobody but a spy or a scrying.** Each rival's land counts 160 gold of it. With that, attacks said at 94% were won in 94%.
- **Whoever beat us** still stood in the land a month later in half of the cases, besiegers before a fort of ours in 1,610 of 1,617. The strongest army that failed there counts, less by half for each month.
- **Their god:** a scout says that somebody "radiates power" or is "very powerful none the less". He is as good as 350 health of soldiers beside an army and 1,400 alone. After he has beaten an army alone, only 2 of 20 next attacks won. Magic hurts him and what pierces armour.
- **Scouts name forts** and sieges, also from outside, and a fort once seen is known until somebody sees it gone.
- **What a victory costs the winner:** 1.3 x / (x + 3) of his army, where x is the loser's strength for each of the winner's.
- **Mages die with a beaten army:** 110 of 240 in lost battles, 12 of 482 in won ones.

### An army left alone

Our lands that went within three months to the owner of an army beside them: 0.06 for an army under 5 men, 0.15 for 15 to 39, 0.31 for 40 to 79, 0.47 for 80 to 159, 0.72 for more. **Striking it first hardly helps**: 77 of 131 such attacks found it gone.

## Hunger

The files don't hold a land's supplies. `questions/food.py` reckons them by the manual and named 376 of 383 lands short of food. A hungry soldier has 4 morale less and falls ill, 5% in the first month and 50% in each later one. Armies with nothing to attack must not all go to one land. **Open:** only the old plan of attacks (`war=plays`) spreads them (`feeding.py`), the usual one does not look at food.

## Mages

### A mage from every fort

A mage from every fort every month brought more lands than a ceiling on mages in five of five long games, and one defeat fewer. Nearly every mage takes two places for commanders and a palisade has one a month, so count places, not forts. A palisade made a fortress has one place more for 600 gold and three months, a new fort with laboratory costs 1,500 and five. Laboratory and temple go up while the fort does.

### What mages are worth to an army

- **What tells most is what he himself can cast**: the mean level L of the five deepest battle spells that he knows and stays awake for. At the front he is as good as 56 x L^1.63 gold of soldiers (L 3: 340, L 5: 770), and half of that behind the foot. Heads, magic levels, price and the gold that `spell_worth.py` expects of his spells all tell less.
- Fitted on 490 staged fights of five nations and 180 of Abysia with shallow, narrow or broad research. An earlier rule gave nothing below 1.7, and so nothing to mages who won 11 of 27 fights that the soldiers alone won 5 of (eight Anathemant Salamanders with Evocation 2, +925 ± 268 gold). On those narrow and shallow fights it misses less, on the deep ones a little more (0.020 ± 0.015), over all it is as good as the old one.
- Counting the spells that a gem lifts him to, or those over which he falls asleep, did not make it better. The great ones count apart (`great_casters.py`).
- **Few attacks need mages.** Each fight calls for as many as raise its gain by more than their study and their risk cost (`battle_mages.py`): a sure attack none, a siege ten. The war plan asks for them before rituals, forging and searches do.

### Where mages stand

- **At the front (x 14) they win more than behind the foot (x -7)**: 70% against 59% by their own choice, 77% against 60% with a script, 1,152 battles each. Their spells reach sooner. At x 19 more of them die and no more is won.
- In fights that are won anyway it only costs mages, 0.47 dead against 0.22, so the bot weighs both places for every attack. In storms they always stand at the front: 67% against 44%.
- **A spell reaches somebody while the script runs if its range is at least 23 less his place**: 9 squares from x 14, 30 from x -7. In 20 staged battles told to cast only such a spell, range 20 was cast 39 times of 80 from x 14 and 13 from x -7.
- Communion Slave is the one spell that they must be kept from: left alone with it nearly all slaves die.

### How often to tell a mage a spell

A script is a request: a mage who has no enemy in reach casts something else, and the step is gone. After the script he chooses for himself, and does so well.

- **Creatures and strikes again and again**, creatures first.
- **What protects or arms our own men is left to their own choice.** After the first round most casts are wasted on men who have it or have walked out of reach: of 480 soldiers a cast covers 28 in round 1, 9 in round 3 and 1 in round 5. Told five times they did worse by 519 ± 106 gold, told just enough in round 1 no better than by their own choice. **Open:** no soldier waits for such a spell. The foot holds for two rounds, riders and flyers go at once, and a full script of creatures and strikes puts the mage's own choice after all that.
- **A gem is a hundred fatigue**, divided by 1 and his levels to spare. With 100 he falls asleep, so a spell that tires him so far can only be his last step. As last step, and with reach reckoned from his place, scripts left 330 ± 136 gold more in 240 pairs of fights and won 126 instead of 120. Not everywhere: with one of five nations' mages they did worse (-288 ± 284), and with another 1.4 more mages of eight died.
- Against knights Cloud of Death, Blast of Unlife, Stellar Cascades and Torpor are worth telling, against crowds Curse of the Desert, Fire Cloud and Poison Cloud, against mammoths Mass Confusion, against crossbowmen Rain of Stones.

### Great spells turn battles

`questions/great_spells.py` holds what each is worth. The enemy, in times our soldiers' gold, against whom half the fights are won:

| Spell | Casters and boosters | A second year's research | That school at 8 or 9, own choice | Told to cast it |
| --- | --- | --- | --- | --- |
| Master Enslave | an Astrologer with Starshine Skullcap and Ring of Sorcery, 8 Mystics in communion | 0.67 | 0.95 | over 8 |
| Flame Storm | 3 Anathemant Dragons, Flame Helmets | 2.34 | 4.06 | 4.26 |
| Lightning Field | 3 Seraphs, Winged Helmets, Horns of Storms, 12 places farther forward | 1.16 | 3.16 | 2.59 |
| Army of Mist | a Seraph, Winged Helmet | 0.86 | 2.46 | 2.12 |
| Marble Army | a Pan, Earth Boots, Blood Stone | 0.86 | 1.11 | 1.82 |

- **Most of it is the deep research with its boosters, not the order to cast.** A school at 9 with the mages left to themselves beats an enemy 2 to 6 times as large as a second year's research does.
- Being told helps with Master Enslave, Marble Army, Fields of the Dead, Astral Tempest, Flame Storm, Army of Bronze and Pillar of Fire. It does harm with Iron Warriors, Giant Warriors and other spells that the mages cast well themselves.
- **A gem lifts a mage one level for one spell**, and a booster one more.
- **Level 9 is far away:** one school costs 17,650 points, its last level 8,100. More mages who study come first.

### Spells for armies of every size

What a spell adds, in percent of the gold in soldiers of armies of 1,000, 4,000 and 12,000 gold, from 936 battles in the open:

- One mage with Howl 41, 18 and 9, with Curse of Stones 22, 15 and 11; a second one adds nothing. Eight with Fog Warriors 51, 40 and 34, with Summon Earth Elemental over 140, 40 and 13, with Horde of Skeletons 52, 15 and 6, without gems or script 10, 5 and 3. So creatures are best in small armies and fade in large ones.
- In storms only the elementals beat the same gold in soldiers (+16 ± 7 points). Skeletons and large foot stop them.
- Between equal armies the defenders won 68 of 79: their squads have one point more morale. The cause is not known.

## The game's own rules

Checked against hosted games or read out of the program:

- Forts take a share of neighbouring resources: 15% palisade, 30% fortress, 45% castle, 60% citadel. Magic sites add resources after scales and unrest. A step of order gives 3% more (the manual says 2%). `land_production.py` has the sums, also for income.
- The game equips the queue in order, commanders first, and stops at the first soldier for whom something lacks. Who waits first keeps the part he has got. **Places for commanders that a month leaves unused are lost.**
- **A land can queue at most 10 commanders.** With 11 the game stops with an error.
- **Holy points go by the god**, not by the dominion in the land: the dominion he was made with, plus one for every five temples.
- **Niefel Giants come only where a magic site offers them**: for Niefelheim's capital in cold 2 or more, never for Jotunheim. The season counts for the cold.
- <a id="one-battle"></a>**Units marked `singlebattle` (Gladiator, Retiarius) go home after one won battle.** The buyer counts them so.
- <a id="a-second-life"></a>**A second life:** units marked `extralives` (Nidbathed, Nidhere) stand up again with all their health when they fall. The forecast and the buyer count one life.
- **Some rituals are only for nations of one part of the world** (`Spell.open_to`). Others are refused and the gems are gone.
- **Old commanders march less far** (`Kind.march`), and a limp or a crippled leg slows them too. Rivers need snow on both sides, passes a warm month or warm scales on both.
- The game drops illegal orders but does not check every price, so every paid order takes its price from the treasury.
- The turn file lists commanders who stand in no land: the dead, and a god who is not awake yet. A capital has the ground its nation comes from, whatever the map file says; the turn file is right.
- Upkeep is a fifteenth of the price a month, half of that for sacred units.
- Sites of one path that a land has, with those nobody has found: 0.27 on average.
- <a id="battle-replays"></a>**Battle replays** are recorded from the running game: all 28 battles of seven months, and all 394 squares the log prints matched. Deaths differ from the log by 2 a battle on average. Replays worked out from a log alone are a guess: 11 blows in 100 had nobody free to strike them.

## Versions tried and removed

These never showed a gain, and their code is gone: `credit=squads` (last in `240863b`); `leading=bands`, `officers=winning`, `recruiting=hire` and `monthly`, `buyer=best` and `party`, `faith=nearest`, `unseen=spread`, `prize=levy`, `plan=alone` and `groups=choosy` (last in `1aa7a69`).
