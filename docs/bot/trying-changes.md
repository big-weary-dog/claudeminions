# Trying a change

Each decision of the bot is a **part** with named **versions**. You add a version, then play it against the usual one.

## The parts

The usual version comes first, in bold. List them with `python scripts/measure_expansion.py parts`. The code is in `claudeminions/bot/decisions/`.

| Part | Decides | Versions |
|---|---|---|
| `garrisons` | how many stand in a land | **`narrowed`**: every report so far narrows it down |
| `forecast` | odds, chance to win and cost of a fight | **`learned`**: [learned from staged fights](findings.md#a-forecast-learned-from-staged-fights), averaged over every garrison that the reports allow. `taught`: rules plus lessons from recorded fights. `raw`: rules alone |
| `plan` | which parties could take which land | **`ahead`**: also counts what the armies could take later. `together`: this attack only, by armies that meet first or that all reach the land this month. `careful`: only safe attacks early |
| `merge` | which small armies go over to the captain beside them | **`weighed`**: plans the whole month again for each merger. `none` |
| `split` | whether flyers leave behind the soldiers who walk | **`weighed`**, in the same way. `none` |
| `war` | the orders of all armies | **`plays`**: attack by attack, by `plan`, `merge`, `split`, `siege` and `onward`. `campaign`: one plan for all squads and mages together, weighed against what the rivals may do in the same month |
| `watch` | which armies stay with a threatened fort | **`enough`** |
| `fort_probes` | whether somebody looks into a rival's fort before the storm | **`one captain`**: the one whom the army misses least goes in alone and [runs at once](findings.md#one-captain-looks-into-a-fort). `nobody` |
| `siege` | what an army before a rival's fort does | **`by odds`**: storms only with a [good chance](findings.md#storming-a-fort), and calls the nearest armies until it has one. `at once`: storms when the walls are breached |
| `summoned` | who leads undead, demons and magic beings | `nobody`. **`gifted`**: whoever in the land has a gift for it, a mage if the soldiers are worth his price |
| `diving` | whether armies go under water | `never`. **`who can`**: those of whom all can breathe there |
| `rings` | whether mages get rings to lead soldiers under water | **`none`**. `divers`: while others hold sea beside our land |
| `onward` | where an army with nothing to attack goes | **`nearest`** |
| `feeding` | whether armies without a task spread over lands that [can feed them](findings.md#hunger) | **`spread`**. `crowd`: all go where they would, fed or not |
| `formation` | squads, places and orders | **`sorted`**: one squad for each role, [flyers in up to 3](findings.md#flyers-in-several-squads) |
| `recruiting` | what all the gold buys, except buildings; the first new fort too, if the gold for it is left over | **`rules`**: land by land |
| `mercenaries` | which companies to hire, and when | **`leftover`**: last of all. `worth`: first, if likely to win more land than it costs. `none`: nobody; the test games play this unless told otherwise |
| `build` | forts, laboratories, builders, savings. The first new fort stands [by a date](findings.md#the-first-new-fort-has-a-date), `first_fort` | **`circles`** |
| `study` | what to research | **`liked`** |
| `magic` | rituals and forging | **`eager`** |
| `site_search` | which mages look for magic sites, and where | **`where they stand`**: whoever is in a land with nothing to do, one look at each land, on the toss of a coin. `sent out`: up to a third of the idle mages walk to where they find the most gems for the research they miss, rare paths first |
| `distant_search` | for which paths mages look for magic sites from afar, by a ritual | **`worth it`**: only where the gems he may find are worth more than his month of study and the gems of the ritual; a path whose gems lie unused is not. `all` |
| `lone_fighters` | who is armed to take lands by himself, and where he goes | **`none`**: nobody. `armed`: up to three commanders with a body and spells for it, one new one at a time, get plate, sword, shield and what frightens the enemy, forged from gems we hold. They go only where such a fighter won 70 of 100 staged fights: rivals' lands without a known fort, army or mage, then independents without great swords. See [thugs.md](thugs.md) |
| `lone_mages` | what mages do who are attacked without an army around them | **`run away`**: they retreat, unless soldiers worth more than the mage are with him, or he is in our fort or on the attack. `fight`: they stay. Staged against 40 heavy foot or 20 knights, 20 of 20 who ran lived and 1 of 20 who stayed |
| `mage_hiring` | how many mages we hire, and what is built for them | `ceiling`: so many by the month and the number of forts. **`every fort`**: from the second year on one from each fort a month, temples and forts for more, laboratories where foreign mages know magic that ours do not, no new captain while an idle one is near, and soldiers from what is left |
| `soldier_gold` | how much of the gold may go to soldiers | **`all`**: what is not kept for a building. `foes in reach`: from the second year on only what it takes to be twice as strong as everybody whom our armies can get at; the rest is left for forts and mages |
| `battle_mages` | which mages go with the armies, their gems and what they cast | `beside`: up to two who stand beside an army and know something useful, without gems or script. **`called`**: every fight, attack or storm, calls for as many as raise its gain by more than they cost in study and in lives; the others study, and walk home for it. Three gems of each path; they choose their spells themselves, except those who would become communion slaves. `none` |
| `mage_strength` | how many times as strong its mages make an army in the odds | **`counted`**: every battle mage who stands where the army stands is as good as soldiers for 109 gold, for each level that his five best spells are above 1.7 on average, and 1.6 times that in a storm; one for each 100 gold of soldiers at most. `none` |
| `spying` | how many scouts, where they go, which rivals' forts we remember | **`next door`**: a few who wander. `far`: enough to see every land behind the border once a year. `none` |
| `errands` | scouts, priests, leaders left behind | **`household`** |
| `faith` | prophet and thrones. In month 1 whoever is not sent out becomes the prophet. The text adventure asks its player instead, from month 2 | **`free`**: nobody with an army, nor the fort builder |
| `talk` | letters, peace and war | **`moody`**. `silent`: writes nothing, makes no peace, declares no war |

Older spare versions that were tried and removed are listed in [findings.md](findings.md#versions-tried-and-removed).

A setting `name=value` picks a version of a part, or changes a number in `claudeminions/bot/bot_settings.py` or the temperament.

## Add a version

Write one function beside the others and put its name above it. Nothing else has to change.

```python
@PLAN.version("bold")
def bold(m, parties, worth_of): ...
```

A version gets the `Month`: the view, the temperament, the memory and what was decided so far. It gives orders only through `Month.do`. `Part.keeps` names what it may write into memory. A new version also needs its name in the table above, which `tests/bot/test_swappable_parts.py` checks.

## Test it

Fast tests first: `python -m pytest -q -m "not game"`. Then play it against today's bot:

```
python scripts/measure_expansion.py ab --maps out/mapnuke/nuke_? --seeds 3 4 --tag bold --b plan=together --win top=1.0 --keep mages=0.5
```

Both versions play in the same games, half the nations each, and swap in a second game from the same start. The margins are two standard errors, paired game by game. `versus bold_a bold_b` prints the result again.

- **Say the win rule before playing.** `--win top=1.0`: the gain for the top half is at least 1 and larger than its margin. `--keep mages=0.5`: mages get worse by 0.5 at most. The verdict is MET, NOT MET or CANNOT BE TOLD YET. Under 5 games nothing is told.
- **A hopeless comparison stops by itself.** With `--win`, `ab` asks after each start from the 6th on, in the order planned: if the version truly gained what is wanted, could the average over all starts still get there? When the chance is under 5%, no new games begin and the verdict is NOT MET, "stopped after 8 of 24 starts, by the rule". It never ends in MET. This costs a version that truly gains one land 1 to 2 of its about 50 chances in 100 to be MET. With 12 games side by side, a version that gains nothing plays about 11 of 12 starts, 14 of 24, or 17 of 48. `--play-all` plays every start.
- **Use the same maps and seeds** to compare. One lucky nation moves an average more than most ideas do.
- A version that changes how we treat rivals needs whole games for each side: `play --tag x --set plan=together`, the same without `--set`, then `versus`.
- The first turn of each map, seed and god is made once and kept in `out/starts`. On Linux with a C compiler the game's own dice are the same too (`dominions/fixed_dice.py`): two games are the same to the byte until the first other order, and only then luck parts them. So a game that a change never touched counts as no difference, and the first month that differs shows where the change acted. Elsewhere battles and events differ from the start. Another folder or computer draws other homes, so each game notes its first turn, and `versus` leaves out pairs that began differently.

Test games start the installed Dominions. The standard runs use [MapNuke](https://github.com/nuke-haus/mapnuke) maps in `out/mapnuke` and 18 Middle Age nations. Every nation has an imprisoned god without a blessing: he sleeps through the first year, so nobody expands with his help. Nobody hires mercenaries (`STANDARD` in `measured_game.py`): a company on offer is luck. In 60 Caelum games one version of the buyer had hired in 2 and another in 21, which blurred the comparison.

He is a middling god, as nobody puts everything into income: order 2, production 2, growth, luck and magic 0, the climate his nation likes, and dominion 6. What is left of his points stays unspent, about what a player would put into paths and a blessing. `--god imprisoned-rich` gives everybody the most income that a player may choose, only to measure what scales are worth. Results with the two are not to be compared as if they were one.

The game's menu lets a scale go 2 steps, 3 where the nation or the form is attuned to it, and only 1 where it is attuned to the other side; `pretender.limits` reads that from the game's data, because the game does not check it in a file. So Phlegra, Pyrène, Shinuyama and Nidavangr have order 1, and so do Abysia and Ashdod because of the forms their gods have. `GODS` in `dominions/pretender.py` has the lists and the reasons, and the game says which one a nation can afford. A kept first turn is named after its map and god, so other scales draw new ones.

A god of your own design goes to `Match.create` as `gods={nation: (number of the form, Build)}`. `Build.paths` holds levels all told, such as `{"earth": 5, "nature": 4}`, and `Build.blessing` the effects by the names in `pretender.blessings()`, which also tells what each needs. `cost` and `bless_points` reckon a build, all but the price of the form. A build without `cold` gets the climate the nation likes, as far as the form allows. Scales, dominion and levels that the menu does not offer are refused before the game starts, and what the game itself refuses is a `MatchError`. An effect that needs level 5 or more in a path works only while the god is awake, by the manual; our staged fights could not settle it, for even an awake god made no clear difference there.

Up to 27 December the test gods were awake, stayed at home, and had the Heat 3 of the saved god, whatever climate a nation likes. For Jotunheim that is five steps off, about a quarter of its income by the manual. Measures from before are not to be compared with later ones, and a search of `tune_bot.py` begun before needs a new `--name`. `--god awake` still plays from the old first turns.

From the evening of 27 December until 28 December the sleeping gods had scales that no player could choose: order, production, growth and magic at 3 were mostly one step too many each, and two where the nation is attuned to the other side, such as order for Abysia. Comparisons of two versions from those games still count, for both had the same gods. Their numbers of lands are flattered and are not to be set beside later ones. On 28 December `imprisoned` was for a few hours the god that is now `imprisoned-rich`, and then became the usual one. So a search of `tune_bot.py` and a half-filled book of staged fights begun before the usual god each need a new start: nothing notices it for the search, and the book is refused if it is from an older stage.

Make such maps with `python scripts/make_mapnuke_maps.py`: `nuke_a` to `nuke_f`, 6 players, 24 lands each, in seconds and without a window. It fetches MapNuke and runs its own code; the top of the script says what it needs and what is ours. `--nations 60 80 ...` makes the lands around each start suit its nation, and then only these nations play there. `--name dry --dry` makes `dry_a` to `dry_f`, the same without any water, above or in the caves.

## Run big batches

Without `--workers`, `measure_expansion.py` plays as many games side by side as the computer bears. On Linux that is three games for every four processor threads, as long as they fit into a third of the memory and into the memory limit of the program's control group (version 2), with 0.8 GB for a game and its Python. On other systems it is three hosting games at most, because more was not tried there. `DOMINIONS_GAMES=8` sets the number by hand, for all programs that start games.

Measured for twelve months on MapNuke maps with six nations and 24 lands each:

| Computer | Side by side | Games an hour | Seconds for a game | Memory in all | Threads busy with other programs |
|---|---|---|---|---|---|
| 8 cores, 16 threads, 30 GB | 9 | 430 | 67 | 7.4 GB | 1.8 |
| | **12** | **453** | 88 | 9.2 GB | 2.6 |
| | 6 | 243 | 86 | 5.1 GB | 6.2 |
| | 9 | 308 | 96 | 6.8 GB | 5.5 |
| | 12 | 246 | 163 | 9.5 GB | 10.7 |
| 6 cores, 30 GB | 4 | 71 | not known | 4.0 GB | 2.4 |
| | **6** | **100** | 201 | 4.9 GB | 2.7 |

One run of 12 games for each line of the second computer, and the one with 4 also drew the six first turns. So 6 may be no better than 4, which is what the program takes there by itself.

- The processor is the limit. A game costs 60 to 75 seconds of one core on the first computer and about 115 on the second, mostly battles in Dominions itself. No switch of the game makes that cheaper. On the small `bench` maps it is 33 seconds, so 12 games at once make 710 an hour there: good for trying a tool, not for judging the bot.
- Give a batch at least as many starts as games side by side, or places stay empty.
- A memory limit around the program, such as that of a job queue, counts too: 6 GB leave room for 7 games, 9 GB for 10.
- Do not compare times taken while other programs work hard. Lands and losses do not depend on it.

## Use a second computer

A comparison can be played as a whole on another Linux computer, so that several need not wait for one place:

```
scripts/compare_on.sh HOST ab --maps out/mapnuke/nuke_? --seeds 1 2 --tag bold --b plan=together --win top=1.0
```

HOST is a name that `ssh` knows. What follows it goes to `measure_expansion.py`. The script gives that computer a folder of its own with this very commit, which has to be pushed, sets it up, copies the maps and the first turns kept in `out/starts`, and starts nothing unless all of it is the same there. The results come back into `out/expansion`, for `versus`, `show` and `idle`.

- It needs git, [uv](https://docs.astral.sh/uv/) and a Dominions 6 of its own that was started once. Nothing of the game is copied, its licence key least of all.
- `RUN_WITH='...'` puts a job queue in front of the program there.
- Never play one side of a comparison here and the other there.

## Full games

Three games of six bots each were played on to month 150, on small `bench` maps and while other programs worked:

- **None ended by itself, so give a full game a last month.** One nation of eighteen was wiped out, in month 41. Between months 30 and 120 the largest nation mostly kept 15 to 21 lands. One then grew to more than 40, and had still not won.
- **Late months are slow because of our bots.** For all six they need 0.4 seconds a month in the first year and 3 to 9 after month 50, often most of it for a single nation. Dominions itself stays at 2 to 3. A whole month goes from 3 seconds to between 6 and 13, and a game to month 150 took 13 to 29 minutes.
- Memory is no limit: 0.47 GB for the game and up to 0.45 GB for our Python.
- Dominions deletes the turn file of a nation that is wiped out. That counts as no lands, not as a broken game.

## Other tools

| Question | Command |
|---|---|
| Did a refactoring change any order? | `python scripts/check_same_orders.py record --maps ...` once, then `check COMMIT` |
| What did one decision bring? | `python scripts/replay_decision.py play --maps out/mapnuke/big_a --change plan=together --tag plans`, then `show plans` |
| What did the soldiers do all year? | `measure_expansion.py play ... --trace`, then `idle TAG` (`--nation`, `--who` for a diary) |
| What looks like a blunder? | `python scripts/review_game.py play --maps out/mapnuke/nuke_a --tag mine`, then `warn mine` or `read mine --nation 60` |
| What happened in a game? | `python scripts/write_game_report.py write TAG --best 3` |
| Who wins a fight? | `python scripts/battle_odds.py "25 39" "about 50: Militia, Archer"` |
| Who wins it in the real game? | `python scripts/stage_battle.py "40 30" "15 39" --times 20` |
| Which army should a nation buy? | `python scripts/drill_armies.py rank 71` (also `tactics`, `versus`) |
| Which numbers should the bot use? | `python scripts/tune_bot.py run --name first --hours 8`, then `report` |
| Does it follow up a lost battle? | `python scripts/check_follow_up_attack.py --world out/The_Dundan_Succession` |
| Are marches forecast right? | `python scripts/measure_marching.py check` |

`find_blunders.py` in `claudeminions/bot_lab` has one short function for each known blunder. Add one when you find a new kind. A warning is a question, not a verdict.

The tuner gives each nation in a game its own settings and keeps apart what nation, map, setting and luck did. It counts lands in the second half of the year, plus 1 for each fort and 0.2 for each mage, and checks the winner in fresh games. It looks at each number on its own, not at pairs.
