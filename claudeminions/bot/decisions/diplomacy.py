"""Letters, peace and war."""
from __future__ import annotations

from ..questions import commander_skills, situation, unit_strength
from .month import Month
from .swappable_parts import Part


def weak(m: Month, nation: int) -> bool:
    """Whether an army of ours stands next to thinly held land of theirs."""
    for team in commander_skills.armies(m.view):
        for n in m.view.near(team[0].unit.province):
            seen = m.view.reports[n].scouted
            if m.view.holders.get(n) == nation and seen and unit_strength.army(m.view, team) > 2 * seen.units * unit_strength.FOE_WORTH:
                return True
    return False


TALK = Part("talk", "letters, offers of peace and declarations of war", keeps=("met", "fought"))


@TALK.version("moody")
def talk(m: Month) -> None:
    """As the temper has it: greets new neighbours, offers peace now and then, breaks it with the weak, and boasts or grumbles about battles."""
    t, v, met = m.temper, m.view, m.memory.setdefault("met", {})
    for n in dict.fromkeys(situation.offers(v)):
        m.do({"do": "answer peace", "nation": n, "yes": m.chance(t.peace)})
    neighbours = {h for h in v.holders.values() if h and h > 4 and h != m.f.nation} & set(situation.others(v))
    for n in sorted(neighbours):
        if str(n) not in met:
            met[str(n)] = m.f.turn
            m.do({"do": "letter", "nation": n, "words": t.first}, quiet=True)
            if m.chance(t.peace):
                m.do({"do": "offer peace", "nation": n})
        elif v.treaties.get(n, 0) >= 0 and (m.f.turn - met[str(n)]) % 7 == 0 and m.chance(t.peace):
            m.do({"do": "offer peace", "nation": n})
        elif v.treaties.get(n, 0) < 0 and m.f.turn > 10 and m.chance(t.betray) and weak(m, n):
            m.do({"do": "declare war", "nation": n})
    for n, won in m.memory.pop("fought", []):
        if n in situation.others(v) and m.chance(0.6):
            m.do({"do": "letter", "nation": n, "words": t.boast if won else t.grudge}, quiet=True)


@TALK.version("silent")
def silent(m: Month) -> None:
    """Writes nothing, offers and answers no peace and declares no war: for whoever does their own talking, and for a plain bot."""
