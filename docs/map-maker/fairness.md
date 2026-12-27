# Fairness

**Nobody publishes win rates by starting position.** Every balance threshold here, and in every tool we looked at, is a
design convention. A score says "this map follows the conventions well", not "each player has an equal chance of winning".

## What makes a map balanced

Marks: **[doc]** the game maker's manuals, **[code]** another tool's source or a published map, **[wiki]** and **[player]**
community sources, **[ours]** our own judgement. The web pages were read through a summarising fetcher, so check a constant
before relying on it.

- About 15 provinces per player is common in multiplayer; blitz uses 10-14, long games 20 or more. [player, code]
- Roughly one throne per player, about half needed to win, and none in capital rings. [wiki, code]
- A capital ring has five neighbours, four underground, six for a few coastal nations. A land ring is typically two forests
  and a plains, or the reverse. Swamp and waste appear only for nations that want them. [code]
- Rivals do not share ring provinces. Capital borders have no river, pass or cliff. [code]
- A fort draws resources from neighbours, but not between land and sea, so a sea province in a land ring is mostly wasted. [player]
- Capitals are at least 3 provinces apart, 4 or more at normal sizes. [ours, agreeing with other tools]
- Players want similar room, 3-5 rivals and similar access to thrones. [code, ours] Wraparound removes corner starts,
  which players consider an advantage. [wiki]
- A river is closed if either bank is not cold, a mountain pass if either side is cold. A province whose only exits are
  rivers and passes can be sealed. [wiki]
- Sea and cave nations need their own space. MapNuke gives a sea nation about 10 water provinces at 16 per player. [code,
  our arithmetic] Too much water is a common complaint. [code changelog] In one player's count of a 20-player game, cave
  nations out-earned the surface; a later patch cut cave population. [one player]

## How we score

`claudeminions.map_maker.judge.evaluate(world)` gives two scores from 0 to 100 and a list of hard failures.

- **Balance** covers capital rings, territory, thrones, topology, sea and cave needs, and a simulated opening of 12
  peaceful turns with identical greedy players, averaged over up to four turn orders. It has no combat, magic or nation
  differences. 30% of the score rests on the worst-off player.
- **Interest** covers chokepoints, varied frontiers, other routes, contested thrones, coherent regions, landmarks, and
  homelands that differ in character and match in worth.
- **Hard failures**, such as shared rings, sealed capitals or thrones in rings, cap balance at 40.

Distances use movement costs, with our own estimates for rivers, passes and shores. The best candidate is chosen by 65%
balance and 35% interest. For [land values](../dominions/game-files.md#land-values), population and resources are
measured; movement costs and magic site bonuses come from the community wiki.

## What the generator makes on its own

One survey of 344 worlds, one candidate each: 0 crashes, 0 hard failures. `python scripts/survey_maps.py` gives current figures.

| | 5th percentile | Median | 95th percentile |
|---|---|---|---|
| Balance | 55 | 73 | 87 |
| Interest | 55 | 69 | 80 |

- Uneven territory size limits balance most: typically 13% between players. Terrain swapping cannot fix it.
- Over 40 seeds, raising the fairness setting from 0 to 1 raised mean balance from 66.6 to 72.4. At 3 it was 69.6, not
  clearly different from 1.
- Sea and cave nations often get 35-65% of par throne access. Mixed sea and cave games score worst (median balance 47).
- More players means an unluckier unluckiest one.

## Does the score predict real games?

Not that we could see. The game's computer players played 188 games, none missing: 30 default worlds with 150 starts, and
8 twin worlds (identical halves) as a control. Each nation played each start of its world once, 25 turns, Middle Age land
nations. A start's strength is its income and provinces over the last five turns against the game's average. The tests
were fixed before the games.

| Test | Result | Verdict |
|---|---|---|
| Our score against strength, all 30 worlds | r = +0.09 (-0.10 to +0.27), p = 0.34 | no evidence |
| Best single predictor from half the worlds (territory value), checked on the other half | r = +0.05 (-0.18 to +0.28), p = 0.34 | does not hold |
| Blend of all 13 predictors, same check | r = +0.15 (-0.05 to +0.33), p = 0.10 | does not hold |
| Spread of start effects | 15.1% seen, 14.6% expected from noise, p = 0.29 | no clear unevenness |
| Twin control, 19 pairs of identical starts | differences 1.65 times the noise figure; 0.45 to 1.88 is normal | noise figure is plausible |

All 13 predictors over the 30 worlds. "Corrected" allows for having tried 13.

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

Against income, provinces or survival alone our score did no better (r = 0.11, 0.06 and 0.08). A map's balance score did
not track how uneven its starts turned out (rank r = -0.05, scores 85 to 99). The weights were left alone.

- **Default maps look close to fair for computer players.** Starts differed by about 4% in strength (95% interval 0 to
  10%), against swings of 33% per player per game from nations and luck. That is an average over 30 worlds and clears no
  single map.
- **It does not show that the score is useless.** The map maker had already evened out what the score measures. We planned
  for a real spread of 12% or more, so at about 4% the test could easily miss a good predictor.
- **Room is the best lead**, but no measure of it passes the correction.
- Eight earlier worlds showed bigger differences ([AI wars](../playing/ai-wars.md)). They had 12 provinces per player, not
  16, one candidate each and an older generator, so the cause is unknown.
- Sea and cave starts were not tested.

## Sources

Official: [map manual](https://www.illwinter.com/dom6/dom6mapman.pdf),
[file formats](https://www.illwinter.com/dom6/dom6fileformats.pdf),
[Dominions 5 technical manual](https://www.illwinter.com/dom5/techmanual.html).

Community: [map movement](https://illwiki.com/dom5/dom6/map-movement),
[province attributes](https://illwiki.com/dom5/dom6/province-attributes),
[population](https://illwiki.com/dom5/dom6/population), [thrones](https://illwiki.com/dom5/dom6/thrones),
[patch notes](https://illwiki.com/dom5/dom6/patchnotes), [Dominions 5 maps](https://illwiki.com/dom5/maps),
[fort resources thread](https://steamcommunity.com/app/2511500/discussions/0/4139439249275815486),
[cave income thread](https://steamcommunity.com/app/2511500/discussions/0/6811212011865949008).

Other map tools: [MapNuke](https://github.com/nuke-haus/mapnuke) (GPL-3, nothing copied),
[DreamAtlas](https://github.com/DreamTlaloc/DreamAtlas) (MIT),
[Pantokrator Atlas](https://github.com/The-LoneGunman/TLGs-Dom6-Map-Maker) (0BSD),
[ThymeWorld](https://github.com/DrThyme/ThymeWorld),
[dom6-simple-map-editor](https://github.com/PKozdra/dom6-simple-map-editor) (MIT),
[Cartographic Revision](https://corbeau.itch.io/cartographic-revision) and its
[design notes](https://itch.io/devlog/2142/looking-back.amp).
