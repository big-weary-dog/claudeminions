"""Local guards: where they are wanted, and what to do with the last of the gold."""
from __future__ import annotations

from ..questions.borders import front, quiet, rivals
from .budget import allowance, spare
from .month import Month

SHARE = 1 / 30              # of the soldiers' gold that one land's guards may cost: about 1,600 gold for ten new ones. Before, 350 had to be
                            # left after the soldiers, and on recorded turns it was from about there on


def beside_rivals(m: Month) -> None:
    """Ten local guards where a rival could walk in, before the soldiers take the gold."""
    f, v, threat = m.f, m.view, rivals(m.view)
    for n in sorted(v.mine, key=lambda n: (n != v.home, n)):
        now, level = f.facts(n)["defence"], min(10, (v.reports[n].population or 0) // 10)
        if now < level and v.reports[n].fort_holder == f.nation and any(x in threat for x in v.near(n)) and sum(range(now + 1, level + 1)) <= SHARE * allowance(m):
            m.do({"do": "raise defence", "at": n, "level": level}, quiet=True)


def guards(m: Month) -> None:
    """Local guards in the forts, and on the border for those who like to be safe."""
    f, v, t = m.f, m.view, m.temper
    for n in sorted(v.mine, key=lambda n: (n != v.home, n)):
        level = 15 if v.reports[n].fort and f.turn > 7 else 0
        level = min(level, (v.reports[n].population or 0) // 10)
        if level > f.facts(n)["defence"] and v.reports[n].fort_holder == f.nation and f.gold > 350 + m.saving // 3:
            m.do({"do": "raise defence", "at": n, "level": level}, quiet=True)
    if t.defence and f.gold > 250 + m.saving:
        for n in sorted(v.mine):
            if front(v, n) and v.reports[n].fort_holder == f.nation and f.gold > 200:
                level = min(t.defence, (v.reports[n].population or 0) // 10, 100)
                if f.facts(n)["defence"] < level:
                    m.do({"do": "raise defence", "at": n, "level": level}, quiet=True)


def walls(m: Month) -> None:
    """The rest becomes local guards. They never march, so they come last."""
    f, v, threat = m.f, m.view, rivals(m.view)
    for step in (10, 15, 20, 25):
        for n in sorted(quiet(v), key=lambda n: (-sum(x in threat for x in v.near(n)), -front(v, n), n)):
            if spare(m) < 150 or not front(v, n):
                break
            now, level = f.facts(n)["defence"], min(step, (v.reports[n].population or 0) // 10)
            if now < level and sum(range(now + 1, level + 1)) <= spare(m):
                m.do({"do": "raise defence", "at": n, "level": level}, quiet=True)
