"""What the month's gold is spent on besides buildings, and in which order."""
from __future__ import annotations

from . import commanders, defences, leading, mercenaries, soldiers, villages
from .month import Month
from .parts import Part


def offices(m: Month) -> list[int]:
    """Where we can hire more than the local people: forts and laboratories, the capital first."""
    v = m.view
    return [n for n in sorted(v.mine, key=lambda n: (n != v.home, n)) if (v.reports[n].fort or v.reports[n].lab) and v.reports[n].fort_holder == m.f.nation]


def recruit(m: Month, n: int) -> None:
    """The commander of the month, then soldiers where there is a fort."""
    commanders.commander(m, n)
    if m.view.reports[n].fort:
        soldiers.garrison(m, n)


RECRUIT = Part("recruiting", "everything the month's gold is spent on, except buildings",
               scores="Recruiting", keeps=("led", "queued", "better", "no mercs"))


@RECRUIT.version("rules")
def purse(m: Month) -> None:
    """Scouts, commanders and soldiers where there is a fort or a laboratory, mercenaries, villagers, local guards. In this order."""
    leading.LEAD(m).hire()
    commanders.scouts(m)
    mercenaries.MERCS(m).first()
    for n in offices(m):
        recruit(m, n)
    mercenaries.MERCS(m).last()
    villages.villagers(m)
    defences.guards(m)
    soldiers.leftovers(m)
    defences.walls(m)
