# Does our balance score predict real games?

**Short answer (22 December 2026):** not that we could see. But on default maps there was little unevenness left to
predict: starts differed by about 4% in strength (95% interval 0 to 10%), against swings of 33% per player per game from
nations and luck. No predictor held up on worlds it had not seen, so the weights were left alone.

188 games, none missing: 30 default worlds with 150 starts, and 8 twin worlds. The plan at the end of this page was
fixed before any game was played.

## Results

| Test | Result | Verdict |
|---|---|---|
| 1. Our score against strength, all 30 worlds | r = +0.09 (-0.10 to +0.27), p = 0.34 | no evidence |
| 2a. Best single predictor from the first half (territory value), checked on the second | r = +0.05 (-0.18 to +0.28), p = 0.34 | does not hold |
| 2b. Blend of all 13, checked on the second half | r = +0.15 (-0.05 to +0.33), p = 0.10 | does not hold |
| 3. Spread of start effects | 15.1% seen, 14.6% expected from noise alone, p = 0.29 | no clear unevenness |
| 3. Twin control, 19 pairs of identical starts | differences 1.65 times the noise figure; 0.45 to 1.88 is normal | noise figure is plausible |

All 13 predictors over all 30 worlds. "Corrected" allows for having tried 13.

| Predictor | r | p | Corrected p |
|---|---|---|---|
| Distance to nearest rival | +0.25 | 0.005 | 0.053 |
| Territory by travel time | +0.24 | 0.010 | 0.080 |
| Mean distance to rivals | +0.23 | 0.009 | 0.100 |
| Territory value | +0.23 | 0.012 | 0.105 |
| Distance to nearest throne | -0.12 | 0.16 | 0.89 |
| Our score | +0.09 | 0.34 | 0.98 |
| Ring gold | +0.04 | 0.64 | 1.00 |
| Ring resources | -0.04 | 0.71 | 1.00 |
| Border length with rivals | -0.02 | 0.79 | 1.00 |
| Opening simulation | -0.02 | 0.81 | 1.00 |
| Rivals bordering | +0.01 | 0.89 | 1.00 |
| Throne access | -0.01 | 0.91 | 1.00 |
| Early room | +0.01 | 0.94 | 1.00 |

Against income, provinces or survival alone, our score did no better (r = 0.11, 0.06 and 0.08). A map's overall balance
score did not track how uneven its starts turned out either (rank r = -0.05, scores 85 to 99).

## What this shows, and what it does not

- **Default maps look close to fair for computer players.** The typical real difference between starts is most likely
  under 10%. That is an average over 30 worlds. It does not clear any one map.
- **It does not show that the score is useless.** The forge had already evened out what the score measures, so scores
  barely varied. We planned for a real spread of 12% or more; at about 4% this test could easily miss a good predictor.
- **Room is the best lead.** Distance to rivals and size of territory all point the same way, but none passes the
  correction, and the one that was tried on the second half failed there.
- **The opening simulation showed no sign of predicting anything here.**
- Eight earlier worlds showed bigger differences ([ARENA.md](ARENA.md)). They had 12 provinces per player instead of 16,
  no choice between candidates and an older generator, so we cannot say which of these made the difference.
- Computer players on normal, Middle Age land nations, 25 turns. Sea and cave starts were not tested.

To test the score itself, worlds would have to differ more on purpose, for example with the fairness setting at 0.

## Notes on the run

- 4 of 192 attempts ended early and were replayed. The cause was the parked human seat dying, since fixed.
- "Border length with rivals" gives tied provinces to the lower-numbered player, so it differs a little between twins.
- One rotation per world leaves each start with 4 to 6 games, so nothing is said about single worlds.
- The scripts, the fingerprints and the full numbers are in `scripts/balance_study/`.

---

# Does our balance score predict real games? The plan, written before the games

Registered 22 December 2026, before any of these games was played. Code: commit 8bb2a2c, frozen.

## Worlds
30 ordinary worlds: `forge()` with default settings, so the best of 6 candidates, and no realms. Ten each with 4, 5 and
6 players (seeds 1100-1109, 1200-1209, 1300-1309). 8 twin worlds as a control: same settings with `symmetry="twin"`
(4 players: 1400-1404, 6 players: 1500-1502). Every map and its predictions are fingerprinted. None is swapped later.

## Games
25 turns, normal computer players, random Middle Age land nations picked by the world's seed. Each world gets one full
rotation: as many games as players, each nation once on each start. That is 150 + 38 = 188 games.
**Why this many.** One rotation is the least that cancels nation strength, and more worlds teach more than more games per
world. In simulations using the noise of our earlier games (about 36% per player per game), if a prediction really tracks
start strength at r = 0.6, all 30 worlds show it 95% of the time or more and the held-out half alone about 80%. At r = 0.4
the held-out half would miss it about half the time, so a miss there would not prove there is nothing.
A game that ends early is replayed, up to 3 tries. A world still missing a game is left out and named.
Nobody looks at results until all games are played.

## Outcome
**Strength**: the mean of income and provinces over the last five turns, each as % above or below the game's average.
Secondary: income alone, provinces alone, and survival (still holding land on the last turn).

## Predictors, per start
Our score (`standing`) and its parts: ring gold, ring resources, territory value, opening simulation, throne access.
Others: early room, territory by travel time, distance to nearest rival, mean distance to rivals, rivals bordering,
border length with rivals, distance to nearest throne. Starts are compared only within their own map.

## Tests
1. **Main test.** Does our score track strength over all 30 worlds? Two-sided at 5%, by shuffling results within worlds.
2. **Learn on half, check on the other half.** Learn on odd seeds: the single best predictor, and a ridge blend of all 13.
   Check both on even seeds, one-sided in the learned direction, at 2.5% each because there are two.
3. **Is there unfairness to explain?** The spread of start effects against the spread noise alone gives. On twin worlds,
   differences inside a pair of identical starts must match our noise figure, or the noise figure is wrong.
All 13 predictors are also reported over all worlds, corrected for trying 13. That table alone changes nothing.

## What happens next
Only if something in test 2 holds do we propose new weights or a new fairness step. Those must then make starts more even
on fresh worlds before they are kept. If nothing holds, the weights stay as they are and we say so.
