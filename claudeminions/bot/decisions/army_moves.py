"""Where armies go: attacks, the watch over our forts, and the way of those who have nothing to attack."""
from __future__ import annotations

from ...dominions import game_tables
from ...dominions.order_file import Commander
from ..questions import buildings, commander_skills, fight_outcome, fighting_god, situation, unit_strength
from . import battle_mages, formations, research, win_chances
from .march_range import Range
from .month import Month
from .swappable_parts import Part


def arrange(m: Month, c: Commander, land: int = 0, men: bool = False) -> None:
    """*men*: whether soldiers go with our god, his own or those of others. He stays behind them and casts what he likes."""
    god, men = fighting_god.fights(m.view, c), men or bool(m.f.army(c))
    if men or not god:
        m.do(*formations.FORMATION(m, c, land), quiet=True)
    if god:
        steps = [] if men else fighting_god.spells(m.view, c)
        place = (dict(order="stay behind troops", target="none", x=fighting_god.BEHIND) if men
                 else dict(order="attack", target="closest", x=0 if steps else fighting_god.FRONT))
        m.do({"do": "battle place", "who": c.number, **place}, {"do": "battle script", "who": c.number, "steps": steps}, quiet=True)


def staffed(m: Month, team: list[Commander], to: int) -> list[Commander]:
    """The team on its way *to* a land, with up to two mages who get there too and know something useful in battle, if enough of them stay
    with their books. A team that comes from several lands takes them from any of these."""
    if m.casters is not None:
        return battle_mages.along(m, team, to)
    f, v = m.f, m.view
    here = {c.unit.province for c in team} & set(v.mine)
    if sum(len(situation.led(v, c)) for c in team) < 20 or not here:
        return team
    mages = [c for c in situation.present(v) if game_tables.kind(c.unit.kind).mage and c.name != v.gods.get(f.nation)]
    able = [c for c in mages if c.unit.province in here and c.number not in m.moved and not f.army(c) and c not in team]
    able = sorted((c for c in able if research.battle_magic(v, c) >= 5 and to in Range(m).near([c])), key=lambda c: -research.battle_magic(v, c))[:2]
    if any(v.reports[c.unit.province].lab for c in able) and len(mages) - len(able) < 4:
        return team
    m.do(*({"do": "battle place", "who": c.number, "order": "cast spells", "x": -12} for c in able), quiet=True)
    return team + able


def attack(m: Month, team: list[Commander], land: int, men: bool = False) -> None:
    """*men*: whether soldiers of others get there from elsewhere."""
    m.claimed.add(land)
    for c in team:
        arrange(m, c, land, men or any(m.f.army(x) for x in team))
    m.all(staffed(m, team, land), "move", to=land)


def slip(m: Month, team: list[Commander], land: int) -> None:
    """Commanders without soldiers attack a land that nobody defends in earnest, and keep to the back. Who hides there comes out."""
    m.claimed.add(land)
    for c in team:
        m.do({"do": "battle place", "who": c.number, "order": "stay behind troops", "x": -19}, quiet=True)
        if c.unit.province == land:
            m.all([c], "attack here")
        else:
            m.all([c], "move", to=land)


def fit(m: Month, team: list[Commander], need: float, start: int = 0) -> list[win_chances.Target]:
    """What this army dares to attack from where it stands, or from *start*."""
    aim, foes = m.memory.get("aim", 0), m.memory.get("foes", [])
    return [t for t in win_chances.targets(m, team, start) if t.land not in m.claimed
            and t.odds >= need * win_chances.care(m, t) * (0.85 if t.land == aim else 1)
            and (not m.temper.only_provoked or (t.holder or 0) <= 4 or t.holder in foes)]     # no war that nobody asked for


def to_the_others(m: Month, team: list[Commander]) -> int:
    """The first step towards the strongest other army, or home if we are the strongest."""
    v, here = m.view, team[0].unit.province
    others = [a[0].unit.province for a in commander_skills.armies(v, 4) if a[0].unit.province not in (here, *([v.home] if v.home else []))]
    mine = unit_strength.army(v, team)
    for goal in [n for n in others if sum(unit_strength.army(v, a) for a in commander_skills.armies(v, 4) if a[0].unit.province == n) > mine] + [v.home]:
        if goal in v.mine and (way := Range(m).paths(goal, team).get(here)) and way[0]:
            return way[1]
    return 0


def stuck(m: Month, here: int) -> bool:
    """Whether an army has found nothing it dares to attack from here for a second month."""
    waited = m.memory.setdefault("waited", {})
    long = waited.get(str(here), 0) == m.f.turn - 1
    waited[str(here)] = m.f.turn
    return long


def at_border(m: Month, here: int) -> bool:
    return any(n not in m.view.mine for n in m.view.near(here)) and not m.chance(0.4)


def mass(m: Month, team: list[Commander]) -> None:
    """Choose what to gather for: the place next door that asks for the fewest more soldiers. The scouts' word decides how many."""
    can = [t for t in fit(m, team, 0.1) if t.sure]
    if not can:
        return
    aim = m.memory.get("aim", 0)
    home = m.view.near(m.view.home) if m.view.home else ()
    t = min(can, key=lambda t: (t.land != aim, fight_outcome.wanted(m.view, team, t, m.nerve) - 6 * (t.land in home)))
    more, here = fight_outcome.wanted(m.view, team, t, m.nerve), team[0].unit.province
    old = m.memory.get("massing")
    if more and (not old or old[3] != m.f.turn or more < old[2]):
        m.memory["massing"] = [t.land, here, more, m.f.turn]


ONWARD = Part("onward", "an army with nothing to attack: gathers, or goes where there is something to do",
              scores="Orders", keeps=("massing", "waited"))


@ONWARD.version("nearest")
def onward(m: Month, team: list[Commander]) -> None:
    """Where an army goes that has nothing to attack, not even with others."""
    v, f, here, aim, go = m.view, m.f, team[0].unit.province, m.memory.get("aim", 0), Range(m)
    coast = go.coast(team)
    if here in v.mine:
        mass(m, team)
    if aim and aim not in go.near(team) and (step := go.seek(team, lambda p: aim in go.near(team, p))):
        m.all(team, "move", to=step)                # towards the place we were told to take
    elif (step := go.seek(team, lambda p: any(fit(m, team, m.nerve, p)))):
        m.all(staffed(m, team, step), "move", to=step)         # towards the nearest place we can take
    elif stuck(m, here) and (step := to_the_others(m, team)):
        m.all(team, "move", to=step)                # stand by a stronger one
    elif here != v.home and (step := go.seek(team, lambda p: p in coast or any(n not in v.mine for n in v.near(p)))) and not at_border(m, here):
        m.all(team, "move", to=step)
    elif here in v.mine and f.facts(here)["unrest"] > 20:
        m.all(team, "patrol")


WATCH = Part("watch", "which armies stay with a fort that a rival stands next to, come back to it, or attack")


@WATCH.version("enough")
def watch(m: Month) -> None:
    """When a rival's army stands next to the capital or a fort, ours beats it, stays, or comes back."""
    v, f = m.view, m.f
    rival = lambda n: (v.holders.get(n) or 0) > 4 and n not in v.mine and v.treaties.get(v.holders[n], 0) >= 0      # noqa: E731
    teams = [t for t in ([c for c in team if c.number not in m.moved] for team in commander_skills.armies(v, 4)) if t]
    for fort in sorted(buildings.forts(v), key=lambda n: (n != v.home, n)):
        close = [n for n in v.near(fort) if rival(n) and v.reports[n].scouted and v.reports[n].scouted.units >= 15]
        if not close:
            continue
        threat = max(v.averages.get(n, v.reports[n].scouted.units) for n in close) * fight_outcome.UNSEEN * unit_strength.FOE_WORTH
        here = next((t for t in teams if t[0].unit.province == fort), None)
        have = (unit_strength.army(v, here) if here else 0) + 8 * f.facts(fort)["defence"]
        if here and (goal := next((t for t in win_chances.targets(m, here) if t.land in close and t.odds >= m.nerve
                                   and (not m.temper.only_provoked or t.holder in m.memory.get("foes", []))), None)):
            attack(m, here, goal.land)
            teams.remove(here)
            continue
        if here:
            here.sort(key=lambda c: unit_strength.army(v, [c]))
            stay = next((here[:k] for k in range(len(here) + 1) if unit_strength.army(v, here[:k]) + 8 * f.facts(fort)["defence"] >= threat), here)
            if len(stay) == len(here) and have > 2 * threat and fit(m, here, m.nerve):
                stay = []                                       # one strong army: it takes the place next door and is back in time
            for c in stay:                                      # no more than it takes: the others have land to win
                arrange(m, c, men=any(m.f.army(x) for x in stay))
                m.moved.add(c.number)
            teams.remove(here)
        if have < 0.8 * threat and teams:
            ways = [(way[0], i, way[1]) for i, t in enumerate(teams) if (way := Range(m).paths(fort, t).get(t[0].unit.province, (9, 0)))[0] <= 3]
            if ways:
                _, i, step = min(ways)
                back = teams[i]
                m.all(back, "move", to=step)
                teams.remove(back)


def errand(m: Month) -> None:
    """A place the player picked knowing the odds comes before our own judgement: "bold" is that place."""
    v, aim = m.view, m.memory.get("bold", 0)
    teams = [t for t in ([c for c in team if c.number not in m.moved] for team in commander_skills.armies(v, 4)) if t]
    if not aim or aim in v.mine or not teams:
        return

    def odds(team):
        return t.odds if (t := win_chances.target(m, team, aim)) else 0
    near = max(teams, key=odds)
    if odds(near) >= 0.85:
        near.sort(key=lambda c: -unit_strength.army(v, [c]))
        party = next((near[:n] for n in range(1, len(near) + 1) if odds(near[:n]) >= 1.8), near)    # no more than it needs
        for c in party:
            arrange(m, c, aim, any(m.f.army(x) for x in party))
        m.claimed.add(aim)
        m.all(party, "move", to=aim)
    elif aim not in (go := Range(m)).near(teams[0]) and (step := go.seek(teams[0], lambda p: aim in go.near(teams[0], p))):
        m.all(teams[0], "move", to=step)            # the strongest army goes there
        m.memory["road"] = m.f.turn
