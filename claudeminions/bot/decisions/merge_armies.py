"""Small armies whose soldiers go over to a stronger captain beside them. That frees a captain: he begins the next fort, or leads the soldiers
for whom one would have been hired. It is weighed, never forced: only if the month is worth no less with it."""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable

from ...dominions import game_tables
from ...dominions.order_file import Commander
from ..questions import commander_skills, situation
from . import arming, building, choose_attacks, idle_commanders, magic, recruiting
from .month import Month
from .swappable_parts import Part

REMNANT = 320                   # gold of soldiers: whoever leads less may give them away
SAME = 1                        # gold: a month that is worth so much less is worth the same


def worth_of(m: Month, c: Commander) -> int:
    """The gold in his soldiers."""
    return sum(game_tables.gold(u.kind) for u in m.f.army(c) if not u.rider)


def may_lead(m: Month, c: Commander) -> bool:
    """A captain with no other work: not the god, the prophet or the builder."""
    kind = game_tables.kind(c.unit.kind)
    return (kind.leads >= commander_skills.CAPTAIN and not kind.mage and c.name != m.view.gods.get(m.f.nation)
            and c.number not in {*building.known_masons(m.memory), m.memory.get("prophet")})


def may_merge(m: Month, c: Commander) -> bool:
    """Such a captain with soldiers whom anybody can lead."""
    if not may_lead(m, c):
        return False
    men = [game_tables.kind(u.kind) for u in m.f.army(c)]
    return bool(men) and c.number not in m.moved | m.on_site | set(m.apart) and all(k.map_move and not k.needs_leader_for for k in men)


def pairs(m: Month) -> list[tuple[int, int]]:
    """Who could take over whose soldiers, as (strong, weak): in each land the strongest takes all of a small army or none, the smallest first."""
    out = []
    for n in sorted(m.view.mine):
        heads = sorted((c for c in m.f.commanders if c.unit.province == n and may_merge(m, c)), key=lambda c: (worth_of(m, c), c.number))
        if len(heads) < 2:
            continue
        strong = heads.pop()
        left = situation.leads(m.view, strong) - len(situation.led(m.view, strong))
        for c in heads:
            many = len(situation.led(m.view, c))
            if worth_of(m, c) < REMNANT and many <= left:
                left -= many
                out.append((strong.number, c.number))
    return out


def carry_out(m: Month, some: list[tuple[int, int]]) -> None:
    """The soldiers change hands, and whoever is free may become the builder."""
    who = {c.number: c for c in m.f.commanders}
    for strong, weak in some:
        men = Counter(u.kind for u in situation.led(m.view, who[weak]))
        m.do({"do": "dismiss", "who": weak}, {"do": "gather", "who": strong, "troops": {str(k): n for k, n in men.items()}}, quiet=True)
    m.freed = {weak for _, weak in some}
    if some:
        building.nearer_builder(m, m.freed)


def month_worth(m: Month, change: Callable[[Month], None]) -> float:
    """What the month brings in gold after this change of who leads whom: the attack plan, less the price of the captains hired. Rehearsed."""
    trial = m.rehearsal()
    change(trial)
    building.BUILD(trial)
    arming.arm(trial)
    choose_attacks.war(trial)
    magic.MAGIC(trial)
    idle_commanders.ERRANDS(trial)
    before = len(trial.given)
    recruiting.RECRUIT(trial)
    hired = Counter({int(k): n for a in trial.given[before:] if a["do"] == "hire" for k, n in a.get("commanders", {}).items()})
    return choose_attacks.altogether(tuple(trial.chosen)) - sum(game_tables.gold(k, True) * n for k, n in hired.items() if (
        kind := game_tables.kind(k)).leads >= commander_skills.CAPTAIN and not kind.mage)


MERGE = Part("merge", "which small armies go over to the captain beside them")


@MERGE.version("weighed")
def merge(m: Month) -> None:
    """All pairs merge if the month is worth no less for it, or else those of them, one after the other, for which that holds."""
    some = pairs(m)
    if not some:
        return
    usual = month_worth(m, lambda trial: carry_out(trial, []))
    if month_worth(m, lambda trial: carry_out(trial, some)) < usual - SAME:
        keep = []
        for pair in some if len(some) > 1 else []:
            if keep + [pair] != some and (worth := month_worth(m, lambda trial, pair=pair: carry_out(trial, keep + [pair]))) >= usual - SAME:
                keep, usual = keep + [pair], max(usual, worth)
        some = keep
    carry_out(m, some)


@MERGE.version("none")
def apart(m: Month) -> None:
    """Everybody keeps his own. The others plan the whole month again for each merger, which costs most of the thinking."""
    carry_out(m, [])
