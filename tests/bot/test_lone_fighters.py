"""Who fights alone, with what, and where he goes."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import arming, choose_attacks, lone_fighters
from claudeminions.bot.decisions.lone_fighters import ARMED, DREAD, FEARED, FULL, PLATE, RING, SHIELD, SWORD, VEILED, record
from claudeminions.dominions import game_tables, order_codes

HOME, NEXT = 1, 2                                               # our lands, the first with a laboratory
RIVAL, WILD, FAR_OFF = 11, 12, 13                                 # beside NEXT, the last beside nothing
GIANT = next(k for k in range(1, 4000) if game_tables.kind(k).name == "Mairu Champion")
BARBARIAN = next(k for k in range(1, 400) if lone_fighters.heavy(k))
MILITIA = next(k for k in range(20, 400) if not lone_fighters.heavy(k) and not game_tables.kind(k).mage and game_tables.kind(k).arsenal)
MAGE = next(k for k in range(1, 4000) if game_tables.kind(k).mage)
ALL = {PLATE, SWORD, SHIELD, DREAD}
WAYS = {HOME: [NEXT], NEXT: [HOME, RIVAL, WILD]}


def number(name):
    return lone_fighters.pieces()[name].number


def land(**more):
    return SimpleNamespace(**{"lab": False, "fort": 0, "building": 0, "throne": 0, "defence": 5, "scouted": None} | more)


def seen(*kinds, units=20):
    return SimpleNamespace(kinds=kinds, units=units)


class Go:
    """Marches by `WAYS`, one land a month."""
    def __init__(self, m):
        pass

    def near(self, team, start=0):
        return WAYS[start or team[0].unit.province]

    def seek(self, team, good):
        return next((n for n in WAYS[team[0].unit.province] if n in WAYS and good(n)), 0)

    def paths(self, goal, team):
        return {goal: (0, goal)} | {n: (1, goal) for n in WAYS if n != goal}


def someone(number, place, kind=GIANT, health=None):
    return SimpleNamespace(number=number, name=f"No. {number}", worn=set(), wounds=[], unit=SimpleNamespace(province=place, kind=kind, health=health or game_tables.kind(kind).health))


@pytest.fixture
def month(monkeypatch):
    """A smith and a giant at home, a rival's land and one of militia within two months, and gems and learning for everything."""
    giant, smith = someone(1, HOME), someone(2, HOME, MAGE)
    team = [giant, smith]
    view = SimpleNamespace(mine={HOME, NEXT}, holders={HOME: 5, NEXT: 5, RIVAL: 6, WILD: 0, FAR_OFF: 0}, treaties={}, counted={}, averages={}, gods={},
                           reports={HOME: land(lab=True), NEXT: land(), RIVAL: land(), WILD: land(scouted=seen(MILITIA)), FAR_OFF: land()})
    f = SimpleNamespace(nation=5, commanders=team, treasury=[], gems=dict.fromkeys(("earth", "water", "nature", "death"), 30), research={"Construction": 5},
                        army=lambda c: [], worn=lambda c: {i: number(n) for i, n in enumerate(sorted(c.worn))}, afflictions=lambda unit: next(c.wounds for c in team if c.unit is unit),
                        why_not=lambda c, order: "" if c.unit.kind == MAGE or order == order_codes.RESEARCH else "no",
                        **dict.fromkeys(("levels", "skill"), lambda c: {"earth": 3, "water": 3, "nature": 3, "death": 3}))
    m = SimpleNamespace(view=view, f=f, memory={}, moved=set(), apart=set(), claimed=set(), guard={}, notes=[], given=[], dials=SimpleNamespace(months=8), giant=giant, smith=smith,
                        temper=None, mark=lambda stage: None)

    def do(*orders, quiet=False):
        for o in orders:
            m.given.append(o)
            if o["do"] == "equip":
                f.treasury.remove(o["item"])
            if o["do"] == "forge":
                for path, n in game_tables.item(o["item"]).price(5).items():
                    f.gems[path] -= n
        return True

    def everyone(team, order, **more):
        for c in team:
            do({"do": order, "who": c.number, **more})
            m.moved.add(c.number)
    m.do, m.all = do, everyone
    skin = SimpleNamespace(name="Personal Ironskin", number=777)
    monkeypatch.setattr(lone_fighters, "castable", lambda v, c: [skin] if c is giant else [])
    monkeypatch.setattr(lone_fighters.situation, "present", lambda v: team)
    monkeypatch.setattr(lone_fighters, "Range", Go)
    monkeypatch.setattr(lone_fighters.land_worth, "worth", lambda m: lambda target: 500)
    return m


def told(m, who, *kinds):
    return [o for o in m.given if o["who"] == who.number and (not kinds or o["do"] in kinds)]


def test_the_record_follows_body_and_arms():
    assert record("giant", ALL) is record("veiled", ALL - {DREAD} | {RING}) is FEARED and record("giant", ALL - {DREAD}) is FULL
    assert record("giant", {PLATE, SWORD}) is ARMED and record("veiled", {PLATE}) is VEILED
    assert record("nimble", ALL) is FULL                        # nobody tried fear with him
    assert not record("giant", {PLATE}) and not record("nimble", {PLATE, SWORD}) and not record("", ALL) and not record("veiled", {SWORD, SHIELD})


def test_the_record_ends_where_nobody_was_tried():
    assert FEARED.against(20) >= lone_fighters.SURE > FEARED.against(21) == 0 and ARMED.against(5) >= lone_fighters.SURE > ARMED.against(6)


@pytest.mark.parametrize("change", [
    {"fort": 1}, {"building": 1}, {"throne": 1}, {"defence": 21}, {"scouted": seen(MILITIA, units=40)}, {"scouted": seen(MAGE, units=1)}, {"scouted": seen(BARBARIAN, units=5)}])
def test_a_rivals_land_with_more_than_a_little_defence_is_left_alone(month, change):
    assert lone_fighters.chance(month, RIVAL, FEARED) == 1
    vars(month.view.reports[RIVAL]).update(change)
    assert lone_fighters.chance(month, RIVAL, FEARED) == 0


def test_nor_does_he_go_where_we_have_a_treaty_or_were_beaten_or_somebody_else_goes(month):
    month.view.treaties = {6: -1}
    assert not lone_fighters.chance(month, RIVAL, FEARED)
    month.view.treaties, month.guard = {}, {str(RIVAL): 500}
    assert not lone_fighters.chance(month, RIVAL, FEARED)
    month.guard, month.claimed = {}, {RIVAL}
    assert not lone_fighters.chance(month, RIVAL, FEARED)


def test_a_fort_we_know_of_keeps_him_away_and_one_nobody_told_of_does_not(month):
    month.view.reports[RIVAL].fort = None
    assert lone_fighters.chance(month, RIVAL, FEARED)
    month.view.reports[RIVAL].fort = 3                      # seen now, or remembered: `remembered_forts.py`
    assert not lone_fighters.chance(month, RIVAL, FEARED)


def test_uncounted_defence_is_only_for_the_best_arms(month):
    month.view.reports[RIVAL].defence = None
    assert lone_fighters.chance(month, RIVAL, FEARED) >= lone_fighters.SURE > lone_fighters.chance(month, RIVAL, FULL)


def test_great_swords_and_the_unknown_keep_him_from_independents(month):
    assert lone_fighters.chance(month, WILD, FULL) == FULL.garrison
    month.view.counted = {WILD: {MILITIA: 20, BARBARIAN: 20}}
    assert not lone_fighters.chance(month, WILD, FULL)
    assert not lone_fighters.chance(month, FAR_OFF, FULL)


def test_plate_comes_first_and_he_waits_for_the_rest_at_his_books(month):
    lone_fighters.armed(month)
    assert told(month, month.smith) == [{"do": "forge", "who": 2, "item": number(PLATE)}] and month.memory["fighters"] == [1]
    assert told(month, month.giant) == [{"do": "research", "who": 1}] and month.moved == {1, 2} and 1 in month.apart


def test_arms_from_the_treasury_are_put_on_and_he_sets_out(month):
    month.f.treasury = [number(PLATE), number(SWORD), number(SHIELD)]
    lone_fighters.armed(month)
    assert [o["item"] for o in told(month, month.giant, "equip")] == [number(PLATE), number(SWORD), number(SHIELD)]
    assert told(month, month.giant, "move") == [{"do": "move", "who": 1, "to": NEXT}]


def test_a_rivals_land_comes_before_independents_and_he_attacks_after_his_spell(month):
    month.giant.worn, month.giant.unit.province = set(ALL), NEXT
    month.memory["fighters"] = [1]
    lone_fighters.armed(month)
    place, script, move = told(month, month.giant)
    assert place["order"] == "attack" and script["steps"] == [777] and move["to"] == RIVAL and RIVAL in month.claimed


def test_he_forges_for_himself_if_nobody_else_can(month):
    month.f.why_not = lambda c, order: "" if c is month.giant else "no"
    lone_fighters.armed(month)
    assert told(month, month.giant) == [{"do": "forge", "who": 1, "item": number(PLATE)}] and month.memory["fighters"] == [1]


def test_who_cannot_get_enough_arms_makes_room(month):
    month.giant.worn, month.memory["fighters"], month.f.gems = {PLATE}, [1], {}
    lone_fighters.armed(month)
    assert not month.memory["fighters"] and not month.given


def test_our_god_does_not_forge_for_him(month):
    month.view.gods = {5: month.smith.name}
    lone_fighters.armed(month)
    assert not month.given


def test_who_serves_already_is_not_recruited_again(month):
    month.giant.worn, month.memory["fighters"] = set(ALL), [1]
    lone_fighters.armed(month)
    assert month.memory["fighters"] == [1] and len(told(month, month.giant, "move")) == 1


def test_badly_hurt_he_goes_home(month):
    month.giant.worn, month.giant.unit.province, month.giant.unit.health = set(ALL), NEXT, 10
    month.memory["fighters"] = [1]
    lone_fighters.armed(month)
    assert told(month, month.giant) == [{"do": "move", "who": 1, "to": HOME}]


@pytest.mark.parametrize("why", ["no gems", "gems for the plate alone", "no learning", "no lands", "crippled", "small"])
def test_nobody_is_armed_in_vain(month, why):
    if why == "no gems":
        month.f.gems = {}
    elif why == "gems for the plate alone":
        month.f.gems = {"earth": 30}
    elif why == "no learning":
        month.f.research = {"Construction": 0}
    elif why == "no lands":
        month.view.treaties, month.view.counted = {6: 1}, {WILD: {BARBARIAN: 20}}
        month.view.reports[RIVAL].fort = 2
    elif why == "crippled":
        month.giant.wounds = ["crippled"]
    else:
        month.giant.unit.kind = MILITIA
    lone_fighters.armed(month)
    assert not month.given and not month.memory["fighters"]


def test_every_name_is_the_games():
    assert set(lone_fighters.pieces()) == set(lone_fighters.KIT)
    assert {lone_fighters.MIST, lone_fighters.FIRE, *lone_fighters.SKINS, *lone_fighters.VEILS} <= {s.name for s in game_tables.spells()}
    assert lone_fighters.GRAVE <= set(order_codes.AFFLICTIONS.values())


def test_the_smith_with_the_least_other_magic_forges(month):
    levels = {1: {"earth": 2, "fire": 5}, 2: {"earth": 2}}
    month.f.levels = month.f.skill = lambda c: levels[c.number]
    assert arming.smith_for(month, lone_fighters.pieces()[PLATE], month.f.commanders) is month.smith


def test_the_war_plan_keeps_the_note_of_who_was_sent(monkeypatch):
    """What battles teach asks for it: see learn_from_battles.beaten."""
    class Stop(Exception):
        pass

    def stop(m):
        raise Stop
    monkeypatch.setattr(choose_attacks.army_moves, "errand", stop)
    m = SimpleNamespace(view=None, memory={"sent": {"11": 900}}, mark=lambda stage: None)
    with pytest.raises(Stop):
        choose_attacks.war(m)
    assert m.memory["sent"] == {"11": 900}
