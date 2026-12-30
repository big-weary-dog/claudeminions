"""What we remember about who stands in a land, put together with each month's reports. questions/garrisons.py says what they tell."""
from __future__ import annotations

from ..questions.garrisons import estimate, report
from .month import Month
from .swappable_parts import Part

GARRISONS = Part("garrisons", "how many stand in a land, from every report about it so far", scores="Scouting", keeps=("seen", "guard", "defeats"))


@GARRISONS.version("narrowed")
def remember(m: Month) -> None:
    """Put this month's reports together with what we knew. Leaves `view.averages`, `view.unsure`, `view.counted` and `view.leaders` for everybody."""
    view, memory = m.view, m.memory
    seen, turn = memory.setdefault("seen", {}), view.orders.turn
    for n in view.mine:
        memory.get("defeats", {}).pop(str(n), None)        # whoever beat us there is gone
    for n, now in view.reports.items():
        if n in view.mine or not now.scouted:
            continue
        old = seen.get(str(n))
        old = old if isinstance(old, dict) else None        # older saves kept a list
        holder, last = (old["holder"], old["turn"]) if old else (now.holder, 0)
        guard = memory.get("guard", {})
        if holder != now.holder:
            guard.pop(str(n), None)                     # someone else stands there now
            memory.get("defeats", {}).pop(str(n), None)
        elif str(n) in guard and last != turn:
            guard[str(n)] *= 0.85                       # a lost battle counts for less every month that scouts look again
            if guard[str(n)] < 100:
                del guard[str(n)]
        seen[str(n)] = report(old, now.holder, now.scouted.units, now.scouted.accuracy, turn) | {"named": list(now.scouted.kinds)}
    known = {int(n): row for n, row in seen.items() if isinstance(row, dict)}
    guess = {n: estimate(row) for n, row in known.items()}
    view.averages, view.unsure = {n: men for n, (men, _) in guess.items()}, {n: off for n, (_, off) in guess.items()}
    met = {n: row for n, row in known.items() if "kinds" in row and row["holder"] == view.holders.get(n, row["holder"])}
    view.counted = {n: {int(k): many for k, many in row["kinds"].items()} for n, row in met.items()}
    view.leaders = {n: row["leaders"] for n, row in met.items() if row.get("leaders")}       # with none left it is for follow_up_attack.py
