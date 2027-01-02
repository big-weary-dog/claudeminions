"""What each kind of fort does, and how much of its month each commander takes, against what the game did when we hosted it."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import hire_commanders
from claudeminions.bot.questions import land_production
from claudeminions.dominions import fort_types, game_tables
from claudeminions.dominions.install import find_install
from claudeminions.dominions.order_file import Given, Province

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")

# three plain commanders were ordered in each of the 32 kinds of fort: so many came
CAME = (1, 2, 2, 3, 1, 2, 2, 3, 2, 2, 2, 2, 2, 3, 1, 2, 2, 3, 3, 1, 2, 2, 3, 2, 3, 1, 1, 2, 2, 2, 3, 1)
# the share of the resources next door that went into soldiers, at least and at most, where resources were what ran out
DREW = {2: (.26, .32), 3: (.40, .50), 5: (.10, .14), 8: (.56, .61), 9: (.41, .43), 10: (.21, .24), 12: (.34, .38), 13: (.44, .49),
        16: (.21, .27), 17: (.41, .44), 20: (.06, .10), 21: (.13, .18), 24: (.36, .39), 25: (.53, .59), 26: (.01, .04), 28: (.14, .18), 32: (.11, .15)}
# months until each type of commander came to a palisade
HIRED = {1: (54, 56, 60, 70, 114, 115, 117, 148, 162, 163, 169, 204, 214, 274, 283, 426, 428, 429, 437, 440, 484, 510, 683, 729, 730,
             887, 896, 1119, 1127, 1128, 1313, 1398, 1436, 1531, 1963, 1974, 2010, 2029, 2288, 2467, 2575, 2647, 2654, 2655, 2660,
             2666, 3334, 3347, 3638, 3670, 3671, 3672, 3682),
         2: (42, 43, 152, 160, 170, 224, 275, 325, 658, 804, 808, 813, 893, 913, 1136, 1143, 1145, 1189, 1283, 1284, 1361, 1591,
             1608, 1888, 1890, 1891, 2038, 2060, 2656, 3679, 3830),
         4: (86, 203, 3340)}


@pytest.mark.parametrize("number, came", list(enumerate(CAME, 1)))
def test_every_kind_of_fort_raises_as_many_commanders_as_it_did(number, came):
    assert fort_types.kind(number).places == came


def test_forts_draw_no_less_than_we_saw():
    """Not all that is drawn can be spent on whole soldiers, and some forts were short of gold, so the table may be higher."""
    assert all(low <= fort_types.kind(n).draws + .02 for n, (low, _) in DREW.items())


def test_the_forts_everybody_builds():
    """As the manual has them on page 25."""
    assert fort_types.kind(1) == fort_types.Fort(5, 1000, 1, 1.5, 0.15, grows=2, walls=200, guards=10)
    assert [(f.months, f.gold, f.places, f.recruits, f.draws) for f in map(fort_types.kind, (2, 3, 4))] == [
        (3, 600, 2, 1.75, 0.3), (3, 600, 2, 2.0, 0.45), (3, 600, 3, 2.25, 0.6)]
    with pytest.raises(game_tables.DataError):
        fort_types.kind(99)


@pytest.mark.parametrize("months", HIRED)
def test_every_commander_takes_as_long_as_it_did(months):
    assert {k: game_tables.kind(k).place for k in HIRED[months]} == dict.fromkeys(HIRED[months], months)


FRIAR, SMITH = 148, 325             # one place, and two


def fort_month(monkeypatch, fort):
    """A function that lets a fort hire whoever is wanted, month after month, once somebody else has hired *before*. It gives who was ordered, and the land."""
    here = Province(1, "", [], [])
    queue = here.commanders

    def month(*picks, gold=5000, before=()):
        f = SimpleNamespace(gold=gold, turn=3, provinces={1: here})
        ordered = []
        queue.extend((k, 1) for k in before)

        def do(a):
            new = [int(k) for k in a["commanders"]]
            queue.extend((k, 1) for k in new)
            ordered.extend(new)
            f.gold -= 100
            return True
        m = SimpleNamespace(f=f, view=SimpleNamespace(orders=f, reports={1: SimpleNamespace(fort=fort)}), memory={}, do=do)
        monkeypatch.setattr(hire_commanders.recruitable_units, "hiring", lambda view, n: {"commanders": {}, "troops": {}})
        monkeypatch.setattr(hire_commanders, "wanted", lambda m, n, can, left_over=False: [(k, 100) for k in picks[len(ordered):]])
        hire_commanders.commander(m, 1)
        return ordered
    return month, here


@pytest.mark.parametrize("fort, picks, hired", [
    (3, [FRIAR] * 3, 2), (4, [FRIAR] * 3, 3), (1, [FRIAR] * 3, 1), (3, [SMITH] * 3, 1), (1, [SMITH] * 3, 1), (4, [SMITH] * 3, 2), (3, [FRIAR, SMITH], 2)])
def test_a_fort_hires_until_its_places_are_used(monkeypatch, fort, picks, hired):
    month, _ = fort_month(monkeypatch, fort)
    assert month(*picks) == picks[:hired]


def test_who_was_begun_takes_only_what_is_missing(monkeypatch):
    """Seen in a hosted game: a captain and a mage ordered together, another captain the month after, and in the third month all three were there."""
    month, here = fort_month(monkeypatch, 3)
    assert month(FRIAR, SMITH) == [FRIAR, SMITH]
    del here.commanders[0]                                                  # the captain has come
    here.begun = Given(points=1), Given()
    assert month(FRIAR, FRIAR) == [FRIAR]
    here.commanders.clear()
    assert month(SMITH, FRIAR) == [SMITH]


def test_a_palisade_raises_a_mage_in_two_months(monkeypatch):
    month, here = fort_month(monkeypatch, 1)
    assert month(SMITH, SMITH) == [SMITH]
    here.begun = Given(points=1), Given()
    assert month(SMITH) == []


@pytest.mark.parametrize("fort, hired", [(0, 0), (1, 0), (3, 1), (4, 2)])
def test_whom_somebody_else_has_ordered_takes_a_place(monkeypatch, fort, hired):
    """Also in a land without a fort, where a laboratory hires mages: scouts and builders are hired before them, and in a court game whoever holds the land hires too."""
    month, here = fort_month(monkeypatch, fort)
    for _ in range(2):
        assert month(*[FRIAR] * 3, before=[FRIAR]) == [FRIAR] * hired
        here.commanders.clear()
    assert month(FRIAR) == [FRIAR]


@pytest.mark.parametrize("queue, got, free", [([], 0, 2), ([SMITH], 1, 1), ([SMITH, FRIAR], 1, 0), ([SMITH, FRIAR], 0, -1), ([FRIAR, FRIAR], 0, 0), ([FRIAR], 1, 2)])
def test_a_queue_leaves_the_places_that_nobody_still_needs(queue, got, free):
    """The last has his place already and waits for resources."""
    here = Province(1, "", [(k, 100) for k in queue], [], (Given(points=got), Given()))
    view = SimpleNamespace(orders=SimpleNamespace(provinces={1: here}), reports={1: SimpleNamespace(fort=3)})
    assert land_production.free_places(view, 1) == free


def test_nobody_is_hired_without_gold(monkeypatch):
    month, _ = fort_month(monkeypatch, 4)
    assert month(FRIAR, FRIAR, FRIAR, gold=110) == [FRIAR]


# what the game charged in staged months: a laboratory, a temple, a temple in a forest, a new fort and raising a palisade
CHARGED = {60: (600, 600, 600, 1000, 600), 50: (300, 600, 600, 1000, 600), 57: (600, 300, 300, 1000, 600), 81: (600, 300, 300, 1000, 600),
           52: (600, 600, 300, 1000, 600), 53: (600, 600, 300, 1500, 900)}


@pytest.mark.parametrize("nation", CHARGED)
def test_buildings_cost_what_the_game_charged(nation):
    assert (fort_types.house(nation, "lab"), fort_types.house(nation, "temple"), fort_types.house(nation, "temple", forest=True), fort_types.price(nation),
            fort_types.price(nation, 1)) == CHARGED[nation]
    assert fort_types.house(53, "lab", forest=True) == 300


def test_forts_grow_as_high_as_the_game_let_them():
    assert [n for n in (60, 50, 52, 53, 70, 71) if not fort_types.after(n, 1)] == [53]
    assert [n for n in (60, 57, 50, 71, 52, 53, 70) if not fort_types.after(n, 2)] == [52, 53, 70]
    assert not any(fort_types.after(n, 3) for n in (60, 57, 50, 61, 81, 71))


def test_a_mason_builds_one_step_higher():
    """From the manual. We have not seen it in the game."""
    mason = next(k for k in game_tables.nation(61).home_commanders if game_tables.kind(k).value(fort_types.MASON))
    assert fort_types.after(61, 3) == 0 and fort_types.after(61, 3, mason) == 4
