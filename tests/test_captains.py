"""Who is a captain, who is a scout, and how soldiers and those who lead them come together."""
from types import SimpleNamespace

import pytest

from pforge.dominions.install import find_install
from pforge.players import codes, gamedata, steward
from pforge.players.bots import Bot

pytestmark = pytest.mark.skipif(find_install() is None, reason="reads the installed game")


def someone(number, kind, land, order=codes.DEFEND):
    return SimpleNamespace(number=number, name=f"No. {number}", order=order, unit=SimpleNamespace(kind=kind, province=land, number=1000 + number))


def realm(*people, idle=None, nation=52):
    """Lands 1 to 5 in a row are ours and 1 is the capital; 6, at the end, is free. *idle* says how many wait for a leader in each land."""
    why_not = lambda c, what: "" if what == codes.PREACH and gamedata.kind(c.unit.kind).priest else "no"             # noqa: E731
    soldiers = {n: SimpleNamespace(number=n, province=land, squad=-1, owner=nation, kind=18)
                for n, land in enumerate(land for land, many in (idle or {}).items() for _ in range(many))}
    f = SimpleNamespace(turn=5, nation=nation, gold=0, commanders=list(people), units=soldiers, army=lambda c: [], why_not=why_not, levels=lambda c: {})
    mine = {1, 2, 3, 4, 5}
    return SimpleNamespace(orders=f, mine=mine, home=1, silent=set(), gods={}, near=lambda n: [m for m in (n - 1, n + 1) if 1 <= m <= 6],
                           paths=lambda to: {p: (abs(p - to), p + (to > p) - (to < p)) for p in mine})


@pytest.mark.parametrize("nation, captain", [(52, 2118), (61, 148), (70, 2467), (80, 283)])
def test_a_captain_who_can_hide_is_no_scout(nation, captain):
    kind = gamedata.kind(captain)
    assert kind.stealthy and kind.leads >= 40
    view = realm(someone(1, captain, 4), nation=nation)
    assert steward.household(view, {}) == []                    # and so _errands sends them for soldiers


@pytest.mark.parametrize("scout", [430, 426, 1963, 786])
def test_scouts_still_look_around(scout):
    order, = steward.household(realm(someone(1, scout, 5)), {})
    assert (order["do"], order["to"]) == ("sneak", 6)


def test_harpies_who_lead_a_handful_count_as_scouts():
    """Pangaea hired one harpy after another, since nobody who can lead was counted."""
    view = realm(someone(1, 430, 5), someone(2, 2118, 2), someone(3, 429, 3))
    assert Bot._spies(SimpleNamespace(f=view.orders)) == 2                                       # the harpy and the assassin


def test_captains_are_not_hired_as_scouts(monkeypatch):
    monkeypatch.setattr(steward.brief, "hiring", lambda view, n: {"commanders": {2118: 30, 430: 35}, "troops": {}})
    assert steward.scout(None, 1) == (430, 35)
