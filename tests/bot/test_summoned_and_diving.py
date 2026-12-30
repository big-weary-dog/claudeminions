"""Undead and magic beings get a leader with a gift for them, and whoever breathes under water may go there."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import assign_leaders, building
from claudeminions.bot.decisions.month import Month
from claudeminions.bot.decisions.temperament import STEWARD
from claudeminions.bot.questions import situation, travel
from claudeminions.dominions import game_tables, order_codes
from claudeminions.dominions.constants import SEA
from claudeminions.dominions.install import find_install

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")

COMMANDER, NECROMANCER, MOTHER, MOUND_KING, PALE_ONE, LONGDEAD, VINE_MAN, MILITIA = 34, 310, 152, 188, 1463, 194, 361, 30


def test_who_needs_whom():
    needs = {n: game_tables.kind(n).needs_leader_for for n in (LONGDEAD, VINE_MAN, MILITIA)}
    assert needs == {LONGDEAD: "undead", VINE_MAN: "magic", MILITIA: ""}
    leads = lambda n, sort, **levels: game_tables.kind(n).leads_summoned(sort, levels)          # noqa: E731
    assert (leads(COMMANDER, "undead"), leads(COMMANDER, "magic")) == (0, 0)
    assert leads(NECROMANCER, "undead", death=2) == 100 and leads(MOUND_KING, "undead") == 100
    assert leads(MOTHER, "magic", nature=1, glamour=1, holy=1) == 20 and leads(MOTHER, "magic", astral=2) == 40


@pytest.fixture
def month(monkeypatch):
    """One land of ours, with these commanders in it, as (type, levels), and these soldiers whom nobody leads."""
    def make(heads, men):
        people = [SimpleNamespace(number=n, name=f"c{n}", order=order_codes.DEFEND, unit=SimpleNamespace(kind=k, province=1)) for n, (k, _) in enumerate(heads, 1)]
        f = SimpleNamespace(turn=30, nation=52, commanders=people, army=lambda c: [], worn=lambda c: {}, levels=lambda c: heads[c.number - 1][1])
        m = Month(SimpleNamespace(orders=f, mine={1}, gods={}, home=1), STEWARD)
        m.do = lambda *actions, quiet=False: m.given.extend(actions)
        monkeypatch.setattr(situation, "idle_troops", lambda view, n, special=False: [SimpleNamespace(kind=k) for k in men] if special else [])
        monkeypatch.setattr(building, "mason", lambda m: 0)
        assign_leaders.gifted(m)
        return [(a["who"], a["troops"]) for a in m.given]
    return make


def test_a_captain_with_the_gift_comes_first_and_the_others_stay(month):
    assert month([(COMMANDER, {}), (NECROMANCER, {"death": 2}), (MOUND_KING, {})], [LONGDEAD] * 40) == [(3, {str(LONGDEAD): 40})]
    assert month([(COMMANDER, {})], [LONGDEAD] * 40) == []


def test_a_mage_leads_as_many_as_he_can_but_not_for_a_few(month):
    many = game_tables.kind(MOTHER).leads_summoned("magic", {"nature": 5})
    assert month([(MOTHER, {"nature": 5})], [VINE_MAN] * 90) == [(1, {str(VINE_MAN): many})]
    assert month([(MOTHER, {"nature": 5})], [VINE_MAN]) == []


def test_only_an_army_that_breathes_there_goes_under_water():
    lands = travel.Lands({1: [2, 3], 2: [1], 3: [1]}, {1: 0, 2: SEA, 3: 0}, {}, {1}, blocked={2})
    go = lambda *kinds: set(travel.reach(lands, 1, travel.pace([PALE_ONE], kinds)))          # noqa: E731
    assert go(PALE_ONE) == {2, 3} and go(MILITIA) == {3}
    swimmer = travel.Pace(20, frozenset(), True, True, True)
    assert set(travel.reach(lands, 1, swimmer)) == {2}, "who lives in the sea alone does not come out"
    assert travel.step(lands, 1, 2, swimmer) == 3 + 5 + 4


def test_a_ring_takes_a_mage_and_her_soldiers_under_water():
    mage, men = SimpleNamespace(number=1, unit=SimpleNamespace(kind=MOTHER)), [SimpleNamespace(kind=VINE_MAN, number=5)]
    orders = lambda *items, army=men: SimpleNamespace(army=lambda c: army, march=lambda c: 14, worn=lambda c: dict(enumerate(items)))        # noqa: E731
    dives = lambda f: travel.pace_of(f, [mage]).dives          # noqa: E731
    assert dives(orders(327)) and not dives(orders()) and not dives(orders(327, army=[SimpleNamespace(kind=MILITIA, number=5)]))
