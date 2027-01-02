"""Mages go where a search brings the most gems for the research it costs."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import search_sites
from claudeminions.bot.questions import magic_sites


def mage(number, land, **levels):
    return SimpleNamespace(number=number, unit=SimpleNamespace(province=land, kind=levels.pop("kind", 1)), levels=levels)


@pytest.fixture
def month(monkeypatch):
    """Lands 1, 2 and 3 are ours in a row, 4 beside 3 belongs to a rival."""
    near = {1: [2], 2: [1, 3], 3: [2, 4]}
    monkeypatch.setattr(search_sites.borders, "rivals", lambda v: v.foes)
    monkeypatch.setattr(search_sites.fighting_god, "awake", lambda v: None)
    monkeypatch.setattr(search_sites.mage_value, "research", lambda kind: 12)
    monkeypatch.setattr(search_sites.game_tables, "kind", lambda n: SimpleNamespace(mage=True))
    monkeypatch.setattr(search_sites, "Range", lambda m: SimpleNamespace(paths=lambda goal, team: {n: (abs(n - goal), n + (1 if goal > n else -1)) for n in near}))
    view = SimpleNamespace(mine={1, 2, 3}, near=near.get, foes={4}, reports={n: SimpleNamespace(fort=0, fort_holder=0) for n in near})
    m = SimpleNamespace(view=view, moved=set(), memory={}, searchers=None, given=[],
                        f=SimpleNamespace(nation=5, gems={}, commanders=[], army=lambda c: [], levels=lambda c: c.levels))
    m.do = lambda order, quiet=False: m.given.append(order) or True
    m.all = lambda team, do, **more: [m.do({"do": do, "who": c.number, **more}) for c in team]
    return m


def test_a_better_mage_finds_more_and_a_searched_path_nothing_new():
    assert 0 < magic_sites.gems("fire", 0, 1) < magic_sites.gems("fire", 0, 3)
    assert magic_sites.gems("fire", 2, 2) == 0 < magic_sites.gems("fire", 2, 3)
    assert magic_sites.paths({"holy": 3, "fire": 6, "air": 0}) == {"fire": 4}


def test_he_searches_where_he_is_and_then_goes_to_the_next_land_away_from_rivals(month):
    who = mage(1, 1, fire=2, earth=2)
    month.f.commanders = [who]
    search_sites.sent_out(month, who)
    assert month.given == [{"do": "search", "who": 1}] and month.memory["searched paths"] == {"1": {"fire": 2, "earth": 2}}
    month.moved, month.searchers, month.given = set(), None, []
    search_sites.sent_out(month, who)
    assert month.given == [{"do": "move", "who": 1, "to": 2}]
    month.memory["searched paths"]["2"] = {"fire": 2, "earth": 2}                       # only the land beside the rival is left
    month.searchers = None
    assert search_sites.plan(month) == {}


def test_paths_we_have_few_gems_of_go_first_and_most_stay_with_their_books(month):
    month.f.gems = {"fire": 400}
    month.f.commanders = [mage(1, 1, fire=2), mage(2, 1, earth=2), mage(3, 2, fire=2)]
    assert list(search_sites.plan(month)) == [2]


def test_nobody_goes_for_less_than_the_research_it_costs(month):
    month.f.gems, month.f.commanders = {"fire": 5000}, [mage(1, 1, fire=1)]
    assert search_sites.plan(month) == {}
