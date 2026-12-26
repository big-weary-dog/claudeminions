# What a player knows and can do each turn

A checklist for writing AI players that play fair. It lists everything a person at the screen can see and order in a
Dominions 6 turn, and says where our code stands on each.

- ✅ our players have it, and it was checked by hosting real turns or against the host's own records
- 🔶 written the way the game's program describes it, but we have not seen it happen in a hosted turn
- ⬜ a person has it, our players do not
- ⛔ it is in the turn file, but a person cannot see it, so our players are never given it

The lists come from the game's own help pages and the
[Dominions 6 manual](https://www.illwinter.com/dom6/dom6manual.pdf) (orders p. 50–55, scouting p. 30, province defence
p. 29), with the turn habits from [illwiki](https://illwiki.com/dom5/good-turn-habits), which are for Dominions 5.

## Where fair information comes from

A player is given only what the game's window would show. **The turn file holds more than that**, so reading it freely is
cheating without meaning to. `pforge/players/sight.py` is the only door.

As far as possible the game itself decides, not our reading of the rules:

| What | Who decides what you may see |
|---|---|
| Which provinces are scouted, how reliably, how many units and of what kind | **The game.** It writes a report for each into the turn file |
| Events, battles, letters, research, proclamations | **The game.** The same messages a person reads |
| Rivals' scores | **The game.** With score graphs off it writes zeros for everyone else |
| Known magic sites and thrones | **The game.** Undiscovered sites are not in the file |
| Prices, spells, items, who may do which order | **The game.** Read from the installed program |
| What else a seen province shows (its owner, fort, population) | Our filter, from the table on p. 30 of the manual |
| Enchantments elsewhere | Our filter: your own, those on your land, and those over the whole world |

We compared the manual's border rule with the game's reports in 61 turn files. All 634 provinces the game reported fit the
rule, but after the first turn the rule also marked nine that the game did not report. So the game's list is what we use.
The first turn has no reports yet, so only there the owners next door come from the rule.

The game cannot be asked directly: its text mode refuses to open a player's turn.

| How you see a province | What the manual says it shows | What our players get |
|---|---|---|
| You own it | Everything; owner and rough army size next door | ✅ all of `Report` for your own, `Report.holder` and `Report.scouted` next door |
| Your dominion covers it | Owner, income, temperature | ✅ `Report.holder`, `Report.population`, `Report.resources`, `Report.strength` |
| A scout or any commander is there | Owner, army, fort building, history | ✅ `Report.holder`, `Report.scouted`, `Report.fort`, `Report.building`; ⬜ history |
| A priest is there | As a scout, plus dominion | ✅ also `Report.faith`, `Report.strength` |
| A spy is there | As a scout, plus income, supplies, sites, unrest, defence | ✅ also `Report.population`, `Report.resources`, `Report.unrest`, `Report.defence`, `Report.lab`, `Report.temple`, `Report.sites`; ⬜ supplies |
| You scry on it | Nearly everything | ✅ `Report.scouted` if the game reports it; ⬜ the rest |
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
| ✅ | The map: neighbours, names, impassable land, rivers and passes | `View.links`, `View.names`, `View.blocked`, `View.borders` |
| ✅ | Your battles, blow by blow | `learn(me, battles, refused)` |
| ✅ | Size and make-up of armies next door ("about 50 units, mainly archers") | `Report.scouted` |
| ✅ | Events, letters, results of orders | `View.news` |
| ✅ | Your income in gold, gems and slaves, after upkeep | `View.scores` |
| ✅ | Score graphs, if the game has them on | `View.scores` |
| ✅ | Magic sites and thrones you know of | `Report.sites`, `Report.throne` |
| ✅ | Magic items, in the laboratory and on commanders | `OrderFile.treasury`, `OrderFile.worn` |
| ✅ | Magic paths, gems carried, experience, afflictions | `OrderFile.levels`, `OrderFile.carried`, `OrderFile.experience`, `OrderFile.afflictions` |
| ✅ | Spells and rituals learned, with their costs | `OrderFile.spells`, `OrderFile.rituals` |
| ✅ | Mercenaries for hire, who employs them and for how long | `View.companies` |
| ✅ | Lasting enchantments | `View.enchantments` |
| ✅ | Treaties and wars with other nations | `View.treaties` |
| ✅ | Which orders a commander may be given | `OrderFile.why_not` |
| 🔶 | Resources and recruitment points for the month | `means` in `ask/means.py`, and `left this month` in the options. Not in the file, so estimated by the game's rules |
| ⬜ | Supplies | the game works these out on screen; they are not in the file |
| ✅ | Hall of fame, names of the other gods | `View.fame`, `View.gods` |
| ⬜ | Other gods' titles and forms | |

## Orders

### For the nation

| | Order | Our players |
|---|---|---|
| ✅ | Recruit commanders and troops, locals in conquered provinces included | `OrderFile.hire`, `Report.people` |
| ✅ | Raise province defence | `OrderFile.defend` |
| ✅ | Choose what to research | `OrderFile.study` |
| ✅ | Queue several research goals | `OrderFile.study`, `OrderFile.study_plan` |
| ✅ | Take units out of the queue | `OrderFile.unhire` |
| ✅ | Bid for mercenaries, withdraw a bid | `OrderFile.bid`, `OrderFile.bids` |
| ✅ | Messages, with gold, gems or an item | `OrderFile.message` |
| ✅ | Offer peace, declare war | `OrderFile.offer_peace`, `OrderFile.declare_war` |
| ✅ | Answer a peace offer | `OrderFile.answer_peace` (two of our own players made peace this way) |
| ✅ | Alchemy | `OrderFile.transmute`; 🔶 `OrderFile.make_gems` |
| ✅ | Hand gems and items to commanders and take items back | `OrderFile.give_gems`, `OrderFile.equip`, `OrderFile.unequip` |
| ⬜ | Repeat recruitment, items for a mount | a player can simply hire again each turn |

### For a commander

| | Order | Our players |
|---|---|---|
| ✅ | Move or attack | `OrderFile.order` with `MOVE` |
| ✅ | Defend (the default) | `DEFEND` |
| ✅ | Hide, or sneak to another province | `HIDE`, with the province as target |
| ✅ | Patrol | `PATROL` (took unrest from 4 to 0) |
| ✅ | Move and patrol | `MOVE_AND_PATROL` (turned into a patrol; not tried over a distance) |
| ✅ | Pillage | `PILLAGE` |
| ✅ | Research | `RESEARCH` |
| ✅ | Search for magic sites | `OrderFile.search` |
| ✅ | Preach | `OrderFile.preach` |
| ✅ | Become prophet | `PROPHET` |
| ✅ | Build a laboratory, temple or fort, or enlarge a fort | `OrderFile.build` |
| ✅ | Demolish a fort | `DEMOLISH` |
| ✅ | Cast a ritual | `OrderFile.cast`; 🔶 every month |
| ✅ | Forge an item, once or every month | `OrderFile.forge` |
| ✅ | Empower a mage | `OrderFile.empower` |
| ✅ | Claim a throne | `CLAIM_THRONE` (the ascension points went from 0 to 1) |
| ✅ | Storm a fort | `STORM` (captured one) |
| ✅ | Attack the province you hide in | `ATTACK_HERE`, `SNEAK_AND_ATTACK` |
| ✅ | Assassinate, seduce, corrupt | `ASSASSINATE`, `SEDUCE`, `CORRUPT` |
| ✅ | Infiltrate, relinquish a province | `INFILTRATE`, `GIVE_PROVINCE` (the game carried them out and reported they failed there) |
| ✅ | Blood hunt, raid, search every month | `BLOOD_HUNT` (9 slaves), `RAID`, `SEARCH_ON` |
| ✅ | Raise the dead, summon allies, take slaves, breed serpents | `RAISE_GHOULS`, `RAISE_WARRIORS`, `SUMMON_ALLIES`, `TAKE_SLAVES`, `TRAIN_MONSTER` (new units appeared) |
| ✅ | Heal, demolish a laboratory or temple | `HEAL`, `DEMOLISH_LAB`, `DEMOLISH_TEMPLE` |
| 🔶 | Orders the game accepted without complaint, but whose effect we did not see | `UPRISING`, `SPREAD_PLAGUE`, `CULTIVATE_PEARLS`, `COLLECT_CARCASSES`, `CALL_SUPAYAS`, `CALL_GOD`, `DISPEL`, `RECRUIT`, `WAIT`, `HIDE_AND_WAIT`, `PREACH_HERESY`, `COMMUNION`, `REANIMATE`, `RAISE_SOULLESS`, `RAISE_HORSEMEN`, `RAISE_LICTORS`, `BREAK_SIEGE` |
| ✅ | Lure, sacrifice blood slaves | `LURE` (tried and failed to lure two commanders), `SACRIFICE` (slaves were used up) |
| 🔶 | Orders the game turned down where we tried them | `UNIFY`, `FETCH_MOUNT` |
| 🔶 | Accepted while hidden abroad, no effect seen in two months | `HIDE_AND_PREACH` |
| 🔶 | Orders nobody in our tests could give | `DEATH_MATCH`, `ENTER_SITE`, event choices |

### Armies

| | Order | Our players |
|---|---|---|
| ✅ | Put garrison troops under a commander | `OrderFile.assign` |
| ✅ | Several squads, moving troops between commanders | `OrderFile.join`, `OrderFile.release`, `OrderFile.squads` |
| ✅ | Squad orders and targets, formations, places on the field | `OrderFile.deploy` |
| ✅ | Commander's place and general battle order | `OrderFile.stand` |
| ✅ | Commander scripts: up to five set actions | `OrderFile.script` |

## Paying and permission

The game does **not** check two things when it hosts, so our code does:

- **Prices.** `OrderFile` always takes the real price. A laboratory or temple is 600 gold, a new fort 1,000 and each step up 600
  (for Middle Age Ulm). Defence costs each level's own number, and the first is free. The game's cheat check reports
  unexplained gold to the exact coin, which is how the building prices were confirmed.
- **A known gap.** The game refused to
  let the Carrion Centaurs of Asphodel preach, although they are priests. We do not know the rule, so `Match` remembers such refusals.
- **Who can do it.** A plain soldier's order to build a temple went through. The manual says a temple needs a priest and
  a laboratory needs a mage. `OrderFile.why_not` holds the conditions the game's own menu uses, and
  `OrderFile.do` and the paid orders go through it. The plain `OrderFile.order` does not check. When a test order broke one, the host's log said so by name ("invalid host_order").

`tests/test_players.py` checks that everything marked ✅ here really exists in the code, and that nothing hidden gets
through.
