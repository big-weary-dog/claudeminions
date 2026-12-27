"""The board in words, and what a rule finds in it by itself. None of this starts the game."""
import copy

from claudeminions.bot_lab import find_blunders, game_diary

INFANTRY, CAPTAIN, MAGE = 38, 34, 114


def head(number=1, at=1, order="defend", to=0, men=0, kind=CAPTAIN, **more):
    return {"id": number, "name": f"C{number}", "kind": kind, "at": at, "order": order, "to": to, "men": {str(INFANTRY): men} if men else {}, "health": 99, "wounds": [],
            "sick": 0, "worth": men, "leads": 80, "magic": {}, "god": False, "squads": []} | more


def land(**more):
    return {"name": "Somewhere", "fort": 0, "holder": 60, "building": 0, "months": 0, "lab": False, "temple": False, "throne": 0, "defence": 1, "unrest": 0, "people": 9000, "faith": 1,
            "resources": 50, "idle": {}, "odd": 0, "heads": [], "troops": {}, "means": [90, 90], "rest": [50, 50], "offers": [1, 1], "next": [2]} | more


def month(number, *who, lands=None, battles=(), **more):
    return {"month": number, "gold": 300, "left": 20, "saving": 0, "income": 300, "score": {}, "gems": {}, "gems left": {}, "research": {"Evocation": 1}, "studying": "Evocation", "goal": None,
            "spent": {"soldiers": 280}, "home": 1, "lands": lands or {"1": land(fort=1), "3": land()}, "beside": {}, "heads": list(who), "attacks": {}, "idle": {}, "notes": [], "claimed": [],
            "foes": [], "prophet": 0, "news": [], "items": [], "battles": list(battles), "refused": []} | more


def game(*months):
    return {"map": "test", "seed": 1, "nations": {"60": list(months)}, "last": {"60": ["1"]}, "stopped": ""}


def found(*months):
    return {w.kind for w in find_blunders.warnings(game(*months)) if w.month == len(months)}


def battle(at=2, won=False, odds=2.0, attacker=60, ours=10):
    return {"month": 1, "at": at, "attacker": attacker, "defender": 2, "won": won, "winner": attacker if won else 2, "ours": {str(INFANTRY): ours}, "theirs": {str(INFANTRY): 30}, "guards": {},
            "lost": [ours, 3], "rounds": 9, "odds": odds, "seen": 30, "leaders": []}


def test_a_quiet_month_raises_no_alarm():
    assert not found(month(1, head(men=30, order="move", to=3)), month(2, head(men=30, at=3, order="move", to=2), attacks={}))


def test_idling_counts_only_unbroken_months_in_one_place():
    here, away = head(men=30), head(men=30, order="move", to=3)
    assert "army stands still" in found(*(month(n, here) for n in (1, 2, 3)))
    assert "army stands still" not in found(month(1, here), month(2, away), month(3, here))
    assert "captain has nothing to do" in found(*(month(n, head()) for n in (1, 2, 3)))


def test_pacing_needs_a_way_back_without_a_fight():
    way = [month(n, head(men=20, at=at, order="move", to=4 - at)) for n, at in ((1, 1), (2, 3), (3, 1))]
    assert "army walks back and forth" in found(*way)
    fought = copy.deepcopy(way)
    fought[1]["battles"] = [battle(at=3, won=True)]
    assert "army walks back and forth" not in found(*fought)


def test_soldiers_alone_and_forts_that_hire_nobody():
    kinds = found(month(1, lands={"1": land(fort=1, idle={str(INFANTRY): 25}, odd=40)}, left=300))
    assert {"soldiers without a leader", "undead or magical soldiers without a leader", "no fort hires"} <= kinds


def test_lost_battles():
    lost = [month(n, head(men=10, order="move", to=2), head(2, men=41), attacks={"2": {"odds": 2.0}}, battles=[battle()]) for n in (1, 2)]
    assert {"lost with good odds", "same land attacked in vain again", "part of an army goes alone"} <= found(*lost)
    assert "same land attacked in vain again" not in found(lost[0])


def test_an_order_that_was_not_carried_out():
    assert "order not carried out" in found(month(1, head(order="move", to=3)), month(2, head()))
    assert "order not carried out" not in found(month(1, head(order="move", to=3)), month(2, head(at=3)))


def test_the_page_says_who_stands_where_and_stays_short():
    crowd = [head(n, men=n % 9, at=1 + 2 * (n % 2)) for n in range(1, 30)]
    text = game_diary.page(game(month(1, *crowd, battles=[battle()]), month(2, *crowd)), 60, 2)
    assert "LOST attacking" in text and "HIRES NOBODY" in text and "2 months" in text
    assert len(text.split()) < 700
    late = game(month(3, *crowd))
    assert "ALL WARNINGS" in game_diary.overview(late, find_blunders.warnings(late))


def test_forts_and_scouts_that_were_forgotten():
    site = {"1": land(fort=1), "3": land(building=1, months=2)}
    assert "fort left unfinished" in found(month(1, head(at=3, order="move", to=1), lands=site))
    assert "fort left unfinished" not in found(month(1, head(at=3, order="build fort"), lands=site))
    hidden = [month(n, head(order="hide"), prophet=who) for who in (0, 1) for n in (1, 2, 3)]
    assert "scout sits in our own land" in found(*hidden[:3]) and "prophet does nothing but hide" not in found(*hidden[:3])
    assert "prophet does nothing but hide" in found(*hidden[3:])


def test_soldiers_hired_where_the_only_captain_leaves():
    lands = {"1": land(fort=1), "3": land(troops={str(INFANTRY): 9})}
    assert "hired where nobody stays to lead" in found(month(1, head(at=3, order="move", to=1), lands=lands))
    assert "hired where nobody stays to lead" not in found(month(1, head(at=3), lands=lands))


def test_a_laboratory_without_a_school():
    months = [month(n, lands={"1": land(fort=1), "3": land(lab=True)}) for n in range(1, 5)]
    assert "laboratory that trains nobody" in found(*months) and "laboratory that trains nobody" not in found(*months[:3])
