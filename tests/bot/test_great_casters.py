"""Mages who can cast a great spell: what they are worth, take along, are told, and have forged."""
from types import SimpleNamespace

import pytest

from claudeminions.bot.decisions import great_casters
from claudeminions.bot.questions.great_spells import TESTED
from claudeminions.dominions import game_tables

MARBLE = next(s for s in game_tables.spells() if s.name == "Marble Warriors" and s.school)
BOOTS = next(i for i in game_tables.items() if i.name == "Earth Boots")
KIND = 242


class File(SimpleNamespace):
    """As much of an order file as the module asks."""
    def skill(self, c): return {p: n + sum(game_tables.item(i).lifts.get(p, 0) for i in self.things[c.number]) for p, n in self.own[c.number].items()}                # noqa: E704
    def worn(self, c): return dict(enumerate(self.things[c.number]))                # noqa: E704
    def battle_gems(self, c): return self.bags[c.number]                # noqa: E704
    def why_not(self, c, order): return ""                # noqa: E704


@pytest.fixture
def month(monkeypatch):
    def make(earth, level=MARBLE.level, construction=0, gems=90, bag=0, treasury=(), lab=True):
        mages = [SimpleNamespace(number=i, unit=SimpleNamespace(province=1, kind=KIND)) for i in range(len(earth))]
        monkeypatch.setattr(great_casters.situation, "present", lambda view: mages)
        f = File(nation=51, turn=20, research={MARBLE.school: level, "Construction": construction}, own=[{"earth": n} for n in earth], things=[[] for _ in earth],
                 bags=[{"earth": bag} for _ in earth], gems={"earth": gems}, treasury=list(treasury))
        m = SimpleNamespace(f=f, view=SimpleNamespace(mine={1}, reports={1: SimpleNamespace(lab=lab)}), given=[], memory={})
        m.do = lambda *orders, quiet=False: m.given.extend(orders) or True
        return m, mages
    return make


NEED = MARBLE.needs["earth"]
BILL = TESTED["Marble Warriors"].casts * (MARBLE.gems + 1)


def test_he_is_worth_what_the_spell_did_in_the_staged_fights(month):
    m, (c,) = month([NEED - 1])
    assert great_casters.worth(m, c) == TESTED["Marble Warriors"].gold > 0


@pytest.mark.parametrize("without", [dict(level=MARBLE.level - 1), dict(gems=0), dict(lab=False)])
def test_without_the_research_or_the_gems_he_is_worth_nothing_more(month, without):
    m, (c,) = month([NEED - 1], **without)
    assert great_casters.worth(m, c) == 0 and great_casters.script(m, c) is None


def test_he_takes_the_gems_for_every_cast_and_is_told_to_cast_it(month):
    m, (c,) = month([NEED - 1])
    great_casters.equip(m, c)
    assert [(o["path"], o["gems"]) for o in m.given] == [("earth", BILL)]
    m, (c,) = month([NEED - 1], bag=BILL, lab=False)                     # on the march he has what he took
    steps, x = great_casters.script(m, c)
    assert steps == [MARBLE.number] * TESTED["Marble Warriors"].casts and x < 0


def test_a_booster_is_forged_for_who_falls_short_and_put_on(month):
    m, (c, smith) = month([NEED - 2, 2], construction=BOOTS.level)
    assert great_casters.worth(m, c) == 0
    assert great_casters.forge(m, smith) and m.given == [{"do": "forge", "who": 1, "item": BOOTS.number}]
    m, (c,) = month([NEED - 2], treasury=[BOOTS.number])
    great_casters.equip(m, c)
    assert m.given[0] == {"do": "equip", "who": 0, "item": BOOTS.number}


def test_nothing_is_forged_once_as_many_can_cast_it_as_were_tried(month):
    m, mages = month([NEED] * 3 + [NEED - 2], construction=BOOTS.level)
    assert not great_casters.forge(m, mages[0])
