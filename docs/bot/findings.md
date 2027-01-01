# What experiments taught

Numbers are from staged fights and recorded test games. "Lands" means lands after twelve months.

**Whole games up to 27 December 2026 were played in Heat 3 with awake gods**, for all 18 nations, whatever climate they like. Their lands, mages, research and gold are void for comparison with [later games](trying-changes.md). A difference between two versions that played the same games still says something, but only about that setting. All staged fights against independents up to that day, but those staged in the cold on purpose, were made with the same god and stood in the heat too, the books of seeds 31 and 32 among them: 34 of 40 looked at took place in 1 to 2 degrees. Later ones stand in a mild climate, 40 of 40, with imprisoned gods. That matters only for the few types whose strength goes with the cold. Jotunheim's Thrymshirdings, one of them, did as badly in the cold (3 with 2 Ulfhednar and a Javelinist won 49% of 72 fights there, 50% in the heat). A half-filled book from the heat is refused on the stage of today, so start a new one. The first of these gods, played until 28 December, also brought growth (0 to 3 in the logs of 12 fights) and magic (0 or 1), of which the old stage had none. [The usual god](trying-changes.md) since then has neither. A book half filled with those on the old stage is refused just the same. Order, production and growth work on the map, not in a fight. Magic can matter where mages cast; how much, nobody has measured.

## Expansion

The guides ask for [12 provinces by turn 12 and call 15 to 20 good](https://illwiki.com/dom5/expansion). Beating the game's own AI says little.

Each change against the bot without it, in the same games, 54 nations each time:

| Change | Map lands per nation | Before | After | Difference |
|---|---|---|---|---|
| Lessons from recorded fights (`forecast=taught`) | 16 | 11.2 | 12.4 | +1.2 ± 0.5 |
| Only safe attacks in the first three months (`plan=careful`) | 16 | 11.6 | 12.1 | +0.6 ± 0.5 |
| Leaders walk to soldiers who have none (`leading=fetch`) | 24 | 13.2 | 15.0 | +1.8 ± 1.1 |
| Looking four months ahead (`plan=ahead`) | 24 | 15.0 | 15.0 | 0.0 ± 1.3 |

- The ±0.5 in the first two rows is one standard error; the 95% margin is about ±1.0.
- Looking ahead took no more land but lost 104 armies instead of 165 for the same, so it is the default.
- All together, on three big maps with three seeds: 15.5 lands instead of 12.0 (+3.5 ± 1.5), and 89% of the attacks that the bot chose won instead of 83%.
- Sharing big armies among captains is not the default: parties have 20 soldiers on average and a typical land asks for 45.

What helps early: a prophet and second captain in month 1; troops by what is scarce (a capital's resources run out first); the lands around the capital first; always a captain at home; parties that meet beside a place none can take alone.

Against the game's normal AI, over six mixed games on one map and 13 months, the scripted rivals held 10.0 provinces and the AI 6.4. These are small tests.

### More attacks in the first half year: no clear gain

Jotunheim alone with an imprisoned god, twelve starts on six MapNuke maps, 12 months, all from the same first turns. What each outcome would mean was fixed before the games. Two probes against the bot as it is:

- **Halves:** in month 2 it had to attack two lands, each with half its men.
- **Bold:** in months 3 to 6 its plan counted nothing that comes after the month itself.

The last column is luck alone: an earlier set of the same bot on the same first turns. The game's dice were not fixed then. Differences are against the bot as it is, margins are 95%.

| Lands in month | The bot | Halves | Bold | Same bot again |
|---|---|---|---|---|
| 3 | 1.9 | +0.4 ± 0.3 | +0.1 ± 0.2 | +0.1 ± 0.2 |
| 4 | 2.9 | +0.1 ± 0.7 | +0.1 ± 0.2 | 0.0 ± 0.3 |
| 5 | 3.9 | +0.2 ± 0.8 | +0.3 ± 0.5 | 0.0 ± 0.3 |
| 7 | 6.4 | +0.1 ± 0.8 | +0.9 ± 0.9 | +0.4 ± 0.6 |
| 13 | 19.5 | +0.3 ± 2.1 | +1.7 ± 1.6 | +2.9 ± 2.4 |

| | The bot | Halves | Bold |
|---|---|---|---|
| Attacks, month 2 | 0.9 | +1.1 ± 0.2 | +0.1 ± 0.2 |
| Attacks, months 3 to 6 | 4.5 | -0.1 ± 0.6 | +1.2 ± 0.8 |
| Soldiers lost, months 2 to 6 | 5.6 | +8.4 ± 3.8 | +6.7 ± 2.2 |
| Gold in living soldiers, month 3 | 938 | -172 ± 109 | -6 ± 71 |
| Mages, month 7 | 4.7 | -0.2 ± 0.4 | -0.1 ± 0.4 |

- **Month 13 decides nothing with twelve starts.** The same bot differed from itself by 2.9 lands there, more than either probe did. Judge such games at month 7, and take more starts: half a land takes about 30.
- **Neither probe reached an outcome fixed before.** The land that the halves win early is gone a month later. The bold plan missed the one land in month 7 that was asked for. It is a hint that the plan holds back too much from month 3 on, no more.
- **The bot attacks only what it is nearly sure of:** it lost one of 224 attacks in the twelve games.

### Six of our bots on one map: the neighbours hardly matter yet

Jotunheim, Caelum, Ulm, T'ien Ch'i, Shinuyama and Pangaea, six MapNuke maps once each, 12 months, 24 lands a nation, no diplomacy, imprisoned gods. This is a look, not a trial. The first year is meant to be peaceful, so our bot starts no wars: it takes a nation's land only after that nation came for it and won.

- **Lands in month 13:** Ulm 19.2, Jotunheim 17.0, T'ien Ch'i 15.2, Shinuyama 14.8, Pangaea 14.5, Caelum 14.2. A third of the map is still free. Jotunheim had 6.3 lands in month 7, as many as alone on 30 other starts.
- **14 fights between nations.** Two lands changed hands and no capital was attacked.
- **First to break: two bots march on the same free land.** 11 of the 14 fights began so, the first in month 6. One beats the tribe, then the other falls on what is left of it. The bot had given both sides 75 to 99%, since it reckons with the tribe alone. Six armies were lost to the last man in months of such a fight. (Where the same two sides fight twice in one land, who took part is not told yet: issue #46.)
- **Nothing allows for an army that moves in.** The report of a rival's land tells who stood there before the month. An attack given 99% on a land without soldiers met about 50 and lost 69.
- **Caelum is slow by itself.** It made no attack in month 3 in any of the six games. In the game read turn by turn nearly all its men follow one captain: 165 against 78, 160 against 30 barbarians, while four free lands stood at 99% or more.
- **Borders are open.** In month 12 half of the rivals' lands beside a nation had no soldier in them, province defence not counted.

### Armies that part and meet again

Looking ahead let only those armies go on together that set out together. So attacking two lands, or attacking now while the recruits are raised, counted for less than one big army or a month of waiting.
That is a fault against the rules, for armies may meet again, so it is put right without a trial of land: two armies that attack two lands may take a third one together afterwards, and those who take no part may join an army that attacked, with the recruits raised where they wait. No land and no army counts twice.

**The trials below lacked half of it.** The plan counted on armies to join next month, but nobody told them. On 720 recorded turns, of the 326 commanders it counted on, 221 were marched elsewhere the same month. Now the plan holds them or sends them there (`choose_attacks.gather`), and all are where they are counted.

| On 720 recorded turns, 360 each | Caelum | Jotunheim |
|---|---|---|
| Turns with other orders | 226 | 132 |
| Turns in which armies are held or sent to join | 205 | 75 |
| Such armies | 251 | 92 |
| of them already there, so they wait a month | 71 | 55 |
| Attacks at once, months 2 to 6, before → now | 124 → 131 | 174 → 181 |
| the same, months 7 to 12 | 296 → 329 | 483 → 494 |
| Seconds a turn, before → now | 0.287 → 0.461 | 0.278 → 0.340 |

- **It does not attack less at once, but with fewer men each time.** Of the 343 armies told to join, 74 stood idle or merely walked before, 36 waited or gathered for something else, and 233 attacked, mostly beside others who now manage without them.
- **Hardly anybody waits twice.** In four whole games of six bots, 88 times somebody was told to join. Of the 85 who could be followed a month later 53 attacked the land they were held for and 10 another; 3 were held again for the same land.
- What recruits are waited for is told to whoever picks them, so they suit the land they are to attack.

- **No held army gives up an attack of its own worth more.** Every attack such armies could have made was put into the plan, also in place of what it was in the way of: the whole never became worth more.
- The search keeps 100 half-made plans, not 40. Against a search that keeps 400, 40 missed a better plan in 39 of 780 turns and 100 in 12, which is 0.07% of the gold.
- Leaders may lack room: 82 of the 6,996 recruits counted on to join are more than those who wait for them can lead. A fort hires a captain for such soldiers.

What the trials of land said, before the armies were told:

Jotunheim alone with an imprisoned god, twelve starts on six MapNuke maps, 12 months, both ways from the same first turns. The rule, fixed before: half a land more on average over months 4, 7 and 13,
in none of them more than half a land fewer, and mages, research and gold in living soldiers no worse than set limits. Margins are 95%.

| Set | Lands in month 7 | Lands in month 13 | Average of months 4, 7 and 13 | Rule |
|---|---|---|---|---|
| Before #36 and #37 | +0.1 ± 0.9 | +0.8 ± 2.3 | +0.3 | failed |
| With them | 0.0 ± 0.7 | +2.5 ± 2.3 | +0.8 | met |
| With #39 too, and a fault in the trial repaired | -0.2 ± 0.8 | -1.2 ± 2.1 | -0.4 | **failed** |

- In the first two sets the trial could count one later land for two armies. Only the third set played the correct code, and it alone was to decide.
- **The rule leant on month 13, which [decides nothing with twelve starts](#more-attacks-in-the-first-half-year-no-clear-gain).** So neither the "met" of the second set nor the -1.2 of the third says what the change is worth.
- In the third set mages (month 7: +0.6 ± 0.5, month 13: 0.0 ± 0.8) and research were no worse, and gold in living soldiers in months 3, 5 and 7 was 3% lower. Attacks in 12 months: 20.8 against 21.5.
- **It is not what mainly makes the start slow.** No set showed a gain in month 4 or 7 beyond its margin. A gain of half a land in month 7 would not have been seen.
- **A lead: the plan leans against small armies.** What a won fight costs is counted, but for 9 men the plan foretells that 21% of their gold dies, and 14% did in staged fights. For 17 men it foretells 14%,
  and 12% did. So splitting looks dearer than it is. The chance to win matters too: see [dealing the men out anew](#dealing-the-men-out-anew-no-more-land).

### Dealing the men out anew: no more land

An army larger than its fight could be two armies that take two lands. The part `dealing` lets soldiers change hands for that. `stand`, the usual version, does not. `stand` does not hold a big army together either: every captain may already attack alone.

**On paper:** 294 recorded turns of months 3 to 10, planned again (Jotunheim 246, Caelum 48).

- Attacks a turn went from 1.33 to 1.35 for Jotunheim and from 1.15 to 1.17 for Caelum with `weighed`. `tested` gave no more.
- Most deals join armies instead of dividing them: 74 of the 106 of `weighed`, 93 of the 97 of `tested`.
- **Captains are not what is missing.** More of them would allow another attack at 80% or better in only 9 turns.
- **The chance of the parts is.** In months 3 to 6 Jotunheim's largest army finds about 2.7 lands at 80% or better as a whole, and 0.7 with half its men. The plan then prefers one sure land now and the next one a month later.

**In games:** `weighed` against `stand`, each nation alone on 30 starts on six MapNuke maps, imprisoned god, 12 months. Margins are 95%. The rule, fixed before, had four conditions:

1. More lands on average over months 5 to 10, both nations together, beyond the margin. **Failed.**
2. Neither nation has fewer by more than its own margin. Held.
3. Mages (months 5 to 10) and research (levels in month 10) not lower by more than their margins, both together. **Failed** on mages; research -0.13 ± 0.14.
4. Gold in living soldiers at most 10% lower in months 5, 7 and 10, both together. Held: -2%, -5%, -6%.

| | Lands, months 5 to 10 | Lands in month 13 | Mages, months 5 to 10 | Attacks a game |
|---|---|---|---|---|
| Jotunheim | 7.8 → 7.7 (-0.2 ± 0.5) | 21.2 → 21.0 | 4.7 → 4.5 | 20.6 → 20.7 |
| Caelum | 5.7 → 5.6 (0.0 ± 0.3) | 14.2 → 13.7 | 8.5 → 8.3 | 13.9 → 13.3 |
| Both | **-0.1 ± 0.3** | -0.3 ± 0.8 | **-0.2 ± 0.1** | 17.3 → 17.0 |

- **`stand` stays.** Land did not rise, and mages fell by more than their margin. A gain above about 0.2 lands is unlikely.
- **The stated chances are too low, more for Jotunheim than for Caelum.** Of the attacks given less than 85%, Jotunheim was given 73% and won 85% (115 attacks), Caelum was given 72% and won 79% (107). These are attacks the bot chose, not those it refused.
- **Higher chances bring more attacks, dealing hardly any.** With 80% read as 92%, the same recorded turns of months 3 to 6 give Jotunheim 1.4 attacks instead of 1.1, armies as they stand. Dealing adds at most 0.05 to that for either nation. With the
  [forecast learned from staged fights](#a-forecast-learned-from-staged-fights-land-for-jotunheim-none-for-caelum) in place of that guess it adds 0.04 in months 3 to 10 (margins 0.06 and 0.04).

**Joining armies only to free a captain is usual** (`merge_armies.py`): small armies that the plan sends the same way join, if nobody gets slower. Until January 2027 each merger was judged by planning the month again, which took 4 to 9 minutes in months 24 to 38 of long games and joined none to three armies there. The older numbers: it saves captains and costs no land: in 60 games of Caelum with the older way of buying soldiers, +0.05 ± 0.58 lands in month 13, +0.34 ± 0.36 mages, 7.8 captains hired a game against 8.7, and a second fort in 29 games against 22. Those games came before a fix: a fort with places for two commanders could still hire a captain although a freed one was on his way. A fuller version, which also moved soldiers to refill armies, was tried and dropped: -0.23 ± 0.25 lands in month 7, -0.25 ± 0.57 in month 13, and slow.

**Flyers may leave behind the soldiers who walk** (`split_armies.py`), weighed like joining. Of 36 such partings in 12 games of Caelum, each game was copied at that turn and played on for four months three times with the parting and three times without. Lands after one month +0.22 ± 0.18, after four +0.10 ± 0.37. Where the plan promised most (the upper half, 913 gold on average) +0.44 ± 0.25 and +0.43 ± 0.43; in the lower half (232 gold) 0.00 ± 0.22 and -0.22 ± 0.57. So a large promise is kept and a small one is worth nothing: the plan promises too much, one reason being that an army that stays together may still part a month later. Soldiers left without a captain cost no land that can be seen.

**The war plan used to forget soldiers who have no captain.** It knew only armies with a leader and next month's recruits. Now such a crowd counts as an army that sets out next month, with the captain who could be hired for it (`assign_leaders.to_come`), and he is hired if the plan needs him. New forts hire mages only, so nobody is expected there. Before, the bot took for granted that a captain could be had in them, and never sent a free one from farther away. On 120 recorded turns that changes little: 168 captains hired instead of 164, 142 mages instead of 144, as a crowd in a fort mostly got its captain before. The plan tries only a few groups of armies for each land. Groups with waiting soldiers must come on top of the others: when they took their places, one turn was worth 424 gold less because a captain could be had.

Whole games with this, the partings and the dearer dead together, against the bot before: Caelum on 48 starts 19.3 and 19.7 lands in month 13 (+0.4 ± 1.3), mages -0.2 ± 0.2; 17 other nations on one start each 17.4 and 18.8 (+1.5 ± 2.0), mages -0.6 ± 0.8. Nothing broke, and no gain is shown. One nation lost six of these mages: in the old bot's game it had a second fort from month 6 that nobody had ordered; without that nation -0.25 ± 0.53.

**A local commander for soldiers left behind fetches them, but no land was seen to come of it.** 19 times in 13 games of 9 nations, months 3 to 10, the game was copied and played on for four months, three times with him hired and three times with nobody ever hired there. The soldiers were worth 90 gold on average, he 57. From the second month on 40 gold of them stood idle in that land with him, 73 to 99 without. Lands after four months -0.23 ± 0.48. `army_future` had said +0.31, so its sum does not decide whom to hire, and the limit `assign_leaders.FEW` stays. Only 7 cases had 80 gold or more, and most such commanders are hired in months 9 to 12, so this is a weak test.

### A forecast learned from staged fights: land for Jotunheim, none for Caelum

The tables of `taught` were learned anew from staged fights ([pull request 48](https://github.com/big-weary-dog/claudeminions/pull/48)), because stated chances from 70 to 90% looked too low. On fights it had not seen it was the better forecast.
**In games:** the bot with it against the bot as it is, each nation alone on the 30 starts of the dealing trial, imprisoned god, 12 months. Margins are 95%. The rule, fixed before the forecast existed:

1. More lands on average over months 5 to 10, both nations together, beyond the margin. **Failed.**
2. Neither nation has fewer by more than its own margin. Held.
3. Mages (months 5 to 10) and research (levels in month 10) not lower by more than their margins. Held: -0.08 ± 0.13 and -0.05 ± 0.10.
4. Gold in living soldiers at most 10% lower in months 5, 7 and 10. Held, only just: -8%, -10%, -8%.
5. At least 90% of attacks won. Held: 92%, before 97%.
6. At most 0.3 armies a game more lost. Held: 0.17 instead of 0.05.

| | Lands, months 5 to 10 | Lands in month 13 | Attacks a game | Attacks won |
|---|---|---|---|---|
| Jotunheim | 7.8 → 8.6 (+0.8 ± 0.5) | +1.9 ± 1.4 | 20.6 → 23.1 | 98% → 96% |
| Caelum | 5.7 → 5.5 (-0.1 ± 0.5) | -0.4 ± 1.2 | 13.9 → 15.0 | 95% → 86% |
| Both | **+0.3 ± 0.4** | +0.8 ± 1.0 | 17.3 → 19.0 | 97% → 92% |

Attacks by the chance they were given, stated → won, their number in brackets:

| | 50 to 70% | 70 to 85% | 85% and more |
|---|---|---|---|
| Jotunheim, before | 62 → 73 (11) | 80 → 95 (40) | 95 → 99 (567) |
| Jotunheim, new | 62 → 77 (26) | 79 → 83 (70) | 95 → 98 (595) |
| Caelum, before | 62 → 56 (18) | 79 → 86 (44) | 96 → 98 (354) |
| Caelum, new | 61 → 50 (28) | 78 → 67 (49) | 95 → 91 (367) |

- **It is not in the bot.** The trial is to be played again on new starts once the forecast has been learned again.
- **For Caelum it says too much.** It sent 119 armies of less than 45 men instead of 40. They were given 80% and won 71%. Gold in Caelum's living soldiers fell by 16 to 23%.
- **The stage wins fights of Caelum that games lose.** The cause is found and mended: [the garrisons stood in the wrong places](#why-staged-fights-were-easier-than-the-same-fights-in-games). Its real attacks were staged once each, with the same men, captains and garrisons. Of those before, 95% were won in both. Of the new ones, 86% were won in the games
  and 95% on the stage (+9 ± 4 points; +19 ± 9 for less than 45 men). So a share won on the stage by small Caelum armies is an upper limit.
- **A lead: raw recruits.** Armies whose soldiers had served a month or less won 76% in the games and 92% on the stage (121 fights, +16 ± 8). The stage gives everybody four months of experience.
  Many ways to split these fights were looked at, and it is not all of the gap.

### The stage with our recorded places and the real experience: the rule, written before the fights

Attacks on independents from whole games of 28 December that no stage check had used, all of them: 782 of Caelum (72 starts) and 750 of Jotunheim (31 games on 12 starts). Our squads, places, orders, commanders and scripts are those of the game's record. Each is staged twice, (a) with four months of experience for everybody and (b) with the recorded experience of both sides, each kind of soldier its mean.

- **Met** if for Caelum (b) minus the games is within two standard errors of nought and those two are at most 1.5 points, and the same for Jotunheim. The error is clustered by start. (a), and (b) minus (a), are reported whatever comes out, and attacks with and without a prophet, and in and out of our dominion, only as looks.
- **One round.** Nothing is tuned on these attacks. An attack that two games played alike would count once; none did.
- **The prophet is kept**, as a priest of level 3. The god of the stage and the gods of these games bless with nothing, so nothing is left out for blessings.
- **Left out, of 1,737:** 192 where a Fravashi stood beside a commander of Caelum, which the stage does not give; 7 with others than the two sides, or a side without a leader; 4 with a mage of ours; 2 whose start is not recorded.
- **Checked before:** 20 attacks, 10 with a prophet, began on the stage with the same men in the same squads, places and orders, and our priests cast the same spells but for the dice.

**Not met, on the error alone.** All 1,532 were staged both ways. Shares won in 100; ± is two standard errors.

| | attacks | games | (a) | (b) | (a) minus games | (b) minus games | (b) minus (a) |
|---|---|---|---|---|---|---|---|
| Caelum | 782 | 92.1 | 91.9 | 92.5 | -0.1 ± 2.1 | +0.4 ± 2.4 | +0.5 ± 2.1 |
| Jotunheim | 750 | 96.0 | 94.8 | 97.3 | -1.2 ± 1.5 | +1.3 ± 1.5 (1.51) | +2.5 ± 1.2 |

- Both gaps of (b) are within their errors, but neither error is at most 1.5. Caelum's games won fewer than those of the earlier check, and attacks differed more than expected.
- **The real experience did not move Caelum much.** So this check does not show that the missing veterans caused the earlier failure.
- **Both checks at four months together** (weighted by error; the first stood our side with today's formations, the second as recorded): Caelum -1.3 ± 1.1, Jotunheim -0.6 ± 0.8. So the usual stage is probably still about a point too hard for Caelum, cause unknown; experience is not shown to be it.
- **Looks only, (b) minus games.** Caelum: with a prophet +0.3 ± 3.0, without +0.5 ± 3.8; lands of our dominion -1.7 ± 3.1, others +3.6 ± 4.1. Jotunheim: with a prophet 0.0 ± 1.9, without +2.3 ± 2.0; our dominion +0.7 ± 3.0, others +1.8 ± 1.3.

### Two attacks in month 2, and what stopped them there

Jotunheim, made to attack two lands in month 2, had more land for a month and no more after that: 3.0 lands against 2.9 a month later where both attacks were won (28 of 54 replays). That was no verdict on attacking twice. In month 3 it made 0.17 attacks, where a single army made 0.85.

- **The cause:** armies could only be planned together from one land where all of them already stood. After two wins they stand in two lands, so every joint attack began with a month of walking. Now armies in different lands attack a land that all of them reach this month. The game fights that as one battle, with the leaders of every army in it (21 of 21 such attacks).
- **What it changed:** 6 starts on MapNuke maps, each twice, nobody else giving orders. Attacks in month 3 rose from 0.25 to 0.92, all of them won. Lands after five months were 5.1 instead of 4.4 and mages 2.2 instead of 3.0, but month 2 went differently in each game, so neither is proven.
- **What was not the cause:** the bar of 80% until month 3. The same 12 turns planned again without it had 0.42 attacks instead of 0.25. It is uneven, though: a plan that waits into month 4 escapes it, and one that goes now does not.

### The captain decides the fight

Staged fights: the same soldiers against the same garrison, taken from recorded attacks with stated odds of 0.8 to 2.5, and only the captain changed. If the captain died, his army lost: 553 of 571 times. Margins are 95%, over pairs of the same fight.

| Nation | Hired before | Won | Another | Won | Difference |
|---|---|---|---|---|---|
| Jotunheim | Chief, 65 gold | 68% | Jotun Herse, 105 | 85% | +17 ± 6 |
| T'ien Ch'i | Eunuch, 45 | 68% | General, 110 | 88% | +19 ± 8 |
| Shinuyama | Bakemono Chief, 60 | 72% and 75% | Bakemono General, 115 | 86% and 92% | +15 ± 9 and +17 ± 8 |
| Bandar Log | Vanara Captain, 50 | 59% | Bandar Commander, 105 | 77% | +18 ± 9 |
| C'tis | Taskmaster, 40 | 63% | Commander of C'tis, 55 | 92% | +28 ± 9 |
| C'tis | Taskmaster, 40 | 63% | Lizard Lord, 95 | 92% | +28 ± 9 |
| Machaka | Machaka Chief, 55 | 62% | Machaka Commander, 95 | 92% | +29 ± 9 |
| Marignon | Friar, 60 | 73% | Paladin, 215 | 90% | +17 ± 9 |
| Pangaea | Satyr Commander, 60 | 81% | Centaur Commander, 105 | 81% | +2 ± 8 |
| Pyrène | Castellan, 70 | 72% | Marquess, 140 | 81% | +9 ± 10 |
| Nidavangr | Nidajarl, 95 | 78% | Nidherse, 60 | 70% | -9 ± 5 |

- **Armour first.** 4,519 fights with 26 captains: what predicts who wins is his armour, up to about 20 resources' worth, and whether he leads 100 men or 50, which steadies them. That also held for nations left out of the fit. Health helped a little in the fit (0.42 ± 0.30 on the log) and nothing for a nation left out, so it is not used.
- **His place does not matter.** The Chief at x -10, at the back or in the far corner: he died in 19%, 22% and 20% of the fights, and 68%, 71% and 68% were won. Three soldiers told to guard him made it worse (-13 ± 12): they are missing in the line.
- **Speed is no reason for the Chief.** On his wolf he marches 22 and the Herse 14, but the giants march 12 to 16.
- **What it changed:** who is hired as captain. It had been the lowest price for each man he can lead. Now it is what his better chance is worth, with 500 gold for a won attack, and a little for room, less his price. He must keep up with the soldiers who wait. Seven nations of 18 hire another: Jotunheim, T'ien Ch'i, Shinuyama, Bandar Log, C'tis, Machaka and Pangaea. If the gold is short, it is the best that can be paid for. The rule is wrong for C'tis, by 40 gold: the Commander of C'tis did as well as the dearer Lizard Lord (0 ± 5). Pangaea's is no better than before, and Marignon keeps the Friar because a Paladin costs too much. In whole games of Jotunheim alone (6 starts, twice, 7 months) nothing can be seen yet: 7.75 lands both ways (0.0 ± 1.4) and 4.0 mages against 3.6 (+0.4 ± 0.9). There the bot attacks only what it is nearly sure to win, 81 of 85 both ways. A Herse costs one or two giants in the month he is hired.
- **Who gets the soldiers:** in a land with several captains they go first to those who keep up with them (as fast, and flying if they all fly), of these to whoever wins most with the men he would take, by the forecast that [knows who leads](#a-commander-can-fall-in-the-forecast), and if two win the same with them, to the one with the most men. Only the new soldiers count, so of two captains the emptier one can come first when the other has no room for all. By the forecast that is right: with 45 giants under a Herse, who has room for 5, and 15 more waiting, a Wolf Lord with all 15 makes chances of 99% and 85%, and filling up the Herse first 99.5% and 67%. In none of 18 such cases tried was filling up first better. Before, the rule for hiring decided here too, and put a Wolf Lord (12 health) before a Herse (36) because he leads 100. With 5, 10 and 15 giants they win 36, 67 and 85% against 41, 70 and 86%. Of 720 recorded turns 8 change. In 7 of them a Herse takes the giants from somebody else, mostly the captain of a hired company, once a Wolf Lord.
- **Hiring by the forecast is not in yet**, only on the branch `fix/hire-captain-by-forecast`. It would hire the Taskmaster in C'tis and often the Eunuch in T'ien Ch'i, who lost far more of the fights above. The forecast has captains gone [half as often](#a-commander-can-fall-in-the-forecast) as they really are, so cheap ones look too good. Among captains who are already there that does less harm: the better one still comes first.
- **On the older stage.** These fights were fought before the stage waited for our dominion. There we win 2 to 10 attacks in 100 fewer, so the shares won are too low. The differences between captains were not measured again.
- **Partly mended:** the stated chance to win [now knows who leads](#a-commander-can-fall-in-the-forecast), but makes too little of it.

### Where a captain goes in battle

**Holding him back does not clearly win more, and the bot is unchanged.** He falls half as often, but the second of two trials did not confirm that more fights are won.

**The rule, written before the fights.** The same close fights, about 1,000 for each of three ways, only the captains' own orders changed: as usual ("stay behind troops" from x -10); held for five rounds at the back edge, then as usual; held for five rounds at his usual place, then as usual. A third with Jotunheim's Chief, the rest with other nations' captains who cast nothing. Garrisons of foot, with archers, and with riders. A new way becomes the bot's if it wins more by over 2.24 standard errors (two are tried), counted over different fights, if no more of the soldiers' gold is lost, and if no sort of garrison is worse by over 2.24 standard errors.

**The first trial: a win more in 20, but one part of the rule was not met.** 3,000 fights, 234 different ones, ± one standard error. The gold is the soldiers' only.

| Captains | Won | A captain fell | Share of the soldiers' gold lost |
|---|---|---|---|
| As usual | 42.2% | 40.6% | 40.9% |
| Held for five rounds at the back edge | 47.3% (+5.1 ± 2.0) | 17.5% | 42.3% (+1.4 ± 1.0) |
| Held for five rounds at the usual place | 46.5% (+4.3 ± 2.0) | 21.4% | 42.2% (+1.2 ± 1.0) |

- **The back edge wins more by 2.6 standard errors, and no sort of garrison is worse:** archers +10.0 ± 3.1, riders +3.0 ± 3.6, foot +1.3 ± 3.4. With the Chief it is +7.1 ± 2.6, with others +3.9 ± 2.7. At the usual place it is 2.2 standard errors, not enough.
- **The part not met: more of the soldiers' gold is lost**, 3.3 ± 4.6 gold a fight. Won fights cost no more (25% against 26%), lost ones do (58% against 52%). Looked at only afterwards, so no proof: with the captains' own price counted, the loss is the same (-0.1 ± 4.8 gold a fight).
- **Most falls do not come first.** They are counted to the end of the battle, so many of these captains fell after their army ran.

**The rule of the second and last trial, written before its fights.** The usual way against five rounds at the back edge. The gold rule is looser than the first time, and was loosened after seeing the first trial: a captain's price is a loss like any other, so it counts now, and only a clear rise fails. The first 3,000 fights count for nothing here. Other recorded attacks, armies drawn up by the bot's own code, captains who cast nothing (for Jotunheim the Chief and the Herse, half each).

- 1,500 close fights each way, stated at 45 to 75%. More must be won by over 1.96 standard errors, and the gold lost, soldiers and captains together, must not be higher by over 1.96.
- 500 fights each way that the forecast states at 75 to 95%, where the bot really attacks. There it must not win fewer by more than 3 points.

**What came of the second trial: it failed.** 3,994 fights came about, ± one standard error, gold a fight for soldiers and captains together.

| Fights | Won, as usual | Held back | Difference | A captain fell | Gold lost |
|---|---|---|---|---|---|
| Close, 1,497 pairs of 1,097 different fights | 61.5% | 62.7% | +1.2 ± 1.5 | 21.3% and 11.1% | +6.1 ± 3.6 |
| Stated at 75 to 95%, 500 pairs of 439 | 94.4% | 94.2% | -0.2 ± 1.4 | 6.4% and 3.4% | +5.4 ± 4.6 |

- The first part of the rule needed 1.96 standard errors and got 0.8. The gold (1.7, on the edge) and the likely fights passed.
- With Jotunheim's captains +3.2 ± 2.5 close fights, with others +0.2 ± 1.9.
- The trials differ in two things: here the bot's own code drew up the armies, and the fights were less even. Either, or luck in the first, may explain the smaller gain. That was not looked into.
- **A captain's fall is saved half the time and seldom saves the fight.** So the fights lost with him cannot simply be counted as won if he had lived.

**What the game's orders make a captain do**, from 285 fights in which a priest had everybody's square written down:

- Under "stay behind troops" he stands still for the first two rounds and walks with the line from round 3, to within a few squares of it, wherever he started.
- "None", "cast spells" (for one who has none), "fire", "hold and fire", "fire and keep distance", "hold and attack" and "guard commander" do the same.
- "Attack" and "advance and cast" take him ahead of his soldiers in round 2.
- "Retreat" takes him off the field, and if he is the only leader, his army runs in round 5 to 7: 0 of 20 won, against 11 of 20.
- Only the script "hold" keeps him where he stands, for the five rounds that a script has. Then he walks up. It costs no morale: the soldiers' was the same at any distance (0.00 ± 0.05).

### What the bot gets wrong about morale

The rules are measured now: see [battle-rules.md](../dominions/battle-rules.md). Here they are set against 1,073 recorded attacks by one captain, months 1 to 12, without home or dominion. The bot of those games still hired the cheapest captains. Its figure was the type's morale -0.8, or -2.0 for the undisciplined, and it knew neither the leader nor the mounts. The forecast has the rules since then: see the next section.

- **Real squads were braver than it thought, by 1.5 points on average.** The -0.8 and -2.0 were fitted to fights, so they also made up for other faults. What misled it was that nations differ: Marignon +0.2, Bandar Log +0.5, Jotunheim +0.9, C'tis +1.0, Pangaea +1.0, against Shinuyama +1.8, Abysia +1.9, Man +2.1 and Nidavangr +2.5.
- **The leader is one cause, mounts are another.** Under a Friar Marignon's Crossbowmen (11) fight with 10; under a Commander of Ulm Infantry of Ulm (10) fight with 12.
- **Brave and timid do share a squad.** In the line of 50 to 90% of the attacks of Abysia, Arcoscephale, C'tis, Jotunheim, Ashdod, Ulm, Shinuyama, Marignon, Bandar Log and Pangaea somebody stands beside another type at least 3 points braver. Pythium does it in 30%, Pyrène in 6%.
- **Being undisciplined costs a squad no morale**, so mixing them with others costs only what their own lower morale does. It is common for Nidavangr, Shinuyama, Arcoscephale, Abysia (66 to 71%), Pangaea (46%) and Pyrène (33%), and rare for Machaka, Bandar Log and Pythium (0 to 3%).

### Every squad's own morale in the forecast

The forecast takes each squad's morale from `squad_morale.py`: leader, number of squads, neighbours in the squad, mounts, home and dominion. Before, it took the type's morale -0.8, or -2.0 for the undisciplined. Nothing is fitted to a result. Nor does any number have to make up for it: over 463 attacks of the 12 recorded games on bench maps the edge of a fight played through moves by +0.02 on average (sd 0.21), so the curve and the blends stay as they are.

The rule, written before anybody looked:

- Judged on the 998 attacks of "Attacks that the bot refused", from games on MapNuke maps, each fought once with our dominion and once without. No number of the forecast was fitted to them.
- The chance is what `TAUGHT` says to the bot's scout report. The new forecast is told whose dominion the land has, as the bot would see it.
- **BETTER** if the log loss of all these fights falls by more than its margin, and the spread over nations is no larger. The margin is two standard errors of the difference in the same fights, drawn by recorded game. The spread is the root mean square of won minus said over nations with 20 attacks or more.
- **WORSE** if the log loss rises by more than its margin. Otherwise it **CANNOT BE TOLD**.
- Told besides, but without a vote: `KNOWN` against the true garrison, each nation, and the fights under a Chief against those under a Herse.

**Result: it CANNOT BE TOLD whether the forecast got better.** 1,998 fights of 1,000 attacks from 24 games; two of the attacks were each fought one way only.

| | Log loss before | After | Gain | Spread over 16 nations, before | After |
|---|---|---|---|---|---|
| `TAUGHT`, the scout report: this decides | 0.5004 | 0.4990 | +0.0013 ± 0.0017 | 8.1 points | 8.2 |
| `KNOWN`, the true garrison | 0.4257 | 0.4249 | +0.0008 ± 0.0021 | 7.1 | 7.2 |

- **The chance hardly moves, by 1 point on average.** True morale goes in, but too little of it comes out. Our dominion was worth 6 ± 3 points in these fights, and the forecast gives it 1. The learned tables are not why: without them (`RAW`) it is 0.9 too. The fight played through alone gives it 1.7, and the blend with adding up takes in only part of that. So nations keep their errors: Caelum is won 17 points more often than said, Pyrène 14 and Mictlan 13 less often.
- **On 3,993 new fights it is a little better, and it still fails the check.** `check_forecast.py` with seed 31, armies of one type of all nations, chances spread evenly. The log loss falls from 0.5444 to 0.5369, a gain of 0.0074 ± 0.0027 (each fight counted for itself; the pairs were drawn by the new forecast's chances). Both fail: the typical error is 13.5 points by type before and 13.2 after, where 5 is allowed. The big ones are the same in both: riders win 15 to 28 points more often than said, archers against riders 17 less often. The rule above still decides on the result. Held by [#32](https://github.com/big-weary-dog/claudeminions/issues/32).
- **It does not know who leads.** Same soldiers, same garrison, another captain, fights of "The captain decides the fight" that could be found again:

| Captains | Fights each | Really | Forecast before | After |
|---|---|---|---|---|
| Jotunheim, Chief to Herse | 220 | +17 ± 6 | +4.3 | +4.4 |
| Machaka, Chief to Commander | 130 | +29 ± 9 | +1.8 | +1.9 |
| C'tis, Taskmaster to Commander of C'tis | 130 | +28 ± 9 | +2.2 | +2.2 |
| T'ien Ch'i, Eunuch to General | 130 | +19 ± 8 | +3.0 | +3.2 |

- **Our captain never died in that forecast** ([mended since](#a-commander-can-fall-in-the-forecast)). The Chief really fell in 19% of these fights and the Herse in 5%, and in the forecast nobody fell in any of them. Both lead 50 men, so morale cannot tell them apart. The 4 points come from adding up the captain's own strength.
- **The 0.3 off the strength of the undisciplined stays**, in `matchups.py`. Its reason is not in the history. Without it, and nothing refitted, the 344 fights where only our side had such soldiers are foretold worse (-0.0085 ± 0.0064). Over all 1,106 fights with such soldiers it is -0.0149 ± 0.0122.

### A commander can fall in the forecast

**How fights are really lost.** In 240 staged fights whose captain we know from the log, we won all 168 in which he was never wounded. All 45 that the log shows as lost had a wounded captain. In 36 of them more than a quarter of the army still stood, in 26 more than half. He seldom dies: one wound makes him test his courage, and if he runs, everybody runs. So the forecast now works out for both sides, round by round, how likely it is that the last leader is gone.

**What decides it**, measured on 515 recorded attacks fought again with their logs, 5 to 97% chance, and never on who won:

- Blows at a commander, for each at one of his soldiers: none in the first two rounds of blows and 0.3 after, if he walks behind them, as ours do. Independent commanders fight among theirs: 0.6 in every round, from the 240 fights in which we sent nobody at commanders. Who is sent at them is reckoned apart. Their priests and mages stay behind.
- One of our captains is on the square where 1 arrow in about 60 comes down.
- 0.7 of the blows and 0.41 of the arrows that reach somebody wound him, against what the dice and armour say on paper. The forecast's arrows at soldiers are not changed by that, and perhaps should be.
- A blow at a rider falls on his mount instead, the more often the larger it is: 0.4 of them for a horse (size 5 under 3), 0.1 for a wolf, 0.8 for a great spider. Arrows are nearly always at the rider.
- Everything else comes from health, armour, courage and the number of commanders.

**A rule that was missing with it:** under half its health, an army tests every squad in every round. The forecast tested a third of them. Alone that changes nothing (-0.0002 ± 0.0006), as before; without it the new rule makes the forecast worse (-0.0044 ± 0.0020), for soldiers held on until their leaders were gone.

What it changes, on top of [who strikes in a round](#who-strikes-in-a-round), ± one standard error. **None of this is a check:** all these fights were looked at while building. The learned tables and blends were not fitted again. Only the first row was counted again after [a repair of the sums](#wounds-only-add-up); it stood at 0.501 before, from 0.529.

| Book | Log loss of the played fight alone, before | After | Gain of `KNOWN` |
|---|---|---|---|
| 515 fights | 0.537 | 0.515, better by 0.023 ± 0.013 | 0.007 ± 0.009 |
| 3,993 fights of seed 31 | 0.587 | 0.577 | 0.002 ± 0.004 |
| 1,536 fights in 24 lands | 0.525 | 0.554, worse by 0.029 ± 0.015 over lands | -0.016 ± 0.023 |

Counted before the repair. Since then the Jotun captains and those of Caelum in the table further down moved by at most 1.7 points, all the same way:

| Captains, same soldiers and foes, margins 95% | Really | `KNOWN` before | After |
|---|---|---|---|
| Jotunheim, Chief to Herse | +17 ± 6 | +4.4 | +8.5 |
| Machaka, Chief to Commander | +29 ± 9 | +1.9 | +10.9 |
| C'tis, Taskmaster to Commander of C'tis; to Lizard Lord | +28 ± 9; +28 ± 9 | +2.2; +2.7 | +10.1; +11.0 |
| T'ien Ch'i, Eunuch to General | +19 ± 8 | +3.4 | +15.2 |
| Marignon, Friar to Paladin | +17 ± 8 | +3.9 | +15.0 |
| Shinuyama, Bakemono Chief to Kappa Chief; to General | +4 ± 7; +15 ± 9 | +1.6; +3.3 | +6.9; +10.4 |
| Bandar Log, Atavi Chieftain to Vanara Captain; to Bandar Commander | +4 ± 10; +22 ± 9 | +0.8; +2.0 | +5.8; +8.0 |

- **What it is for: the forecast now tells captains apart.** Where the difference was clear, it sees a third to nearly all of it, before a tenth to a quarter.
- **For the finished forecast nothing measurable is gained or lost.** Over the lands, said and won go together at 0.65, before at 0.68.
- **His fall is the cause, not a sign, of the defeat.** In the 240 fights he fell 25 times, 24 times before anybody ran, and all were lost: the army ran in that round (14) or the next (10). What the 24 would have won is worked out from the 216 fights in which he stood until somebody ran, by the health of both armies in the same round and the stated chance: 17.2 of 24. In 5 of them the fight was already going badly (under 35%), in 18 it would have been won three times in four or better. He fell where the stated chance was a little lower, 74% against 86%.
- **Foot soldiers kill him, 14 times of 24, and mostly while our line still fights.** Of these and the one that a mount killed: in 11 of 15 over 60% of our health was left, in the median 0.87, no more than two squads had run, and in the last round the foes still struck at soldiers more than at him in all but three. In the other 4, between 23% and 47% was left. So they come past the line or around its end, for 14 of these 15 armies had under 30 men. The log has no squares for the soldiers, so it cannot say which. The other 9 times no blow was seen, so probably arrows. No rider struck him down.
- **Can his place matter?** It could: he is hit while there is still a line to stand behind. [Another place at the start and three guards](#the-captain-decides-the-fight) did not help, but there he always had the order to stay behind the troops, and with it he walks up to where the lines fight. An order that keeps him away from the fighting was never tried.
- **Armour and health keep him alive.** Of 40 each fell: Machaka Chief 7 (armour 0), Taskmaster 7 (5), Chief 6 (9), Machaka Commander 3, Commander of C'tis 1 (17), Jotun Herse 0 (19, with 36 health). So do men: with fewer than 20 he fell in 15 of 118 fights, with 40 or more in 2 of 22.
- **He still goes too seldom.** Dead or run before the army: 10% said and 19% seen in the 240 fights, 12% and 24% in the 206 of the 515 with one captain. The Chief 13% and 30%, the Taskmaster 18% and 38%.
- Played alone, our dominion is worth 2.4 points and 1.5 after the blend. Really it is 6 ± 3. Counted before "who strikes in a round".
- One fight takes 0.5 ms instead of 0.3.

<a id="wounds-only-add-up"></a>**Wounds only add up.** At first the forecast kept the mean size of all his wounds. After heavy ones, some light ones lowered the mean and brought him back to life: 10 health, half a wound of 9, 64% alive; half a wound of 1 more, 74%. Now it keeps how many wounds of each size he has, and works out the chance that all together are less than his health and that he stood the test after each. More wounds can only lower that. The second fault: soldiers sent at commanders also counted as striking at the soldiers, who then hit him a second time. With that went the rate for commanders among their men, which had been counted with such squads in it (2.9 in the first two rounds and 1 after; now 0.6). The other rates are right as they were: independents send nobody at our captains, and the shares of blows and arrows that wound are for each that reaches somebody.

**On recorded attacks**, 5,182 on independents from 120 starts, nothing fitted again. Main's own forecast chose all of them, and nearly all had the same three good captains, so they cannot say whether the rule is right. It is in because the game has it: a commander can fall, and then his men may leave.

| Said | Caelum before: said / won (attacks) | After | Jotunheim before | After |
|---|---|---|---|---|
| 50 to 70% | 62 / 68 (88) | 62 / 67 (92) | 62 / 78 (88) | 63 / 77 (64) |
| 70 to 80% | 75 / 79 (90) | 76 / 83 (102) | 75 / 86 (132) | 76 / 82 (107) |
| 80 to 90% | 86 / 90 (288) | 86 / 88 (241) | 86 / 96 (485) | 86 / 95 (380) |
| 90% and more | 97 / 98 (1,536) | 97 / 98 (1,568) | 96 / 99 (2,416) | 96 / 99 (2,571) |

**The same army under another captain**, mean chance over many sizes and three garrisons:

| Captain | Before | After | He is gone at the end |
|---|---|---|---|
| Caelum: High Seraph | 76.4 | 74.9 | 30% |
| Spire Horn Seraph | 75.9 | 75.5 | 25% |
| Storm General | 78.3 | 79.1 | 12% |
| Airya Noble | 78.0 | 79.5 | 12% |
| Jotunheim: Chief | 82.4 | 77.5 | 25% |
| Gygja | 86.1 | 83.8 | 18% |
| Gode | 91.0 | 92.3 | 4% |
| Herse | 92.8 | 94.2 | 2% |

The order follows from health and armour, with one exception: a Wolf Lord (85.2, 12 health) stands above a Gygja (30 health), because he has more morale and leads 100. For one army size the chance can jump by about 4 points, for the fight goes in whole rounds.

**In 720 recorded turns** 190 give other orders, and 1,068 attacks start in the same month instead of 1,048, said at 94.5% on average instead of 94.2%. The 42 lands that are new in turns with more attacks are said at 86%, 7 of them under 70%. Jotunheim sends 19 independent Commanders instead of 29, for they no longer add to an army that a Herse leads. Planning takes as long as before, about a quarter of a second per turn.

### Who strikes in a round

The forecast let far too few strike. In 515 staged fights with logs we counted the blows in the second to fourth round of contact, for each man still alive:

| | Really strike | Forecast before | Now |
|---|---|---|---|
| 1 to 3 on foot against 30 to 60 | 57% | 44% | 61% |
| 16 to 29 on foot against 30 to 60 | 49% | 31% | 49% |
| 30 to 59 on foot against 10 to 30 | 39% | 23% | 43% |

- **The cause:** the old share was counted over whole armies, so it took in those who had not arrived. A small troop of riders that is there first struck like a crowd. Now the share is of those at the enemy, and only those near enough make the crowd.
- **With it goes the harm of a blow:** 0.70 of what the table says, as measured, not 0.85. The two errors had partly made up for each other.
- **Rider and mount are two lives.** When one falls the other fights on, so a rider bears the health of both; the forecast gave him three quarters of it.
- **Kept against the logs:** riders are struck at less often (0.62). The logs show no such thing, but without it all three books are foretold worse. Something else about riders is still missing.

Log loss of the fight played through alone, with its scale fitted on the other half of each book. All three had been looked at before, so this is not the check:

| Book | Before | Now |
|---|---|---|
| 515 fights the shares were counted in | 0.547 | 0.529 |
| 1,536 fights in 24 lands | 0.577 | 0.525 |
| 3,993 fights of seed 31 | 0.618 | 0.587 |

**Little of it reaches the finished forecast yet**, because its table and its blend were learned with the old play and give it little weight. Gain of `KNOWN`: 0.013 ± 0.006 in the 24 lands, where said and won now go together at 0.68 instead of 0.62; 0.004 ± 0.004 in the 515 fights; 0.001 ± 0.002 on seed 31, where riders still win far more often than said. `TAUGHT`, the one in use, loses 0.001 ± 0.001 on 2,740 recorded attacks. Where most of the garrison rides, 64 of the 1,536 fights, 8% were won; the fight played through alone now says 26% there, before 45%.

**Flyers are still said too low, and `KNOWN` a little worse than before:** in the 136 fights of seed 31 with flyers its gain is -0.017 ± 0.013, and that of the played fight -0.010 ± 0.019. They were won 62% of the time; `KNOWN` said 47% before and says 45% now.

### All of a fort's places for commanders

A fort hired one commander a month and let its other places lapse. Now the usual way of recruiting (`rules`) hires until a month's places are all used, and who needs more than is left is begun now and finished next month. Places that a month leaves unused are lost. 6 starts of Jotunheim alone on MapNuke maps, 12 months, each start once both ways. Margins are 95%.

| | Month 7, before | After | Difference | Month 13, before | After | Difference |
|---|---|---|---|---|---|---|
| Lands | 6.2 | 5.8 | -0.3 ± 1.3 | 19.8 | 17.0 | -2.8 ± 2.7 |
| Mages | 4.0 | 5.0 | +1.0 ± 0.0 | 4.8 | 8.3 | +3.5 ± 1.1 |
| Levels of research reached | 3.7 | 3.5 | -0.2 ± 0.4 | 4.8 | 5.0 | +0.2 ± 0.4 |

- **It buys 3 to 4 mages in the first year.** That is what was wanted: mages are scarce and are not cut for land.
- **What it costs in land is not known.** Six starts cannot tell it: the same bot [differed from itself](#more-attacks-in-the-first-half-year-no-clear-gain) by 2.9 lands in month 13 over twelve. In month 7 it was -0.3 ± 1.3.
- **The mages have not paid yet.** They studied 41 mage-months in the year instead of 30, but most came late, and the levels reached are the same within the margin.
- **No gold was idle to pay them with.** In the first six months 15 gold a month were left before and 4 after. So a mage more is soldiers less. How many attacks that costs is as uncertain as the land: 16.0 were won in the year instead of 18.8.
- Turning to mages only from month 3 gave 16.7 lands and 7.2 mages. Whether that is worse cannot be told from six starts either.

### A prophet in month 1

The first prophet came in month 6 or 7, because captains had land to win until then. But in month 1 the starting captain only waits for recruits. Now whoever is not sent out that month becomes the prophet, and marches the month after. 6 starts of Jotunheim alone on MapNuke maps, 12 months, against the bot that fills its forts' places. Margins are 95%.

| | Before | After | Difference |
|---|---|---|---|
| Lands, month 7 | 5.8 | 6.2 | +0.3 ± 1.1 |
| Lands, month 13 | 17.0 | 18.0 | +1.0 ± 3.4 |
| Mages, month 13 | 8.3 | 8.3 | 0.0 ± 1.1 |
| Levels of research, month 13 | 5.0 | 5.0 | 0.0 ± 0.0 |
| Attacks won in the year | 16.0 | 17.2 | +1.2 ± 3.2 |

- **Neither a gain nor a loss is proven.** Six starts could not show even three lands in month 13. It costs no gold and no march. He led the same 12 men out in month 2 in 5 of 6 starts. In the sixth the best attack stood just under the bar of 80%, by that game's report of the garrison.
- **He fights in twice as many battles**: 63 instead of 31 in the six years. By himself he casts Holy Avenger first, then mostly Sermon of Courage (275 times) and Smite (273 times). He needs no script.
- Dominion in the score graph is the same in months 4, 7 and 13.
- **Still open:** the stated chance to win does not know his spells.

### The first new fort has a date

The first new fort stands by month 13 with its laboratory (`first_fort`): it is ordered by month 8, for it takes five months. (The table below was measured with month 12 and 7.) It is the only new fort of the first year. The gold is kept in time, a builder looked for eight months ahead and a mage sent so that he builds the laboratory in the last month of the work. Against the bot without a date on the same starts, 18 nations, six maps, seeds 204 and 205, 72 games of one nation each. Margins are 95%.

| | Before | After | Difference |
|---|---|---|---|
| First new fort stands by month 12 | 13 of 72 | 64 of 72 | |
| Laboratory in the same month | 7 of 69 | 55 of 68 | |
| Mages trained there by month 15 | 0.2 | 1.2 | +0.9 ± 0.2 |
| Mages, month 15 | 11.6 | 12.3 | +0.8 ± 0.3 |
| Lands, month 7 | 6.2 | 6.1 | -0.1 ± 0.3 |
| Lands, month 13 | 15.5 | 14.6 | **-0.9 ± 0.8** |
| Lands, month 15 | 18.1 | 17.4 | -0.8 ± 1.0 |
| Levels of research, month 13 | 6.0 | 5.8 | -0.3 ± 0.2 |
| Levels of research, month 15 | 6.8 | 6.7 | -0.1 ± 0.2 |
| Attacks lost by month 12 | 1.3 | 1.4 | +0.1 ± 0.4 |

- **It costs about a land and brings about a mage.** Most land went to Bandar Log (16 to 11), Marignon (11 to 8), Shinuyama (17 to 14) and Nidavangr (18 to 15), four games each; Caelum has more (11 to 14).
- **The eight late ones:** three were taken by an enemy while they went up (Jotunheim, Gath, Abysia). Marignon had no builder three times (see below). Pythium had the gold in month 7, but its builder was not at the place; another one began elsewhere in month 8. Bandar Log never got out of its capital.
- **That Bandar Log kept up to 820 gold for a fort that had no place**, which its soldiers needed; without the date it had 9 lands by month 13. Mended after these games: with no place for a fort nothing is kept. It was the only nation of the 72 that kept gold without a place, so the other numbers stand.
- **The thirteen late laboratories** belong to nations whose new forts train nobody without a temple: Pythium, Bandar Log, Nidavangr and Abysia.
- **Marignon** lost the most land in two games: 5 lands instead of 15 and 6 instead of 8 in month 13. In both its only army fell in month 5, in attacks the bot gave 94% and 74%. Then the gold was kept for the fort: from month 5 or 6 until it was ordered it raised 0 to 17 soldiers a month, against 18 to 37 if nothing had been kept. And the fort came a month and two months late, because no commander was allowed to build it: its captains are stealthy friars, whom the rule "the only captain leads the army" did not count. Mended after these games; on the same turns all three late forts of Marignon have a builder in month 6. The gold kept in months 5 and 6 is still the price of the date.
- **A local commander builds the first new fort** if one can be hired in time (`building.builders_among_locals`). Before, a captain of our own was allowed to go in the same month in which a local one would have been hired, so in 28 of 48 games of Caelum a Storm General built it: 95 gold, a flyer, away from the war from about month 6 to 13. Now that happens in 2 of 48. The builder also takes no waiting soldiers along until this fort is begun: in 6 of 7 late forts he had marched off with them. Whole games before and after: ordered in month 8 in 62 and 65 of 65 (the others in month 9 or 10); mages in month 13 +0.4 ± 0.3 for Caelum on 48 starts and +0.65 ± 0.54 for 17 other nations on one start each; lands 19.7 and 19.9 (+0.2 ± 1.1), 18.8 and 19.5 (+0.7 ± 1.3), no difference shown.
- **New forts are there to train mages**: away from the capital a fort that has mages on offer hires nobody else, no captain, builder or scout, whether we built or conquered it. If the capital is lost, this no longer holds.
- Snow and passes can make a mage's way of one month take two. No month is added for that: it would cost a month of study at every fort.
- **Early gold still lies idle** where the month's mages and soldiers take all there is to buy. Gold left at the end of months 1 to 4 that no building was kept for: Man 205, 347, 335, 163; Marignon 165, 246, 195, 57; T'ien Ch'i 285, 490, 342, 206; Ulm 195, 287, 160, 83. Four games each.
- **A better mage was no use for it.** Idle gold paid the step to a better mage in none of the 45 nation-months of 288 that had one on offer. On 432 other months a rule for it made 3 exchanges. Tried and dropped.

### Caelum: long flights, separate fliers, less waiting

24 starts on MapNuke maps, 6 nations with 24 lands each, both sides from the same first turns. The rule, written before playing: MET if Caelum gains at least 1.0 lands and more than its margin, and the others together lose no more than 0.5 or their margin. NOT MET if it gains less than 1.0 with a margin under 1.0. Otherwise it cannot be told. Margins are 95%.

| Change, for all nations | Caelum before | Caelum after | Difference | The other five | Verdict |
|---|---|---|---|---|---|
| As far as the slowest can go (`marching=full`) | 10.5 | 11.0 | +0.5 ± 1.5 | 0.0 ± 0.6 | cannot be told: at most about 2 lands |
| Fast and slow soldiers sorted (`leading=paced`), both sides with `marching=full` | 10.9 | 11.3 | +0.5 ± 1.2 | +0.2 ± 0.6 | cannot be told: at most about 1.5 lands |
| An army that the bot believes strong enough goes instead of waiting (`waiting=go`) | 10.4 | 10.9 | +0.5 ± 0.9 | +0.3 ± 0.4 | NOT MET |

- The first two were played before the bot knew which rivers are frozen, the third after.
- **`marching=full` is the usual version now, because the game lets armies go that far.** It won Caelum some land, cost nobody any, and gave Jotunheim none. See [Armies go as far as the game lets them](#armies-go-as-far-as-the-game-lets-them).
- With `waiting=go` all six nations together gained 0.37 ± 0.34. That was not the measure chosen beforehand, so it is a hint and no more.
- **Where Caelum falls behind:** after 6 months it has 4.2 lands, the others 5.5. It wins 3.2 attacks in months 2 to 6, the others 4.6. Most is lost in month 3, when it stays home in 18 of 24 games. In 12 of the 18 the bot believed that its best fight was less likely to be won than the 80% it asks for until month 3. Over all nations staged fights [agree with such chances](#attacks-that-the-bot-refused), on a stage that failed its own check. For Caelum alone too few were tried. What holds it back when it plays alone is [below](#caelums-first-months-what-holds-it-back).

### Caelum's first months: what holds it back

30 recorded starts of Caelum alone, their turns read and planned again, and about 5,600 staged fights with the armies it really had. Jotunheim's 30 starts stand beside it. Margins are 95%.
Caelum makes 4.2 attacks a game in months 2 to 6 and Jotunheim 5.6; in month 7 it has 5.1 lands against 6.6.
Staged armies are compared with each other only: [the stage is too kind to small Caelum armies](#a-forecast-learned-from-staged-fights-land-for-jotunheim-none-for-caelum).

**The walkers in its armies cost next to nothing.** 114 of 125 attacks in months 2 to 6 had some, 96 of them at most 5 men. Mostly it is the same two men of month 1, Temple Guards and a Mammoth Rider, who go along each time.
The buyer likes them for how they fight and gives nothing for flight. 391 armies of months 2 to 4 against garrisons known to a man, beside the army as it is:

| | Won, points | Gold that dies |
|---|---|---|
| The walkers' gold in Spire Horn Warriors, who fly | +3 ± 5 | -1 ± 14 |
| The walkers' resources in Warriors | +5 ± 5 | -7 ± 13 |
| Walkers left out | -2 ± 5 | -14 ± 14 |

**The rule of one land a month is one cause, the smaller part of the gap at first.** Attacks a game when the recorded turns are planned again. This is what the plan would order, not land won; for that see [the games](#armies-go-as-far-as-the-game-lets-them):

| | Months 2 to 6 | Months 7 to 10 |
|---|---|---|
| As it is | 4.2 | 5.7 |
| Each walker turned into one Warrior | 4.1 (0.0 ± 0.1) | 5.7 (0.0 ± 0.2) |
| As far as the slowest can go (`marching=full`) | 4.6 (+0.4 ± 0.3) | 6.7 (+1.0 ± 0.4) |
| Both | 4.4 (+0.3 ± 0.3) | 6.8 (+1.1 ± 0.4) |

- **Its share:** 0.4 of the 1.4 attacks that Caelum makes fewer than Jotunheim in months 2 to 6. In months 2 and 3 it gives nothing: no land at 80% or more lies beyond next door. There are 0.5 such lands a turn in month 4 and 4.1 in month 6.
- **The rest** is less gold in soldiers and more turns without an attack, see below. The two hang together, so they were not split.
- **Leaders on foot are not the reason:** 11 of 256 armies had one.
- **Far targets are nearly all on our own border.** Of 339 attacks planned with `marching=full`, 5 went to a land that an ordinary army could not have entered from any land of ours. The 339 lie on average 1.4 lands from the capital in months 2 to 6, instead of 1.1, and reports on targets beyond next door were all of the same month.
- **Less gold in soldiers:** 1,990 by month 6 against Jotunheim's 2,672. About half of the gap goes to mages, half is income from fewer lands. In month 1 resources run out on about five dear men, and 196 of 600 gold waits a month.
- **Turns without an attack:** 1.2 a game in months 2 to 6, Jotunheim 0.2. Of these 35 turns 17 are in month 2 and 9 in month 3. In 18 the best chance was under 80%; in 17 a land stood at 80% or more, and the plan waited for a dearer one or a better chance.
- **Other men for the same gold have little to give.** In month 2 none of 11 other purchases did better than what it buys (the best +1 ± 5 points). In month 1 21 Warriors for 210 gold, instead of 135 gold spent, gave +4 ± 6.

### Armies go as far as the game lets them

An army of the bot used to go one land a month (`marching=step`), although the game counts points: a flier of Caelum often gets over two or three lands. That was an error against the rules, so `full` became the usual version without waiting for more land to be proven.
30 games of Caelum with `full` were read against the next month's turn: 1,393 marches of commanders, 529 of them beyond next door.

- **This found a fault.** 34 far marches never started, 16 of them attacks, and 3 of these armies were missed in a joint attack that was lost without them. 33 had mammoths, which walk, and one was a lone rider. All went out of the capital, through it or into it.
  The bot took the ground from the map file, where that capital is a plain. In the game it is a highland, 3 points dearer to leave and to enter for whoever has no wings.
- **With the ground from the turn file** all 34 are known to be out of reach, and every march that did happen still counts as in reach. 12 other armies stood at home afterwards because they had arrived, lost their battle and fled.
- **Followers and home:** nobody was left behind at the start of a far march. Whether home lies open longer cannot be told from these games, where Caelum had no rival. 416 of 420 far attacks met their enemy, and 396 of those were won.
- **After the repair**, in 30 new games of Caelum, all 576 marches beyond next door started, and 481 of 484 far attacks were won.

**Nobody loses by it.** 30 starts of Caelum and 30 of Jotunheim, each alone, 12 months, played with `step` and with `full` on the repaired code. The rule was fixed before the first game (commit `f53d653`), and all six points of it hold. Difference by start, margins 95%:

| | Caelum | Jotunheim |
|---|---|---|
| Lands, mean of months 5 to 10 | 5.3 → 5.9 (**+0.6 ± 0.5**) | 7.8 → 7.8 (0.0 ± 0.5) |
| Lands after 12 months | +0.9 ± 1.1 | +0.7 ± 1.6 |
| Mages, mean of months 5 to 10 | 8.5 → 8.5 (0.0 ± 0.2) | 4.7 → 4.7 (0.0 ± 0.1) |
| Research levels by month 10 | 0.0 ± 0.2 | -0.1 ± 0.1 |
| Attacks a game | 12.9 → 13.7 | 20.3 → 21.1 |
| Attacks won | 96% → 98% | 98% → 98% |
| Armies lost a game | 0.03 → 0 | 0.07 → 0.10 |

- **Caelum's gain is only just beyond its margin.** The same 30 starts were played once before the repair and gave +0.4 ± 0.5. Those games were set aside because the code changed, not because of what they showed.
- **Caelum stays behind Jotunheim**, by about 2 lands instead of 2.5. Marching was the smaller part of the gap, as reckoned above.
- **Not tested:** other nations, and games with rivals, where an army far from home may be missed.

## Battle orders

960 staged fights with the same soldiers. The result runs from -1 (we are wiped out) to +1 (they are), over eight sorts of enemy, give or take 0.07.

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

- Attacking at once and aiming bows at archers made no clear difference. The screen that guides suggest did harm.
- At equal gold, a militia wall paid for with fewer infantry mostly did not pay: against 14 Heavy Cavalry, 32 infantry won 12 of 12, 24 behind 11 militia won 3 of 12. Against 9 Knights: 1 of 12 and 3 of 12. Adding militia to an unchanged army was not tested.
- Flyers sent at the commanders win more in several squads: see [below](#flyers-in-several-squads).
- **Javelin men who throw from beside a line that attacks at once are not worth an option.** They won more in staged fights against barbarians and tribes, but at the size the bot really sends such fights are won anyway, and no whole game was played. The code is not in the bot; it is kept in commit 4d48c73 (pull request 15). Armies that the bot had sent, with javelin men and fewer than 6 archers, were staged again at 65% of their size, so that fights were close: 208 armies, each against another garrison, 4,200 fights.

  | Orders | Won | Gold of the dead |
  |---|---|---|
  | as today: hold and attack | 80% | 124 |
  | the line attacks at once, nobody throws | 85% (+5 points, give or take 3) | 120 (-4, give or take 6) |
  | and javelin men throw from beside it | 86% (+6, give or take 3) | 110 (-15, give or take 7) |

  So attacking wins the fights, and throwing saves men. The 20 armies whose leader had no room for one squad more without strain gained nothing, so the code left them alone. In an earlier round, 20 armies with archers gained nothing. **Doubt:** 169 of the 208 garrisons had a mage or priest, and those are easier to beat staged than in real games. Among the 39 armies that met none, today's orders won 56% and the new ones 5 points more, give or take 8: the same size, but not proven. At their full size, armies win 94% whatever the orders.
- **Against garrisons in general, holding or attacking at once, near (x 5) or forward (x 14), makes no clear difference.** 259 armies with fewer than 6 archers at 65% of their size, against new garrisons without mages or priests, 5,200 fights. The rule, written before, asked for 3 points, more than the margin, and no kind of enemy worse. None met it, so no whole games were played.

  | Orders | Won | Gold of the dead, against today |
  |---|---|---|
  | as today: hold and attack, x 5 | 73% | |
  | attack, x 5 | -1.0 points, give or take 2.6 | +6, give or take 7 |
  | hold and attack, x 14 | +0.8, give or take 2.6 | -1, give or take 7 |
  | attack, x 14 | +0.9, give or take 2.9 | -2, give or take 8 |

  At full size, 60 armies without javelin men won 89 to 90% whichever way, with margins up to 4 points. By kind of enemy at 65%, in points against today's orders:

  | Garrison | Armies | Today | Attack, x 5 | Hold, x 14 | Attack, x 14 |
  |---|---|---|---|---|---|
  | Archers | 38 | 80% | -3 ± 6 | -3 ± 6 | -5 ± 6 |
  | Barbarians | 33 | 60% | -1 ± 8 | -2 ± 9 | +5 ± 10 |
  | Big animals | 8 | 45% | -5 ± 7 | +8 ± 23 | -13 ± 25 |
  | Cavalry | 38 | 73% | -1 ± 7 | 0 ± 6 | +1 ± 6 |
  | Heavy infantry | 38 | 83% | -2 ± 7 | +1 ± 7 | 0 ± 6 |
  | Militia and light infantry | 37 | 70% | **-8 ± 6** | +2 ± 6 | -2 ± 6 |
  | Tribes, 31 of 32 Horse Tribe Cavalry | 32 | 79% | +8 ± 9 | +4 ± 7 | **+11 ± 10** |
  | Others | 35 | 71% | +1 ± 7 | +3 ± 8 | +2 ± 8 |
  | *Our armies with javelin men* | 60 | 72% | +1 ± 6 | +4 ± 5 | +1 ± 6 |

  With so many rows, one or two pass their margin by chance. Against the tribes attacking also saved gold: 37 ± 32 at x 5 and 46 ± 32 at x 14. Against all but barbarians and tribes it cost 14 ± 6 and 10 ± 6 gold more.

  Seen in the logs: holding puts off the first blow by about 0.7 of a round. The arrows and dead before it are nearly the same, and so is who strikes more just after it. So holding costs next to nothing. Guessed: it changes when the fight begins and little else; mounted archers are the exception because every round before contact is one in which only they do harm.
- In 24 recorded games, 35% of the attacks on barbarians and tribes had five or more javelin men. Of these, 91% were won already.
- Searching for a better way to stand does not help yet. In 77 match-ups in the real game the usual way won 52% and the found one 50% (-2 points, give or take 10), where the model had promised +17.

### Flyers in several squads

The bot sends flyers at the commanders in up to 3 squads for each captain, 5 men each at least, and only as many as he leads without strain. Where the commanders stand in front of their men, which is only known of Barbarians, they go in one (`unit_roles.LED_FROM_THE_FRONT`).

Staged in pairs, the same army against the same garrison, in one squad and in several. Armies that the bot had sent in recorded games (Caelum, and Pangaea with Harpies), garrisons from such games, up to twice as many so that one squad won 30 to 80%. Independents stood [where the game puts them](#why-staged-fights-were-easier-than-the-same-fights-in-games). Margins 95%.

| Fights | Pairs | Won in one squad | In several | Difference, points | Gold of our dead |
|---|---|---|---|---|---|
| First round, without Barbarians | 1,036 | 61% | 69% | +8.6 ± 3.5 | -28 ± 15 |
| **Fresh ones, without Barbarians, to confirm** | 500 | 61% | 74% | **+12.4 ± 4.6** | **-34 ± 21** |
| First round, Barbarians | 164 | 9% | 7% | -1.2 ± 5.3 | +23 ± 19 |
| Fresh ones, Barbarians, at even odds | 600 | 53% | 54% | +0.8 ± 4.8 | +19 ± 14 |

- **Why:** a squad lands on one commander, then its order is gone and it fights [whoever is closest](../dominions/battle-rules.md#fliers). In one squad, the first commander was dead by round 3 in 83 of 100 fights, each other one by round 5 in 48. Others escape more often the further to the side they stand, the more men they have, and the fewer flyers come.
- With all commanders dead by round 5 the fight was won in 97 of 100, otherwise in 32. Several squads make that happen in 57 of 100 instead of 44 (first round, without Barbarians).
- **Barbarians:** some commander was dead by round 3 in only 53 of 100 fights, in one squad or in several. So more squads bring nothing, and cost men. The rule set before asked for no kind of enemy to be worse. The exception was therefore made after the first round, and the 500 fresh pairs were fought to confirm it.
- By nation, in the fresh pairs: Caelum +14.8 ± 5.2, Pangaea +6.4 ± 9.0, which is not clear.
- The old stage, which had the commanders in the wrong places, had said more: 40 Spire Horn Warriors 0.66 in one squad, 0.83 in two, 0.86 in three. Those numbers no longer count. A fourth squad for one captain added nothing there, and was not tried again.
- **The forecast does not count it yet.** It says the same chance for one squad and for several.
- No whole games were played one way against the other. In three games of 12 months the 66 armies with 10 or more flyers fought in the squads and with the orders that the bot had written, and the four that met Barbarians did so in one squad.

## Matchups and forecasts

- A shield is armour in the way, not a miss. Barbarians hit hard and wear little: shoot them, with a line in front. Archers die to riders.
- The weights in `claudeminions/battles/matchups.py` were fitted to 622 staged fights and 652 from recorded games. On 1,514 later fights, the higher number picked the winner at 0.83, against 0.75 for one number per unit (0.5 is guessing).
- Known miss: at even strength, heavy infantry alone lost to barbarians far more clearly than expected.
- Playing the fight round by round: right about the winner in 70.8% of 3,773 held-out staged fights, against 67.4% for odds alone. On 8,829 recorded attacks, 84.1% against 83.7% (84% of them were won).
- Soldier by soldier is right about the winner in 81% of 878 random fights and 77% of 1,790 of first parties against garrisons.
- **The battle soldier by soldier does not replace the formula, and is no longer repaired rule by rule.** It can play much of a fight as the game's log tells it: who goes for whom, when they set off, who breaks. It cannot say better than `taught` which of our own attacks will fail. On 807 of them (all the lost ones and 600 won ones, true garrisons, 200 simulated battles each) it put a won attack above a lost one in 0.857 of the pairs for Caelum and 0.848 for Jotunheim, `taught` in 0.897 and 0.919. With 20 battles each it was about 0.07 and 0.04 lower still. The last two rules read from the log each brought some fights nearer and others further off: missiles came right for men and hit giants 3.8 times too hard, so that rule was left out. [Fliers who forget the commanders once they have landed](../dominions/battle-rules.md#fliers), counted in the figures above, brought Caelum's lost attacks on tribes, fought again, from 0.87 to 0.75 won (game 0.71), but those on other garrisons from 0.68 to 0.56 (game 0.71). Spells are not the reason: in 192 staged fights we won 54% against shamans with magic and 55% without, and the simulator had said 82%. To open this again, something new is needed: recordings with places, fatigue and every blow, so that many rules can be checked at once, or a question that the formula cannot answer.

Skill on 13,466 real attacks as scouted, each judged without its own start or nation:

| | New start | New nation | One-sided calls | of these wrong |
|---|---|---|---|---|
| Before | 0.17 | 0.17 | 30% | 4.7% |
| `raw` | 0.19 | 0.19 | 41% | 5.7% |
| `taught` | 0.28 | 0.22 | 50% | 4.0% (new nation 4.9%) |

Attacks on nations were too few to judge here: 64 fights with both armies noted. [Later games](#is-the-stated-chance-honest) have more.

### The forecast is no better buyer than the liking

`greedy`, the buyer of that time, picked soldiers one by one by how much each was liked. Tried in its place: the forecast (`taught`) chooses the whole lot, together with those who
stay at home, against the garrisons that scouts have seen in reach, with the same gold, resources and points. Both lots were bought on the same
recorded turns of months 2 to 4, three starts for each nation, and fought against 24 garrisons in the climate each nation likes. The rule was fixed before: more fights won over
all nations by more than the margin, no nation worse by more than its own, and no more gold dead a fight. Six whole games with limits on lands, mages, research and
thinking time were to follow. They were not played, since the staged part had failed.

| | Turns | `greedy` won | Forecast won | Difference (95%) | Foretold (`greedy`, forecast) | Gold that dies a fight (the same) |
|---|---|---|---|---|---|---|
| Jotunheim | 9 | 62% | 58% | -3.7 ± 6.8 | 47%, 57% | 126, 131 |
| Arcoscephale | 9 | 56% | 59% | +2.3 ± 6.5 | 52%, 56% | 193, 218 |
| Caelum (the same lot on 6 turns) | 9 | 71% | 71% | 0.0 ± 2.6 | 45%, 47% | 156, 156 |
| Shinuyama | 8 | 47% | 66% | +18.8 ± 7.6 | 39%, 58% | 214, 165 |
| T'ien Ch'i | 9 | 36% | 28% | -7.9 ± 5.6 | 27%, 29% | 149, 131 |
| All | 44 | 55% | 56% | +1.5 ± 2.7 | 42%, 49% | 167, 160 |

- **It failed the rule, so `greedy` stays.** The forecast promised 7 points more and 1.5 came. Whoever picks the best of many lots by a forecast also picks what it is wrong about.
- **It ranks lots well, and that is not enough.** Over 32 lots of Jotunheim, each fought alone, what it said goes with the staged results by 0.89. But those lots won from 0 to 83%. On the 38 turns
  here where the two buyers differed, the gain it promised goes with the gain that came by only 0.51.
- **T'ien Ch'i:** it bought plain Imperial Footmen, `greedy` Imperial and Red Guards. The guards won more than foretold.
- **Shinuyama is a lead:** the forecast's lots won more on 7 of 8 turns. Two of its soldiers are called Dai Bakemono, at the same price:
  type 1397 has a Long Bow, type 1396 has none, but 1 more health, strength, defence and morale. `greedy` bought 5 to 8 of 1397 on all nine turns and hardly any 1396. The forecast never bought 1397.
  Whether the bow explains the gain has not been tested: `greedy` may like bows too much.
  Kappa alone do not explain it: `greedy` bought 7 to 16 a turn, the forecast none on five turns and nearly as many on the other three.
  One of its nine turns could not be staged.
- An earlier buyer by forecast (`best_party.py`, removed after `1aa7a69`) did no better than `greedy` either. The code tried here is on the branch `feat/forecast-chooses-lot`.

### How much of a fight is luck

9,779 recorded attacks and 3,773 staged fights. The best forecast has skill 0.24 with scouted armies and 0.37 with true ones. Knowing everything but luck would give about 0.48 (0.4 to 0.55). So about 70% of what is left is luck. A very steep win curve is impossible: luck allows at most about 3.5 to 4.

Where the model misreads (won / foretold, true armies, gap over two standard errors; about 280 kinds were looked at, so some are chance):

- Ours overrated: Hydra 39/84%, Spider Warrior 62/79, Sobek Sacred Guard 70/85.
- Ours underrated: Gileadite 93/78, Knight of Man 89/76, Warden of Avalon 95/82.
- Garrisons underrated: Bloodhenge Druid 59/84, six leaders or more 23/52. Overrated: Woodsman 98/89, Bear Tribe 92/85.

### One full square against another, by the rules of a blow: tried and dropped

The idea: work out exactly how a full square of one type fares in melee against one of another, and build the forecast from that. **It failed its fresh test and was
no better than today's forecast on the same fights.** The code is not in the project; it is kept in commit 346ed10, in the history of pull request 75.

The marks were written down before the fights, and nothing was changed after the fresh ones:

| | 20 pairs, 212 squares, rules corrected on them | 12 fresh pairs, 51 squares |
|---|---|---|
| Wins of the first, seen and said | 97, 88.4 | 31, 32.1 |
| All pairs together, chi square | 44.4, at most 31: **failed** | 31.1, at most 21: **failed** |
| Length of the fight | 1.04 times | 1.15 times, at most 1.10: **failed** |
| Log-likelihood: duel | -117.4 | -37.2 |
| Today's forecast (three versions) | -122.0 to -124.6 | -37.9 to -38.6 |
| A coin | -146.9 | -35.4 |

So it is right on average and too often wrong for a single pair, as today's forecast is. On the fresh pairs neither beats a coin.

- **Riders do better than both say.** In 35 squares of men on foot against riders, tramplers left out, the riders won 31; the duel says 22.6, today's forecast 19 to 21. Blows at a
  rider miss more often than his defence says ([measured](../dominions/battle-rules.md#where-a-blow-lands)). That explains most of the duel's error, but only about 2 of
  the 11 wins today's forecast is short; the rest was not found. It is not put into the forecast: no known rule of the game stands behind it, and in the
  attacks that the bot really chose [riders show no clear error](#is-the-stated-chance-honest).
- Mammoths kill faster than the duel says: they won 20 of 21 squares, said 14.8. The cause was not found.
- **Withdrawn: that giants kill men with shields twice as often as the rules say.** 30 fights with one thing changed at a time showed two causes: rage was missing (Gigantes),
  and the other pair had been picked as the worst and was mostly chance (Hirdman against Temple Guard, 24 kills in 93 new strikes, said 0.24 a strike).

### A forecast learned from staged fights

`battles/learned_fight.py` is taught with some 49,000 match-ups that the game fought, about 9,000 of them of [lone gods](#any-god-not-a-list-of-gods) and about 4,400 of [gods behind men](#a-god-behind-his-men) or of the same men without him, and was judged on 12,288 more that nothing had learned from. The table is of an earlier teaching with 42,000; today's log loss on the 12,288 is 0.366:

| | log loss | typical miss, in points | says 90% or more, wins | says 50 to 59%, wins |
|---|---|---|---|---|
| `taught` | 0.518 | 24.3 | 90% | 51% |
| `learned` | 0.370 | 16.0 | 96% | 53% |

Where `taught` said less than 10%, 14% were won, where `learned` did, 3%.

- **What it has never seen it gets wrong, although all tests on the stage look good.** Taught with random armies, it said 76% for 1,014 attacks of Caelum in recorded games, and 90% were won. 88% of those armies were nearly all flyers, often with mammoths, and of 7,378 staged ones only 541 were, 21 of them with tramplers. The stage itself is right: 1,013 of these attacks, fought again there, won 87%, and 90% in the game.
- **Armies of a kind have to be staged on purpose.** Armies that share an ability closed about a third of the gap (80%), armies drawn from one nation's soldiers no more of it. What closed most of the rest were armies that the bot had built, in other numbers, against random garrisons (`fight_collection.built`): random mixtures are seldom that well balanced. In games kept apart from this it said 85% for Caelum, and refought on the stage 90% were won (log loss 0.206, `taught` 0.274).
- It is still a little too careful there: of what it calls 85 to 95%, 62 of 62 were won.
- **Five dials no longer do anything against independents:** `unseen_care`, `crowding`, `glance`, `mage_fear` and `play`. What they stood for is in the staged fights.
- **Dominion and mages of the garrison** came with the last 8,000 match-ups: every type of garrison mage, half of them without our dominion. On the unseen fifth of these the forecast said 64% with our dominion and 61% without, and 63% and 60% were won; the earlier teaching said 76% and 78% (log loss 0.29 and 0.28 instead of 0.55 and 0.62).
- **Not solved: Bolivar.** Independent heroes with rich magic of their own, such as Bolivar Wise with Grisman at Bolivar's Tower of Reflections, are taken for common mages: 81 to 83% said, 11% won in 28 attacks. The other garrisons in 4,018 attacks: 90 to 91% said and won.
- Our leaders' magic counts as the garrison's does. Mages of ours other than gods have not fought on the stage. Armies of nations are left to `taught`.
- **Lands that nobody has scouted were taken for a handful of men.** The first 65 games counted 27 men there where 63 stand on average, and Caelum lost 0.5 ± 1.1 lands and 0.8 ± 0.3 mages. Now the average runs over all garrisons that may stand anywhere, and the table of them has 24 instead of 12, all new.

**It is usual now**, though it wins no land that can be shown. Whole games against `taught`, the same starts, month 13, ± is 95%:

| | Starts | Lands | Mages | Attacks lost a game |
|---|---|---|---|---|
| Caelum | 48 | 19.9 → 20.2 (+0.4 ± 1.3) | 0.0 ± 0.3 | 2.1 → 0.9 |
| 17 other nations | 51 | 18.2 → 18.3 (+0.1 ± 1.1) | -0.3 ± 0.4 | 2.1 → 1.6 |

Caelum ended below 15 lands in 2 starts instead of 5, and lost 170 soldiers a game instead of 205.

**Said against won**, attacks promised 70% or more in months 11 and 12: Caelum 95% and 97%, the others 93% and 94%. Before it heard of dominion and of garrison mages, it said 93% for the others and 86% were won. From 50 to 95% it is now a little too careful: the others won 74% of what it calls 50 to 70% (said 62).

### Any god, not a list of gods

The forecast is told what a unit is like where it stands, not its name (`dominions/as_he_stands.py`): its type, what it wears, its health, the spells it casts on itself and its blessings. All 93 blessings are in the game's table as abilities with amounts and as marks for states, and spells share these marks.
What a mark does stands in the game's help: Stoneskin gives 10 points of natural protection up to 15, Ironskin 13 up to 20, Barkskin 7 up to 10.

11,603 fights were staged with 194 forms of gods, their paths, blessings, arms and spells all drawn by lot, each alone against a garrison as they come. Judged on **forms that the net had never seen**, by the Brier score (always saying the average: 0.237). This table is of the first 2,351 fights:

| | Brier | said | won |
|---|---|---|---|
| no god in the teaching | 0.144 | 37% | 39% |
| gods in the teaching | 0.128 | 37% | 39% |
| and a weaker shape goes on in the stronger, fear and awe count by their strength | 0.113 | 39% | 39% |

- **A frail wise man may be a dragon.** When the shape with less health dies, he goes on in the other: Great Sages with 10 points of health won 85 of 100 fights, and the forecast said 6.
- **A crowd lowers a lone giant's defence, and bare arms are found under a good cuirass.** Both are in the traits now. Ordinary fights are judged as well as before: log loss 0.365 with the old traits and with the new, on the same folds.
- **Said against won, lone gods of forms never taught** (fights): 0 to 9 said, 3% won (998); 10s, 13 (228); 20s, 33 (137); 30s, 45 (125); 40s, 49 (82); 50s, 60 (105); 60s, 64 (121); 70s, 83 (127); 80s, 81 (149); 90 and up, 96 (254).
- **Our own blessings stand in the turn file**, before the god's name in the list of gods, not in his record in the order file. Seen in three games over four months.
- **He tires, and some bring beasts.** The errors of the forecast went by god, twice as large as chance allows, and two things in the game's tables explained much of them. Whoever tires by 6 points a round, armour, shield and all, won 42% where 50 were said. Those beside whom beasts appear when the battle starts, such as the Great Stag and the Moose, won 58% where 48 were said. Both are in the traits now, for every type: log loss of unseen lone gods 0.342 → 0.332.
- **Many nets that agree can all be wrong.** The ten nets were as sure of the misjudged gods as of the others, so how far they differ is no warning. What helped was to sort the errors by god and to try every property of a type against them.
- **The fights that the bot chooses are those it overrates.** 71 lone fights of titans from whole games, each fought again some 20 times: the old nets said 83% and 74% were won, without a skin spell 74 and 50. On random fights the same nets were right. With four times as many lone gods in the teaching, tiring and beasts: 75% said, 74% won, without a skin spell 56 and 50.
- **Still wrong:** the Serpent of Heavenly Fires (14% said, 36% won), the Great White Stag, Dog of the Underworld and Teteo Inan win more than it says, Asynja and the Son of the Fallen less. A Titan of Winds lost 18 of 20 fights against two Lizard Shamans and a warrior where it says 94%: the spells of garrison mages by name are unknown to it. Mirror Image and blessings of weapons change nothing in the forecast.

### A god behind his men

6,995 staged fights: any of 173 forms of gods behind any nation's men, garrisons as they come, research as in a first year. The same fights three ways, in 100:

| | Won | He fell | Fights |
|---|---|---|---|
| Men alone / with him behind them | 50 / 70 | - / 11 | 625 |
| He stays behind them / holds three rounds, then attacks | 68.5 / 67.7 | 14.5 / 23.1 | 607 |

- **So he stays behind them.** He wins as often there, and falls less.
- **The forecast had sold him short where chances were poor**: of what it called less than 10%, 18% were won. Taught with these fights, on forms it had never seen: 73% said, 71% won; under 10% said, 8% won; 90% and up, 95%.
- **Enough captains, or the stage lies.** Earlier fights of gods with men had up to 158 men under one captain who can lead 50, and those armies ran early. Their numbers were thrown away. Test a new stage on men alone against the forecast first.
- **He falls where the battle is lost** (`fighting_god.dies`): behind men who win under 1%, behind men who lose 59 to 76%, the more the fewer they are. So the danger is the chance to lose, times the chance that he falls then. A formula taught on single garrisons but fed a chance averaged over many calls nine in ten "nearly safe".
- **Arms that make him berserk at once are his death.** The same 279 fights three ways: bare he fell in 6.5%, in a Blacksteel Plate in 1.4%, in a Berserker Pelt in 30%, also where his men won. He runs at the enemy whatever his orders. In played years 6 of 7 gods in a pelt fell beside their men. `Item.frenzied` knows such pieces, and `arming.py` leaves them.
- **In 269 played fights beside men, without a pelt:** 12 falls said, 19 came. It still says a little too little.

### An awake god belongs in the attack plan first

A god is a mage too, and orders for magic came before the attack plan, so he spent every second month searching the land he had just taken. With the plan first and magic only when it has nothing for him, the Fire Dragon took 24.7 lands by month 13 instead of 22.6 (18 starts, +2.1 ± 2.0), and he fought 9 to 10 times instead of 6. Against staying at home: Dragon +5.9 ± 2.4, Golden Lion +14.7 ± 3.3, mages the same within the error. All of it in [awake-gods.md](awake-gods.md#a-whole-year-with-the-god-in-the-attack-plan).

## Two doubts

Who stands there, and who wins if we know that, are separate questions.

What reports tell, from 10,883 monthly looks in nine starts, against the garrisons lands began with:

| Looks | Off by | Within a quarter | 90% range holds | Width of range, against the number |
|---|---|---|---|---|
| 1 | 19% | 72% | 89% | 0.86 |
| 2 | 14% | 85% | 87% | 0.60 |
| 3 | 11% | 92% | 89% | 0.49 |
| 4 to 6 | 9% | 95% | 89% | 0.38 |
| 7 or more | 6% | 99% | 92% | 0.26 |

- The two types named never change unless the garrison does. So looking again teaches nothing about make-up, the larger doubt. "Militia, Archer" garrisons mostly hold some ten Heavy Infantry that nobody mentions.
- On 16,974 attacks, `parted` is a little better than `taught`: skill 0.245 against 0.236, log-likelihood +0.0039 ± 0.0013. Knowing the garrison exactly would give 0.32. It takes 0.47 s a month against 0.08, and no game has been played with it.

### Is the stated chance honest?

On average yes, for the attacks it chooses. For [those it refuses](#attacks-that-the-bot-refused) staged fights agree on average, but not reliably: the stage failed the check set beforehand, and seems some points too hard.

**Attacks on independents that the bot chose:** 20,515 in games on 80 starts, several versions of the bot. It said 89.2% and won 91.0%. No nation is off by more than 4 points, and riders show no clear error. For 11,529 of them the chance was not recorded and was worked out again from the recorded odds; both parts fit alike.

It was badly wrong for some of its attacks, on independents and on other nations; ± is two standard errors by start:

| Attacks | Fights | Said | Won | Gap in points |
|---|---|---|---|---|
| on land not scouted, all by Pythium in month 1 | 54 | 88% | 44% | -44 ± 18 |
| on garrisons with six or more leaders | 146 | 85% | 43% | -42 ± 9 |
| on other nations, when it said 80% or more | 241 | 95% | 73% | -21 ± 6 |
| led by archers, when it said 30 to 60% | 70 | 51% | 36% | -15 ± 13 |

**On staged armies of one sort both forecasts are poor.** **Void as proof about the odds:** these fights were too hard for us, [as found later](#why-staged-fights-were-harder-than-the-same-fights-in-games). `KNOWN` is the forecast for garrisons known to a man. 1,917 fights, spread evenly over what it said, with the true garrison given:

| Forecast | Skill | Main troop types off, of 92 with 8 or more fights |
|---|---|---|
| `KNOWN` | 0.23 | 27 |
| `taught`, which the bot goes by | 0.13 | 35 |

Off means by more than 15 points and by more than two standard errors. With `KNOWN`, riders won 22 ± 5 points more than said and archers 13 ± 8 less. This need not carry over to the bot's own attacks: those go by scouts' reports, and the armies are mostly mixed and larger (a median of 43 men against 22). The comparison is also unfair to `taught`, because the fights were picked by what `KNOWN` said.

An earlier count of attacks that the bot chose, 27 December, was as close on average:

| Maps | Attacks | `taught` said | Won | Skill | Average gap |
|---|---|---|---|---|---|
| bench_a, bench_b | 5,418 | 90.2% | 90.1% | 0.185 | 0.7% |
| bench_c | 2,477 | 90.2% | 90.9% | 0.208 | 1.2% |
| MapNuke, 24 games | 2,128 | 90.1% | 91.1% | 0.142 | 1.5% |

Small parties, chosen by the bot in the same way: under 10 men, said 68% and won 67% (238 attacks); 10 to 15, 81% and 82% (498). In months 1 to 4, parties under 10 men won 51% where 62% was said, but that is 55 attacks (± 11 points).

### For whom the stated chance is wrong

5,181 attacks on independents by Caelum and Jotunheim, 120 starts, all later than those the forecast learned from, by [the table of said against won](measures.md#for-whom-the-chance-is-wrong), 28 December. The worst of each kind with 60 attacks or more:

**What was asked:** the forecast of today, in which a captain can fall, about the garrison as the bot reckoned it that month, with the doubt that it then still added to scouts' numbers (typically 7% more men, [since taken out](#the-doubt-was-counted-twice)). Before a captain could fall it said 92.6% of the Thrymshirdings below, not 93.6%. The attacks came from saved turns, given to the module directly. The command reads only recorded games and rebuilds garrisons without that doubt, so it does not give these numbers.

| Attacks | Fights | Said | Won | Gap in points |
|---|---|---|---|---|
| Jotunheim's armies of mainly Thrymshirdings | 1,827 | 93.6% | 98.0% | +4.4 ± 1.1 |
| armies under 12 men, nearly all Jotunheim's | 382 | 80.7% | 91.4% | +10.6 ± 3.8 |
| armies of 200 to 400 health | 460 | 80.0% | 88.0% | +8.1 ± 3.4 |
| garrisons of mainly Light Cavalry (#25) | 172 | 90.6% | 99.4% | +8.8 ± 4.1 |
| Jotunheim, when it said 80 to 90% | 380 | 86.3% | 95.0% | +8.7 ± 3.5 |
| Caelum against Deer Tribe Warriors, **the worst of those that said too much** | 69 | 88.6% | 78.3% | -10.3 ± 6.8 |

- **These are leads.** They are the largest of about 100 lines looked at. The sizes in heads and in health say the same thing twice.
- **Jotunheim's main soldier is nearly unknown to the forecast.** Thrymshirdings were the main type in 1,827 of its 3,141 attacks, but the learned table has 6 fights of theirs, and calls them slightly worse than the rules say. Its other giants have 682 to 1,554 fights each and are called better. That is part of Jotunheim's gap and not all: 399 armies without any were still 3.5 ± 2.7 points too low (before a captain could fall in the forecast).
- **Not the cause: counting an army by its heads.** The same odds count for less if fewer than 30 soldiers bring them, and eight giants are not eight men, so size by health looked better on these attacks. On 49,104 older attacks by the 16 other nations it did not hold (these numbers and the next are from before a captain could fall). The gap did not grow with the size of the soldiers, and Ashdod, with giants as big, was said 91.2% and won 92.2%. With the curve fitted anew and each nation held out, the log loss was worse by 0.0024 ± 0.0016 with health and by 0.0019 ± 0.0008 with size points.
- In those older games Jotunheim itself was said 89.0% and won 89.4%, armies under 12 men 69% and 69%. The forecast had learned from most of them, so part of that fit is built in. Why its small armies do so much better in the newer games is not known.

### The doubt was counted twice

The bot used to tell the forecast of more men than it expected, by a share of its doubt about their number (`glance`). That was older than the forecast. The forecast's odds and curve are fitted to recorded attacks **as they were scouted** (only the numbers of the soldier types come half from the true garrisons), so what scouts miss was in its chance already. Now it hears the number expected. Checked on the 5,181 attacks above, 28 December:

| | Attacks | Said before | Says now | Won | Gap now, in points | Log loss better by |
|---|---|---|---|---|---|---|
| Caelum | 2,040 | 91.9% | 92.9% | 94.0% | +1.1 ± 1.1 | 0.0039 ± 0.0024 |
| Jotunheim | 3,141 | 93.5% | 94.2% | 97.4% | +3.1 ± 0.8 | 0.0060 ± 0.0011 |

- From 80% up, neither says more than it wins: Caelum 85.8% and won 88.2% (said 80 to 90%), 97.0% and 97.6% (90% and more).
- **In 720 recorded turns planned both ways, 175 came out differently, 120 with other targets.** The bot starts 1,103 attacks instead of 1,065 (+4%), at the same mean chance. Most changes swap one land for another worth about as much. Whether that brings land, no whole games have tried.
- The setting still counts where scouts saw somebody but named no soldiers, so that strength is added up instead: 2 of the 720 turns.

### Attacks that the bot refused

**On the stage they were won about as often as the bot said: 52% against 51% (+1 ± 3 points). But the stage failed the check set beforehand, so this is no proof that the chance is right.** The attacks made should have been won 82% of the time, as in the records, and came out 4.1 ± 2.8 points lower. If refused attacks suffer as much, the bot says some points too little for them.

500 refused attacks and 500 made ones from 24 recorded games were staged as the bot draws them up, each with our dominion in the land and without. Records do not say which lands had it, but 24 saved turns do: 129 of 157 lands attacked, and 427 of 725 refused. So each attack counts by how often such lands had it (made or refused, distance from home, season). The rule was set before the fights: `bot_lab/real_armies.py`. ± is two standard errors.

| The bot said | Made: fights | Won minus said | Refused: fights | Won minus said | Refused, months 1-4: fights | Won minus said |
|---|---|---|---|---|---|---|
| 0 to 10% | 1 | | 43 | +2 ± 5 | 15 | +12 ± 19 |
| 10 to 20% | 0 | | 51 | +10 ± 11 | 21 | +30 ± 19 |
| 20 to 30% | 3 | | 51 | +9 ± 10 | 22 | +3 ± 16 |
| 30 to 40% | 11 | +1 ± 29 | 48 | +11 ± 15 | 22 | +20 ± 19 |
| 40 to 50% | 10 | +4 ± 31 | 51 | -1 ± 11 | 21 | -5 ± 20 |
| 50 to 60% | 31 | -12 ± 16 | 51 | +6 ± 10 | 23 | +10 ± 16 |
| 60 to 70% | 63 | +1 ± 11 | 51 | -18 ± 10 | 14 | -26 ± 25 |
| 70 to 80% | 126 | -6 ± 7 | 51 | -2 ± 11 | 27 | +1 ± 15 |
| 80 to 90% | 128 | +4 ± 5 | 51 | -4 ± 8 | 29 | -6 ± 12 |
| 90 to 100% | 126 | 0 ± 3 | 51 | -3 ± 6 | 22 | -6 ± 12 |
| All | 499 | -1 ± 3 | 499 | +1 ± 3 | 216 | +4 ± 6 |

- No tenth is off by the rule (10 points beyond its margin). The rows for months 1-4 have too few fights to be judged. The attacks made in those months: 73, +1 ± 8.
- **Dominion matters, and the bot of those games did not ask for it.** (The forecast does now, but gives it too little: see "Every squad's own morale in the forecast".) The same refused attacks were won 54% with it and 44% without (+10 ± 5), the made ones 80% and 77% (+2 ± 3). Lands next door to home had it in 341 of 389 cases, lands three or more away in 9 of 73 that were refused.

**The 80% bar of months 1 to 3** stopped 136 attacks in the records, most of them called 50 to 80%. Each was fought three times each way.

| | Attacks | Won, with our dominion | Won, without | Weighed |
|---|---|---|---|---|
| Said 70% or more | 76 | 83 ± 7% | 72 ± 6% | |
| Said less | 60 | 68 ± 11% | 51 ± 11% | |
| All, said 70% | 136 | 76 ± 6% | 63 ± 6% | 71 ± 5% |

- By the rule the bar costs none: they are not secret 80% fights. If the stage is 2 to 4 points too hard, the upper end comes to about 80%, so this is likely and not proven.
- It says nothing about whether 80% is the right bar. Attacks won 7 times in 10 may still be worth it for the land, and only whole games can tell.
- Lead, not tried in games: those called 70% or more pass the bar where the land has our dominion.

By nation, a hint only: refused attacks of Caelum were won 26 ± 21 points more often than said (16 fights), those of Jotunheim 4 ± 21 (27). Under the bar Caelum has 5 attacks and Jotunheim 9, too few to say anything.

### Why staged fights were harder than the same fights in games

**The stage had fresh soldiers in lands without our dominion.** The 500 attacks made were staged again and again with the same soldiers, leaders and garrisons.

| The stage | Won | Minus the record (82%) |
|---|---|---|
| as it was | 74% | -8.4 ± 5.3 |
| with squads, places and orders as the bot gives them | 73% | -8.8 ± 4.2 |
| and with a squad for each leader of the garrison, as in games | 73% | -9.4 ± 4.6 |
| and after four months, without our dominion | 77% | -4.8 |
| and with our dominion in every land, which is too much | 81% | -0.9 ± 2.8 |
| and with it as often as lands really had it (74%) | 80% | -2.5 ± 2.4 |

The last two rows take both runs with dominion together. All steps are of the same 499 attacks, so they add up:

| Of the 9.4 ± 4.2 points | |
|---|---|
| four months of experience | 4.6 ± 2.9 |
| dominion, as often as lands really had it | 2.3 ± 2.8 |
| not explained | 2.5 ± 2.4 |

- **About half is experience. Perhaps a quarter is dominion, which these attacks alone do not prove. The last quarter is unexplained.** The margins are as wide as most of the parts.
- In every land dominion would be worth 3.9 ± 3.1 here. That number must not be used for real games, where 74% of such lands had it.
- The two runs with dominion differ by 3.0 ± 3.0 points, by luck. The check above was to use the second alone, which leaves 4.1 ± 2.8 unexplained. The first alone leaves 0.9 ± 2.5. An earlier version of this page took the first, with dominion everywhere, and called the gap closed.
- That dominion matters at all is clear from closer fights: +6.1 ± 3.1 over the 998 attacks made and refused, +14 ± 6 for those under the bar.
- Seen in 110 battles of real games, 90 in our dominion and 20 not: garrisons had a point less morale where it was ours. Our squads had 2.2 more than their types, against 0.2 on the old stage.
- Not a cause: items, gems and scripts (hardly any in those battles), hit points, numbers, distance.
- A known fault, now mended: the first leader of a staged garrison had up to four squads, which cost it about a point of morale.
- Real soldiers have more experience still (12 on average, against 4), real garrisons about the same.

**What it means for earlier staged fights against independents.** All were fought with fresh soldiers and without dominion. `Stage` now waits four months for both unless told otherwise.

| Earlier result | Now |
|---|---|
| 1,917 fights of armies of one sort | void as proof that the odds are off |
| the first round of the 500 refused attacks (won 43%) | void, replaced by the table above |
| rounds on javelins, holding or attacking, near or forward; the 960 on orders | the differences stand, for both sides of each comparison had the same stage. The shares won do not, and with more morale on our side a difference may be of another size |
| fliers in several squads | void, replaced by [new fights](#flyers-in-several-squads) |
| weights and forecasts fitted partly to staged fights (622, 3,773) | not checked again. Scores on recorded attacks are not touched |

The tables behind the forecast come from recorded attacks, so the usual dominion is built into their level. It is not counted twice, though the forecast now asks whose dominion a land has: over the 463 recorded attacks made, with our dominion in 82% of the lands, the edge of the fight played through is 0.02 higher than before (0.04 higher with it, 0.06 lower without).

### Why staged fights were easier than the same fights in games

**The garrisons stood in the wrong places.** The game lines up independents side by side and close together, each commander with a squad of his own a few squares before him. Whoever comes out of a map file stands anywhere, up to 19 squares off, and every commander stood in the middle at 0, 0. Armies of small flyers took such garrisons apart piece by piece. `garrison_lines.py` now puts them where the game would.

2,178 attacks of whole games were staged again with the same men, those by the forecast in use and those by [the one learned from staged fights](#a-forecast-learned-from-staged-fights-land-for-jotunheim-none-for-caelum). Each once, and the 379 that were stated under 85% or made by a small army (Caelum under 45 men, Jotunheim under 13) three times or more, except in the column with dominion. The numbers are the share won on the stage minus that in the games. ± is two standard errors.

| | Attacks | Won in games | As the stage was | Garrison as in games | + our dominion only where it was | + real months of service |
|---|---|---|---|---|---|---|
| Caelum | 813 | 89.9% | +3.4 ± 2.0 | +0.1 ± 1.8 | -2.6 ± 2.5 | -0.2 ± 1.8 |
| chosen by the forecast in use | 404 | 95.3% | +0.6 ± 2.1 | -1.5 ± 1.9 | -4.2 ± 2.7 | -1.3 ± 2.0 |
| by the new one | 409 | 84.6% | +6.2 ± 3.4 | +1.8 ± 3.1 | -1.0 ± 4.1 | +1.0 ± 3.1 |
| under 45 men | 142 | 72.5% | +9.7 ± 7.4 | +1.8 ± 6.4 | -1.4 ± 8.0 | +0.9 ± 6.2 |
| stated under 85% | 134 | 67.2% | +9.9 ± 8.1 | -3.4 ± 7.0 | -9.0 ± 9.3 | -2.2 ± 7.4 |
| Jotunheim | 1,280 | 97.5% | -0.3 ± 0.8 | -0.6 ± 0.9 | -0.9 ± 1.1 | -0.7 ± 1.0 |
| under 13 men | 166 | 91.0% | -3.9 ± 3.7 | -4.8 ± 3.7 | -6.9 ± 6.1 | -3.6 ± 4.1 |

- **The places alone close the gap.** Between the two stages Caelum wins 3.3 ± 1.7 less, 13 ± 5 less where the odds are close, and Jotunheim 0.2 ± 0.7.
- **Months of service and dominion cancel out.** The stage gives everybody four months and us dominion everywhere. Really a third of Caelum's lands lack it and recruits have a month or two, but veterans have many. A forecast learned on this stage needs to know neither.
- **What is left:** Jotunheim's armies of up to 12 men still win 4 or 5 points more in games than staged. Not explained.
- 85 attacks could not be staged alike, 54 of Caelum's and 31 of Jotunheim's, mostly because soldiers of the garrison had no leader or had too many types for one. Caelum won 96% of its own in games, Jotunheim 87%.
- The repaired stage knows only types and numbers and shares out the men itself. On the same attacks it is off by -0.2 ± 2.1 for Caelum (small armies -0.9 ± 7.0, large ones 0.0 ± 2.0) and -0.5 ± 0.9 for Jotunheim. These fights came before priests and some wizards were held to 5 men, which changes 10 of the garrisons. A first version gave every squad as many men and was too hard for Caelum by 2.2 ± 2.2; in games the squads of one type are uneven. That was changed after a look at these fights, so they are no independent check of it.
- **On other attacks it is too hard for Caelum.** 2,009 attacks of 120 other whole games, each staged twice, with the rule written before: within two standard errors of nought for each nation. Caelum won 97.1% in games and 95.3% staged, -1.8 ± 1.3: failed. Jotunheim 97.5% and 97.2%, -0.4 ± 0.9: passed. Caelum's gap is -3.5 ± 1.7 where its men have 15 or more experience on average and -0.4 ± 1.9 where they have less (the stage gives everybody four months). That cut was one of many looked at afterwards, so it is a lead and not a finding.
- **In doubt until staged again: every earlier staged fight against independents,** above all where places matter: [what captains are worth](#the-captain-decides-the-fight) and [where they go](#where-a-captain-goes-in-battle), formations and orders ([battle orders](#battle-orders)), and whatever was found about flyers. The two sides of a comparison stood on the same stage, so their difference is safer than the shares won. The forecasts learned from staged fights, and their checks, share the fault. Apart from [flyers in several squads](#flyers-in-several-squads), this covers the numbers from staged fights under [the morale of squads](#what-the-bot-gets-wrong-about-morale), [a commander who falls](#a-commander-can-fall-in-the-forecast), [who strikes](#who-strikes-in-a-round), [Caelum's first months](#caelums-first-months-what-holds-it-back), [battle orders](#battle-orders), [matchups and forecasts](#matchups-and-forecasts) and [the check of the make-up of garrisons](#what-a-report-leaves-out).
- Books say now on which stage they were fought. Unlike ones are refused.

### What the scouted garrison costs, and why more scouts would not pay

- With the true garrison, skill on bench_a and bench_b rises from 0.150 to 0.299. Both were refitted on these attacks alone and judged on starts held out, so 0.150 is lower than the 0.185 above, which is `taught` with the tables it ships with. Of the gain, types nobody named make 0.065, leaders 0.038, the number of men 0.028 and the shares of the two named types 0.019 (they add to 0.149 before rounding). Scouts never tell the first, second or fourth.
- Had every number been exact in the 24 MapNuke games (144 nations, 190 attacks lost), 29 attacks would have fallen below a chance of 0.7: 13 lost and 16 won. One more report from a scout inside does nearly the same. The whole garrison: 24 lost and 17 won.
- Of 1,188 times that a party passed over a scouted land at under 0.7, the true number would have lifted 14 to 0.7 or more, on 10 lands; the same nation took 9 of them anyway, two months later on average. This covers the 61% of options where a later fight showed the garrison.

### Tried on the forecast, and dropped

Gains in log-likelihood on starts held out, ± two standard errors:

- Half `taught`, half `parted` (which averages over the garrisons that reports allow), against `taught` alone: +0.0050 ± 0.0032 on bench_a and bench_b, but +0.0017 ± 0.0034 on bench_c and +0.0022 ± 0.0028 on MapNuke maps. Among the tenth of attacks it liked least were 73 of the 190 lost ones; with `taught`, 76.
- Rules of the manual in the quick forecast, refitted each time. Fatigue from encumbrance at three strengths: at best +0.0004 ± 0.0009. Harassment at three strengths, the morale test under half strength (taken since, [together with commanders who can fall](#a-commander-can-fall-in-the-forecast)), squads of four or fewer, leadership, mixed squads, mounts, the cap on damage to limbs, shots that hit a neighbour: each within its margin. Fatigue and harassment together: +0.0007 ± 0.0015. All at once: +0.0003 ± 0.0020, and worse with the true garrison (-0.0027 ± 0.0017).
- Not tried: pursuit of the routed.

## Garrisons: estimate against truth

Checked in two games against the host's own file, on all 1,281 inexact reports.

- The percentage in a report is a margin: 50 from next door, 30 with a scout inside, 10 with a spy. The truth was always within it, anywhere in it. There is no steady bias.
- Independents change in 3 of 100 months, mostly by fighting.
- **Illusionists hide a garrison.** Each takes 25 off the number, and the game then says the land is free from enemy units. All 18 independent lands reported empty in 90 games held 3 to 37 men; the bot attacked 16 of them and lost 14. Now an independent land that looks empty counts as unseen, and what a battle there showed is kept.
- Reports narrow the number: 12 soldiers off after one instead of 17, and 5 instead of 9 after six or more.
- A land beside ours is reported every month without a scout.
- A battle shows everyone: after 28 attacks beaten off, 25 counts were exact and three too high by one to three.
- A lone commander retreating from the rear learns the same (98 of 98 exact, 33 of 35 lived). It rarely pays, so the bot does not.
- Remembering reports cut the miss before an attack from 18.1 to 7.8 soldiers in six pairs of games. It won no land: -0.1, give or take 1.5.

### Counted garrisons, and those without leaders

Two faults against the rules, put right without a trial of land. Shown on 720 recorded turns of 60 games, 30 of Caelum and 30 of Jotunheim.

- **A counted garrison was still guessed from our defeat.** A land that beat us off was reckoned at least 1.5 times as strong as our lost army, also where the battle had shown every survivor. In 54 of 64 cases that was more than the count with its usual margin, by 2.6 times in the middle and 17 at most. Now the guess is kept only where the battle does not show who is left. Orders change in 8 turns of Caelum and 18 of Jotunheim. The count holds: 14 such lands were fought over again later. 11 had exactly the men counted, 2 one man fewer, and for one the record names nobody.
- **A garrison without leaders was treated like any other.** It gives way to whoever attacks, so going there is no longer a version (`follow`) but how the bot plays. In the real game (`check_follow_up_attack.py`, 24 lands) 14 garrisons were left without a leader: the bot sent somebody to all 14 and took all 14, 9 of them with a scout alone. No scout went alone to the 7 that kept a leader. It is rare in play: 3 of the 720 turns change.
- **Everybody was reckoned with two leaders**, also where a battle had shown how many are left. Now the forecast takes the number that it showed, which was right in 102 of 103 lands. In 5,189 recorded attacks on independents the log loss stays the same overall (Caelum 0.1725 -> 0.1717, change -0.0008 ± 0.0006; Jotunheim -0.0000 ± 0.0001). On the counted lands alone it falls by 0.021 ± 0.015 (Caelum, 76 attacks) and 0.004 ± 0.013 (Jotunheim, 27). Of the 720 recorded turns, 57 know the number and 5 give other orders.
- **Where nobody has counted them, two stays**, although it is too few. Unlike garrisons (2,880 known from reports) have 2.9 on average: two is right for 31%, one for each reported type and at least two for 56%. But the forecast gets worse with that rule: log loss +0.0077 ± 0.0024 for Caelum, +0.0069 ± 0.0031 for Jotunheim. The true number is no better than two either (+0.002 ± 0.006, +0.003 ± 0.003). Probably the curve, which was fitted with two, has the usual leaders in its level already. With a new fit it is no better: see [below](#the-forecasts-level-is-not-fitted-anew).

### The forecast's level is not fitted anew

Level and slope of the chance were fitted again on the same 5,182 attacks, one curve for both nations, each start judged by the fit on the others. Changes of the log loss, ± two standard errors, below 0 is better:

| | Caelum | Jotunheim |
|---|---|---|
| New fit alone, against main | +0.0001 ± 0.0102 | -0.0242 ± 0.0052 |
| A captain can fall, both fitted anew | +0.0004 ± 0.0024 | +0.0007 ± 0.0015 |
| Leaders by type in uncounted garrisons, both fitted anew | +0.0032 ± 0.0021 | -0.0006 ± 0.0031 |
| Both rules, fitted anew, before [the sums were repaired](#wounds-only-add-up) | +0.0014 ± 0.0034 | -0.0011 ± 0.0034 |

- **No new fit.** What Jotunheim gains makes Caelum too sure: it wins 79% of 107 attacks where 86% is said. A curve for each nation would only hide what the forecast does not know about them.
- **Two leaders stay for garrisons nobody has counted.** The rule by type makes Caelum worse even after the fit.
- **A captain who can fall gains nothing measurable here either.** Why it is in all the same: [above](#a-commander-can-fall-in-the-forecast).

### Next month's recruits, where they are really raised

A fault against the rules, put right without a trial of land. The war plan counted recruits only in the capital, bought for 0.6 of the income, whatever gold there was. But the bot raises soldiers in every fort and in conquered lands too. Now it tries its own buying on a copy of the month (`recruiting.next_month`) and counts who can be equipped in time, land by land. All lands share the one purse, so no gold is spent twice, and gold kept for a building stays kept. The setting `levy` is gone.

Shown on the 720 recorded turns of 60 games, 30 of Caelum and 30 of Jotunheim:

| | Caelum | Jotunheim |
|---|---|---|
| Soldiers foretold too many or too few, before | 3688 | 3051 |
| now | 1578 | 1568 |
| Turns foretold exactly, of 360, before | 33 | 51 |
| now | 164 | 198 |
| Turns with other orders | 7 | 16 |
| Seconds a turn, before | 0.184 | 0.186 |
| now | 0.195 | 0.212 |

- **Plans now get the recruits they wait for.** Over the recorded turns, plans that were carried out counted on 1795 recruits, and 67 of them were missing. Before it was 128 of 1431. 20 of the 104 times they wait outside the capital, before never.
- **It cannot be exact.** The bot buys after the plan has moved the leaders, and the plan needs the recruits first. With other people at home it may hire a scout more, and the last small order in line drops out.
- Recruits count only where somebody of the army stands to lead them, or where the army meets.
- Two plans may now wait in two lands.

### The buyer asks what the whole force would win

The buyer before liked each soldier by himself, as if all of them lasted equally long, so armour looked like a waste. `army_future.py` sends the whole force through four months of fights, in as many armies as win most, against the easiest garrisons in reach; the dead of a fight are missing in the next. A soldier is worth the lands that he adds to it, and `raise_soldiers.py` spends the purse on the lots that add most. Sacred soldiers no longer come first: they are bought when they add most.

- Caelum, month 13, 24 starts on MapNuke maps with mages who add resources first (below): 18.9 lands, 16 or more in 20 of 24; the worst had 14. Without those mages 14.6.
- With it came: one new fort in the first year, dead soldiers weighing a quarter (`blood` 0.5) and resources beside a fort four times as much (`ring` 6). Each alone gave 0.2 to 0.3 lands, which proves nothing.
- **The 17 other nations**, 78 starts, 3 or 6 each, against the version before: 16.9 → 18.7 lands in month 13 (+1.7 ± 1.1), mages -0.3 ± 0.3, levels of research +0.3 ± 0.2. Most gained Marignon (+5), Abysia, Mictlan, Machaka and Pangaea (+4 each). Pythium (-2.5) and Pyrène (-2.3) lost some, six starts each. Arcoscephale (11.0) and Pyrène (13.2) stay below 15.
- **Cheaper mages first for everybody is not in it.** Nine nations have a much cheaper mage. Early gold for soldiers instead of dear mages: +1.1 ± 1.3 lands, -0.9 ± 0.4 levels of research, 54 starts.
- **How careful it is hangs on how far it plans** (`ahead`). With `blood` 0.5 most of the worth of soldiers comes from the lands they could still take within the plan. With two months instead of four, Caelum lost 45 battles instead of 27 on 12 starts. So the dead now cost a plan what they would have won after its end (`Dials.mourned`): all of `blood` (2 again) for a plan that ends with the fight, and 0.72 of it for each month that it still runs. On 32 recorded turns the attacks a turn's plan makes are now as many, 67 to 70, for plans of 1, 2, 4 and 6 months; before, 83, 76, 68 and 70.
- It costs time: 2 to 4 seconds a turn instead of 0.2 to 1.

### Mages who add resources come first

An Ice Crafter of Caelum costs 65 gold instead of the 175 of a Caelian Seraph and adds 4 resources for each degree of cold to the fort he stands in, every month, and several add up (ability 489; hosted, two of them at cold 4 raised 171 resources to 203). The bot counted that as nothing. Now a mage who adds at least 8 resources comes first until month 9 (`hire_mages.py`).

- Caelum, the same 24 starts, everything else equal: +4.3 ± 1.4 lands in month 13, better in 23 of 24; mages -0.4 ± 0.3; **levels of research 5.0 instead of 6.8. That is the price.**
- **Why:** in months 1 to 7 mages took 766 gold instead of 2,057 and soldiers 3,297 instead of 1,901. There were more attacks (17.2 instead of 13.2 in months 2 to 11), not better ones: both won 88%.
- Taken apart: the cheap price alone brings +3.8 lands, the resources alone +2.0.

### Why splitting flyers helps

480 staged fights of 12 near even match-ups, read blow by blow: flyers in one squad won 66%, split in two 82%. The garrison runs one round after its **last leader** falls, with 91% of its men still alive. With all leaders dead by round 3, 99% of the fights were won; with one alive, 46%. Split flyers reach the leaders sooner. Against a Barbarian Chief splitting did not help. The forecast does not know this: it wears garrisons down by numbers.

### Gold is the only price of a soldier

Resources, recruitment points and holy points lapse with the month. The bot used to divide a soldier's worth by the sum of his shares in all of them and in the gold (since `47e1905`), so 120 gold went to a mammoth where two Iceclads for 30 were worth more. Now they are only limits (`choose_soldiers.py`), and a gold piece goes to whichever of our lands buys most for it (`raise_soldiers.py`). An exact solver finds the same purchases: the bot's own reaches 99.9% of the best worth on 441 recorded purchases.

- **Earlier attempts** weighed whole baskets but left gold without a use elsewhere (`buyer=best`: the same lots in 322 of 336 months), or bought by the forecast (see above). New is that gold competes across lands.
- **Nothing is kept for better soldiers.** Tried: keep gold as far as next month's income will not pay for soldiers worth more. Rebuilt from recorded turns, with the kept gold there again next month: one game of each of the 18 nations, months 1 to 6, and all three sides as shares of the worth the old buyer bought. Keeping bought 103%, spending at once 107%, with 91 mages each. Only Caelum is level (12 games, six months: 99% and 98%, 97 and 95 mages, 97 with the old buyer). Both trials were given 540 gold as the income of month 1, where the game's score table still says 0. On paper only.
- **Buildings** are kept for only if they can be paid and begun next month; the first new fort and laboratories beside forts going up [have dates](#the-first-new-fort-has-a-date). Before, half a month's income a month was trusted, and gold could wait for several months.

In whole games, together with the mines of #82, on 60 Caelum starts with each buyer: month 4 +0.20 ± 0.13 lands, months 5 to 10 +0.13 ± 0.25, month 13 +0.55 ± 0.62, mages +0.41 ± 0.37, a second fort in 35 of 60 games against 22. The year's end proves nothing: the same bot played twice differed by 0.80 ± 0.76. Staged fights and other nations were not tried.

**Local guards beside a rival are paid before the soldiers** (`local_guards.py`): ten in each land, if they cost no more than a thirtieth of the soldiers' gold. Paid from what the soldiers left, they had almost vanished. On 56 recorded turns (28 games, months 4 to 12) with a rival's land beside ours, a turn: 21 gold of them with the buyer before, 2 after the soldiers, 21 now; 41, 60 and 40 of 72 such lands stayed below ten; soldiers bought 1,021, 1,087 and 1,075 gold. Whether they save lands is not known.

**The other guards and mercenaries still get what the soldiers leave**, which is little. On those turns the forts' guards fell from 4 gold a turn to none and the rest from 38 to 10. Mercenaries are rarely bid for now; the test games hire none.

### Giants that the game refuses

A fault against the rules, put right without a trial of land. Jotunheim queued Niefel Giants that the game never raised, and since the plan counts next month's recruits it waited for them too.
Asked of the real game, with the giants queued by force each month:

| Niefel Giant queued | Accepted |
|---|---|
| Jotunheim, capital, cold 0 to 3, all seasons | never |
| Jotunheim, other forts, also with temple and laboratory at cold 3 | never |
| Niefelheim, capital | exactly when the cold with the season is 2 or more |
| Niefelheim, other forts, also with temple and laboratory at cold 2 and 3 | never |

- **It comes only where a magic site offers it.** Niefelheim's own site does, Jotunheim's do not. Both nations have the giant on their list for forts too, but its limit a month is -2 there, and no other type on any nation's list has one below 0.
- **The season counts:** spring makes a land one step warmer and autumn one colder, for hiring as for rivers. A Thrymshirding, who needs cold 1, was refused in spring at cold 1 and accepted in autumn at cold 0.
- On 720 recorded turns 76 of Jotunheim's change, the 76 in which it had queued giants (143). It buys 922 Thrymshirdings instead of 733. Caelum's turns stay as they were.
- The forecast of Jotunheim's recruits is off by 1908 soldiers, not 1645. The old number counted the giants as raised. The gold they held now goes to other soldiers, many in villages, and where those are bought is harder to foretell.

### What a report leaves out

10,705 reports on 2,703 lands, against who really stood there. All came from next door; the bot had no scout inside in these games:

- The number is right for every sort of garrison: 1.05 of the truth, barbarians 1.00, wolf tribe 0.99, foot 1.06, horsemen 1.12.
- The make-up is not. A third type is never named: the two named make up all of the tribes, 91% of the lands with horsemen and 80% of those with foot.
- Types that share a name are named once. Barbarians with great swords and with mauls stood together in all 149 lands, but the report names only mauls. The forecast gives 17 giants 57% against 58 swords and 94% against 58 mauls.
- With only one name in the land, the second one is that of the two or three chiefs (34 of 149 barbarian lands). The bot took half the land for chiefs.

So the bot now takes the usual make-up of the garrisons met with these types (`scouting.shares`), not equal parts of what was named. On 2,740 recorded attacks that were not used for that table, log-likelihood against equal parts, where the whole truth would bring about 0.027:

| | Change |
|---|---|
| the forecast in use | +0.0048 ± 0.0023 |
| the rules alone | +0.0070 ± 0.0033 |
| in use, but garrisons matched by name only (three sorts of militia share one) | +0.0017 ± 0.0026 |

On 1,536 staged fights of Jotunheim in 24 lands: barbarians said 34%, now 23%, won 16%. All lands: +0.004 ± 0.015, so nothing told. **Horsemen are still called far too easy** (52%, won 29%) and lions, jaguars and deer too hard, and they stay so with the true garrison: that is the fight, not the report. The learned table (`unit_lessons.json`) still comes from equal parts and could not be made anew here. The versions `raw` and `taught` of the forecast use the new make-up (as did the removed `played` and `summed`; the removed `parted` averaged over whole garrisons anyway). Equal parts remain in `garrisons.garrison`, for whether archers stand in a land (`decisions/formations.py`).

## Storming a fort

About 5,000 storms staged in the real game (`battles/staged_storms.py`), conditions drawn by lot: four kinds of fort, soldiers for 200 to 9,000 gold of nine middle-era nations and of the computer players' own armies. Margins are two standard errors. `battles/fort_sieges.py` answers with these numbers.

**A storm.** 1,340 storms without mages, walls down. The gold in soldiers, commanders left out, that heavy foot needs to win four storms of five:

| Inside | Palisade | Fortress | Castle | Citadel |
| --- | --- | --- | --- | --- |
| nobody but the fort's own men | 800 | 1,800 | 4,000 | 4,800 |
| 1,000 gold of heavy foot | 2,800 | 3,900 | 6,100 | 6,900 |
| 1,000 gold of archers | 4,500 | 5,500 | 7,700 | 8,500 |

- The rule: 1.67 x (fort + k x gold inside) / q; without the 1.67 it is an even chance. The fort is worth 450, 1,050, 2,300, 2,750 gold (x or / 1.2 to 1.3).
- k: archers 2.1, fliers 1.5, foot 1.15, riders 1.1, tramplers 0.8 (x or / 1.3 to 1.5). q: archers with foot 1.5, foot 0.95, fliers 0.75, riders and tramplers 0.55 (x or / 1.1 to 1.2). Large foot counts as foot. Archers alone were not tried.
- An army as we have it in a war, of 2 to 28 types, is worth half of what its types promise. Before, that was a power of the number of types (-0.31 ± 0.04), but only the computer players' armies had more than two, so it may be those armies and not the mixing.
- Creatures that nobody hires used to count for nothing, inside and out. Now they count what soldiers as good would cost. 384 storms of a fortress say that this is right within about 2.6 times either way: too little for mantises and crocodiles inside, too much for those who storm. Hired foot misses by as much.
- Fitted on the first 940 storms alone, it said 53% for 240 new ones, of which 48% were won. A first version without the number of types said 65% where 47% were won.
- **A storm that failed says more than the rule does.** In 150 long games 70% of 484 first storms were won, but only 59 of 232 after a lost one: 7% with under half of the army that had failed, 36% with as much, 48% with 1.2 to 2 times and 58% with 2 to 4 times as much, however many months later. The rule takes every nation's castle for the same, and some have far better men of their own on the walls. So every storm that fails there makes it likelier that the fort holds more than we think, the more so the stronger the army was, until we take it (spread of the logarithm 1.3, from those 232). To hold the chance to the strongest failed army alone wasn't enough: whole armies were sent at the same forts again and again, one of them about fifteen times.
- **A rival's god sat in the forts that beat us again and again**, and the plan counted soldiers and mages inside, but not him. Now whoever saw him there counts him at what he is worth in the open; his worth behind walls was not measured. With both changes, two whole games on the same starts and dice, months 27 to 52: the health of our beaten armies at the three worst forts fell from 70,200 to 29,500, that of all our beaten attacks by 22%, and lands went from 132 to 134 and from 109 to 119. One fort still beat us nine times: this saves armies, it doesn't take the fort.
- Gold lost where the rule says 70 to 90%: 18% when won, 57% when lost. Below 20%: 60% when lost.
- The province defence fights outside, before the siege, and has no part in the storm.

**A god nobody believes in is out of the game**, however many lands and forts are left (manual, "Dominion victory"), and the bot did nothing about it: it built temples only to unlock mages, and no priest preached against another god.

- In 8 of our 14 kept defeats against the computer we still had 7 to 30 lands and at least one fort in the last month, while our faith was left in 1 to 3 lands with a summed strength of 1 to 4. Abysia went out with 30 lands, 5 forts and the capital. Six of the 8 are Marignon from one start (two of them the same game move for move), so these are three starts, not eight. That dominion ended them is concluded from the rule; the game's own words were not kept.
- In most long games rivals' faith lay in more of our lands than ours by months 36 to 60. Man had 157 lands and 2 temples in month 100.
- For a rival's last fort it is a second way in besides the storm. Not tried yet.
- **A dead god stayed dead.** In 32 of 34 long wars our god fell, half of them by month 22, and none came back: the bot did not know the order "call god". He gives one sure step of dominion and two temple checks a month, a temple gives one (manual, "Increasing your dominion"). Now every priest without soldiers in a land of ours calls him, also those who were preaching or studying. In a real game 26 levels of holy magic brought him back in two months; the manual says about 50 points, one for each level. In the file a dead god and one who has yet to awaken both stand in no land, but only the dead one has no health.
- **Why he fell so early.** In 23 of 24 staged wars he was dead within 12 months, mostly by month 3. The war plan counted him as a few soldiers and his life at nothing against a nation, though not against independents, and sent him alone at a chance of 3%. And beside an army he was still ordered to charge from the front, because only his own soldiers were asked for. Now his life is staked in every fight, defence too, and he stays behind whenever soldiers are there, from whichever land they come: he fell in 3 of 12 wars, on other dice. The first mend alone: 9 of 12.

**The siege.**

- **Our own besieged forts were taken for a rival's.** The land counts as his during a siege, and the report didn't say that the fort is ours. So the war plan wanted to storm it, and nobody inside was ever told to break the siege. In 24 of 25 long games forts of ours were besieged, 0.6 of them in an average month; in one of five cases there were soldiers inside, in two of three mages. In one game 5,800 gold of soldiers and 13 mages stood behind walls that 190 besiegers couldn't harm. Now the plan weighs going out against staying, and whoever is inside joins those who come to relieve them. Armies can also simply march out of a besieged fort: about 130 commanders did in four games.
- **The bot forgot rivals' forts.** Only somebody standing in the land sees its fort (manual, "Scouting and Scrying"), and the plans read this month's reports alone. So a fort was an open land again as soon as the scout walked on or the siege broke. In five of six long games it had seen about 1.5 to 7 forts of rivals but knew of only 1 to 2.5 in a month. Now a fort once seen is known until somebody sees it gone (`remembered_forts.py`).

- Walls 200, 500, 1,000, 1,500. A month takes off strength² / 100 for each man outside, less half of that for each man inside, less 27, 53, 79, 105 for the fort's own men. A hundred men of strength 11 breach a palisade in 3 months and a castle in 24, and 20 of them never breach a fortress. It fits 14 staged sieges to within 3 points a month. That fliers count twice is from the manual; engines, spells and commanders are not counted.
- Our own turn file has the exact walls of a fort we besiege (40 of 40 months), 0 in the month of the message "has been breached" (4 of 4). The game tells a besieger in words whether the walls are lightly, severely or critically damaged or breached, never the number.
- The monthly words, against the exact numbers of 99 months: undamaged, 97% or more is left; hardly 95 to 98; lightly 86 to 94; moderately 52 to 83; severely 15 to 47; critically under 14. The bot goes by the words, since a player sees no number.
- **A siege with too few men is worth nothing.** 305 sieges in 18 long games, 105 forts taken. Of forts with walls of 500 or more, 54 were besieged by too few ever to breach them (middle: 614 gold of soldiers): none was taken. 9 were besieged by enough to breach within two months: 8 were taken. Only 4 to 26% of our strength stood before a fort in a month with a siege. Once breached: 4 of 27 taken with less than 1,000 gold before them, 87 of 121 with 2,000 or more. The larger armies also came against weaker forts, so this doesn't say what more men alone would change.
- Because the fort's own men repair a fixed amount, twice the pull goes more than twice as fast. 282 of pull takes 12% of a capital's walls a month, and 564 takes 31%.
- **Cheap men and fliers bring walls down for the least gold.** Pull for 100 gold: Spire Horn Militia 20, Harpies 18, slingers and militia 14, most soldiers 6 to 16, dear ones 1 to 9.
- **The game hosts a storm on standing walls, but its window does not offer that order** (read from the program: no "Storm Castle" while the walls are above 0). The bot used to do it every month; now it besieges until the breach. An army goes free that is too weak even for the fort's own men, or of which the game says that the fort "is unharmed, we need more men to breach it": that came every month at 5 staged forts whose walls lost nothing, and never at 3 that lost some.
- **Storming only by the odds** (`siege`, usual) saves armies. Seven games against the computer, months 60 to 100: 35 of 49 storms won instead of 31 of 89, and 2,971 men worth 35,400 gold lost in failed storms instead of 6,993 worth 84,800.
- Waiting does not make the storm easier. The same 80 storms after 2 more months: +1 ± 8 points; after 5: -4 ± 9. Walls up instead of down: 0 ± 8. Tried in rich land, where the besieged hunger late.

**Mages.** Two mages of one kind with the spell scripted, against the same storms without them and with 700 gold more of the same soldiers; 80 storms each, points of wins for their side. The price is that of both mages, and their gems. The two highest rows of 16 are partly luck.

| Spell | Gold, gems | Attackers: over nothing | over 700 gold | Defenders: over nothing | over 700 gold |
| --- | --- | --- | --- | --- | --- |
| Summon Earth Elemental (160 for attackers) | 650, 10 | **+22 ± 7** | **+16 ± 7** | +18 ± 9 | +4 ± 9 |
| Foul Vapors | 1,000, 4 | +24 ± 11 | +8 ± 11 | +22 ± 13 | +9 ± 13 |
| Howl | 710, 6 | +22 ± 9 | +6 ± 8 | +10 ± 10 | -4 ± 10 |
| Horde of Skeletons | 660, 0 | +19 ± 9 | +2 ± 7 | +15 ± 9 | +1 ± 9 |
| Flaming Arrows | 830, 2 | +18 ± 10 | +1 ± 10 | +6 ± 7 | -8 ± 9 |
| Falling Fires | 830, 0 | +16 ± 10 | 0 ± 10 | +12 ± 9 | -1 ± 10 |
| Marble Warriors | 650, 6 | +15 ± 8 | -1 ± 10 | +1 ± 8 | -12 ± 10 |
| Fog Warriors | 710, 6 | +15 ± 10 | -3 ± 10 | +6 ± 10 | -8 ± 11 |
| Curse of Stones | 650, 6 | +15 ± 8 | -1 ± 8 | +5 ± 7 | -9 ± 9 |

- Wind Guide, Magma Eruption, Stellar Cascades, Wooden Warriors, Shadow Blast, Orb Lightning and Panic: +10 to +12 for attackers and -4 to +6 for defenders, nowhere better than the 700 gold. The last, Orb Lightning and Magma Eruption were cast in about a third of the fights or fewer.
- **Only the elementals beat the same gold in soldiers**, for attackers, and again on 80 fresh storms (+20 ± 11).
- Foul Vapors costs the attackers 30 points more of their own gold.
- The game leaves out a scripted spell that would do nothing: Flaming Arrows were cast in 45 of 45 storms with archers and in 4 of 35 without.
- Not tried: Rigor Mortis, which no national mage of the era casts alone. Fog Warriors, Marble Warriors, Curse of Stones and the elementals need a mage with a lucky pick, except for Agartha's Oracle in earth magic.

**What stops the elementals.** 80 storms with them, 69% won. For about 700 gold more the defenders cut that by: two mages with Horde of Skeletons 36 ± 11 points, no gems; large foot (Jotun Spearmen) 35 ± 12; elementals of their own 28 ± 11; more of the same soldiers 20 ± 10; archers 20 ± 10; Falling Fires 14 ± 10; Foul Vapors 9 ± 13. The first two beat more of the same by 16 ± 10 and 15 ± 9. Not repeated on fresh storms.

## Many against few

`soldier_worth.worth` says what one soldier counts for, whoever he meets. It used to overrate a few dear ones: in 1,829 battles of wars the number of soldiers said something beyond their worth. So who lasts and strikes twice as well now counts for about one and a half of the others, not for 1.8.

- The powers were fitted to 4,797 staged fights without province defence: how long he lasts 0.32, what he deals 0.26, morale 0.43, what is special about him 1.4 times. The error in telling the winner fell from 0.626 to 0.603 (log loss).
- On 353 battles of wars that the fit had not seen it tells the winner better too: 0.393 instead of 0.414, in the first two months 0.356 instead of 0.424.
- In 24 small wars that alone changed nothing in who won.

## Battles of small wars

A small war is two nations of a second year on a small map, us with 1.3 times his army, played for 12 to 24 months. `campaign.py` reckons with these numbers.

- **The chance to win.** 1,066 battles: its logit is 3.0 times the logarithm of the odds in gold of soldiers, less 0.73 for whoever comes. A captain is as good as 32 gold of soldiers, and a mage shows 0.75 of what he is worth in staged fights. A later count of 1,612 attacks of ours says a mage is as good as 75 gold (50 to 100), where the plan takes 122.
- **Province defence is seen by nobody but a spy or a scrying** (manual, "Scouting and Scrying"). Scouts had told of 0 to 5 men in 67 lands of the rival; 14 to 26 men of province defence stood in every one. So attacks that the plan called 96% sure were won in 74%. Now each such land counts 160 gold of it, and in 24 new wars attacks said to be 94% sure were won in 94%.
- **Whoever beat us.** Of 597 attacks on nations that we lost in 150 long games, about half of those who beat us still stood in the land a month later. A defeat was remembered, but each weaker attempt overwrote it, so that army after army went against the same single god. Now the strongest army that failed there counts, less by half for each month. Besiegers stay: before a fort of ours all but 7 of 1,617 were there a month later if nobody had fought there, before somebody else's 506 of 644, lone gods all 38 (150 kept games). The war plan drew them like any other army, thought them gone in most of the months it imagined, and attacked.
- **Scouts name forts.** "There is a Castle located here", or "The army is besieging a Fortress". The bot took a fort only from somebody who stood in its land, so in two long games it knew 4 of 60 forts that its scouts had named, and saw no siege of others at all. Now it reads both (`Sighting.fort`, `Sighting.besieging`). In 81 of 81 cases with the fort also seen by ourselves the name was right.
- **Their god.** A scout says of a land that somebody in it "radiates power", or is "very powerful none the less"; nearly always that is the rival's god, and the bot didn't read it. In 766 attacks on such lands (of 15,376) he was as good as 350 health of soldiers beside an army and 1,400 alone. Alone he beat 6 of 10 armies of 400 to 1,000 health. Once he has beaten an army alone, the next attacks fail too: 57% of 80 first attacks on such gods won, after a defeat 2 of 20, and only 1 of 17 with up to four times the army that had failed. So he counts as four times whom he beat, and an army that loses against him isn't credited with wounds, because he is dead or well again a month later. The bot can't yet choose those who hurt him: he is hit by magic and by what pierces armour, not by common weapons.
- **What a victory costs the winner** (811 battles): 1.3 x / (x + 3) of his army, where x is the loser's strength for each of the winner's. The formula before made him lose far too much against a weak enemy (3.9% where it was 0.7%), so that tiny parties seemed worth sending.
- **Mages die with a beaten army:** 110 of 240 in lost battles, 12 of 482 in won ones.
- **Mages without gems do nearly as well as with them.** 1,259 staged battles, twelve mages a side at the research of a second year: no mages 25% won, mages without gems 48%, as they are 50%, one school of magic studied deeper 53 to 64%, all six battle schools at level 6 71%.
- **A small war is no judge of the whole bot.** Many ended by dominion or with the rival in his last fort, and the same dice don't give the same war twice: rounds of 24 swing by 2 to 4 wins. A living god, remembered forts and mages sent together each did what they were built for, and none won more wars.

## An army left alone

Ten games of one bot against five of the game's own players (normal), months 13 to 48. Our lands that went within three months to the owner of an army beside them, each laid to the largest such army:

| men in it | armies | lands lost to it |
|---|---|---|
| under 5 | 1,386 | 0.06 |
| 5 to 14 | 677 | 0.10 |
| 15 to 39 | 803 | 0.15 |
| 40 to 79 | 846 | 0.31 |
| 80 to 159 | 578 | 0.47 |
| 160 and more | 322 | 0.72 |

- We won nine in ten of our attacks on rivals and lost 932 of 1,279 fights in our own lands. The losers there had about 80 health (ten local guards), the takers about 700.
- Of 205 lands lost in 80 of the months, 53 went to an army that we saw and dared to attack but left alone, 84 to one too strong or out of reach, 40 to one nobody saw.
- **Striking it first hardly helps.** Of 131 attacks on lands where an army of 40 or more had been seen, 77 found it gone: everybody marches at once. Within four months its owner took 46% of our lands beside an army of 40 to 79 that we left alone and 41% beside one that we caught, and 56% either way beside one of 80 or more. So a price for the lands that an army takes was tried in the choice of attacks and removed before any game: it would have paid for something that does not come.

## Hunger

- The files don't hold a land's supplies. Reckoned by the manual (`questions/food.py`), they named 376 of the 383 lands of which the game itself said that supplies are lacking, in 4 games to month 100; 86 more were named without such news, many of them ruined lands with a handful of men, or within a tenth of the limit.
- A hungry soldier has 4 morale less and falls ill with 5% in the first month, 50% in each later one; the ill lose health until they die.
- From month 60 on about half of Man's soldiers stood in lands short of food, and all together had 80 to 87% of their health. Three quarters of them were in our own quiet lands: every army with nothing to attack went to the same one, up to 30 captains at once. All our lands together had food for eight times as many.
- Two storms by such armies, played again with 6 other dice each, were won 2 and 0 times. They were won 7 of 7 times each by the same soldiers fresh, fed and in tidy squads. Which of the three did it was not taken apart.

## A mage from every fort

Five games against five normal computer players, maps without water, played twice from the same month 13 with the same dice to month 60: with a ceiling on mages, and with a mage from every fort every month (`mage_hiring`).

| Nation | Lands, ceiling | Lands, every fort | Mages, ceiling | Mages, every fort | Levels of magic, ceiling | Levels, every fort |
| --- | --- | --- | --- | --- | --- | --- |
| Man | 67 | 88 | 56 | 98 | 32 | 28 |
| Pangaea | 17 | 109 | 42 | 84 | 26 | 33 |
| Abysia | 23 | 47 | 33 | 62 | 34 | 34 |
| Marignon | 65 | 104 | 55 | 201 | 29 | 40 |
| Machaka | lost, month 52 | 52 | 19 | 143 | 29 | 44 |

- More lands in five of five, and one defeat fewer. That was the condition for making it usual.
- Two of the marks set before were missed: twice the mages came in three games instead of four, and half as many captains without soldiers in one.
- At that time the number of forts followed a fixed pace, and what the mages left went to soldiers. In saved turns of these games (months 14, 18 and 24, four nations) we had 2 forts with up to 45 lands, and our soldiers were worth 2,900 to 12,800 gold. The strongest army we saw beside us was worth 400 to 2,500 in most of them.
- So soldiers are now bought for a named need (`soldier_jobs.py`): to equal the strongest rival army beside us, and to take the weakest fort in reach. The rest goes to forts, their laboratories and temples, as many as could each train a mage a month from the income. The orders were read in those saved turns; what it wins has not been measured.
- Upkeep is a fifteenth of the price a month, half of that for sacred units. Income less that is the gold that really came, within a few percent in nearly all months looked at.
- **No fort trained a mage every month.** Nearly every mage takes two [places for commanders](#all-of-a-forts-places-for-commanders), a Pan four, and a palisade has one a month: that Pan took four months. So places are counted, not forts.
- **A palisade made a fortress** has one place more for 600 gold and three months. A new palisade with its laboratory costs 1,500 and five months for the same. The bot had never raised one.
- Three of these starts, months 13 to 21, before and now: Pangaea 8 and 21 mages, Machaka 10 and 16. Abysia has 19 now. One run each, on the same dice; Pangaea and Machaka held 22 and 25 lands instead of 30 and 22.
- The laboratory and the temple go up while the fort does. Abysia's new forts used to stand without either, since its mages there need both.
- Builders held up the forts, not places or gold: there were 4 to 32 places. A local commander for 45 to 110 gold, hired on the spot, can begin the next month.
- At month 60 there were still 650 to 5,000 gold and 260 to 450 gems unspent, and no game was won yet.

## Mages in the open

936 battles without a fort (`StormStage.field`), one side with mages who cost it nothing. Half of the time they attack, half defend; half against the same soldiers, half against armies of the computer players for the same gold.

**What a spell is worth**, in percent of the army's own gold in soldiers, by the number of mages who cast it. In brackets the 95% margin:

| Spell | Mages | Army of 1,000 gold | 4,000 | 12,000 |
| --- | --- | --- | --- | --- |
| Howl | 1 | 41 (30 to 57) | 18 (10 to 24) | 9 (3 to 15) |
| Curse of Stones | 1 | 22 (11 to 42) | 15 (8 to 26) | 11 (4 to 26) |
| Fog Warriors | 1 | 15 (10 to 24) | 12 (9 to 16) | 10 (7 to 14) |
| | 2 | 22 (17 to 32) | 18 (13 to 23) | 15 (10 to 20) |
| | 4 | 33 (25 to 47) | 26 (19 to 33) | 22 (14 to 30) |
| | 8 | 51 (34 to 75) | 40 (26 to 55) | 34 (18 to 50) |
| Summon Earth Elemental | 1 | 24 (19 to 39) | 6 (5 to 10) | 2 (1 to 4) |
| | 2 | 47 (36 to 74) | 11 (9 to 16) | 4 (3 to 7) |
| | 4 | 97 (70 to 154) | 21 (16 to 28) | 7 (5 to 12) |
| | 8 | over 140 | 40 (28 to 57) | 13 (9 to 20) |
| Horde of Skeletons | 1 | 22 (15 to 30) | 7 (5 to 10) | 3 (2 to 5) |
| | 2 | 29 (22 to 38) | 9 (6 to 12) | 4 (2 to 6) |
| | 4 | 39 (29 to 52) | 11 (8 to 16) | 5 (3 to 8) |
| | 8 | 52 (37 to 78) | 15 (10 to 23) | 6 (3 to 11) |
| Marble Warriors | 1 | 5 (1 to 14) | 3 (1 to 7) | 2 (1 to 5) |
| | 2 | 8 (3 to 21) | 5 (3 to 10) | 4 (2 to 8) |
| | 4 | 13 (4 to 32) | 9 (5 to 15) | 7 (4 to 11) |
| | 8 | 22 (7 to 48) | 15 (7 to 24) | 11 (5 to 18) |
| Flaming Arrows | 1 | 3 (1 to 10) | 3 (1 to 7) | 3 (1 to 6) |
| | 2 | 5 (2 to 11) | 4 (1 to 8) | 4 (1 to 7) |
| | 4 | 6 (2 to 14) | 6 (2 to 10) | 5 (2 to 9) |
| | 8 | 8 (3 to 19) | 8 (3 to 13) | 7 (2 to 13) |
| Falling Fires | 8 | 4 (-10 to 10) | 3 (-3 to 7) | 3 (-1 to 9) |
| The same mages without gems or script | 8 | 10 (3 to 22) | 5 (2 to 8) | 3 (1 to 6) |

- A second mage with Howl or Curse of Stones added nothing that shows.
- **In large armies one mage does about as well with Howl, Curse of Stones or Fog Warriors, and several do best with Fog Warriors.** Elementals and skeletons are the best in small armies and fade, for they are so many soldiers more whatever the size of the army.
- **Falling Fires are worth no more than the same mages left to themselves.** Marble Warriors and Flaming Arrows hardly more.
- **Points of wins**, attackers against the same soldiers, all sizes and numbers of mages together: Howl 12 of 12, Fog Warriors 20 of 24, elementals 19 of 24, skeletons and Flaming Arrows 18 of 24, Falling Fires 14 of 24, Marble Warriors 13 of 24, Curse of Stones 6 of 12, the mages without gems or script 15 of 30. Without mages 11 of 79. Armies of the computer players lost at equal gold almost always, so there only the losses tell anything.
- **How it is read:** from the gold lost on both sides, held against 144 battles with 1, 1.5, 2 and 3 times the soldiers. One curve for each spell goes through all sizes and numbers, so a cell leans on its neighbours; each had 8 battles. Fitted on half of the armies, the curves miss the other half by 12.8 and 10.7 points of losses, against 14.8 and 12.9 if spells were worth nothing. A curve that knows only mages for each gold piece does as well there (12.9 and 10.7), but gives 8 mages with Fog Warriors 22% in the largest army, where the battles themselves say 46%.
- **Against whom:** Howl and Fog Warriors did better against soldiers like ours, Curse of Stones and Marble Warriors better against the computer players' armies, each by about 4 points of losses to either side of the mean.
- **Limits.** No mages on the other side. Our soldiers were heavy foot with 30% of the gold in crossbowmen, so Flaming Arrows may be worth more to an army of archers; in armies of 1,000 gold the game left them out in 25 of 32 battles. A pilot of 192 battles had put Curse of Stones far too high. Rigor Mortis was good there, but no national mage can cast it.
- **Gems for each mage:** 9 for three casts of Fog Warriors, Marble Warriors or Flaming Arrows, 8 for five elementals, 4 for Howl or Curse of Stones, none for the other two. Fewer were not tried.

**Who casts them without a lucky pick** (middle era): Howl (Conjuration 5) Pangaea, Asphodel, Man; Flaming Arrows (Enchantment 5) and Falling Fires (Evocation 5) Phlegra, Marignon, Abysia, Na'Ba; Horde of Skeletons (Enchantment 5) eight nations; Curse of Stones (Alteration 4), Marble Warriors (Alteration 7) and Summon Earth Elemental (Conjuration 5) Agartha, and eight more have a mage one level short; Fog Warriors (Alteration 7) nobody, Caelum and Phaeacia one level short.

**Why defenders win between equals.** Of 79 battles between equal armies without mages the defenders won 68, whichever of the two nations it was (16 and 15 of 20 when they changed places). Both lose the same until the eighth round, but the attackers run first: all squads of the defenders have one point more morale. The point was measured, its cause was not: the manual gives +1 in friendly dominion and +1 in a unit's home province, where it was recruited, and nothing for holding or defending a land. With captains who give the attackers that point, each side won 10 of 20.

## Mages of our own with an army

600 staged battles with the soldiers, mages, magic and research that five of our games (Pangaea, Abysia, Man, Machaka, Marignon) really had in month 50. 2,000 gold in soldiers met 1.2 times what an even fight takes: heavy foot with crossbows, knights, giants or undead. Each mage stood at x -7 with three gems of each of his paths.

| Mages | Won, spells of their own choice | Won, told by `battles/spell_worth.py` what is best against this enemy |
| --- | --- | --- |
| none | 32 of 120 | |
| 8 | 92 | 94 |
| 20 | 112 | 109 |

- Few of them die: of 20 left to themselves 3 or 4, most of these for the reason below.
- **Telling them what to cast is no better than their own choice** (with fatigue counted right: +175 ± 82 gold for 8, -30 ± 91 for 20, 60 pairs each), which was the place: from x -7 half of it reaches nobody. [At the front](#where-mages-stand) scripts win more.
- **Except those who know Communion Slave**: left alone they become slaves and nearly all slaves die, 8 to 12 of 20 in most battles of Abysia and Marignon. Told what to cast, they lost 3 mages where 14 died before, counting one battle with 8 and one with 20 together, and won 39 of 48 battles instead of 38.
- **A gem is a hundred fatigue.** A mage without a level to spare who casts a spell of one gem falls asleep over it.

### Where mages stand

Eight mages with three gems of each path, a research of about month 30 and 2,400 gold of soldiers of their nation, against armies of other nations with five mages. The foot starts at x 5. All arms of a row were fought side by side in the same games.

| | x -15 | x -7 | x -1 | x 5 | x 9 | x 14 |
| --- | --- | --- | --- | --- | --- | --- |
| Won, own choice, 4 nations, 576 battles each | 51% | 52% | 57% | 58% | 58% | 67% |

| 12 nations, 1,152 battles each | Won | Dead of 8 mages | Steps of the script really cast |
| --- | --- | --- | --- |
| Own choice, x -7 | 59% | 0.4 | |
| Script of `battles/spell_worth.py`, x -7 | 60% | 0.4 | 49% |
| Own choice, x 14 | 70% | 0.8 | |
| The same script, x 14 | 77% | 0.9 | 91% |

- **It is their spells, which reach sooner.** Captains without magic in their places won 80% at x 14 and 81% at x -7 (1,224 battles each).
- It held for eight nations and ten enemies that had no part in picking the place (47% against 57%, 1,368 battles each), attacking and holding.
- **In fights that are won anyway it only costs mages**: against three tenths of our gold 97% were won from either place, with 0.22 and 0.47 mages dead. So the bot weighs both places for every attack. At x 19 more of them die, and no more battles are won.
- From the front mages add twice as much strength: our soldiers alone are even with 0.50 times their gold, with mages at x -7 with 0.92, at x 14 with 1.35.
- The script beat own choice at x 14 by 7.5 ± 1.3 points, by nation from -10 (Pangaea, the only one clearly worse) to +23 (Marignon).
- Not tried: armies with beasts that trample.

Storms of a breached fortress by 2,400 gold of soldiers and the same eight mages, with a quarter or half as much gold and three mages inside; 12 nations against 6, 576 storms each:

| | Won | Dead of 8 mages when won | when lost |
| --- | --- | --- | --- |
| Own choice, x -7 | 42% | 0.1 | 0.8 |
| The script, x -7 | 44% | 0.1 | 0.7 |
| The script, x 5 | 58% | 0.3 | 1.3 |
| The script, x 14 | 67% | 0.2 | 2.0 |

- **In storms they always stand at the front**: 22 ± 2 points more, none of the 12 nations worse. Where the storm is won it costs hardly a mage more.
- In the rule of `battles/fort_sieges.py` they count about as much as 109 gold for each level above 1.7 from x -7 (1.04 times), and 1.6 times that from x 14.

### Great spells turn battles

2,400 gold of our soldiers with casters, boosters and gems, against enemies of other sizes with mages of a second year; 63 fights for each number. It is the enemy, in times our soldiers' gold, against whom half the fights are won. The scenes were picked to suit the spells, and the deep school also gave the mages its other spells of levels 5 to 8.

| Spell | Casters and boosters | No mages | They with a second year's research | With that school at 8 or 9, own choice | The same, told to cast it |
| --- | --- | --- | --- | --- | --- |
| Master Enslave | an Astrologer with Starshine Skullcap and Ring of Sorcery, 8 Mystics in communion | 0.70 | 0.67 | 0.95 | over 8, all 63 won |
| Flame Storm | 3 Anathemant Dragons, Flame Helmets | 1.65 | 2.34 | 4.06 | 4.26 |
| Lightning Field | 3 Seraphs, Winged Helmets, Horns of Storms, 12 places farther forward | 1.00 | 1.16 | 3.16 | 2.59 |
| Army of Mist | a Seraph, Winged Helmet | 0.90 | 0.86 | 2.46 | 2.12 |
| Marble Army | a Pan, Earth Boots, Blood Stone | 0.74 | 0.86 | 1.11 | 1.82 |
| Army Regeneration | a Pan, Thistle Mace, before Satyrs and Centaurs | 0.90 | 1.00 | 1.05 | 1.05 |
| Army Regeneration | the same before Minotaurs | 0.52 | 0.61 | 0.52 | 0.74 |

- **A gem lifts a mage one level for one spell**, and a booster one more, as the manual says: that is how these casters reach them.
- **Left alone they cast** Flame Storm and Army of Mist in every fight, but Marble Army in 18 of 63 and Master Enslave in 13: these have to be told.
- **The place counts.** From x -7 Lightning Field, which reaches 30 squares, was cast in 33 of 63 fights and hardly helped (1.42 against 1.16); from x 5 in 49.
- Fire Fend showed nothing: both enemies with 8 fire mages beat its side in every arm.

**Most of it is the deep research with its boosters, not the order to cast.** Every spell of level 8 or 9 that three buyable mages of ten nations reach, and the area spells of level 6 and up, each fought by the same mages with the same research, items and place, once told and once left alone:

- A school at 9 with the mages left to themselves beats an enemy 2 to 6 times as large as a second year's research does. Alteration 9: Man 6.1, Asphodel 5.0, Pangaea and Machaka 3.7, Abysia and Ind 3.3, Phlegra 2.9, Arcoscephale and Marignon 2.6. Evocation 9: Abysia 3.5, Caelum 3.2, Machaka 2.7, Ind 2.1.
- Being told adds to it with Fields of the Dead (2.3 times), Astral Tempest (2.1), Flame Storm, Marble Warriors, Army of Bronze and Pillar of Fire (1.3 to 1.4) and Niefel Flames (1.2).
- Being told does harm with Iron Warriors (0.8 after three casts each, 0.9 after one), Giant Warriors, Steel Slice Warriors, Eagle-eyed Warriors and Wave Warriors. Iron Warriors is a strong spell all the same: who knows it and is left alone beats 1.8 to 2.1 times as much.
- Resistances for a whole army showed nothing here because no enemy used that element. They are not judged.
- Awaken Forest is not cast in 9 of 100 battles, and then by none of its casters, whatever the land, the enemy or the nation (587 fights). Why is not known.

`questions/great_spells.py` holds what each is worth.

**Level 9 is far away.** One school from 0 to 9 costs 17,650 points, its last level 8,100. With as many mages as the bot had in month 18 (12 to 14, 150 to 200 points a month if all study) none of five nations gets there by month 52, even in a straight line. So more mages who study come first.

**Who is asked first decides.** In three real turns of month 45 rituals, forging and searches had their orders before the war plan, and took the best battle mages: one of 17 of Machaka's was left for it, and of Pangaea's three who knew Awaken Forest none. With the war plan first 14 of Machaka's stand with armies, and by the plan's own reckoning that month is worth 18,000 gold in place of 11,500.

### What mages are worth to an army

330 more staged battles with the same five armies and enemies, against larger forces. 1 is an even fight for the soldiers alone, without a doubt about their number.

| Soldiers | Mages | Won against 1.3 times | 1.6 | 2.2 | 3.0 |
| --- | --- | --- | --- | --- | --- |
| 2,000 gold | 8 | | 28 of 40 | 19 | 15 |
| 2,000 gold | 20 | | 35 of 40 | 35 | 29 |
| 5,000 gold | 20 | 23 of 30 | 22 | 13 | |

- **With that month's research one mage is as good as soldiers for 450 gold.** A curve that counts mages so misses the fights of a nation it has not seen by 0.633, one without mages by 0.720 (mean logarithm of the chance given to what happened).
- **With little research he is worth little.** The same fights (160, 2,000 gold) with every school held at a level at most:

| Schools at most | 8 mages, against 1.6 times | 2.2 | 20 mages, 1.6 | 2.2 |
| --- | --- | --- | --- | --- |
| 2 | 4 of 20 | 1 | 12 | 6 |
| 4 | 12 of 20 | 9 | 19 | 15 |
| as in month 50 | 28 of 40 | 19 | 35 | 35 |

- **What tells most is what he himself can cast**: the mean level of the five deepest battle spells that he knows and stays awake for. Over 490 of these fights, on nations not seen, it misses by 0.574, his deepest spell by 0.594, our best school by 0.626, the average of the schools by 0.654, heads by 0.674. He counts for 109 gold for each level above 1.7 from behind the foot, and twice as much at the front ("Where mages stand"), which is what `decisions/mage_strength.py` takes.
- Worse than heads were their levels of magic, their price, and the gold that `battles/spell_worth.py` expects of their spells. So that module is no measure of a mage.
- Most against giants, least against heavy foot and knights; Abysia's mages were worth least.

### Mages take forts

270 staged storms of a fortress by the same five armies, 2,500 gold in soldiers against foot, knights or giants inside, so many that `battles/fort_sieges.py` gave the soldiers alone one storm in four. The mages chose their spells themselves.

| Mages | Won, schools at 4 at most | Won, as in month 50 | Our dead in soldiers | Dead mages |
| --- | --- | --- | --- | --- |
| none | 3 of 45 | 3 of 45 | 1,250 gold | |
| 8 | 33 | 33 | 910 | 0.7 |
| 20 | 44 | 43 | 760 | 1.0 |

- A mage is worth 1.6 times what he is worth in the open. So reckoned, the storms are missed by 0.339, by the soldiers alone 0.682.
- Man's 8 mages won 2 of 18, all other nations' 64 of 72. With 20 Man won all.
- Won storms cost our soldiers 0.2 gold for each gold piece that an even chance would take, lost ones half the army.

### Mages inside the fort

192 storms of a fortress held by 300 gold of foot and mages of another nation, both sides with the knowledge of month 50 and choosing their spells themselves. Storms won:

| Ours | nobody inside | 5 mages | 10 | 20 |
| --- | --- | --- | --- | --- |
| 2,500 gold in soldiers | 4 of 7 | 0 of 10 | 0 of 8 | 0 of 8 |
| 5,000 | 7 | 4 | 1 | 0 |
| 10,000 | 7 | 9 | 5 | 1 |
| 2,500 and 8 mages | 7 | 4 of 9 | 1 | 1 of 7 |
| 2,500 and 20 mages | 7 | 5 of 9 | 3 | 1 of 7 |
| 2,500 and 40 mages | 7 | 8 of 9 | 5 | 2 of 7 |

- A mage inside is as good as the soldiers that our own measure gives a mage in the open (`decisions/mage_strength.py`, times 1.09). So reckoned the storms are missed by 0.341, on nations left out of the fit by 0.367; without the mages inside by 1.353, by the number of mages alone 0.41.
- Of 157 storms in whole games 117 were of forts with a mage inside, 0.08 more on average with every month of the game: 0.7 in the twenties, 5 in the sixties, 21 at the most.

### One captain looks into a fort

A besieger is not shown who is inside. One captain without soldiers who storms alone is: in 9 of 9 staged storms the battle report named everybody inside, soldiers and up to 20 mages. Those outside kept up the siege, the walls stayed down, and the whole army could storm the month after. With the order to retreat he lived in 6 of 6 (there was a land of ours next door). So `decisions/fort_probes.py` sends one before every storm of a fort into which nobody has looked for three months. In 20 replayed sieges an army had a captain to spare in 18.

### Which fights call for mages

A share of all mages, or so many for each soldier, sends them where nobody needs them: with one for every five soldiers, up to half of all, only 40 to 50% of them studied from month 30, and five long games of five were worse than an older version with two beside an army (which also steered research otherwise). So each fight calls for as many as raise its gain by more than their study and their risk cost (`decisions/battle_mages.py`). A sure attack takes nobody, a siege ten. Of 60 to 140 useful mages 10 to 25 march in a month, and that hardly changes if study is reckoned at a quarter of its price.

## How often to tell a mage a spell

A script is a request: a mage who has no enemy in reach casts something else, and the step is gone. After the script he chooses for himself, and does so well.

384 staged battles, 1,500 gold in soldiers against 1.4 times as much, 2 or 8 mages, always the same mages with the same knowledge and gems. Gold killed less gold lost, against telling them the spell five times (Howl and Curse of Stones: once):

| Spells | Mages | Once, then their own choice | Only their own choice |
| --- | --- | --- | --- |
| For our own men (Fog Warriors, Marble Warriors, Flaming Arrows) | 8 | +508 ± 196, won 12 of 24 instead of 8 | +758 ± 168, won 21 |
| | 2 | +167 ± 81 | +23 ± 76 |
| Creatures (Summon Earth Elemental, Horde of Skeletons) | 8 | -508 ± 95 | -810 ± 146 |
| Falling Fires | 8 | -251 ± 253 | -385 ± 228 |
| | 2 | -244 ± 92 | -232 ± 110 |

- **So what protects or arms our own men is cast once by each, creatures and strikes again and again**. Told five times, mages cover those who are covered already.
- Two mages hardly ever turn a battle against such odds, whatever they cast; eight often do.
- **Limit:** the staged mage was a Sage with one level of astral magic, so his own choice was often Body Ethereal.

**Against whom.** 62 other battle spells that kill nobody by themselves, 8 mages told the spell against the same 8 left to themselves, six dice, once against the enemy it is meant for and once against ordinary foot. Nine are worth telling against their enemy, by 350 to 1,050 gold: Mass Confusion against mammoths; Cloud of Death, Blast of Unlife, Stellar Cascades and Torpor against knights; Curse of the Desert, Fire Cloud and Poison Cloud against crowds; Rain of Stones against crossbowmen. Seven of the nine are worth less than half as much against foot. Foot is slow: spells that reach 30 squares or less are hardly ever cast at it in the first four rounds, against riders from the second round on.

**Whom a buff still reaches.** 144 staged battles, 8 mages at x -7 with 5 gems, 143 or about 480 of our soldiers. A buff reaches 15 squares and covers about 20. The log names everybody it touches (`eff_ben`). Soldiers who did not have it yet, for each cast, when all are told it five times (six buffs; the log does not show Fog Warriors and Haste):

| Round | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- |
| 143 soldiers | 9.4 | 4.8 | 3.3 | 1.4 | 0.7 |
| 480 soldiers | 28.4 | 13.4 | 8.7 | 2.1 | 1.4 |

- **After the first round most casts are wasted**: the men have it already or have walked out of reach. Told five times they did worse than left alone by 519 ± 106 gold (143 soldiers) and 649 ± 252 (480).
- **Just enough casts in the first round, one for every 60 soldiers, then their own choice**, is better than five times but no better than their own choice from the start: -109 ± 89 and -323 ± 227 (all eight buffs). Left alone they cover a quarter of the soldiers, cast other things as well, and win as often or oftener. So they stay alone.

## The game's own rules

Prices, units, spells and forts are read from the installed game. Checked against hosted games:

- Forts take a share of neighbouring resources: 15% palisade, 30% fortress, 45% castle, 60% citadel.
- **Magic sites with resources (keys 14 and 384 of a site, 25 sites) add them after scales and unrest, which lower only what the ground gives**: 100 / (100 + unrest) of it is left. Caelum's ice forts draw a tenth of their share more for each degree of cold above 3 and a tenth less below. Forts that together want more than all of a land divide it, land and sea give each other nothing, Ulm's forts add 25% to their own land and its smiths 5 to 10 each. All read out of the game's program (`land_production.iron`, `share`, `means`). The game's own screen, 13 months of a Caelum capital with the Great Iron Mine (150) beside it from month 7: our sum is right to the last resource in all 13, before it was up to 198 short. In 216 recorded games of 18 nations, queues that could tell a rule from its absence spoke for it: sites 25 to 0, cold 24 to 0, dividing 119 to 2, unrest 320 to 108; for Ulm's forts (3) and smiths (2) they are few.
- Commanders in the queue and the crews of mammoths and chariots take resources too: 127 of 176 recorded deliveries come out right, 58 without them.
- **Who waits first in a queue has often got a part already, and the game writes down how much**: the 12 bytes after a land's queue hold, for the first commander and the first soldier, the resources, the places or recruitment points, and the holy points they were given in earlier months. They still take only the rest (`Province.begun`, `land_production.needs`). So a commander who was begun is not paid for twice, one who merely waited takes everything, and what resources are left over in a month go into the next soldier instead of being lost. In 4,731 of 4,799 recorded queues our count of resources is then right, and in none did more come than we count; charging everybody in full it was 4,330, with 402 where more came. In the other 68 something was left over although somebody waited: 44 in lands with unrest, 10 in queues of 59 men or more, not explained. The bot used to keep the missing places of commanders in its own memory; now it reads them from the turn file.
- **Holy points go by the god, not by the dominion in the land**: the dominion he was made with, plus one for every five temples, 20 at most, the same in every land (read out of the game's program, as is the manual's rule; Ind and Piconye get one more for each temple). Sacred commanders take them too. Of 1,274 recorded queues with sacred soldiers none got more than that, 115 took exactly that much (46 only with their commanders counted), and three got more than the dominion in the land allowed, where a rival's faith had taken the capital. In the first six months the capital has less in 1,277 of 1,296 recorded months, so the bot took its limit for too low. The number stands in the god's record in the turn file, also while he is imprisoned. That it stays there when he is dead was not seen in a game: none of ours died. (`OrderFile.god_dominion`, `land_production.holy_points`)
- **What a land pays**: a hundredth of its people, times 3% for each step of order and of production, 1% of growth, 5% less for each degree away from the climate the nation likes, half of the share its fort draws on top, then 100 / (100 + 2 x unrest) of it (the manual's rules, multiplied with each other and rounded down each time). In month 1 the score table still says 0, and the bot took that for its income; now it counts this sum (`land_production.tax`), before upkeep as in the table. Of 216 recorded first months 196 come within 1% of what the game put into its table a month later, 213 within 2.5%; Abysia comes out 7 to 10 gold too high and C'tis 3 to 10 too low: not explained. In 31 of 2,592 later turns the table was not found, because its mark turned up again in a fight further down the file, and the income was taken for 400; now it is found in all of them. The table starts with 1, the month, 500 and the number of lands on the map plus one.
- The game equips the queue in order, commanders first, and stops at the first soldier for whom something lacks (48 of 48 first months).
- **Places for commanders that a month leaves unused are lost.** Only a commander already begun keeps what he has got. In a staged game of 12 months, 39 lands without a fort or with one of four kinds rested for up to 7 months, or hired one commander a month, and were then given a long queue: the first month raised one month's places everywhere, never more. A commander who takes two places came every second month where there is one. This also explains the hosted game from which we once concluded the opposite: a Herse and a Gygja in the first month, a Herse in the second, all three there in the third. The Gygja takes two places and was finished in the second month.
- **A land can queue at most 10 commanders.** With 11 the game stops with an error ("bad comque") when it is hosted: 11 in a land with one place, 11 and 12 in one with three. Queues of 8, 9 and 10 went through. So `OrderFile.hire` refuses the eleventh. In 720 replayed turns the bot ordered at most 2 new ones in a land in one turn.
- **Whoever studies where the laboratory is lost in the same month is refused by the game** (`invalid host_order 4 ... lab 0`), and stands on defend the month after. In a staged game one mage tore the laboratory down while three others studied, and all three were refused. The file still shows the laboratory when the orders are given, so the bot cannot foresee it; it never tears one down itself. In 120 recorded games no mage began a month with an order to study and no laboratory (5,700 such orders). The six Gurus refused in a real game probably lost theirs that way, but its log is gone.
- <a id="one-battle"></a>**Units marked `singlebattle` (Gladiator, Retiarius) go home after one battle.** In 216 recorded games 3,641 of 4,755 who lived through a won attack were gone the month after, but only 4 of 93 after a lost one. Bought in months 2 to 6 they fight 1.2 battles by month 13, the others 3.4, so the buyer counts them as gone after their first battle (`army_future.py`; the mark is read in `good_parties.single_use`). The bot knew this once (`97b27e1`) and lost it in a rewrite (`392bd93`).
- <a id="a-second-life"></a>**A second life: units marked `extralives` (Nidbathed 50, Nidhere 100, nobody else) stand up again with all their health when they fall.** They have as many lives to spare as the strength of our dominion where they were raised, times the mark in percent, rounded up (287 of 287 recruits; byte 85 of a unit in the turn file), so at least one. A life used was back by the next battle for 1 man of 309. The forecast and the buyer count one: Nidbathed on hard garrisons in month 3 were given 50% and won 61% of 75 staged fights, and now get 61%. More lives from a strong dominion, and those already used, are not counted. **The 75 fights were on the old stage, where Nidbathed had no life to spare** (a unit put there by a map file has none), so the 61% is what they win without one. The stage now gives one: in 10 fights of 30 Nidbathed against 30 heavy foot, 23 died with none and 12 with one.
- A step of order gives 3% more resources and a step of turmoil 3% less, multiplied with the share for production or sloth; the manual says 2%. In 40 staged capitals (Ulm left out) 3% was right in every first month, 2% in 35. Of 227 recorded queues in orderly lands that came in full, 99 used more than 2% allows by over one resource, none more than 3% allows.
- **A dead prophet is mourned for five months.** The month after his death nobody may be named; in the fifth month after that the game says that a new one can be appointed (three deaths in two staged games; the manual says six turns). The game takes an order written into the file sooner than that, so the bot has to keep the rule itself (`prophets_and_thrones.vacant`). Some of the dead stay in the turn file, in no land, and others vanish from it. So the bot used to name nobody ever again in two of 120 recorded games, and somebody at once in a third.
- **Some rituals are only for nations of one part of the world.** The program compares key 602 of the ritual with key 289 of the nation: Herd of Moose and Sloth of Bears are for the north (Jotunheim, Vanheim, Ulm), Pride of Lions for Machaka, C'tis, Ind and the like, elephants, tigers and buffaloes for India's part and a few nations named one by one. Others are refused with "invalid host_order 9", and the gems are gone. Seen with the Mothers of Avalon in played games. In two staged games Jotunheim called moose and was refused lions, Machaka the other way round, and Man was refused both every month. A few rituals also name nations that may not have them (key 279, read from the modding manual, not tried). (`Spell.open_to`)
- The game drops illegal orders but does not check every price. So every paid order takes its price from the treasury.
- Marching: of 5,902 marches in five games, 98% went as forecast. Armour slows an army on the map (up to 6 points for mail). The forecast errs towards too short; about one in ten marches it calls 1 or 2 points too dear arrives anyway. Rivers and mountain passes go by how cold the lands on both sides are, not by the month alone: a river needs snow on both sides, a pass a warm month (3 to 5) or warm scales on both, so that between two neutral lands it is shut in a mild month. The game shows the cold of the neighbours too. Checked with 3,330 more marches: of 17 armies sent over a river in winter with a mild side, 13 stood still and 4 had a way round.
- The turn file lists commanders who stand in no land: the dead, and a god who is not awake yet, both in land -7. `situation.present` leaves them out, `OrderFile.leaders_land` finds the capital past them: such a god is sometimes listed first, for the list goes by numbers, and captains get higher ones than the gods when too few lower ones are free. The bot used to count such a god as a mage: on 720 recorded turns it now orders 582 mages instead of 575.
- **Old commanders march less far.** "invalid host_order 1" in the game's log means that a march was too far. All 11 refused moves of one commander in five games of 14 months were by such people: a Theurg past 50 goes 14, not 16, an Abysian Warlock of 53 at most 8, not 14, for Abysians are old at 35. Being old takes 2 map move, 2 more from 1.2 times that age and 2 more from 1.4 times. Nature magic puts off old age and fire brings it on. A limp takes 4, and a cripple goes a quarter as far. Flight is not slowed. The rule is read out of the game's program and was compared with 1,070 marches of known cost: all went or stayed as it says. None of those commanders limped or was crippled, so wounds are not measured. Played again with this known, the five games had no such refusal among 2,320 marches. (`Kind.oldest`, `Kind.march`)
- A capital has the ground that its nation comes from, whatever the map file says: Caelum's is a highland, those of Shinuyama and Pangaea are forests, Jotunheim's is a plain. The turn file has the true ground of every land, and the bot takes it from there wherever it sees the land.

## Battle replays

- Recorded from the running game: all 28 battles of seven months; all 394 squares the log prints matched. Deaths differ from the log by 2 a battle on average.
- Sides worked out from a log alone, over five games: 2,043 deaths on the right side, none wrong, 393 (16%) left unclear.
- Replays worked out from the log are a guess. In 245 battles the checker found no rule breach, but 11 blows in 100 had nobody free to strike them. In 25 staged fights the middle soldier was 0 squares off early and 3.6 after moment 40.

## Versions tried and removed

Spare versions removed from `claudeminions/bot/decisions/` that did not already have a section above:

| Version | What it did | What was seen | Last commit |
|---|---|---|---|
| `credit=squads` | Better odds for many flyers, by the squads they make | Never judged in whole games. Drawn from the old stage | `240863b` |
| `leading=bands` | Share big armies among captains (see [Expansion](#expansion)) | Never judged in whole games | `1aa7a69` |
| `officers=winning` | Hire a captain before a mage when leaderless soldiers at home could likely win an unclaimed land | Never judged in whole games | `1aa7a69` |
| `recruiting=hire` | Plan recruiting across all lands at once using `rules`'s soldier buyer | Never judged in whole games | `1aa7a69` |
| `recruiting=monthly` | Plan all lands at once with `best_party.monthly` against garrisons ahead | Won as often as `greedy` in staged fights (8 nations; no difference on 5 held-out); never judged in whole games | `1aa7a69` |
| `buyer=best` | Pick the best whole basket of soldiers by liking, preferring one that takes clearly more land for its dead | Bought the same as `greedy` on 48 first turns and 322 of 336 recorded nation-months; never judged in whole games | `1aa7a69` |
| `buyer=party` | Buy this month's share of the multi-month party that takes the most land in staged fights | 11 of 24 pairs, +0.5 ± 0.8 lands at month 13, trial stopped early, under test conditions now void (gods awake, Heat 3) | `1aa7a69` |
| `faith=nearest` | Ordain the first commander at hand as prophet, even if leading an army or building a fort (replaced by `free`) | Never judged in whole games | `1aa7a69` |
| `unseen=spread` | Average odds for unscouted lands over garrisons met in recorded games | Never judged in whole games | `1aa7a69` |
| `prize=levy` | Value a land beside a fort by the soldiers its resources would buy | Never judged in whole games | `1aa7a69` |
| `plan=alone` | Plan attacks without armies meeting up first | Never judged in whole games | `1aa7a69` |
| `groups=choosy` | Consider more combinations of parties, including leaving one out of a crowd | Never judged in whole games | `1aa7a69` |
