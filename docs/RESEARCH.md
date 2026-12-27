# Research notes

What we learned about Dominions 6 maps before and while building the forge, and how sure we are.
Researched on 22 December 2026 by reading public documentation, source code and forum posts.

**Confidence marks:** **[doc]** Illwinter's own manuals. **[code]** read in another tool's source or a published
map file. **[wiki]** or **[player]** community sources. **[ours]** our judgement or measurement.
Most web pages were read through a summarising fetcher, so check any single constant before relying on it.

**The big caveat: nobody publishes win rates by starting position.** Every balance threshold here, and in every tool
we looked at, is a design convention. Our scores say "this map follows the conventions well", not "each player has an
equal chance of winning". Our own test against 188 real AI games found default maps
nearly even on average, and no sign that the score predicts which starts do better ([BALANCE_TEST.md](BALANCE_TEST.md)).

## 1. Existing generators

| Tool | Approach | Worth learning from | Limits |
|---|---|---|---|
| **MapNuke** (GPL-3) | Hand-made grid layouts per player count, then terrain, then art | Exact capital neighbour counts; terrain as quotas rather than dice; valuable provinces dealt out in turn; every cave region has two entrances | Fixed layouts, no seed or balance report found, thrones cannot go in caves |
| **DreamAtlas** (MIT) | Equal player-contact graph first, then regions on a torus | Homeland, borderland and throne regions; borderland theme taken from both neighbours | No distance check on thrones, no balance report found |
| **Pantokrator Atlas** (0BSD) | Seeded generator with a large test suite | Fixed and held-out evaluation seeds; publishes its own miss rate | Its docs say the score ignores rivers and sailing |
| **ThymeWorld** (source not published) | Tunable fairness weights | Thrones contested by exactly two players; named frontier shapes | Closed, so ideas only |
| **Cartographic Revision** (closed) | Distorted grid | Rivers and mountains radiate from starts, cutting expansion into slices | Can fail to fill a capital ring |
| **dom6-simple-map-editor** (MIT) | Editor, plus a generator resembling the built-in one | World-shape presets; best public view of vanilla behaviour | Little sign of a fairness step |
| **The game's own generator** | Height field, random provinces, independent dice | Easy and varied | Players report uneven starts and too much water |

What we saw nobody do, and so aim for: scoring with real movement costs, naming the worst-off player and why, a
separate measure of *interest*, and believable geography fitted around fair starts.

**Licensing.** MapNuke's code and nation data are GPL-3, so nothing is copied from it. DreamAtlas and the simple map
editor are MIT and need attribution if anything is reused. Facts and general ideas are used freely, in our own words.

## 2. What makes a map balanced

**Size and thrones**
- About 15 provinces per player is the common multiplayer choice. Blitz layouts use 10-14, long games 20 or more. [player, code]
- Roughly one throne per player, with about half needed to win. Thrones stay out of capital rings. [wiki, code]

**The capital ring**
- Five neighbours is standard, four for underground starts, six for a few coastal nations. [code]
- A typical land ring is two forests and a plains or the reverse. Swamp and waste appear only for nations that want them. [code]
- Rings must not be shared between rivals. Capital borders carry no river, pass or cliff. [code]
- A fort draws resources from its neighbours, but not between land and sea, so a sea province in a land ring is mostly wasted. [player]

**Space**
- Capitals should be at least 3 provinces apart, and 4 or more at normal sizes. [ours, agreeing with other tools]
- Players want similar room, a similar number of rivals (3-5) and similar access to thrones. [code, ours]
- Wraparound removes corner starts, which players consider an advantage. [wiki]

**Borders**
- A river is closed if *either* bank is not cold. A mountain pass is closed if *either* side is cold. They open in
  opposite seasons, so a province whose only exits are rivers and passes can be sealed. [wiki]

**Sea and cave nations**
- They need their own space but not a private world. MapNuke gives a sea nation about 10 water provinces at 16 per player. [code, our arithmetic]
- Too much water is a recurring complaint, and MapNuke cut its water share several times. [code changelog]
- One player's count from a 20-player game had cave nations out-earning the surface. A later patch cut cave population. [one player]

**Terrain values** live in `pforge/core/economy.py`. They are Dominions 5 multipliers adjusted toward Dominions 6's
wording. **They have not been measured in the game.**

## 3. Format facts that matter

- A map is a folder holding a `.map` text file and an image with the same base name. [doc]
- Each province is one pure white pixel (255,255,255). [doc] Numbering runs from the bottom row up, left to right. [code; the manual does not say]
- Terrain is a bit mask that differs from Dominions 5: mountains are 2^23, good throne 2^25, good start 2^26, cave wall 2^36. [doc]
- Borders: 0 normal, 1 pass, 2 river, 4 impassable, 8 road. [doc] Bridge (16) and the mountain look (32) come from other tools. [code]
- Extra planes are separate files ending `_plane2` and so on, joined by matching `#gate` numbers. [doc]
- Deep without sea, and sea combined with a river, are invalid since 6.18. [patch notes; we read "river" as the freshwater bit]

Still to confirm in the game: province numbering order, `#pb` row direction, bridge behaviour, and terrain values.

## 4. How we score

`pforge.evaluate.evaluate(world)` gives two separate 0-100 scores plus a list of hard failures.

**Balance** covers capital rings, territory, thrones, topology, sea and cave needs, and a **simulated opening**. The
simulation plays 12 turns of peaceful expansion with identical greedy players, averaged over up to four turn orders. It is
a cross-check for things static counts miss, and has no combat, magic or nation differences. 30% of the balance score
rests on the single worst-off player, because an average can hide one bad start.

**Interest** covers chokepoints, varied frontiers, alternative routes, contested thrones, coherent regions, landmarks,
and homelands that differ in character while matching in worth. Shuffling terrain at random *lowers* it, and so does
making both halves of the map identical.

**Hard failures** (shared rings, sealed capitals, thrones in rings and so on) cap balance at 40.

Distances use half-step movement costs, with extra for rivers, passes and shorelines. The extras are our estimates.

`Report.total` (65% balance, 35% interest) exists only to choose between candidate maps.

## 5. What the first survey showed

344 worlds, one candidate each, so no cherry-picking: 0 crashes, 0 hard failures.

| | 5th percentile | Median | 95th percentile |
|---|---|---|---|
| Balance | 55 | 73 | 87 |
| Interest | 55 | 69 | 80 |

These figures describe the generator on the day of the survey. Rerun `python scripts/survey.py` for current ones.

- **Uneven territory size is the main limit on balance.** Typical spread is 13% between players. Terrain swapping cannot fix it, because it comes from where capitals and seas fall.
- **The fairness setting helps up to a point.** Over 40 seeds, turning it from 0 to 1 raised mean balance from 66.6 to 72.4. At 3 it was 69.6, which is not a clear difference from 1.
- **Sea and cave nations get poor throne access**, often 35-65% of par, because few or no thrones are placed in their realm.
- **Mixed sea and cave games score worst** (median balance 47). Those nations also tend to get more home territory than the convention suggests.
- Expect lower balance with more players: the more starts there are, the unluckier the unluckiest one is.

## Sources

Official: [map manual](https://www.illwinter.com/dom6/dom6mapman.pdf), [file formats](https://www.illwinter.com/dom6/dom6fileformats.pdf),
[Dominions 5 technical manual](https://www.illwinter.com/dom5/techmanual.html).

Community: [map movement](https://illwiki.com/dom5/dom6/map-movement), [province attributes](https://illwiki.com/dom5/dom6/province-attributes),
[population](https://illwiki.com/dom5/dom6/population), [thrones](https://illwiki.com/dom5/dom6/thrones),
[patch notes](https://illwiki.com/dom5/dom6/patchnotes), [Dominions 5 maps](https://illwiki.com/dom5/maps),
[fort resources thread](https://steamcommunity.com/app/2511500/discussions/0/4139439249275815486),
[cave income thread](https://steamcommunity.com/app/2511500/discussions/0/6811212011865949008).

Tools: [MapNuke](https://github.com/nuke-haus/mapnuke), [DreamAtlas](https://github.com/DreamTlaloc/DreamAtlas),
[Pantokrator Atlas](https://github.com/The-LoneGunman/TLGs-Dom6-Map-Maker), [ThymeWorld](https://github.com/DrThyme/ThymeWorld),
[dom6-simple-map-editor](https://github.com/PKozdra/dom6-simple-map-editor),
[Cartographic Revision](https://corbeau.itch.io/cartographic-revision) and its [design notes](https://itch.io/devlog/2142/looking-back.amp).

Not reached: Reddit, several Steam guides, Something Awful directly, and Dominions 6's main manual.
