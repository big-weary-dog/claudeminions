"""Who does well against whom. All of it from the game's own tables, so the game has to be there."""
from types import SimpleNamespace

import pytest

from pforge.players import gamedata, matchup
from pforge.players.brain import buying
from pforge.players.ask import garrisons, hiring, means
from pforge.players.party import Means

try:
    gamedata.kind(18)
except Exception:                                                                                   # noqa: BLE001
    pytest.skip("needs Dominions 6", allow_module_level=True)

MILITIA, ARCHER, CROSSBOW, JAVELINS, HEAVY, KNIGHT, BARBARIAN, GIANT = 18, 17, 47, 29, 39, 21, 139, 278


def test_an_even_fight_is_one_and_more_men_help_in_proportion():
    assert matchup.margin({HEAVY: 20}, {HEAVY: 20}) == pytest.approx(1)
    assert matchup.margin({HEAVY: 40}, {HEAVY: 20}) == pytest.approx(2)
    assert matchup.margin({HEAVY: 30}, {MILITIA: 40}) * matchup.margin({MILITIA: 40}, {HEAVY: 30}) == pytest.approx(1)


def test_shields_and_mail_are_worth_more_against_arrows_than_against_great_swords():
    lead = lambda foe: matchup.merit(HEAVY, {foe: 30}) / matchup.merit(MILITIA, {foe: 30})          # noqa: E731
    assert lead(ARCHER) > 1.15 * lead(BARBARIAN)
    shot, cut = matchup.deals(ARCHER, HEAVY) / matchup.deals(ARCHER, BARBARIAN), matchup.deals(BARBARIAN, HEAVY) / matchup.deals(BARBARIAN, MILITIA)
    assert shot < 0.3 and cut > 0.5


def test_archers_are_worth_more_against_barbarians_than_against_armour_and_shields():
    def against(foe):
        return matchup.merit(ARCHER, {foe: 1}) / matchup.merit(HEAVY, {foe: 1})
    assert against(BARBARIAN) > 1.15 * against(HEAVY)


def test_a_bow_is_drawn_with_half_of_the_strength_and_a_crossbow_with_a_third():
    k, c = gamedata.kind(ARCHER), gamedata.kind(CROSSBOW)
    assert next(a for a in k.arsenal if a.name == "Short Bow").damage == 6 + k.strength // 2
    assert next(a for a in c.arsenal if a.name == "Crossbow").damage == 8 + c.strength // 3


def test_the_dice_are_fair():
    assert sum(matchup.GAP.values()) == pytest.approx(1, abs=1e-3)
    assert matchup._beats(0) < 0.5 < matchup._beats(1)                      # a tie goes to the defender


def test_a_few_giants_cannot_fight_everybody_at_once():
    one = matchup.value(GIANT, {MILITIA: 1}) / matchup.value(MILITIA, {GIANT: 1})               # what he is worth man to man
    assert matchup.odds({GIANT: 14}, {MILITIA: 280}) < 0.6 * 14 * one / 280


def test_a_lance_is_used_once_and_a_javelin_twice():
    lance = next(a for a in gamedata.kind(KNIGHT).arsenal if a.name == "Lance")
    throw = next(a for a in gamedata.kind(JAVELINS).arsenal if a.name == "Javelin")
    bolt = next(a for a in gamedata.kind(CROSSBOW).arsenal if a.name == "Crossbow")
    assert lance.once and not lance.far
    assert throw.far and throw.shots == 2 and throw.damage > 10             # thrown with the strength of the arm
    assert bolt.pierces and bolt.pace == 0.5


def test_the_horse_counts_too():
    horse = gamedata.kind(KNIGHT).value(gamedata.MOUNT)
    assert matchup.riders({KNIGHT: 5}) == {KNIGHT: 5, horse: 5}
    assert matchup.merit(KNIGHT, {MILITIA: 10}) > matchup.value(KNIGHT, {MILITIA: 10})


def test_nobody_raises_beasts_that_poison_their_own_side(monkeypatch):
    hydra = 1831
    assert "poisoncloud" in gamedata.kind(hydra).abilities
    monkeypatch.setattr(hiring, "hiring", lambda view, land: {"troops": {hydra: 10, HEAVY: 10}})
    monkeypatch.setattr(means, "left", lambda view, land, have: Means(200, 200, 0))
    assert set(buying.greedy(None, 1, 300, have=Means(200, 200, 0), foes={ARCHER: 30})) == {HEAVY}


def test_what_fights_have_taught_corrects_what_scouts_see():
    def view(kind):
        return SimpleNamespace(reports={7: SimpleNamespace(scouted=SimpleNamespace(kinds=[kind], units=30))}, averages={}, counted={})
    assert garrisons.garrison(view(BARBARIAN), 7) == {BARBARIAN: pytest.approx(21)}
    assert garrisons.garrison(view(HEAVY), 7) == {HEAVY: 30}


def test_practice_leaves_out_nations_that_live_on_sacrifice():
    from pforge.lab import trial
    assert gamedata.nation(25).lives_on_sacrifice and gamedata.nation(111).lives_on_sacrifice
    assert not any(gamedata.nation(n).lives_on_sacrifice for group in trial.NATIONS for n in group)


def test_mail_adds_less_on_a_thick_hide():
    """The game adds what is worn times (40 - hide) / 40."""
    bare = [k for k in map(gamedata.kind, range(1, 3000)) if k.protection >= 10 and k.armour]
    assert bare and all(k.cover[0] <= 40 for k in bare)
    heavy = gamedata.kind(HEAVY)
    assert heavy.protection == 0 and heavy.cover[0] > 10                    # and nothing changes for men


def test_both_hands_add_a_quarter_of_the_strength():
    axe = next(a for a in gamedata.kind(BARBARIAN).arsenal if a.both)
    assert axe.both == gamedata.kind(BARBARIAN).strength and matchup.WEIGHTS.both == 0.25


def test_two_weapons_get_in_each_others_way_unless_the_soldier_is_trained():
    """Both weapons lose in attack what they are long together, less what practice makes up for. Hooves and lances cost nothing."""
    def raw(k):
        table = gamedata._start(gamedata.WEAPON, (1, "Spear"), (2, "Pike"))
        ids = gamedata._read("10h", gamedata._units() + k.number * gamedata.UNIT + gamedata.WEAPONS_AT)
        return [gamedata._read("7h", table + n * gamedata.WEAPON + 36)[6] for n in ids if n > 0]
    lost = lambda n: [r - a.attack for r, a in zip(raw(gamedata.kind(n)), gamedata.kind(n).arsenal)]     # noqa: E731
    assert lost(90) == [1, 1]                                               # Lava Warrior: two morningstars of length 1, ambidextrous 1
    assert not any(lost(KNIGHT) + lost(HEAVY) + lost(876))                  # Spider Warrior: falchion and dagger, ambidextrous 1


def test_a_longer_weapon_holds_blows_off_unless_they_know_no_fear():
    arm = next(a for a in gamedata.kind(MILITIA).arsenal if not a.far)
    long = next(k.number for k in map(gamedata.kind, range(1, 400)) if any(w.name == "Pike" for w in k.arsenal))
    dagger = gamedata.kind(ARCHER).arsenal[0]
    assert 0.1 < matchup._repelled(ARCHER, long, dagger, 0) < 0.9 and not matchup._repelled(long, ARCHER, gamedata.kind(long).arsenal[0], 0)
    assert matchup._repelled(ARCHER, long, dagger, 4) < matchup._repelled(ARCHER, long, dagger, 0)      # whoever faces many cannot hold them all off
    undead = next(k.number for k in map(gamedata.kind, range(1, 400)) if k.morale >= 30 and k.arsenal)
    assert not matchup._repelled(undead, long, arm, 0)


def test_most_blows_go_through_the_ethereal():
    ghost = next(k for k in map(gamedata.kind, range(1, 3000)) if matchup.ETHEREAL in k.flags and k.health > 8 and not k.cover[0])
    assert "ethereal" not in ghost.abilities
    solid = sum(matchup._blows(HEAVY, ghost.number, 0.25, 1.0))
    assert 0 < solid < 0.3 * gamedata.kind(HEAVY).arsenal[0].damage


def test_the_heat_of_a_body_counts_though_no_word_names_it():
    hot = next(k for k in map(gamedata.kind, range(1, 3000)) if matchup.HEAT in k.flags and "heat" not in k.abilities)
    assert matchup._spirit(hot.number, 0.0) >= 1.3 * 0.74                   # even if they are undisciplined
    assert any(matchup.HEAT in gamedata.kind(n).flags for n in (82, 90))    # Abysians


def test_a_mammoth_brings_its_rider_and_both_archers_and_they_are_counted_once():
    rider = gamedata.kind(419)
    whole = matchup.riders({419: 6, KNIGHT: 4})
    assert whole[rider.rides.number] == 6 and whole[rider.crew[0].number] == 12 and whole[gamedata.kind(KNIGHT).rides.number] == 4
    assert matchup.dismounted(whole) == {419: 6, KNIGHT: 4}
    assert matchup.dismounted(matchup.riders({419: 6}) | {rider.crew[0].number: 15}) == {419: 6, rider.crew[0].number: 3}


def test_an_order_file_lists_horses_and_crews_but_an_army_has_them_once():
    from collections import Counter

    from pforge.players.ask import fights, strength
    whole = matchup.riders({419: 6, KNIGHT: 4, MILITIA: 10})
    captain = SimpleNamespace(unit=SimpleNamespace(kind=44))                                        # a Mounted Commander, whose horse is listed too
    units = [SimpleNamespace(kind=k) for k, n in whole.items() for _ in range(n)] + [SimpleNamespace(kind=gamedata.kind(44).rides.number)]
    view = SimpleNamespace(orders=SimpleNamespace(army=lambda c: units))
    assert strength.soldiers(view, [captain]) == Counter({419: 6, KNIGHT: 4, MILITIA: 10})
    us = fights.Army.of(view, [captain])
    assert {g.kind: g.count for g in us.line} == {419: 6, KNIGHT: 4, MILITIA: 10, 44: 1}
    assert us.bodies[gamedata.kind(419).rides.number] == 6 and us.men == 18 + 4 + 10 + 1


def test_men_are_counted_without_horses_and_with_the_archers_on_a_mammoth():
    from collections import Counter

    from pforge.players.ask import fights, strength
    units = [SimpleNamespace(kind=k) for k, n in matchup.riders({419: 6, KNIGHT: 4, MILITIA: 10}).items() for _ in range(n)]
    team = [SimpleNamespace(unit=SimpleNamespace(kind=34))]
    view = SimpleNamespace(orders=SimpleNamespace(army=lambda c: units))
    assert strength.men(view, team) == 3 * 6 + 4 + 10 and strength.men(view, team, Counter({KNIGHT: 5})) == 37
    assert fights.Army.of(view, team).men == strength.men(view, team) + 1
    assert fights.wanted(view, team, SimpleNamespace(odds=1.0), 2.0) == 20             # as many riders and men on foot as there are


def test_a_recorded_army_names_each_rider_once_also_where_two_kinds_ride_the_same_horse():
    from pforge.lab import scores_board_obs, scores_fights
    heavy, chief = 19, 45                                                               # a Heavy Cavalry and a commander on the same horse
    horse = gamedata.kind(heavy).rides.number
    assert gamedata.kind(chief).rides.number == horse
    listed = {str(k): n for k, n in matchup.riders({heavy: 7, chief: 3, 419: 6, MILITIA: 10}).items()}
    assert scores_fights._dismounted(listed) == {heavy: 7, chief: 3, 419: 6, MILITIA: 10}
    archer = gamedata.kind(419).crew[0]
    assert scores_board_obs.fallen_gold({gamedata.kind(419).name: 1, archer.name: 2}) == gamedata.gold(419)


def test_no_table_of_garrisons_lists_horses_or_crews():
    import json

    from pforge.lab import drill
    from pforge.players.ask import scouting
    rows = [g for r in json.loads(scouting.TABLE.read_text("utf-8"))["named"] for g in r["garrisons"]]
    lots = [(g["chiefs"], g["troops"]) for g in rows] + [([[k, 1] for k in g.chiefs], g.troops) for g in drill.garrisons()]
    for chiefs, troops in lots:
        whole = dict(map(tuple, chiefs))
        for k, n in troops:
            whole[k] = whole.get(k, 0) + n
        assert matchup.dismounted(whole) == whole
