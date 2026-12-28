"""Who raises a fort stays until it stands, and a fort that nobody works on gets somebody."""
from dataclasses import dataclass
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import assign_leaders, building, march_range, prophets_and_thrones
from claudeminions.bot.decisions.month import Month
from claudeminions.bot.decisions.temperament import STEWARD
from claudeminions.bot.questions import buildings, situation, travel
from claudeminions.dominions import game_tables, order_codes

LINKS = {1: [2], 2: [1, 3], 3: [2]}


def commander(number, land, order=order_codes.DEFEND):
    return SimpleNamespace(number=number, name=f"c{number}", order=order, unit=SimpleNamespace(province=land, kind=1))


@pytest.fixture
def month(monkeypatch):
    """Three lands in a row, a fort in the first and another begun in the third. All the forts that are wanted."""
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=False, stealthy=False, leads=40, sacred=False))
    monkeypatch.setattr(march_range.Range, "pace", lambda self, team, more=(): travel.Pace(0, frozenset(), False))
    monkeypatch.setattr(march_range.Range, "ways", lambda self, start, who, won: self.view.near(start))
    monkeypatch.setattr(building, "forts_wanted", lambda *a: 2)
    monkeypatch.setattr(buildings, "lab_sites", lambda view: [])
    land = lambda fort, building: SimpleNamespace(fort=fort, building=building, lab=True, temple=True)                      # noqa: E731
    f = SimpleNamespace(nation=5, turn=12, gold=300, commanders=[], army=lambda c: [], levels=lambda c: {})
    view = SimpleNamespace(mine=[1, 2, 3], borders={}, near=LINKS.get, home=1, gods={}, orders=f, reports={1: land(1, 0), 2: land(0, 0), 3: land(0, 1)},
                           paths=lambda to: {p: (abs(p - to), p + (to > p) - (to < p)) for p in LINKS})

    def people(*them):
        f.commanders = list(them)
        out = Month(view, STEWARD)
        out.do = lambda *actions, quiet=False: not out.given.extend(actions)
        return out
    return people


def test_nobody_else_is_sent_while_the_builder_is_at_work(month):
    now = month(commander(7, 3, order_codes.FORT), commander(8, 1))
    building.BUILD(now)
    assert building.mason(now) == 0 and now.given == []


def test_an_abandoned_fort_gets_a_new_builder(month):
    building.BUILD(now := month(commander(7, 1), commander(8, 1)))
    assert [(a["do"], a["to"]) for a in now.given] == [("move", 2)]


def test_the_work_goes_on_without_paying_again(month):
    building.BUILD(now := month(commander(7, 3), commander(8, 3)))
    assert [a["do"] for a in now.given] == ["build fort"]


def test_a_builder_is_given_no_soldiers(month, monkeypatch):
    monkeypatch.setattr(situation, "idle_troops", lambda view, n: [SimpleNamespace(kind=1)] * 20)
    monkeypatch.setattr(assign_leaders.travel, "keeps_up", lambda captain, men, most: True)
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=False, leads=40, arms=10))
    now = month(commander(7, 3, order_codes.FORT))
    monkeypatch.setattr(building, "mason", lambda m: 0)
    assign_leaders.fill(now)
    assert now.given == []
    assert [a["who"] for a in assign_leaders.muster(now.view)] == [7]


# the first new fort, by its date

@pytest.fixture
def dated(month, monkeypatch):
    """Only the capital stands. The third land is the place for the first new fort, which takes 5 months and 1,000 gold."""
    monkeypatch.setattr(building, "fort_kind", lambda n: SimpleNamespace(months=5))
    monkeypatch.setattr(building, "fort_price", lambda nation: 1000)
    monkeypatch.setattr(building, "fort_sites", lambda view, crowded=False: [3])
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=False, stealthy=False, leads=10, sacred=False))

    def now(turn, gold, *them, heads=200, income=1000):
        m = month(*them)
        m.view.reports[3].building = 0
        m.view.scores = {5: [SimpleNamespace(income=income)]}
        m.f.turn, m.f.gold, m.memory = turn, gold, {"heads": heads}
        return m
    return now


@pytest.mark.parametrize("turn, gold, kept", [(4, 900, 0), (5, 900, 0), (6, 900, 400), (6, 300, 300)])
def test_only_what_next_months_will_not_bring_is_kept_for_the_first_fort(dated, turn, gold, kept):
    """800 of the income are sure next month and 900 the month after, and 200 of it go to mages and captains each time."""
    building.BUILD(m := dated(turn, gold, commander(7, 3)))
    assert (m.saving, m.due) == (kept, kept) and m.given == []


def test_the_first_fort_is_ordered_in_its_month(dated):
    building.BUILD(m := dated(7, 1000, commander(7, 3)))
    assert [a["do"] for a in m.given] == ["build fort"] and m.saving == 0


def test_nothing_is_kept_while_there_is_no_place_for_a_fort(dated, monkeypatch):
    """One of 72 recorded nations stood in its capital for a year and kept up to 820 gold that its soldiers needed to get out."""
    monkeypatch.setattr(building, "fort_sites", lambda view, crowded=False: [])
    building.BUILD(m := dated(8, 900, commander(7, 1)))
    assert (m.saving, m.due, m.builder, m.given) == (0, 0, False, [])


def test_it_is_ordered_earlier_only_with_idle_gold(dated):
    m = dated(6, 1000, commander(7, 3))
    building.BUILD(m)
    assert m.given == []
    building.with_idle_gold(m)
    assert [a["do"] for a in m.given] == ["build fort"]


@pytest.mark.parametrize("turn, gold, idle, land, given, kept", [
    (3, 1200, 0, 3, ["build fort"], 0),             # the mages' 200 are still there, only this month's soldiers are given up
    (3, 1100, 0, 3, [], 0),                         # it would cost mages, and without idle gold next month will not pay it either
    (3, 1100, 300, 3, [], 300),                     # next month pays it with what lay idle, so that is kept
    (3, 1200, 300, 3, ["build fort"], 0),
    (2, 900, 100, 3, [], 100)])                     # idle gold is put aside from the start, and nothing else
def test_it_is_ordered_earlier_for_one_months_soldiers(dated, turn, gold, idle, land, given, kept):
    m = dated(turn, gold, commander(7, land))
    m.memory["idle"] = idle
    building.BUILD(m)
    assert ([a["do"] for a in m.given], m.saving) == (given, kept)


# its laboratory

@pytest.mark.parametrize("done, land, given, kept", [
    (1, 1, [], 0),                                  # a month too early for two months of road, and the months until then bring the gold
    (2, 1, ["move"], 0),
    (2, 3, [], 0),
    (3, 3, [], 0),
    (4, 3, ["build lab"], 0),
    (3, 2, ["move"], 0)])
def test_a_mage_comes_for_the_laboratory_as_late_as_he_can(month, monkeypatch, done, land, given, kept):
    monkeypatch.setattr(buildings, "kind", lambda n: SimpleNamespace(months=5))
    monkeypatch.setattr(buildings, "would_train", lambda view, n, temple=False: True)
    m = month(commander(7, 3, order_codes.FORT), commander(8, land))
    m.view.scores = {5: [SimpleNamespace(income=1000)]}
    m.view.reports[3].lab, m.view.reports[3].months = False, done
    m.f.gold, m.f.levels, m.f.bill = 700, lambda c: {"fire": 1}, lambda land, what: 600
    building.BUILD(m)
    assert [a["do"] for a in m.given] == given and m.saving == kept


@pytest.mark.parametrize("somebody", [False, True])
def test_gold_is_kept_for_a_laboratory_only_if_somebody_can_build_it(month, monkeypatch, somebody):
    """The fort stands in a month, and an income of 400 less 150 for commanders brings too little for a laboratory of 600."""
    monkeypatch.setattr(buildings, "kind", lambda n: SimpleNamespace(months=5))
    monkeypatch.setattr(buildings, "would_train", lambda view, n: True)
    m = month(commander(7, 3, order_codes.FORT), *[commander(8, 3)] * somebody)
    m.view.reports[3] = SimpleNamespace(fort=0, building=1, months=3, lab=False)
    m.view.scores = {5: [SimpleNamespace(income=400)]}
    m.f.gold, m.f.levels, m.f.bill, m.memory = 500, lambda c: {"fire": 1} if c.number == 8 else {}, lambda n, what: 600, {"heads": 150}
    building.BUILD(m)
    assert (m.saving > 0, m.due > 0, m.given) == (somebody, somebody, [])


def test_of_two_builders_the_one_who_is_there_in_time_goes(dated):
    building.BUILD(m := dated(6, 500, commander(7, 1), commander(8, 2)))
    assert [(a["who"], a["to"]) for a in m.given] == [(8, 3)]


@pytest.mark.parametrize("friar, builder", [(True, 7), (False, 0)])
def test_a_captain_may_build_if_a_stealthy_one_leads_the_army(dated, monkeypatch, friar, builder):
    """Marignon's captains are stealthy friars, who do not build. A commander at the place counted as its only captain, so it had no builder for two months."""
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=False, stealthy=k == 2, leads=50))
    m = dated(7, 1000, commander(7, 3), *[commander(8, 1)] * friar)
    if friar:
        m.f.commanders[1].unit.kind = 2
    assert building.mason(m) == builder


def test_a_captain_at_work_on_a_fort_does_not_lead_the_army(month, monkeypatch):
    monkeypatch.setattr(building, "forts_wanted", lambda *a: 3)
    now = month(commander(7, 3, order_codes.FORT), commander(8, 1))
    assert now.on_site == {7} and building.mason(now) == 0


def test_the_builder_does_not_leave_a_place_he_can_begin_at_for_one_that_is_too_far(dated, monkeypatch):
    monkeypatch.setattr(building, "fort_sites", lambda view, crowded=False: [3, 2] if crowded else [3])
    building.BUILD(m := dated(7, 1000, commander(7, 2)))
    assert [a["do"] for a in m.given] == ["build fort"]
    building.BUILD(m := dated(6, 1000, commander(7, 2)))
    assert [(a["do"], a["to"]) for a in m.given] == [("move", 3)]


def test_the_mage_at_a_fort_nearly_done_is_not_sent_to_another(month, monkeypatch):
    monkeypatch.setattr(buildings, "kind", lambda n: SimpleNamespace(months=5))
    monkeypatch.setattr(buildings, "would_train", lambda view, n, temple=False: True)
    m = month(commander(6, 2, order_codes.FORT), commander(7, 3, order_codes.FORT), commander(8, 3))
    m.view.scores = {5: [SimpleNamespace(income=1000)]}
    m.view.reports[2] = SimpleNamespace(fort=0, building=1, lab=False, temple=True, months=3)
    m.view.reports[3].lab, m.view.reports[3].months = False, 4
    m.f.gold, m.f.levels, m.f.bill = 700, lambda c: {"fire": 1}, lambda land, what: 600
    building.BUILD(m)
    assert [(a["do"], a["who"]) for a in m.given] == [("build lab", 8)]


def test_a_mage_who_came_late_builds_where_the_fort_stands_before_he_goes_on(dated, monkeypatch):
    monkeypatch.setattr(buildings, "kind", lambda n: SimpleNamespace(months=5))
    monkeypatch.setattr(buildings, "would_train", lambda view, n, temple=False: True)
    now = dated(12, 1000, commander(8, 3))
    now.view.reports[2] = SimpleNamespace(fort=0, building=1, lab=False, temple=True, months=3)
    now.view.reports[3].fort, now.view.reports[3].lab = 1, False
    now.f.levels, now.f.bill = lambda c: {"fire": 1}, lambda land, what: 600
    building.laboratory(now, now.f.commanders)
    assert [(a["do"], a["who"]) for a in now.given] == [("build lab", 8)]


def test_the_builder_hired_last_month_is_not_made_prophet(dated, monkeypatch):
    monkeypatch.setattr(prophets_and_thrones, "vacant", lambda view, memory: True)
    monkeypatch.setattr(prophets_and_thrones, "anybody", lambda m, c: True)
    made = lambda m: [a["who"] for a in m.given if a["do"] == "become prophet"]                    # noqa: E731
    for people, prophet in (([commander(7, 3)], []), ([commander(7, 3), commander(8, 1)], [8])):
        now = dated(7, 0, *people)
        now.memory.pop("mason", None)
        now.view.reports = {n: SimpleNamespace(**{**vars(r), "throne": False}) for n, r in now.view.reports.items()}
        prophets_and_thrones.faith(now)
        assert made(now) == prophet


def test_where_only_holy_mages_can_be_had_a_priest_builds_the_temple_with_the_laboratory(dated, monkeypatch):
    monkeypatch.setattr(buildings, "kind", lambda n: SimpleNamespace(months=5))
    monkeypatch.setattr(buildings, "would_train", lambda view, n, temple=False: temple or view.reports[n].temple)
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=False, stealthy=False, leads=10, sacred=False))
    for gold, built in ((1300, [("build lab", 8), ("build temple", 9)]), (700, [("build lab", 8)]), (300, [])):
        now = dated(11, gold, commander(7, 3, order_codes.FORT), commander(8, 3), commander(9, 3), income=300)
        for n, land in now.view.reports.items():
            land.temple, land.building, land.lab, land.months = n == 1, int(n == 3), n != 3, 4
        now.f.levels, now.f.bill = lambda c: {9: {"holy": 1}, 8: {"fire": 1}}.get(c.number, {}), lambda land, what: 600
        now.do = lambda *a, now=now, quiet=False: not (now.given.extend(a), setattr(now.f, "gold", now.f.gold - 600))[0]
        building.laboratory(now, now.f.commanders)
        assert [(a["do"], a["who"]) for a in now.given] == built and (now.due > 0) == (len(built) < 2)
        assert not now.priest
    now.f.commanders, now.f.provinces = [commander(8, 1)], {n: SimpleNamespace(commanders=[]) for n in LINKS}
    building.laboratory(now, now.f.commanders)
    assert now.priest == 3                          # nobody holy: one has to be trained for that fort
    now.priest, now.f.commanders = 0, [commander(8, 1), commander(9, 1)]
    monkeypatch.setattr(building, "nearest", lambda m, who, sites: building.FAR)
    building.with_the_fort(now, now.f.commanders)
    assert not now.priest                           # one is idle, though he cannot get there: no second one


@pytest.mark.parametrize("others, builds", [([], []), ([commander(8, 1)], [9])])
def test_the_only_captain_does_not_leave_to_build_a_temple(dated, monkeypatch, others, builds):
    monkeypatch.setattr(buildings, "lacking", lambda view, n: [order_codes.TEMPLE] * (n == 3))
    monkeypatch.setattr(buildings, "kind", lambda n: SimpleNamespace(months=5))
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=False, stealthy=False, leads=50, sacred=True))
    now = dated(11, 700, commander(9, 3), *others)
    now.f.provinces, now.f.bill = {n: SimpleNamespace(commanders=[]) for n in LINKS}, lambda land, what: 600
    now.view.reports[3].building, now.view.reports[3].months = 1, 4
    monkeypatch.setattr(building, "mason", lambda m: 0)
    building.with_the_fort(now, [c for c in now.f.commanders if c.number == 9])
    assert [a["who"] for a in now.given] == builds


@pytest.mark.parametrize("bare, with_temple, lab, expected", [
    ([1], [1], False, [order_codes.LAB]),
    ([], [1], False, [order_codes.LAB, order_codes.TEMPLE]),
    ([], [1], True, [order_codes.TEMPLE]),
    ([], [], False, [])])                           # a temple would not help either
def test_what_a_fort_lacks_to_train_mages(monkeypatch, bare, with_temple, lab, expected):
    @dataclass
    class Land:
        fort: int = 0
        building: int = 1
        lab: bool = False
        temple: bool = False
    monkeypatch.setattr(game_tables, "kind", lambda k: SimpleNamespace(mage=k == 1))
    monkeypatch.setattr(buildings.recruitable_units, "hiring", lambda view, n: {"commanders": dict.fromkeys(with_temple if view.reports[n].temple else bare, 100)})
    assert buildings.lacking(SimpleNamespace(reports={3: Land(lab=lab)}), 3) == expected
