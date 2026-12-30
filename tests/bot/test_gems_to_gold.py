"""Gems into gold: who casts, what is kept back, and what research is worth."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import gems_to_gold, hire_mages
from claudeminions.dominions import game_tables

FIRE, EARTH, HIGH_FIRE = (next(s for s in game_tables.spells() if s.name == name) for name in ("Distill Gold", "Alchemical Transmutation", "Transmute Fire"))
PLATE = next(i for i in game_tables.items() if i.name == "Blacksteel Plate")
HOME, ABROAD = 1, 2


@pytest.fixture
def month(monkeypatch):
    def made(gems, mages, known=(FIRE, EARTH), sites=(), goal=None):
        crew = [SimpleNamespace(number=n, unit=SimpleNamespace(province=p)) for n, (p, _) in enumerate(mages, 1)]
        magic, given = {c.number: levels for c, (_, levels) in zip(crew, mages)}, []
        f = SimpleNamespace(nation=5, gems=dict(gems), rituals=list(known), commanders=crew, levels=lambda c: magic[c.number], army=lambda c: [],
                            why_not=lambda c, order: "" if c.unit.province == HOME else "no laboratory")
        view = SimpleNamespace(orders=f, mine={HOME, ABROAD}, reports={HOME: SimpleNamespace(sites=list(sites)), ABROAD: SimpleNamespace(sites=[])})

        def do(order, quiet=False):
            if order["do"] == "alchemy":
                f.gems["astral"] -= order["gems"]
                f.gems[order["to_path"]] = f.gems.get(order["to_path"], 0) + order["gems"] // 2
                given.append(("alchemy", order["gems"]))
            else:
                s = game_tables.spell(order["spell"])
                f.gems[gems_to_gold.path_of(s)] -= s.gems
                given.append((order["who"], s.name))
            return True
        monkeypatch.setattr(gems_to_gold.situation, "present", lambda view: crew)
        monkeypatch.setattr(gems_to_gold.fighting_god, "awake", lambda view: None)
        monkeypatch.setattr(gems_to_gold.spells, "unresearched", lambda view: [s for s in (FIRE, EARTH, HIGH_FIRE) if s not in known])
        return SimpleNamespace(view=view, f=f, moved=set(), memory={"goal": goal}, do=do, given=given)
    return made


def cast(m):
    gems_to_gold.cast(m)
    return m.given


def test_mages_in_a_laboratory_cast_as_long_as_the_gems_last(month):
    assert cast(month({"fire": 25}, [(HOME, {"fire": 3}), (HOME, {"fire": 1}), (HOME, {"fire": 2})])) == [(2, FIRE.name), (3, FIRE.name)]
    assert cast(month({"fire": 25}, [(ABROAD, {"fire": 1}), (HOME, {"water": 1})])) == []


def test_the_ritual_that_brings_more_for_a_gem_comes_first(month):
    assert cast(month({"fire": 10, "earth": 10}, [(HOME, {"fire": 1, "earth": 1})])) == [(1, FIRE.name)]


def test_pearls_make_up_for_missing_gems(month):
    assert cast(month({"fire": 4, "astral": 12}, [(HOME, {"fire": 1})])) == [("alchemy", 12), (1, FIRE.name)]
    assert cast(month({"fire": 4, "astral": 11}, [(HOME, {"fire": 1})])) == []


def test_the_gems_for_the_piece_we_study_for_are_kept(month):
    goal = [PLATE.name, "Construction", 1]
    assert cast(month({"earth": 12}, [(HOME, {"earth": 1})], goal=goal)) == []
    assert cast(month({"earth": 15}, [(HOME, {"earth": 1})], goal=goal)) == [(1, EARTH.name)]


def test_research_is_worth_the_gold_of_six_months(month):
    fire_site = next(s for s in map(game_tables.site, range(1, 200)) if s.gems == {"fire": 1})
    of = lambda *a, **k: {g[0]: round(g[3] * gems_to_gold.GOLD) for g in gems_to_gold.goals(month(*a, **k))}          # noqa: E731
    assert of({"fire": 34}, [(HOME, {"fire": 1})], known=(), sites=[fire_site.number]) == {FIRE.name: 1000}
    assert of({"fire": 9}, [(HOME, {"fire": 1})], known=()) == {}
    assert of({"fire": 990}, [(ABROAD, {"fire": 1})], known=()) == {FIRE.name: 6 * 250}                                 # one mage, six months
    assert of({"fire": 20, "earth": 20}, [(HOME, {"fire": 1, "earth": 1})], known=(FIRE,)) == {EARTH.name: 400}


def test_a_later_ritual_counts_only_what_it_adds_to_the_one_on_the_way(month):
    worth = {g[0]: round(g[3] * gems_to_gold.GOLD) for g in gems_to_gold.goals(month({"fire": 20}, [(HOME, {"fire": 2})], known=()))}
    assert worth == {FIRE.name: 500, HIGH_FIRE.name: 200}


def test_one_caster_of_a_ritual_is_enough_when_hiring(month):
    goal = [HIGH_FIRE.name, HIGH_FIRE.school, HIGH_FIRE.level]
    assert hire_mages.sought(month({}, [(HOME, {"fire": 1})], goal=goal)) == HIGH_FIRE.needs
    assert hire_mages.sought(month({}, [(HOME, {"fire": 2})], goal=goal)) == {}
