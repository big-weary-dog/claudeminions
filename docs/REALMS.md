# Realms beyond

A realm is an extra plane that changes how the war is played. Tick one or more under **Realms** in the app, or:

```
forge.bat forge --players 6 --realms hell,void --realm-danger deadly --realm-depth wild
```

| Realm | What it is for |
|---|---|
| Hell (`hell`) | A place to hold. Few ways in, richer and better guarded towards the middle, with infernal sites and sometimes a throne at its heart. |
| The Void (`void`) | A gamble. Poor islands among the stars that link far-apart places. The more a path saves, the worse what waits on it. |
| The Otherworld (`otherworld`) | A gentler place to hold, with good land and lighter guards, worth an early expedition. |
| The High Winds (`sky`) | A crossing with land worth keeping, and stronger guards than the void. |

The Void and the High Winds are islands. Armies cross only where a bridge is painted; the gulf between the others cannot be passed on foot. Gold in the ground marks the richest provinces.

Every map gets its own version. The forge rolls the outline, ways in, guardians, sites, terrain, colours, names and twists from the map's seed. Nothing is looked up online.

- **Danger** (`uneasy`, `deadly`, `doomed`) sets how strong the guardians are.
- **Variety** (`subtle`, `rich`, `wild`) sets how far a realm strays from its middle: no twist, one twist, or two.

## In the game

On the Create World screen, set **Underground Layout** to **None**, or the game adds a random cave plane of its own. The option's wording comes from the game's files; nobody has yet looked at that screen with one of these maps loaded.

The game also adds a small plane called "The Void" to every game, for one of its spells. That one is not ours.

## Can I recruit imps?

Not with gold. A map cannot make a province sell a chosen creature; that takes a mod.

What a map can do is place the game's own magic sites. At the Tower of the Devil's Bride, a Blood mage who enters the site can summon imps. Other sites do the same for devils, fiends of darkness and magma children, and a few, such as the Blood Keep, sell troops or mages for gold. Hell uses all of these.

A small optional mod could add a site that sells imps for gold, horror attacks on armies crossing the void, and new site names and pictures. None of that exists yet.

## What we know

**Confirmed in Dominions 6.40**

- Maps with one to four realms, with and without the underworld, load and host. Six different ones each ran three turns.
- All 174 guardian leaders on those six maps were still in the save, under the names we gave them. Names are cut at 35 letters.
- In a separate check, the guardian creatures and every site in the ingredient list were created as written.
- Unique creatures exist once per game. A second copy moves the first, so the ingredient list leaves them out.
- The game still adds random sites of its own to realm provinces.

**Assumed**

- **Guardian strength is an estimate**, counted in ordinary heavy infantry. Computer players have tested it, people have not. See "Guardians in real wars" below.
- Summoning at sites works as the site descriptions say. Nobody has done it in play.
- A throne inside a realm behaves like any other.
- Which ordinary troops realm provinces offer is the game's choice, and we have not checked it.

**Not possible with a map alone**

- Selling chosen creatures for gold, random attacks on passing armies, or new sites.

## Fairness

Gates are picked from measured marching distances, whatever a recipe says. All ways into a realm have the same guards. If no fair place exists for the gates, the realm is left out and the forge says so.

Measured on 100 mixed maps of 2 to 10 players, each asked for all four realms:

| | Hell | Void | Otherworld | High Winds |
|---|---|---|---|---|
| Maps where it fitted | 100 | 100 | 99 | 86 |
| Gap between nearest and furthest nation, typical | 0.9 | 0.7 | 0.9 | 1.2 |
| Largest gap | 2.2 | 2.7 | 2.9 | 3.1 |

Gaps are in marches across plains. The High Winds go last, so they lose out when space is short.

On those maps the best void crossing took about 5.6 marches where the road took 12. 550 of 568 nations saved at least half a march from their own nearest gate.

The balance and interest scores for the everyday world ignore realms. Realms have their own lines in the report.

The underworld stays a separate setting, because cave nations start there. Nobody starts in a realm.

## Guardians in real wars

The game's computer players fought 18 wars of up to 40 turns on four-player maps with all four realms. The first twelve used four worlds, each at all three danger levels. After them we corrected three creatures (imps and Storm Demons were tougher than we thought, Will o' the Wisps weaker) and a fault that left large hosts too small. Six more wars, on two of those worlds, checked the result.

**Does the estimate predict fights?** After the corrections, by attacking soldiers per point of guard:

| Soldiers per point | Attacker won |
|---|---|
| About half or less | 1 of 13 |
| About equal | 8 of 13 |
| About double or more | 15 of 16 |

**Do the computer players go in?** Each war counts once for each realm on its map.

| Danger | Realms never attacked | Fights with guards won, first 12 wars | Last 6 wars |
|---|---|---|---|
| Uneasy | 12 of 24 | 29 of 46 | 15 of 22 |
| Deadly | 11 of 24 | 17 of 21 | 8 of 12 |
| Doomed | 18 of 24 | 4 of 16 | 1 of 8 |

- The first attack usually came between turns 13 and 40. Three came by turn 10, all at hell in the first 12 wars. One of those worked.
- Every realm was entered in some wars and left alone in others. The Otherworld was never attacked at doomed.

**What this can tell you:** whether the guards are roughly as strong as intended, that doomed really is harder, and that computer players mostly leave realms alone until the middle of the war.

**What it cannot tell you:**

- How people will do. Computer players choose fights on numbers, and use spells, tactics and scouting poorly. A good player should break in earlier and with fewer losses.
- Whether the shortcuts and sites are worth it. Computer players do not plan around them.
- How much the right troops matter. Heads are a crude measure: on turn 5, nine elephants trampled 60 imps.
- How different uneasy and deadly feel. Computer players entered realms about equally often at both, and picked only fights they liked.
- Exact odds. The first table rests on the 42 fights of the last six wars.

## Your own realm

Put a recipe in **Realm recipe** under Advanced, or save it as `plugins/realms/my_realm.json` and restart the forge. The shortest recipe changes an existing realm:

```json
{
  "based_on": "hell",
  "label": "The Drowned Hell",
  "help": "Hell after the flood.",
  "gulf": "water",
  "terrain": {"swamp": [4, 7], "waste": [1, 3], "highland": [0, 2]},
  "palettes": [{"name": "brine", "ground": ["4a5a54", "2e3c3a"], "ridge": "7c8a80", "growth": "6a8a5a",
                "gulf": ["9ad0c0", "2a6a70", "08202c"], "glow": "7affd0", "light": "e0fff4"}],
  "story": ["The sea broke into {name}, and {host} learned to swim."]
}
```

Without `based_on`, every entry below is needed.

| Entry | Meaning |
|---|---|
| `label`, `help` | Name in the menu, and one sentence about it |
| `role` | `hold` or `crossing` |
| `size` | Share of the surface's provinces, 0.1 to 0.6 |
| `gulf` | What lies between the land: `lava`, `stars`, `clouds`, `mist`, `water` |
| `shapes` | Weights for `rings`, `spiral`, `petals`, `wheel`, `lobes`, `maze`, `crescent`, `shards`, `loop`, `bridge` |
| `terrain` | Weight ranges for `plains`, `farm`, `forest`, `highland`, `mountain`, `swamp`, `waste` |
| `wealth` | Income compared with ordinary land, 0.05 to 1.5 |
| `guard` | Guardian strength compared with hell, 0.4 to 1.6 |
| `gates` | Weights for `doors` (one per nation), `pairs` (shared by two), `great` (one for all). Crossings always use `doors` |
| `twists` | Weights. To hold: `great_gate`, `many_doors`, `private_pockets`, `crown`, `hoards`, `barracks`. Crossings: `long_bridge`, `shattered`, `safe_harbour`, `toll_lord`, `second_doors`. Both: `civil_war` |
| `rosters` | Hosts of guardians: `name`, `units`, `leaders`, optional `weight` |
| `sites` | Lists called `outer`, `inner`, `heart`, `recruit` |
| `names` | Word lists `realm`, `start`, `middle`, `end`, `adjectives`, `gate`, `heart`, `land`. `realm` may use `{root}` and `{adj}` |
| `palettes` | Six-digit colours: two `ground`, `ridge`, `growth`, three `gulf` from bright to dark, `glow`, `light`. `waste` and `farm` are optional. `ridge` colours highland and `growth` forest, so pick different hues |
| `story` | Sentences that may use `{name}`, `{host}`, `{Host}` |

A range is `[low, high]`. Creature and site names must be in `pforge/data/realms/_ingredients.json`. Mistakes are listed in plain words, and numbers outside the limits are pulled in.

## Let a chatbot write one

The forge never contacts a chatbot. Paste this into one yourself, with the contents of `_ingredients.json` under it, then paste its answer into **Realm recipe**.

```
Write a realm recipe for a Dominions 6 map generator. Theme: <YOUR IDEA HERE>.
Answer with one JSON object and nothing else. Plain ASCII, no double quotes inside texts.
Start from "based_on": "hell" (a place to hold) or "based_on": "void" (a dangerous shortcut), and add:
"label" (at most 40 letters), "help" (one sentence),
"gulf" (one of lava, stars, clouds, mist, water),
"terrain" (weight ranges like [2, 5] for plains, farm, forest, highland, mountain, swamp, waste),
"rosters" (2 to 4 objects with "name", "units" (3 to 5) and "leaders" (2 or 3)),
"sites" (lists "outer", "inner", "heart", "recruit"),
"names" (lists "start", "middle", "end" of name pieces, "adjectives", "land", each with 8 or more entries),
"palettes" (2 objects with "name", "ground" (2 colours), "ridge", "growth", "gulf" (3 colours, bright to dark), "glow", "light"; colours like "ff8040"),
"story" (2 sentences that use {name} and {host}).
Only use creature names from "units" and site names from "sites" in the list below, spelled exactly.
```