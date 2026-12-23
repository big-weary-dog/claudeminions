"""Scripted rivals with minds of their own. They can play any nation that lives on land.

A bot sees only `View` and gives only the actions in brief.py, so it knows and pays exactly what a person would.
Its temperament sets what it values, and a few dice of its own make two bots of one temperament differ.

    rival = Bot("raider", seed=7)
    notes = rival.turn(view)            # gives orders, and says in words what it did
    rival.learn(nation, battles)        # after the month was hosted
"""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass

from . import brief, codes, gamedata, steward
from .orders import FORT_GOLD, SCHOOLS, Commander


@dataclass(frozen=True)
class Temper:
    name: str
    about: str                          # a rumour about them, for people
    nerve: float                        # odds they need before they attack
    spite: float                        # how much sweeter a rival's land is than a free tribe's
    peace: float                        # chance to offer or accept peace
    army: int                           # soldiers they wait for before leaving home
    elite: float                        # share of soldiers hired from the best kind, not the best value
    mages: int                          # how many mages they want by the end of the first year
    priests: int
    scouts: int
    mercs: float                        # chance to bid when a company is free
    defence: int                        # province defence on the border
    forts: int
    split: bool                         # send commanders to different places when each is strong enough
    betray: float                       # chance a month to break a treaty with a weak neighbour
    schools: tuple[str, ...]
    stance: str                         # how their soldiers fight
    first: str                          # what they write when they meet someone
    boast: str                          # after beating someone
    grudge: str                         # after losing to someone


TEMPERS = {t.name: t for t in (
    Temper("raider", "strikes first and counts later", 0.95, 1.6, 0.1, 14, 0.15, 1, 0, 1, 0.3, 0, 0, True, 0.15,
           ("Alteration", "Evocation", "Construction"), "attack",
           "Nice land you have there. We will be over shortly.", "That was easy. More, please.", "You hit back! Good. I was getting bored."),
    Temper("turtle", "never leaves home without locking the door twice", 1.6, 0.8, 0.95, 45, 0.5, 2, 1, 1, 0.1, 15, 2, False, 0.0,
           ("Construction", "Enchantment", "Alteration"), "hold and attack",
           "Greetings. Please note the walls. They are for looking at.", "Kindly stay on your own side.", "This will be remembered. In writing."),
    Temper("sage", "has not looked up from a book in years", 1.3, 0.9, 0.75, 32, 0.3, 6, 0, 1, 0.1, 5, 1, False, 0.0,
           ("Conjuration", "Evocation", "Thaumaturgy", "Enchantment"), "hold and attack",
           "You are interrupting my research. Is it important?", "An instructive experiment.", "Fascinating. I must have misread a page."),
    Temper("schemer", "smiles at everyone and means none of it", 1.3, 1.5, 1.0, 26, 0.3, 2, 0, 4, 0.8, 5, 0, True, 0.25,
           ("Thaumaturgy", "Conjuration", "Evocation"), "attack",
           "My dear friend! I have heard so much about you. From inside your palace.", "Nothing personal, dear friend.",
           "I am hurt. I thought we had something special."),
    Temper("zealot", "hears a voice, and it is their own", 1.1, 1.3, 0.35, 24, 0.4, 1, 5, 1, 0.2, 3, 0, False, 0.05,
           ("Enchantment", "Evocation", "Construction"), "attack",
           "Repent! Or do not. The fire is the same size.", "The faithful prevail.", "You will burn twice for this."),
    Temper("reveller", "decides everything by whatever happens to be nearest the cup", 1.05, 1.0, 0.5, 18, 0.5, 2, 1, 1, 0.6, 2, 0, True, 0.1,
           tuple(SCHOOLS[:6]), "attack",
           "Who are you? Who am I? Bring wine, we shall find out.", "Did we win something? Splendid.", "Ow. Was that you?"),
)}


class Bot:
    def __init__(self, temper: str | None = None, seed: int = 0, memory: dict | None = None):
        dice = random.Random(seed)
        self.temper = TEMPERS[temper or dice.choice(list(TEMPERS))]
        self.seed, self.memory = seed, memory if memory is not None else {}
        # the same temperament, but never quite the same person
        self.nerve = self.temper.nerve * dice.uniform(0.85, 1.2)
        self.army = round(self.temper.army * dice.uniform(0.75, 1.3))
        self.elite = min(1.0, self.temper.elite * dice.uniform(0.5, 1.8))

    def save(self) -> dict:
        return {"temper": self.temper.name, "seed": self.seed, "memory": self.memory}

    # a month

    def turn(self, view) -> list[str]:
        self.view, self.f = view, view.orders
        self.dice = random.Random(self.seed * 1000 + self.f.turn)
        self.notes: list[str] = []
        self.moved: set[int] = set()
        self._study()
        self._talk()
        self._faith()
        self._do(*steward.muster(view), quiet=True)
        self._magic()
        self._war()
        self._errands()
        self._purse()
        return self.notes

    def _do(self, *actions: dict, quiet: bool = False) -> bool:
        """Give orders. True if the first went through."""
        results = brief.apply(self.view, list(actions))
        if not quiet:
            self.notes += [r["said"] for r in results if r["ok"]]
        return bool(results) and results[0]["ok"]

    def _chance(self, p: float) -> bool:
        return self.dice.random() < p

    def _study(self) -> None:
        plan = [s for s in self.temper.schools if self.f.research[s] < 9] or [s for s in SCHOOLS if self.f.research[s] < 9]
        if self.temper.name == "reveller":
            self.dice.shuffle(plan)
        if plan and (not self.f.study_plan or self.temper.name == "reveller" and self._chance(0.2)):
            self._do({"do": "study", "schools": plan[:4]}, quiet=True)

    # other players

    def _talk(self) -> None:
        t, v, met = self.temper, self.view, self.memory.setdefault("met", {})
        for n in dict.fromkeys(brief.offers(v)):
            self._do({"do": "answer peace", "nation": n, "yes": self._chance(t.peace)})
        neighbours = {h for h in v.holders.values() if h and h > 4 and h != self.f.nation} & set(brief.others(v))
        for n in sorted(neighbours):
            if str(n) not in met:
                met[str(n)] = self.f.turn
                self._do({"do": "letter", "nation": n, "words": t.first}, quiet=True)
                if self._chance(t.peace):
                    self._do({"do": "offer peace", "nation": n})
            elif v.treaties.get(n, 0) >= 0 and (self.f.turn - met[str(n)]) % 7 == 0 and self._chance(t.peace):
                self._do({"do": "offer peace", "nation": n})
            elif v.treaties.get(n, 0) < 0 and self.f.turn > 10 and self._chance(t.betray) and self._weak(n):
                self._do({"do": "declare war", "nation": n})
        for n, won in self.memory.pop("fought", []):
            if n in brief.others(v) and self._chance(0.6):
                self._do({"do": "letter", "nation": n, "words": t.boast if won else t.grudge}, quiet=True)

    def _weak(self, nation: int) -> bool:
        """Whether an army of ours stands next to thinly held land of theirs."""
        for team in steward.armies(self.view):
            for n in self.view.near(team[0].unit.province):
                seen = self.view.reports[n].scouted
                if self.view.holders.get(n) == nation and seen and steward.strength(self.view, team) > 2 * seen.units * steward.FOE_WORTH:
                    return True
        return False

    # faith

    def _faith(self) -> None:
        f, v = self.f, self.view
        god = v.gods.get(f.nation)
        if self.memory.get("prophet") not in {c.number for c in f.commanders} and f.turn > 1:
            fit = [c for c in f.commanders if c.unit.province in v.mine and c.name != god and not gamedata.kind(c.unit.kind).mage]
            # a priest gains little by it, and an army should not wait for the ceremony
            fit.sort(key=lambda c: (len(f.army(c)), bool(f.levels(c).get("holy")), c.number))
            if fit and self._do({"do": "become prophet", "who": fit[0].number}):
                self.memory["prophet"] = fit[0].number
                self.moved.add(fit[0].number)
        claimed = self.memory.setdefault("claimed", [])
        thrones = [n for n in v.mine if v.reports[n].throne and n not in claimed]
        for c in f.commanders:
            if not thrones or f.levels(c).get("holy", 0) < 3 or c.number in self.moved or c.unit.province not in v.mine:
                continue
            here = c.unit.province
            if here in thrones:
                if self._do({"do": "claim throne", "who": c.number}):
                    claimed.append(here)
                    self.moved.add(c.number)
            elif ways := [(way[here], n) for n in thrones if here in (way := v.paths(n))]:
                if self._do({"do": "move", "who": c.number, "to": min(ways)[0][1]}, quiet=True):
                    self.moved.add(c.number)

    # magic

    def _magic(self) -> None:
        f, v = self.f, self.view
        eager = {"sage": 0.9, "reveller": 0.5, "zealot": 0.4, "schemer": 0.4}.get(self.temper.name, 0.25)
        for c in f.commanders:
            here = c.unit.province
            if c.number in self.moved or f.army(c) or here not in v.mine or set(f.levels(c)) <= {"holy"}:
                continue
            if self._chance(eager) and not f.why_not(c, codes.CAST):
                known = next((r["spells"] for r in brief.commander_options(v, c)["can"] if r["do"] == "cast"), [])
                calls = [s for s in known if s["reach"] == 0 and gamedata.spell(s["id"]).effect in steward.SUMMONS]
                if calls:
                    best = self.dice.choice(sorted(calls, key=lambda s: -gamedata.spell(s["id"]).level)[:3])
                    if self._do({"do": "cast", "who": c.number, "spell": best["id"]}):
                        self.moved.add(c.number)
                        continue
            looked = self.memory.setdefault("searched", {})
            if looked.get(str(here), 0) < 1 and self._chance(0.5):
                if self._do({"do": "search", "who": c.number}, quiet=True):
                    looked[str(here)] = looked.get(str(here), 0) + 1
                    self.moved.add(c.number)

    # war

    def _war(self) -> None:
        v, f, claimed = self.view, self.f, set()
        guard = self.memory.setdefault("guard", {})
        home = v.home if v.home in v.mine else 0
        for team in steward.armies(v, 4):
            team = [c for c in team if c.number not in self.moved]
            if not team:
                continue
            here = team[0].unit.province
            if not f.why_not(team[0], codes.STORM):
                self._all(team, "storm" if steward.strength(v, team) > 700 or self._chance(0.4) else "defend")
                continue
            for c in team:
                self._formation(c)
            if self.temper.split and len(team) > 1:         # each to a place of their own, if they can take it alone
                for c in list(team):
                    goal = self._goal([c], guard, claimed, self.nerve * 1.35)
                    if goal:
                        self._attack([c], goal, claimed)
                        team.remove(c)
                if not team:
                    continue
            men = sum(len(f.army(c)) for c in team)
            ready = men >= self.army or here != home
            goal = self._goal(team, guard, claimed, self.nerve) if ready else None
            if goal:
                self._attack(team, goal, claimed)
            elif here != home and home and (men < self.army * 0.6 or self._stuck(here)) and (way := v.paths(home).get(here)):
                self._all(team, "move", to=way[1])          # too few, or no way forward: go and meet the recruits
            elif ready and (step := steward.front(v, here)) and not self._at_border(here):
                self._all(team, "move", to=step)
            elif f.facts(here)["unrest"] > 20 if here in v.mine else False:
                self._all(team, "patrol")

    def _stuck(self, here: int) -> bool:
        """Whether an army has found nothing it dares to attack from here for a second month."""
        waited = self.memory.setdefault("waited", {})
        long = waited.get(str(here), 0) == self.f.turn - 1
        waited[str(here)] = self.f.turn
        return long

    def _at_border(self, here: int) -> bool:
        return any(n not in self.view.mine for n in self.view.near(here)) and not self._chance(0.4)

    def _goal(self, team: list[Commander], guard: dict, claimed: set[int], need: float):
        fit = [t for t in steward.targets(self.view, team, guard) if t.land not in claimed and t.odds >= need * (1 if t.sure else 1.25)]

        def value(t):
            now = self.view.reports[t.land]
            out = min(t.odds, 2.5) + (1.2 if t.throne else 0) + (now.population or 0) / 40000
            return out * (self.temper.spite if (t.holder or 0) > 4 else 1) * self.dice.uniform(0.8, 1.25)
        return max(fit, key=value, default=None)

    def _attack(self, team: list[Commander], goal, claimed: set[int]) -> None:
        claimed.add(goal.land)
        self._all(team, "move", to=goal.land)

    def _all(self, team: list[Commander], do: str, **more) -> None:
        for c in team:
            if self._do({"do": do, "who": c.number, **more}):
                self.moved.add(c.number)

    def _formation(self, c: Commander) -> None:
        shoots = sum(any(w in gear for w in ("Bow", "bow", "Sling", "Javelin")) for u in self.f.army(c)
                     for gear in [" ".join(gamedata.kind(u.kind).weapons)]) * 2 > len(self.f.army(c))
        stance = "fire" if shoots else self.temper.stance
        shape = {"raider": "skirmish", "turtle": "double line", "reveller": self.dice.choice(list(codes.FORMATIONS))}.get(self.temper.name, "line")
        self._do({"do": "battle plan", "who": c.number, "order": stance, "target": "closest", "formation": shape, "x": 2 if shoots else 6},
                 {"do": "battle place", "who": c.number, "x": -8}, quiet=True)

    # everyone else

    def _errands(self) -> None:
        f, v = self.f, self.view
        wandered = self.memory.setdefault("wandered", {})
        priests = [c for c in f.commanders if f.levels(c).get("holy") and c.number not in self.moved and c.unit.province in v.mine
                   and not f.army(c)]
        for c in priests:                                   # those who love temples build them away from home
            here = v.reports[c.unit.province]
            if self.temper.priests > 2 and not here.temple and f.gold > 900 and self._do({"do": "build temple", "who": c.number}):
                self.moved.add(c.number)
        idle = [c for c in f.commanders if c.number not in self.moved and not f.army(c) and c.unit.province in v.mine
                and gamedata.kind(c.unit.kind).leads and not gamedata.kind(c.unit.kind).mage and c.name != v.gods.get(f.nation)]
        forts = sum(bool(v.reports[n].fort or v.reports[n].building) for n in v.mine) - 1
        if forts < self.temper.forts + (f.gold > 1300) + (f.gold > 2500) and idle and f.gold >= FORT_GOLD:
            here = max((c for c in idle if not v.reports[c.unit.province].fort), key=lambda c: v.reports[c.unit.province].resources or 0, default=None)
            if here and self._do({"do": "build fort", "who": here.number}):
                self.moved.add(here.number)
            elif steps := v.near(idle[0].unit.province):
                own = [n for n in steps if n in v.mine]
                if own and self._do({"do": "move", "who": idle[0].number, "to": self.dice.choice(own)}, quiet=True):
                    self.moved.add(idle[0].number)
        for c in f.commanders:                              # forts take months, and the builder has to stay
            if c.order == codes.FORT:
                self.moved.add(c.number)
        for a in steward.household(v, wandered):
            if a["who"] in self.moved:
                continue
            if self._do(a, quiet=True) and a["do"] == "sneak":
                wandered[str(a["to"])] = f.turn
        for c in f.commanders:
            if c.unit.province not in v.mine and gamedata.kind(c.unit.kind).assassin and not f.why_not(c, codes.ASSASSINATE) and self._chance(0.5):
                self._do({"do": "assassinate", "who": c.number})
        lost = [c for c in f.commanders if c.number not in self.moved and not f.army(c) and gamedata.kind(c.unit.kind).leads
                and not gamedata.kind(c.unit.kind).mage and c.unit.province in v.mine and c.unit.province != v.home
                and c.order == codes.DEFEND and not brief.idle_troops(v, c.unit.province)]
        way = v.paths(v.home) if v.home in v.mine else {}
        for c in lost:                                      # leaders without soldiers go home to fetch some
            if c.unit.province in way:
                self._do({"do": "move", "who": c.number, "to": way[c.unit.province][1]}, quiet=True)

    # gold

    def _purse(self) -> None:
        f, v, t = self.f, self.view, self.temper
        for n in sorted(v.mine):
            if v.reports[n].fort and v.reports[n].fort_holder == f.nation:
                self._recruit(n)
        free = [c for c in v.companies if c.employer < 0 and c.troop and c.troops and c.number not in f.bids]
        if free and v.home in v.mine and self._chance(t.mercs):
            best = max(free, key=lambda c: c.troops * steward.worth(c.troop))
            price = int(best.troops * max(9, gamedata.gold(best.troop)) * self.dice.uniform(0.8, 1.3))
            if price < f.gold - 100:
                self._do({"do": "bid", "company": best.number, "gold": price, "at": v.home})
        if t.defence and f.gold > 250:
            for n in sorted(v.mine):
                if any(m not in v.mine for m in v.near(n)) and v.reports[n].fort_holder == f.nation and f.gold > 200:
                    level = min(t.defence, (v.reports[n].population or 0) // 10, 100)
                    if f.facts(n)["defence"] < level:
                        self._do({"do": "raise defence", "at": n, "level": level}, quiet=True)

    def _recruit(self, n: int) -> None:
        f, v, t = self.f, self.view, self.temper
        saving = FORT_GOLD if t.forts and f.turn > 8 and len(v.mine) > 3 and self._chance(0.4) else 0
        queue, can = f.provinces[n], brief.hiring(v, n)
        count = lambda test: sum(test(gamedata.kind(c.unit.kind)) for c in f.commanders)                # noqa: E731
        year = min(1.0, 0.3 + f.turn / 12)
        if not queue.commanders and f.gold - saving > 60:
            room = sum(max(0, min(gamedata.kind(c.unit.kind).leads, steward.FULL_SQUAD) - len(f.army(c))) for c in f.commanders
                       if not gamedata.kind(c.unit.kind).mage and c.unit.province == n)
            wants = []
            if room < 30:
                wants.append(steward.leader(v, n))
            if count(lambda k: k.mage) < 1 + t.mages * year:
                wants.append(steward.mage(v, n, max(120, f.gold - 80)))
            if count(lambda k: k.stealthy and not k.leads) < t.scouts:
                spies = [k for k in can["commanders"] if gamedata.kind(k).stealthy and (gamedata.kind(k).assassin or gamedata.kind(k).spy)]
                wants.append((spies[0], can["commanders"][spies[0]]) if spies and t.scouts > 2 and self._chance(0.6) else steward.scout(v, n))
            if count(lambda k: k.priest and not k.mage) < t.priests * year:
                holy = [(k, price) for k, price in can["commanders"].items() if gamedata.kind(k).priest and not gamedata.kind(k).mage]
                wants.append(self.dice.choice(holy) if holy else None)
            wants = [w for w in wants if w and w[1] <= f.gold - saving]
            if wants:
                kind, _ = wants[0] if room < 10 and wants[0] == steward.leader(v, n) else self.dice.choice(wants)
                self._do({"do": "hire", "at": n, "commanders": {str(kind): 1}})
        choice, waiting = steward.soldiers(v, n), len(queue.troops)
        purse = f.gold - saving - (60 if t.mages > 3 else 0)
        if choice and waiting < 45 and purse > 40:
            kind, price = choice[-1] if purse > 900 or self._chance(self.elite) else choice[0]
            many = min(45 - waiting, purse // price)
            if many > 0:
                self._do({"do": "hire", "at": n, "troops": {str(kind): many}})

    # afterwards

    def learn(self, me: int, battles: list, refused: list[str] = ()) -> None:
        """Remember who stood where, and who beat whom. A person sees the same in the battle replay."""
        guard, fought = self.memory.setdefault("guard", {}), self.memory.setdefault("fought", [])
        for b in battles:
            if me not in b.sides:
                continue
            foe, theirs = (b.defender, "defender") if b.attacker == me else (b.attacker, "attacker")
            if b.winner == me:
                guard.pop(str(b.province), None)
            else:
                left = [r.health[theirs] for r in b.rounds if theirs in r.health]
                guard[str(b.province)] = max(150, left[-1] if left else 0) * 1.15
            if foe > 4:
                fought.append([foe, b.winner == me])


def cast(rivals: int, seed: int) -> list[str | None]:
    """Who sits in the other seats: scripted temperaments and None for the game's own player, always both if there is room."""
    dice = random.Random(seed)
    own = max(1, round(rivals / 3)) if rivals > 1 else dice.randint(0, 1)
    out: list[str | None] = [None] * own
    while len(out) < rivals:                                # no temperament twice until all have had a turn
        out += dice.sample(list(TEMPERS), min(len(TEMPERS), rivals - len(out)))
    dice.shuffle(out)
    return out


def describe(name: str) -> dict:
    return asdict(TEMPERS[name])
