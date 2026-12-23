# What a player knows and can do each turn

A checklist for writing AI players that play fair. It lists everything a person at the screen can see and order in a
Dominions 6 turn, and says where our code stands on each.

- ✅ our players have it, and it was checked by hosting real turns or against the host's own records
- ⬜ a person has it, our players do not yet
- ⛔ it is in the turn file, but a person cannot see it, so our players are never given it

The lists come from the game's own help pages and the
[Dominions 6 manual](https://www.illwinter.com/dom6/dom6manual.pdf) (orders p. 50–55, scouting p. 30, province defence
p. 29), with the turn habits from [illwiki](https://illwiki.com/dom5/good-turn-habits), which are for Dominions 5.

## The rule for fair information

A player is given only what the game's window would show. **The turn file holds more than that**, so reading it freely is
cheating without meaning to. `pforge/players/sight.py` is the only door: it hands out a `Report` for each province and
leaves out what the player has not earned.

| How you see a province | What the manual says it shows | What our players get |
|---|---|---|
| You own it | Everything; owner and rough army size next door | ✅ all of `Report` for your own, `Report.holder` next door |
| Your dominion covers it | Owner, income, temperature | ✅ `Report.holder`, `Report.population`, `Report.resources`, `Report.strength` |
| A scout or any commander is there | Owner, army, fort building, history | ✅ `Report.holder`, `Report.fort`, `Report.building`; ⬜ the rest |
| A priest is there | As a scout, plus dominion | ⬜ counts as any commander |
| A spy is there | As a scout, plus income, supplies, sites, unrest, defence | ⬜ counts as any commander |
| You scry on it | Nearly everything | ⬜ |
| None of these | Only what is drawn on the map | ✅ nothing, `Report.seen` is empty |

### In the file, but not fair

Found by comparing our own turn files with the host's records of the same games.

- ⛔ Every rival's exact treasury, before and after they spent it. It matched the host's log to the coin.
- ⛔ Which province each rival's capital is.
- ⛔ Where pretenders and some famous commanders are, and mercenary companies with every soldier.
- ⛔ Population, resources and similar figures for provinces you cannot see into.
- ⛔ A neighbour's exact province defence and buildings.
- ⛔ The host's file (`ftherlnd`), other players' turn files, and battles you were not part of. The host's log is used
  only for your own battles, which a person can watch as replays, and for hires the game refused.

Our example player used to break this rule: it counted mercenaries and pretenders anywhere on the map, and knew some
owners it could not see. Both are gone. Now, over a 26-turn game, all 491 owners it was shown were right, and 3,331 times
it was correctly told nothing.

The game's built-in AI does get extra: the manual says it knows who owns every province without scouting.

## Information

| | A person sees | Our players |
|---|---|---|
| ✅ | Turn number, own nation, treasury | `OrderFile.turn`, `OrderFile.nation`, `OrderFile.gold` |
| ✅ | Own provinces and what is queued there | `OrderFile.provinces` |
| ✅ | Population, resources, unrest | `Report.population`, `Report.resources`, `Report.unrest` |
| ✅ | Province defence | `Report.defence` |
| ✅ | Laboratory, temple, fort, and a fort going up | `Report.lab`, `Report.temple`, `Report.fort`, `Report.building`, `Report.months` |
| ✅ | Whether an enemy holds the fort in your province | `Report.fort_holder` |
| ✅ | Dominion strength and scales | `Report.faith`, `Report.strength`, `Report.scales` |
| ✅ | Own commanders, troops, health, squads, current orders | `OrderFile.commanders`, `OrderFile.units`, `OrderFile.army` |
| ✅ | Gems of each kind (earth was checked on screen, the others follow the game's order) | `OrderFile.gems` |
| ✅ | Research levels and what is being studied | `OrderFile.research`, `OrderFile.studying` |
| ✅ | The map: neighbours, names, impassable land | `View.links`, `View.names`, `View.blocked` |
| ✅ | Your battles, blow by blow | `learn(me, battles, refused)` |
| ⬜ | Rough size and make-up of armies next door ("about 50 units, mainly archers") | not found in the file yet |
| ⬜ | Messages and events | the text is scrambled in a way we have not worked out |
| ⬜ | Income, upkeep, supplies, recruitment points | |
| ⬜ | Magic items, magic sites, magic paths, experience, afflictions | |
| ⬜ | Thrones, hall of fame, pretenders, global enchantments (public screens) | |
| ⬜ | Score graphs, if the game has them on | |
| ⬜ | Mercenaries for hire and who won the last bids | |

## Orders

### For the nation

| | Order | Our players |
|---|---|---|
| ✅ | Recruit commanders and troops | `OrderFile.hire` |
| ✅ | Raise province defence | `OrderFile.defend` |
| ✅ | Choose what to research | `OrderFile.study` |
| ⬜ | Queue several research goals | |
| ⬜ | Repeat recruitment, take units out of the queue | |
| ⬜ | Bid for mercenaries | |
| ⬜ | Messages, treaties, gifts of gold, gems and items | |
| ⬜ | Alchemy, moving gems and items to and from commanders | |

### For a commander

| | Order | Our players |
|---|---|---|
| ✅ | Move or attack | `OrderFile.order` with `MOVE` |
| ✅ | Defend (the default) | `DEFEND` |
| ✅ | Hide or sneak | `HIDE` for staying hidden; sneaking to another province is untested |
| ✅ | Patrol | `PATROL` (took unrest from 4 to 0) |
| ✅ | Move and patrol | `MOVE_AND_PATROL` (turned into a patrol; not tried over a distance) |
| ✅ | Pillage | `PILLAGE` |
| ✅ | Research | `RESEARCH` |
| ✅ | Search for magic sites | `OrderFile.search` |
| ✅ | Preach | `OrderFile.preach` |
| ✅ | Become prophet | `PROPHET` |
| ✅ | Build a laboratory, temple or fort, or enlarge a fort | `OrderFile.build` |
| ✅ | Demolish a fort | `DEMOLISH` |
| ⬜ | Cast a ritual, monthly ritual | |
| ⬜ | Forge an item, monthly forging, empower | |
| ⬜ | Claim a throne | |
| ⬜ | Siege: maintain, storm, break | |
| ⬜ | Blood hunt, blood sacrifice, call god | |
| ⬜ | Assassinate, seduce, corrupt, lure, instil uprising, infiltrate, attack current province | |
| ⬜ | Raid, reanimate, contact allies, capture slaves, shape change, claim a mount, relinquish a province | |

### Armies

| | Order | Our players |
|---|---|---|
| ✅ | Put garrison troops under a commander | `OrderFile.assign` |
| ⬜ | Several squads, moving troops between commanders | |
| ⬜ | Squad orders: attack, fire, hold and attack, hold and fire, guard commander, retreat, and their targets | |
| ⬜ | Commander scripts: up to five set actions, then a general order | |
| ⬜ | Places on the battlefield, and formations: box, line, double line, sparse line, skirmish | |

## Paying and permission

The game does **not** check two things when it hosts, so our code does:

- **Prices.** `OrderFile` always takes the real price. A laboratory or temple is 600 gold, a new fort 1,000 and each step up 600
  (for Middle Age Ulm). Defence costs each level's own number, and the first is free. The game's cheat check reports
  unexplained gold to the exact coin, which is how the building prices were confirmed.
- **Who can do it.** A plain soldier's order to build a temple went through. The manual says a temple needs a priest and
  a laboratory needs a mage, so `OrderFile.build`, `OrderFile.preach` and `OrderFile.search` refuse anyone else.

`tests/test_players.py` checks that everything marked ✅ here really exists in the code, and that nothing hidden gets
through.
