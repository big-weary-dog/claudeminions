"""Who looks into a rival's fort before it is stormed, and what we think of the mages inside."""
from collections import Counter
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import fort_probes, learn_from_battles, mage_strength
from claudeminions.bot.decisions.temperament import STEWARD
from claudeminions.dominions import game_tables

HEAVY, CAPTAIN = 67, 34
MAGE = next(k for k in range(1, 4000) if game_tables.kind(k).mage and game_tables.kind(k).levels.get("fire", 0) >= 3)


@pytest.fixture
def month(monkeypatch):
    """A month in land 3 before a fort, with captains who lead so many heavy foot."""
    def make(*led, room=50, memory=None):
        men = {n: [HEAVY] * k for n, k in enumerate(led)}
        soldiers = lambda c: [SimpleNamespace(kind=k) for k in men[c.number]]                # noqa: E731
        monkeypatch.setattr(fort_probes.situation, "led", lambda view, c: soldiers(c))
        monkeypatch.setattr(fort_probes, "room", lambda m, c: room - len(men[c.number]))
        heads = [SimpleNamespace(number=n, name=f"c{n}", unit=SimpleNamespace(kind=CAPTAIN, province=3)) for n in men]
        m = SimpleNamespace(f=SimpleNamespace(turn=40, nation=5, commanders=heads, army=soldiers), view=SimpleNamespace(gods={}, mine=set(), holders={3: 9}, scores={}), memory=memory or {},
                            moved=set(), casters=None, did=[])

        def do(*actions, quiet=False):
            for a in actions:
                m.did.append(a)
                if a["do"] == "dismiss":
                    men[a["who"]] = []
                if a["do"] == "gather":
                    men[a["who"]] += [HEAVY] * sum(a["troops"].values())
            return True

        def everyone(team, what):
            m.did.append({"do": what, "who": [c.number for c in team]})
            m.moved |= {c.number for c in team}
        m.do, m.all, m.men = do, everyone, men
        return m, heads
    return make


def test_the_captain_with_the_fewest_men_goes_in_alone_and_runs(month):
    m, heads = month(40, 5, 30)
    assert fort_probes.FORT_PROBES.versions["one captain"](m, heads)
    assert {"do": "storm", "who": [1]} in m.did and m.moved == {1}
    assert any(a["do"] == "battle place" and a["who"] == 1 and a["order"] == "retreat" for a in m.did)
    assert sum(map(len, m.men.values())) == 75 and not m.men[1]                # the others lead his men
    assert not fort_probes.one_captain(m, heads)                                # once is enough
    m.f.turn += fort_probes.FRESH + 1
    m.moved = set()
    assert fort_probes.one_captain(m, heads)


def test_an_army_with_one_captain_has_nobody_to_send(month):
    m, heads = month(40)
    assert not fort_probes.one_captain(m, heads) and not m.did


def test_who_ran_for_us_fights_again_the_month_after(month):
    m, heads = month(40, 5)
    fort_probes.one_captain(m, heads)
    m.did.clear()
    fort_probes.back(m)
    fort_probes.back(m)
    assert m.did == [{"do": "battle place", "who": 1}]


def test_mages_inside_are_expected_until_somebody_has_looked(month, monkeypatch):
    monkeypatch.setattr(mage_strength, "skill", lambda m, levels: 200)
    m, _ = month(40)
    early = month(40)[0]
    early.f.turn = 10
    assert fort_probes.mages(m, 3) > fort_probes.mages(early, 3) > 0 and not fort_probes.soldiers(m, 3)
    m.memory["inside"] = {"3": {str(HEAVY): 7, str(MAGE): 4}}
    assert fort_probes.mages(m, 3) == 800 and fort_probes.soldiers(m, 3) == Counter({HEAVY: 7})
    m.memory["inside"] = {"3": {}}
    assert fort_probes.mages(m, 3) == 0


def test_a_look_into_a_fort_is_remembered_and_no_lost_battle():
    units = [SimpleNamespace(kind=MAGE, owner=9, number=1), SimpleNamespace(kind=CAPTAIN, owner=5, number=2)]
    battle = SimpleNamespace(province=1, sides=(5, 9), attacker=5, defender=9, winner=9, certain=True, units=units, rounds=[],
                             leaders=[SimpleNamespace(name="Zuher", unit=units[0]), SimpleNamespace(name="Waido", unit=units[1])])
    memory = {"storming": {"1": 7}}
    learn_from_battles.learn(memory, STEWARD, 5, [battle])
    assert memory["inside"] == {"1": {str(MAGE): 1}} and memory["fought"] == [] and memory["leaders inside"] == {"1": ["Zuher"]}


def test_a_god_inside_counts_as_in_the_open(month):
    m, _ = month(40)
    m.view.gods = {9: "Zuher"}
    m.memory |= {"inside": {"3": {str(MAGE): 1}}, "leaders inside": {"3": ["Zuher"]}}
    alone = fort_probes.god(m, 3)
    m.memory["inside"] = {"3": {str(MAGE): 1, str(HEAVY): 9}}
    assert alone == 4 * fort_probes.god(m, 3) > 1000
    m.memory["leaders inside"] = {"3": ["Thoas"]}
    assert fort_probes.god(m, 3) == 0
