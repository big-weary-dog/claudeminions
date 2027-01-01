# Which module answers what

Read this before the code. Paths starting with `questions/` or `decisions/` are under `claudeminions/bot/`; those starting with `bot_lab/`, `battles/` or `dominions/` are under `claudeminions/`.

## Who may use whom

| Layer | Folder | Does | May use |
|---|---|---|---|
| Game and battles | `claudeminions/dominions`, `claudeminions/battles` | reads and writes files, knows units and rules | |
| Questions | `claudeminions/bot/questions` | answers one plain question | game, battles, other questions |
| Decisions | `claudeminions/bot/decisions` | chooses | all above, other decisions |
| Bot | `claudeminions/bot` | puts the decisions in order | all above |
| Lab | `claudeminions/bot_lab` | plays test games, measures, reviews | everything |

A **question** takes a view or plain values. It gives no orders, keeps no memory, rolls no dice and does not know the temperament. If the answer depends on what somebody likes, it is a decision.

A **decision** gets the `Month`, gives orders only through `Month.do`, and is usually a [part with versions](trying-changes.md). No behaviour hangs on a temperament's name, only on its settings.

`tests/test_modules.py` checks the imports and that this page lists every module of the questions, decisions and lab.

## The bot

| Module | Answers |
|---|---|
| `claudeminions/bot/bot_player.py` | A temperament's month, from view to orders |
| `claudeminions/bot/bot_settings.py` | The numbers that can be tuned |
| `claudeminions/bot/simple_player.py` | A small example player |

## Questions

| Module | Answers |
|---|---|
| `questions/situation.py` | How do things stand this month, as data? |
| `questions/options.py` | What can each commander and land do? |
| `questions/report.py` | How does the month read, for a language model? |
| `questions/buildings.py` | Where are our forts, and where could one go? |
| `questions/land_production.py` | What can a land raise in a month? |
| `questions/recruitable_units.py` | Whom can a province recruit, and for how much? |
| `questions/mercenary_value.py` | What would a mercenary company bring? |
| `questions/borders.py` | Which lands are exposed, quiet or next to rivals? |
| `questions/commander_skills.py` | Who is good at what, and who leads whom? |
| `questions/army_future.py` | How many lands all our soldiers would win in the months to come, and what one more of a type adds |
| `questions/magic_sites.py` | How many gems a month a search by a mage of some level can still bring |
| `questions/leaderless_soldiers.py` | Which soldiers have no leader, and who could lead them? |
| `questions/mage_value.py` | What does a mage bring? |
| `questions/spells.py` | Which spells and items are within reach? |
| `questions/great_spells.py` | How could a mage of ours get to a spell that is too high for him: boosters, gems, research? |
| `questions/food.py` | How many men does a land feed, and how many will eat there? |
| `questions/travel.py` | How far does an army get in a month? |
| `questions/unit_strength.py` | What is a soldier worth in battle? |
| `questions/good_parties.py` | How a party fares against independent garrisons, by battles fought out beforehand |
| `questions/garrisons.py` | How many stand in a land, and who? |
| `questions/scouting.py` | Given the reports, who may stand there? |
| `questions/unscouted_lands.py` | Who may stand in a land nobody has looked at? |
| `questions/fight_outcome.py` | Who wins against them, and at what cost? |
| `questions/fighting_god.py` | Is our god awake, what may his death cost, and what does he cast on himself in a fight? |
| `questions/attack_odds.py` | How likely do we win, and why are we unsure? |

## Decisions

| Module | Decides |
|---|---|
| `decisions/month.py` | (the shared month, and the only way to give orders) |
| `decisions/swappable_parts.py` | (the registry of parts and versions) |
| `decisions/temperament.py` | What a player is like |
| `decisions/recruiting.py` | What the gold is spent on, in which order |
| `decisions/budget.py` | How much gold may be spent this month, and what a building may keep |
| `decisions/hire_commanders.py` | Which commanders a fort hires, and where to hire scouts |
| `decisions/battle_mages.py` | Which mages go with which army, with how many gems, and what they cast there |
| `decisions/great_casters.py` | Who can cast a great spell in the next battle, what is that worth, and what does he need for it: gems, boosters, place, script? |
| `decisions/mage_strength.py` | How much stronger do its mages make an army? |
| `decisions/spying.py` | How many scouts there are, and where they go |
| `decisions/hire_mages.py` | Which priest or mage a fort gets |
| `decisions/raise_soldiers.py` | Which lands raise soldiers, from one purse |
| `decisions/choose_soldiers.py` | Which soldiers a land raises |
| `decisions/local_guards.py` | Province defence |
| `decisions/mercenaries.py` | Which mercenaries to hire |
| `decisions/building.py` | Forts and laboratories: where, when, who |
| `decisions/assign_leaders.py` | Who leads whom, and when to hire a captain |
| `decisions/merge_armies.py` | Which small armies go over to a captain who goes the same way, and so free their own |
| `decisions/split_armies.py` | Whether flyers leave behind the soldiers who walk, and who leads those from then on |
| `decisions/march_range.py` | Where an army can be next month |
| `decisions/remembered_garrisons.py` | What we remember about each garrison |
| `decisions/remembered_forts.py` | Which rivals' forts do we know of, though nobody of ours stands there now? |
| `decisions/win_chances.py` | Which forecast to go by |
| `decisions/land_worth.py` | What a land is worth to us |
| `decisions/choose_attacks.py` | Which armies take which lands |
| `decisions/campaign.py` | Where does every army go, planned for all at once against what the rivals may do in the same month? |
| `decisions/water_breathing.py` | Which mage gets a ring to lead soldiers under water, and who forges it |
| `decisions/fort_probes.py` | Who holds a rival's fort, what are the mages inside worth, and who goes in to look? |
| `decisions/sieges.py` | Whether an army before a rival's fort storms, waits or leaves, and who comes to help it |
| `decisions/look_ahead.py` | The same, looking months further |
| `decisions/follow_up_attack.py` | Who takes a garrison that lost its leaders |
| `decisions/many_mages.py` | Whether the gold goes to mages, how many more forts could train one every month, who builds temples and where, and which foreign mages bring new magic |
| `decisions/soldier_jobs.py` | The gold for the soldiers we lack to hold against the strongest rival army beside us, and to take the weakest rival fort |
| `decisions/feeding.py` | Which armies without a task go where there is food |
| `decisions/army_moves.py` | Where armies march, and which guard forts |
| `decisions/formations.py` | How soldiers stand and fight |
| `decisions/research.py` | What mages research: the school that brings most over the next two years |
| `decisions/magic.py` | Rituals, forging |
| `decisions/search_sites.py` | Which mages look for magic sites, and where |
| `decisions/lone_fighters.py` | Who is armed to take lands alone, which piece is forged next, and which land he takes |
| `decisions/lone_mages.py` | Which mages run from a battle |
| `decisions/god_life.py` | What is our god's life worth, and what does an attack stake of it? |
| `decisions/arming.py` | Which arms would make our god win more, who forges them, and is it worth going home for them? What could research do for him? |
| `decisions/prophets_and_thrones.py` | Prophets and thrones |
| `decisions/idle_commanders.py` | What those with no orders do |
| `decisions/diplomacy.py` | Letters, peace and war |
| `decisions/learn_from_battles.py` | What the month's battles teach |

## Battles

| Module | Answers |
|---|---|
| `battles/battle_forecast.py` | Who wins, and at what cost? The one entry for forecasts |
| `battles/learned_fight.py` | The same, learned from thousands of staged fights: who wins, and what a won fight costs |
| `dominions/as_he_stands.py` | What is somebody like as he stands there, with what he wears, the spells he casts on himself and his blessings? |
| `battles/fight_traits.py` | What does a fight look like in numbers, each type kept apart? |
| `battles/matchups.py` | How does one army fare against another? |
| `battles/quick_battle.py` | The same, played round by round with averages |
| `battles/squad_morale.py` | What morale does a squad fight with, under this leader? |
| `battles/soldier_battle.py` | How often does an army win, soldier by soldier? |
| `battles/soldier_battle_men.py` | What one soldier brings, and when a squad loses heart |
| `battles/soldier_battle_rules.py` | How such a battle runs, deed by deed |
| `battles/unit_lessons.py` | What recorded fights taught about unit types |
| `battles/unit_roles.py` | Where each sort of soldier stands, and its orders |
| `battles/battle_lines.py` | How armies line up and what orders mean |
| `battles/arrange_army.py` | Could an army stand better? An experiment the bot does not use |
| `battles/staged_battles.py` | Fights staged in the real game |
| `battles/fort_sieges.py` | How long until a fort is breached, and how much gold in soldiers does it take to storm it? |
| `battles/soldier_worth.py` | What does one soldier count for, whoever he meets, and what does losing him cost? |
| `battles/spell_effects.py` | What does one hit of a battle spell do to one sort of soldier? |
| `battles/spell_worth.py` | What is a battle spell worth against exactly this enemy, and what should a mage be told to cast? |
| `battles/staged_storms.py` | Storms of forts and battles in the open, staged in the real game, with mages, their gems and the spells they were taught |
| `battles/garrison_lines.py` | Where do independents stand when a battle begins? |
| `battles/battle_log.py` | What happened in each hosted battle |
| `battles/battle_recorder.py` | Recorded from the running game: on Windows where every soldier stood, on Linux every blow |
| `battles/battle_ledger.py` | Who did how much to whom in a battle, and what the spells did. Hits and damage are known only where the blows were recorded, so on Linux; elsewhere `sure` is false |
| `battles/recorded_film.py` | A film from a recording |
| `battles/walked_battle.py` | A film worked out from the log |
| `battles/battle_film.py` | A battle as steps, blows and falls |

## Game

The parts the bot leans on most: `dominions/order_file.py` (order files), `dominions/player_knowledge.py` (the fair view), `dominions/month_view.py`, `dominions/plain_orders.py` (orders as plain objects), `dominions/hosted_game.py` (a game played turn by turn), `dominions/fixed_dice.py` (the game's own dice, the same again), `dominions/pretender.py` (gods for test games: scales, paths, blessings, prices), `dominions/game_tables.py` (units, spells and items from the installed game) and `dominions/fort_types.py`.

## Lab

| Module | Answers |
|---|---|
| `bot_lab/measured_game.py` | One measured game with the bot in every seat |
| `bot_lab/against_computer.py` | Can the bot win a whole game against the game's own computer players? |
| `bot_lab/replay_decision.py` | What did one decision really bring? |
| `bot_lab/tuning.py` | Which settings help, from many noisy games? |
| `bot_lab/soldier_trace.py` | Why did each soldier do what it did? |
| `bot_lab/month_facts.py` | What a player knows and owns, as data |
| `bot_lab/game_report.py` | A recorded game as a page to read |
| `bot_lab/game_diary.py` | A game written down for a language model |
| `bot_lab/find_blunders.py` | Known blunders in such a game |
| `bot_lab/army_drills.py` | Armies tried in many staged battles |
| `bot_lab/random_battles.py` | Random armies, to test forecasts on the unforeseen |
| `bot_lab/fight_collection.py` | Which fights part the causes of a wrong forecast, and which armies does the bot really weigh? |
| `bot_lab/forecast_check.py` | Is the stated chance right, from easy fights to hard ones? |
| `bot_lab/dominion_of_lands.py` | Which lands had our dominion, among those attacked and those refused? From saved turns |
| `bot_lab/real_armies.py` | Is the bot's chance right for its own mixed armies, on attacks it made and on those it refused? |
| `bot_lab/learn_unit_lessons.py` | How good is each unit type, from recorded attacks? |
| `bot_lab/learn_odds.py` | Scouting and battle, learned and judged apart |
| `bot_lab/odds_calculator.py` | A fight under any conditions |
| `bot_lab/paper_campaign.py` | A year of expansion on paper |
| `bot_lab/paper_campaign_plans.py` | Who goes where in that year |
| `bot_lab/film_checker.py` | Does a replay film keep the game's rules? |

[Awake gods](awake-gods.md) says how to get the best out of a god who fights from month 1, and how far the forecast can be trusted for him. The bot sends him out as a party of his own.

[Measures](measures.md) come from `claudeminions/bot_lab/part_scores` (each part by itself: `table.py`, `stats.py`, `fights.py`, `odds.py`, `drills.py`, `games.py`, `compare_versions.py`; `said_against_won.py`: for whom the chance is wrong) and `claudeminions/bot_lab/scoreboard` (the whole bot: `board.py`, `lines.py`, `observations.py`, `breakdowns.py`, `certainty.py`, `text.py`, `page.py`).
