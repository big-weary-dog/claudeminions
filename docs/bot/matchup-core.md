# One square against another

`battles/fighter.py` holds everything about a soldier that counts in a fight, as plain data; a buff turns one `Fighter` into another.
`battles/square_matchup.py` lets one square of them fight another with dice, 200 games at once: who wins, how fast, what health is left, and what
the losers died of (blows, crowding, tiredness, trampling, poison, fear). Nothing is learned per type, and heads are not counted as strength.

**The bot does not use it yet.** It knows no field, no walking, no arrows and no spells. How whole armies meet is the next step.

## Rules measured for it

In staged fights between made-up types, December 2026. The numbers stand at the top of `square_matchup.py`. The last column says what today's
forecast (`matchups.py`, `quick_battle.py`) and the simulator (`soldier_battle.py`) make of the rule.

| Rule | Seen | Today |
|---|---|---|
| Rage protects as well: about as much armour as it adds strength, up to 7 | armour 12 lasts 12, 18, 29, 45 rounds at rage 0, 2, 5, 10 | missing in both |
| Stabbing takes 15% off armour, what is left is rounded up; nothing on top of an armour-piercing weapon | 13.1 rounds against 13.1 | too strong in both |
| Trampling: three walks a round, each over one foe; each other foe on the square is caught with 0.2 | 5 types, 25 fights | not so in either |
| A lance has no charge against foes who come down from the air; fear changes nothing | riders hardly use it then, always against others | missing in both |
| Fear puts squads to the test every round, more often the more men see it. Squads of up to 4 are tested in half of the rounds | 60 squads of 1 to 24 | flat bonus / missing |
| Fear wears morale down by about 2 (fear 5), 7 (fear 10), 8 to 9 (fear 20) | same fights | flat bonus / missing |
| Awe: to strike, morale and dice must beat 6 + awe, not 10 + awe | 0.70, 0.37, 0.09 dared at awe 1, 5, 10 | flat bonus / missing |
| A rider is about 3 harder to hit and his mount about 4 easier, while both live | logged blows | not in the simulator; `quick_battle` only lets riders be struck at less |
| Who was struck at stays harassed: 0.3 of it is left a round later | 6,000 blows by 1 to 12 at one man | too weak in `quick_battle` |
| All blows of a square go at one man of the square before it until he falls, then at the next | kills per blow of Spire Horn Warriors in their first round, two squares on one, on Militia, Heavy Infantry, Archers: game 0.26, 0.07, 0.27, here 0.27, 0.07, 0.25, with a man at random 0.20, 0.04, 0.19. On 172 staged duels no worse: error of the wins 0.100, at random 0.102 | in the simulator every man picks his own foe; `quick_battle` shares the blows out |
| The unconscious are not easier to hit by another 10 | logged blows | the simulator adds it |
| Long weapons driving off short ones was never seen (length 5 against 1) | all strikes made, normal hit rate | both have it |

Shields, size, invulnerability and regeneration (but see the end) came out as the rules have them.

## How good it is

Fresh pairs drawn before the fight and fought 6 to 8 times in the real game. The first exam was followed by a repair, the second judged it.
Error is how far the share of wins is off, beside today's forecast (`KNOWN`) on the same fights.

| | Pairs | This | Today |
|---|---|---|---|
| First exam, before the repair | 65 | 0.120 | 0.200 |
| Second exam | 64 | 0.093 | 0.142 |

- A perfect forecast would show 0.069 in the second exam, by the dice alone. The gain there is 0.049 ± 0.026 (one standard error).
- Over both exams it is neither too sure nor too soft: its log odds would have to be multiplied by 0.9 (0.75 to 1.05) to fit best.
- It gains most where today's forecast is blind: a second shape (0.11 against 0.53) and fear (0.06 against 0.56, two pairs only).
- **No better than today:** even pairs (0.134 against 0.094), able foes of high defence (0.221 against 0.162), lances (0.234 against 0.202).
- Clear ends: 11 of 13 called with 0.8 or more, none on the wrong side; today's forecast calls all 13.
- Crowds on one: rounds until he falls within a factor of 1.5 in 10 of 11.
- Gods alone against crowds, never tuned on, 263 fights with few arrows: share of health lost, game / this: Serpent .56/.51, Bull .81/.89,
  Dracolich .49/.57, Titan .50/.58, Fire Dragon .57/.59, Eagle .70/.66. Over all 597 fights it foresaw 73 of 107 deaths and called 22 of 156
  survivors dead. It has no arrows, which explains most of what is left.
- Speed: 8 ms for a new pair in the middle, 28 ms at worst; a pair asked again is remembered.

- Who lost nobody in any fight of a pair: called with at most 5% lost for 15 of 20. The others were told too gloomily, by up to 57% (Triton Knight).

**Buffs**, one at a time, on four types that fight their own kind, 8 fights each. Without a buff the share would be 0.5; this is what it adds:

| Buff | Game | This |
|---|---|---|
| Defence 4 | +0.44 | +0.38 |
| Attack 4 | +0.44 | +0.28 |
| Protection 5 | +0.31 | +0.25 |
| Strength 4 | +0.19 | +0.29 |
| Health by half | +0.12 | +0.15 |
| Awe 3 | +0.09 | +0.17 |
| Regeneration 20% | 0.00 | +0.22 |

Where the game moved by more than its error the direction was right in 15 of 15; the size has a slope of 0.92 ± 0.13. Regeneration was fought again
on six other types, 95 fights: +0.24 in the game, +0.21 here.

**It does not rank units for whole armies.** Against the 11,088 fights of units with equal gold against garrisons, its ranking of nine types
without flyers and archers agrees with the game's by 0.58 (rank correlation, all garrisons together); with all twelve types it is between −0.05
and 0.85, garrison by garrison. It puts Black Knights far too high and Jotun Spearmen too low. Who reaches whom, and who runs, is not in it.

## Army against army

`army_battle.py` plays an army against another on the pair tables of `pair_rates.py`: squads with a place, a width and an order, no field. It is judged
together with today's forecast (`KNOWN`), in one curve, because on the building fights that beat either alone. **Frozen before the exam:**

| | Played | Today's | Constant |
|---|---|---|---|
| Both together, the one candidate | 0.521 | 0.362 | -0.036 |
| Today's alone, its fresh curve | | 0.652 | -0.128 |
| Played alone, reported without marks | 0.79 | | 0.287 |

Weights on log odds, chances kept within 0.01 and 0.99, 40 plays a fight, a share of k wins read as (k + 0.5) / 41. Fitted with 100 plays, on 1,552 real attacks (Caelum
and Jotunheim) and 2,400 staged fights, both weighing the same.

Log loss of the frozen numbers on those building fights (so flattered for all three), standard error by game or garrison:

| | Played | Today's | Both | Both minus today's |
|---|---|---|---|---|
| Real attacks | 0.225 | 0.207 | 0.190 | -0.017 (0.004) |
| Staged, mixed armies | 0.621 | 0.602 | 0.581 | -0.021 (0.011) |
| Staged, one type | 0.646 | 0.718 | 0.654 | -0.064 (0.033) |
| Staged, flyers | 0.725 | 0.769 | 0.721 | -0.049 (0.031) |

The better of two armies against one garrison (one won, one lost; both / today's): mixed 0.792 / 0.780, one type 0.713 / 0.666, flyers 0.690 / 0.717.

**Marks for "both"**, once, on fresh fights. A to D decide whether it tells the chances of attacks, E whether it also ranks armies for buying:
A 4,000 staged fights with real places: log loss below today's by 2 SE, and below today's plus the best constant by 2 SE. B real attacks of `main_second_life`: not worse by
more than 1 SE, with the lost ones among the safest as foreseen. C said and won agree by tenths. D no kind of foe or army worse by more than 2 SE. E names the better of
two armies of equal gold more often, by 2 SE. F at most 1.5 times today's time a turn: for making it usual, not for the exam. If "both" misses, the played one is not put in its place.

**The exam: missed, so the bot does not use it.** Only B was run, once, with the code of commit 6973efd: 4,660 attacks of all 18 nations in 276 games of `main_second_life`, 342 lost.

| Log loss | Played | Today's | Both | Today's as the bot has it |
|---|---|---|---|---|
| All attacks | 0.251 | 0.226 | 0.214 | 0.199 |

- First half met: both against today's with its fresh curve -0.011 (0.003). But that curve made today's worse; against today's as the bot has it, both is behind by 0.016 (0.005).
- Second half missed: of 3,488 attacks that both gave 85% and more, 84 were lost and 177 foreseen; of 3,323 that today's gave as much, 73 and 192.
- Cause: one curve for staged fights and real attacks. The attacker wins half of the staged ones and 93% of the real ones, and no single constant suits both.
- Looked at afterwards, no mark: with a curve from the real building attacks only, both is ahead of today's as it is by 0.003 (0.003). So on real attacks no gain is shown even then.
- A, C, D and E were not run: 4,000 staged fights with real places are still unspent.

**Speed.** A fight alone takes about 24 ms, of which 16 ms do not depend on the number of plays. Many garrisons in one set of arrays would take an estimated 6 ms a fight and give the same
chances; that is not built. A new pair of types takes about a second, so tables have to be reckoned ahead and kept.

## Open

- Riders and lancers win a little more often in the game than here (+0.09 over 15 pairs), too few to be sure, and no rule was found for it.
- Cutting weapons are still slightly too weak against thick armour (34 ± 3 rounds in the game, 42 here).
- Somebody large who regenerates lasted longer among eight foes than here (20.6 rounds against 13.2).
- Quickness, fire shields and clouds are built in by the manual and were never checked in the game.
- The tables give a soldier with lives to spare one of them. How many he really has depends on [where he was raised](findings.md#a-second-life).
- Giants struck by two or three squares at once fell 2 to 4 times too fast in the pair tables when last checked; at one square they fit.
- Ice Lances killed Archers and Militia 1.2 to 1.4 times as fast in the game as here. The armour of ice counting less on the warm stage is assumed, not measured.
