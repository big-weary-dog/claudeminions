"""Which rivals' forts we know of, also in months when nobody of ours stands there.

A fort shows to somebody who stands in its land, or by scrying (manual, "Scouting and Scrying"), and the reports of scouts next door name it in words.
It does not walk away, so whoever has heard of it knows of it until somebody sees that it is gone or ours."""
from __future__ import annotations

from .month import Month

NATION = 4                      # a holder with a higher number is a nation


def remember(m: Month) -> None:
    """Puts the rivals' forts that we remember into this month's reports, where every part of the bot looks for them. In the memory: {land: [kind, holder]}."""
    forts, v = m.memory.setdefault("forts", {}), m.view
    for n, now in v.reports.items():
        holder = now.fort_holder or v.holders.get(n) or 0
        if now.fort is not None:                        # somebody saw for himself
            forts.pop(str(n), None)
            if now.fort and holder > NATION and holder != m.f.nation:
                forts[str(n)] = [now.fort, holder]
        elif (seen := now.scouted) and seen.fort and holder > NATION and n not in v.mine:
            before = forts.get(str(n), (0, None))[1]    # while somebody besieges it the land counts as his, and whose the fort is nobody tells
            forts[str(n)] = [seen.fort, (before if before != holder else None) if seen.besieging else holder]
        if now.fort is None and str(n) in forts:
            now.fort, now.fort_holder = forts[str(n)]
