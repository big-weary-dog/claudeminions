"""Commanders who take lands alone: who gets arms, which, and where he goes.

    LONE_FIGHTERS(m)        # before the battle mages and the armies: whom it has given orders is taken, and the lands he goes to are claimed

Nothing here asks the forecast, which knows too little of arms and of spells on oneself. `Record`s say how often such a fighter won in staged fights,
and all that counts is what his body is, what he can cast on himself and what he wears: docs/bot/thugs.md. Gems are never reckoned in gold. A piece
is forged when we hold the gems for it.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache

from ...dominions import game_tables, order_codes
from ...dominions.order_file import Commander
from ..questions import fight_outcome, fighting_god, scouting, situation
from ..questions.spells import castable
from . import arming, land_worth, win_chances
from .march_range import Range
from .month import Month
from .swappable_parts import Part

MOST = 3                        # fighters at a time, and only one of them without his first arms
SURE = 0.7                      # the chance to win that he needs
ETHEREAL = 25                   # the mark of an ethereal type
HEALTH = 40                     # who has so much is a giant
NIMBLE = 16                     # the defence of those who live by mist without being ethereal
HURT = 0.6                      # with less of his health he goes home
GRAVE = frozenset(("blind", "mute", "crippled", "feeble minded", "never healing wound"))         # wounds that no month of rest heals, and with which he does not go again
HEAVY = 16                      # damage of the two-handed weapons that go through any armour
SOME = 0.1                      # so great a part of a garrison with these is too many
CROWD = 80                      # garrisons larger than this were hardly tried
FEW = 15                        # soldiers of a rival seen in a land: more are an army
UNSEEN = 20                     # province defence that we reckon with where no scout has counted it
FAR = 3                         # months to a land that counts when we ask whether arms would pay
LANDS = 2                       # so many he should find in that time
LOST = 0.5                      # of the fights he loses he dies in about half

PLATE, SWORD, SHIELD, DREAD, RING, GIRDLE = "Blacksteel Full Plate", "Frost Brand", "Vine Shield", "Horror Helmet", "Ring of Regeneration", "Girdle of Might"
KIT = PLATE, SWORD, SHIELD, DREAD, RING, GIRDLE     # in this order, by what each did for him
MIST, FIRE, SKINS = "Personal Mistform", "Fire Shield", ("Personal Ironskin", "Personal Stoneskin")
VEILS = "Blurred Body", "Air Shield"

LONE_FIGHTERS = Part("lone_fighters", "who is armed to take lands by himself, and where he goes", usual="none", keeps=("fighters",))


@dataclass(frozen=True)
class Record:
    """How often such a fighter won and lived, by province defence (up to so much: so often) and against independents without heavy weapons."""
    defence: tuple[tuple[int, float], ...]
    garrison: float

    def against(self, defence: int) -> float:
        return next((won for most, won in self.defence if defence <= most), 0.0)


VEILED = Record(((5, 0.75), (10, 0.55), (20, 0.45)), 0.83)      # ethereal, in mist and fire, with the plate alone
ARMED = Record(((5, 0.90), (10, 0.60), (20, 0.45)), 0.42)       # a giant with a hard skin, plate and sword
FULL = Record(((15, 0.80), (30, 0.40)), 0.76)                   # and the shield
FEARED = Record(((5, 1.0), (10, 0.85), (20, 0.75)), 0.90)       # and fear or regeneration


def sort_of(kind: game_tables.Kind, known: set[str]) -> str:
    """What makes him a fighter: "veiled", "giant", "nimble", or nothing."""
    if MIST in known and FIRE in known and ETHEREAL in kind.flags:
        return "veiled"
    if kind.health >= HEALTH and known & set(SKINS):
        return "giant"
    return "nimble" if MIST in known and kind.defence >= NIMBLE else ""


def record(sort: str, worn: set[str]) -> Record | None:
    """What we know of a fighter of this sort with these arms, None if he had better stay at home."""
    if not sort or PLATE not in worn:
        return None
    if {SWORD, SHIELD} <= worn:
        return FEARED if worn & {DREAD, RING} and sort != "nimble" else FULL
    if sort == "veiled":
        return VEILED
    return ARMED if sort == "giant" and SWORD in worn else None


def script(sort: str, known: set[str]) -> list[str]:
    """What he casts on himself first. Nobody gets a longer script than was tried."""
    if sort == "giant":
        return [next(s for s in SKINS if s in known)]
    return [MIST, FIRE] if sort == "veiled" else [MIST, *(s for s in VEILS if s in known)]


@lru_cache(None)
def pieces() -> dict[str, game_tables.Item]:
    return {i.name: i for i in game_tables.items() if i.name in KIT}


@lru_cache(None)
def heavy(kind: int) -> bool:
    """Whether these soldiers strike through his armour."""
    return any(a.both and not a.far and not a.once and a.damage >= HEAVY for a in game_tables.kind(kind).arsenal)


@dataclass
class Fighter:
    """One of ours as he stands today."""
    who: Commander
    sort: str
    casts: dict[str, int]       # the spells he knows: name -> number
    worn: set[str]

    @classmethod
    def of(cls, m: Month, c: Commander) -> Fighter:
        casts = {s.name: s.number for s in castable(m.view, c)}
        return cls(c, sort_of(game_tables.kind(c.unit.kind), set(casts)), casts, {game_tables.item(i).name for i in m.f.worn(c).values()})

    def missing(self, m: Month) -> list[game_tables.Item]:
        """The pieces of the kit he lacks and has room for, the most useful first."""
        out: list[game_tables.Item] = []
        carried = list(m.f.worn(self.who).values())
        for name in KIT[:1] if self.sort == "veiled" else KIT if self.sort else ():
            if name not in self.worn and arming.has_room(self.who, [*carried, *(i.number for i in out)], pieces()[name]):
                out.append(pieces()[name])
        return out


def badly_hurt(m: Month, c: Commander) -> bool:
    return c.unit.health < HURT * game_tables.kind(c.unit.kind).health


def chance(m: Month, land: int, known: Record) -> float:
    """How likely he takes this land, 0 where nobody of his sort should go."""
    v = m.view
    now, holder = v.reports.get(land), v.holders.get(land)
    if holder is None or not win_chances.open_to_us(m, land) or land in m.claimed or str(land) in m.guard or now and now.throne:
        return 0.0
    seen = now.scouted if now else None
    counted = v.counted.get(land)
    if holder > fight_outcome.INDEPENDENTS:
        fort = now is None or now.fort or now.building or str(land) in m.memory.get("forts", {})      # unknown is as good as none: 14 of 464 had one
        kinds = {*(seen.kinds if seen else ()), *(counted or ()), *map(int, m.memory.get("inside", {}).get(str(land), {}))}
        if fort or seen and seen.units > FEW or any(k and (game_tables.kind(k).mage or heavy(k)) for k in kinds):
            return 0.0
        return known.against(UNSEEN if now.defence is None else now.defence)
    share = counted and {k: n / sum(counted.values()) for k, n in counted.items()} or (scouting.shares(tuple(seen.kinds)) if seen else {})
    if not share or v.averages.get(land, seen.units if seen else 0) > CROWD or sum(part for k, part in share.items() if heavy(k)) > SOME:
        return 0.0
    return known.garrison


def gain(m: Month, c: Commander, land: int, won: float, worth_of) -> float:
    """Gold: the land if he wins, less his price if he falls, and less the month that he does not study, which costs what he
    cost us, shared over the months we count for a land."""
    kind = game_tables.kind(c.unit.kind)
    price = game_tables.gold(c.unit.kind, True)
    target = win_chances.Target(land, 0, 0.0, None, m.view.holders.get(land), True)
    return won * worth_of(target) - (1 - won) * LOST * price - (price / m.dials.months if kind.mage else 0)


def goals(m: Month, f: Fighter, known: Record | None, start: int, worth_of) -> list[tuple[bool, float, int]]:
    """The lands he could take from *start* this month, the best first: rivals' lands before those of independents."""
    out = []
    for n in Range(m).near([f.who], start) if known else ():
        if (won := chance(m, n, known)) >= SURE and (gold := gain(m, f.who, n, won, worth_of)) > 0:
            out.append(((m.view.holders.get(n) or 0) > fight_outcome.INDEPENDENTS, gold, n))
    return sorted(out, reverse=True)


def attack(m: Month, f: Fighter, land: int) -> None:
    steps = [f.casts[name] for name in script(f.sort, set(f.casts))]
    m.claimed.add(land)
    m.do({"do": "battle place", "who": f.who.number, "order": "attack", "target": "closest", "x": 5},
         {"do": "battle script", "who": f.who.number, "steps": steps}, quiet=True)
    m.all([f.who], "move", to=land)


def lab(m: Month, land: int) -> bool:
    return land in m.view.mine and bool(m.view.reports[land].lab)


def stay(m: Month, c: Commander) -> None:
    """At home he studies, if he can."""
    if m.f.why_not(c, order_codes.RESEARCH) or not m.do({"do": "research", "who": c.number}, quiet=True):
        m.do({"do": "defend", "who": c.number}, quiet=True)
    m.moved.add(c.number)


def home(m: Month, c: Commander) -> None:
    """To the nearest laboratory, where he rests and finds his arms."""
    if not lab(m, c.unit.province) and (step := Range(m).seek([c], lambda n: lab(m, n))):
        m.all([c], "move", to=step)
    else:
        stay(m, c)


def dress(m: Month, f: Fighter) -> None:
    """Whatever of his kit lies in the treasury, if he stands in a laboratory."""
    for item in f.missing(m) if lab(m, f.who.unit.province) else ():
        if item.number in m.f.treasury and m.do({"do": "equip", "who": f.who.number, "item": item.number}):
            f.worn.add(item.name)


def learnt(m: Month, item: game_tables.Item) -> bool:
    return 0 < item.level <= m.f.research["Construction"] and (not item.nations or m.f.nation in item.nations)


def smith(m: Month, item: game_tables.Item, f: Fighter, team: list[Fighter]) -> Commander | None:
    """Who could forge it for this fighter: somebody who does not fight, or else he himself as long as he has too few arms to go."""
    if not learnt(m, item):
        return None
    gods = [c for c in m.f.commanders if c.name == m.view.gods.get(m.f.nation)]         # he has better things to do
    other = arming.smith_for(m, item, arming.craftsmen(m, *(x.who for x in team), f.who, *gods))
    return other or (arming.smith_for(m, item, [c for c in arming.craftsmen(m) if c is f.who]) if not record(f.sort, f.worn) else None)


def forge(m: Month, item: game_tables.Item, f: Fighter, team: list[Fighter]) -> bool:
    """Whether somebody forges it this month."""
    who = smith(m, item, f, team) if arming.payable(m, item) else None
    if not who or not m.do({"do": "forge", "who": who.number, "item": item.number}):
        return False
    m.moved.add(who.number)
    return True


def in_hand(m: Month, f: Fighter, team: list[Fighter]) -> set[str]:
    """What he will wear once everything is made for which we hold the gems today, all of it together."""
    left, out = dict(m.f.gems), set(f.worn)
    for item in f.missing(m):
        price = {} if item.number in m.f.treasury else item.price(m.f.nation)
        if (not price or smith(m, item, f, team)) and all(left.get(p, 0) >= n for p, n in price.items()):
            out.add(item.name)
            left = {p: n - price.get(p, 0) for p, n in left.items()}
    return out


def order(m: Month, f: Fighter, worth_of) -> None:
    """One who has arms: home if he is hurt, else the best land he can take, else on his way to the nearest from which he can take one."""
    c, go = f.who, Range(m)
    known = record(f.sort, f.worn)
    if badly_hurt(m, c) or not known:
        return home(m, c)
    if found := goals(m, f, known, c.unit.province, worth_of):
        return attack(m, f, found[0][2])
    if any(i.number in m.f.treasury for i in f.missing(m)):
        return home(m, c)
    step = go.seek([c], lambda n: any(goals(m, f, known, n, worth_of)))
    if step:
        return m.all([c], "move", to=step)
    home(m, c)


def pays(m: Month, f: Fighter, arms: set[str], worth_of) -> bool:
    """Whether he would find enough to do with these *arms*."""
    known, go = record(f.sort, arms), Range(m)
    if not known:
        return False
    here = f.who.unit.province
    near = {n for start in m.view.mine if go.paths(start, [f.who]).get(here, (99,))[0] < FAR for _, _, n in goals(m, f, known, start, worth_of)}
    return len(near) >= LANDS


def recruit(m: Month, serving: Sequence[int], team: list[Fighter], worth_of) -> Fighter | None:
    """The next one to arm: whoever is of the right sort, costs the realm least study and gold, and we hold the gems for enough arms."""
    v, f = m.view, m.f
    free = [c for c in situation.present(v) if c.number not in {*m.moved, *serving} and c.name != v.gods.get(f.nation) and not f.army(c)
            and lab(m, c.unit.province) and not badly_hurt(m, c) and not GRAVE & set(f.afflictions(c.unit))]
    for c in sorted(free, key=lambda c: (game_tables.gold(c.unit.kind, True), c.number)):
        one = Fighter.of(m, c)
        if not one.sort:
            continue
        if pays(m, one, in_hand(m, one, team), worth_of):
            return one
    return None


@LONE_FIGHTERS.version("none")
def none(m: Month) -> None:
    """Nobody."""


@LONE_FIGHTERS.version("armed")
def armed(m: Month) -> None:
    """Up to `MOST` commanders with a body and spells for it get plate first and then the rest of the kit, piece by piece. They go where such
    fighters won most staged fights: rivals' lands without a known fort, army or mage and with little province defence, then weak independents."""
    worth_of, numbers = land_worth.worth(m), m.memory.setdefault("fighters", [])
    ours = {c.number: c for c in situation.present(m.view)}
    numbers[:] = [n for n in numbers if n in ours and not GRAVE & set(m.f.afflictions(ours[n].unit)) and not m.f.army(ours[n])]
    team = [Fighter.of(m, ours[n]) for n in numbers if n not in m.moved]
    for f in [f for f in team if not record(f.sort, in_hand(m, f, team))]:        # his gems went elsewhere: he makes room for another
        numbers.remove(f.who.number)
        team.remove(f)
    if len(numbers) < MOST and all(record(f.sort, f.worn) for f in team) and (one := recruit(m, numbers, team, worth_of)):
        numbers.append(one.who.number)
        team.append(one)
    m.apart = {*m.apart, *numbers}
    for f in team:
        dress(m, f)
    for f in team:
        wanted = [i for i in f.missing(m) if i.number not in m.f.treasury]
        if item := next((i for i in wanted if forge(m, i, f, team)), None):
            m.notes.append(f"{f.who.name} is to have {item.name}.")
    for f in team:
        if f.who.number not in m.moved:                     # he may be at the forge
            order(m, f, worth_of)
    m.mark("lone fighter")
