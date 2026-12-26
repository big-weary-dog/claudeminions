"""What the mages work towards."""
from __future__ import annotations

from dataclasses import dataclass

from .. import gamedata
from ..orders import SCHOOLS
from ..ask import scholars
from .month import Month
from .parts import Part

SUMMONS = {1, 21}           # effects of rituals that bring troops, or a commander, to where the caster is
# Spells worth working towards, and how much. The ones a computer player casts well by itself count most:
# straight damage, raising soldiers, and blessings for a whole army.
BATTLE = {
    "Lightning Bolt": 4, "Fireball": 5, "Magma Bolts": 5, "Acid Bolt": 4, "Cold Blast": 3, "Geyser": 2, "Mind Burn": 3,
    "Thunder Strike": 8, "Blade Wind": 6, "Fire Cloud": 6, "Acid Rain": 6, "Falling Fires": 9, "Orb Lightning": 6, "Gifts from Heaven": 7,
    "Shadow Blast": 7, "Nether Darts": 7, "Rain of Stones": 6, "Wrathful Skies": 7, "Paralyze": 5, "Soul Slay": 7, "Enslave Mind": 8,
    "Raise Skeletons": 6, "Horde of Skeletons": 10, "Flaming Arrows": 7, "Strength of Giants": 4, "Weapons of Sharpness": 7,
    "Soldiers of Steel": 6, "Legions of Steel": 8, "Wooden Warriors": 7, "Marble Warriors": 8, "Body Ethereal": 4, "Swarm": 5,
    "Curse of Stones": 5, "Destruction": 4, "Howl": 5, "Foul Vapors": 7, "Tangle Vines": 2, "Quickness": 3}
SEARCHES = {"Dark Knowledge": 4, "Auspex": 4, "Gnome Lore": 4, "Haruspex": 4, "Voice of Apsu": 4, "Augury": 4}     # find magic sites from afar
SCHOLARS = 4                                            # an item that helps research, for each one we could forge


@dataclass(frozen=True)
class Goal:
    name: str
    school: str
    level: int
    value: float


def goals(view) -> list[Goal]:
    """Everything worth researching that somebody of ours could use, not yet known. In no order."""
    f, levels, out = view.orders, scholars.reach(view), []
    able = lambda needs: all(levels.get(p, 0) >= n for p, n in needs.items())                # noqa: E731
    for s in gamedata.spells():
        if not s.school or s.level <= f.research.get(s.school, 9) or s.nations and f.nation not in s.nations or not able(s.needs):
            continue
        value = BATTLE.get(s.name, 0) or SEARCHES.get(s.name, 0)
        if s.nations and s.ritual and s.effect in SUMMONS:
            value = max(value, 5)                       # the nation's own creatures
        if value:
            out.append(Goal(s.name, s.school, s.level, value))
    for i in gamedata.items():
        if i.level > f.research["Construction"] and "researchbonus" in i.abilities and not i.nations and able(i.needs) and sum(i.gems.values()) < 20:
            out.append(Goal(i.name, "Construction", i.level, SCHOLARS))
    return out


def effort(known: int, level: int) -> int:
    """How much research lies between two levels of a school. Each level takes about one step more than the last."""
    return sum(range(known + 1, level + 1))


def rank(view, liked: tuple[str, ...] = ()) -> list[Goal]:
    """The goals, best first: what a school's levels give on the way counts too, and so does how far away it is."""
    known, found = view.orders.research, goals(view)

    def worth(g: Goal) -> float:
        way = [x for x in found if x.school == g.school and x.level <= g.level and x is not g]
        total = g.value + 0.4 * sum(x.value for x in way)
        return total * (1.35 if g.school in liked[:2] else 1.1 if g.school in liked else 1) / effort(known[g.school], g.level) ** 0.85
    return sorted(found, key=lambda g: (-worth(g), g.level, g.name))


def queue(view, school: str, level: int) -> list[str]:
    """What to research to get there: the school as often as it still has to rise."""
    return [school] * min(4, max(1, level - view.orders.research[school]))


def battle_magic(view, who) -> int:
    """How useful a mage is to an army with what we know now."""
    levels, known = view.orders.levels(who), view.orders.research
    return sum(BATTLE[s.name] for s in gamedata.spells() if s.name in BATTLE and s.school and s.level <= known.get(s.school, -1)
               and (not s.nations or view.orders.nation in s.nations) and all(levels.get(p, 0) >= n for p, n in s.needs.items()))


STUDY = Part("study", "which spell or item the research is for", keeps=("goal",))


@STUDY.version("liked")
def study(m: Month) -> None:
    """Work towards one good spell at a time. memory["goal"] is [its name, school, level]; a person may have picked it."""
    f, goal = m.f, m.memory.get("goal")
    if goal and f.research.get(goal[1], 9) >= goal[2]:
        goal = None
    if not goal:
        best = rank(m.view, m.temper.schools)
        loose = {"steward": 1, "reveller": 8}.get(m.temper.name, 3)
        if best:
            pick = m.dice.choice(best[:loose])
            goal = [pick.name, pick.school, pick.level]
        else:                                       # nothing special in reach: read widely
            school = min((s for s in SCHOOLS[:6] if f.research[s] < 9), key=lambda s: f.research[s], default="")
            goal = ["", school, f.research[school] + 1] if school else None
        m.memory["goal"] = goal
    if goal and f.studying != goal[1]:
        m.do({"do": "study", "schools": queue(m.view, goal[1], goal[2])}, quiet=True)
