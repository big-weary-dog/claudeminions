"""Scripted rivals with minds of their own. They can play any nation that lives on land.

A bot sees only `View` and gives only the actions in brief.py, so it knows and pays exactly what a person would.
Its temperament sets what it values, and a few dice of its own make two bots of one temperament differ.

    rival = Bot("raider", seed=7)
    notes = rival.turn(view)            # gives orders, and says in words what it did
    rival.learn(nation, battles)        # after the month was hosted
"""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import asdict, dataclass

from . import brief, campaign, codes, gamedata, garrisons, leading, lineup, matchup, plans, prudence, steward
from .dials import Dials
from .orders import BUILDING_GOLD, FORT_GOLD, SCHOOLS, Commander

TAX = 0.01                              # gold a month from each inhabitant
THRONE = 500                            # gold that a throne is worth to us
GOD_FIGHTS = 1e9                        # a god worth this much in battle leads armies: none does, they stay at home


@dataclass(frozen=True)
class Temper:
    name: str
    about: str                          # a rumour about them, for people
    nerve: float                        # odds they need before they attack
    spite: float                        # how much sweeter a rival's land is than a free tribe's
    peace: float                        # chance to offer or accept peace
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
    dials: Dials = Dials()              # what is the same for everybody, until somebody tunes it


TEMPERS = {t.name: t for t in (
    Temper("raider", "strikes first and counts later", 1.15, 1.6, 0.1, 0.15, 1, 0, 1, 0.3, 0, 0, True, 0.15,
           ("Alteration", "Evocation", "Construction"), "attack",
           "Nice land you have there. We will be over shortly.", "That was easy. More, please.", "You hit back! Good. I was getting bored."),
    Temper("turtle", "never leaves home without locking the door twice", 1.8, 0.8, 0.95, 0.5, 2, 1, 1, 0.1, 15, 2, False, 0.0,
           ("Construction", "Enchantment", "Alteration"), "hold and attack",
           "Greetings. Please note the walls. They are for looking at.", "Kindly stay on your own side.", "This will be remembered. In writing."),
    Temper("sage", "has not looked up from a book in years", 1.55, 0.9, 0.75, 0.3, 6, 0, 1, 0.1, 5, 1, False, 0.0,
           ("Conjuration", "Evocation", "Thaumaturgy", "Enchantment"), "hold and attack",
           "You are interrupting my research. Is it important?", "An instructive experiment.", "Fascinating. I must have misread a page."),
    Temper("schemer", "smiles at everyone and means none of it", 1.4, 1.5, 1.0, 0.3, 2, 0, 4, 0.8, 5, 0, True, 0.25,
           ("Thaumaturgy", "Conjuration", "Evocation"), "attack",
           "My dear friend! I have heard so much about you. From inside your palace.", "Nothing personal, dear friend.",
           "I am hurt. I thought we had something special."),
    Temper("zealot", "hears a voice, and it is their own", 1.3, 1.3, 0.35, 0.4, 1, 5, 1, 0.2, 3, 0, False, 0.05,
           ("Enchantment", "Evocation", "Construction"), "attack",
           "Repent! Or do not. The fire is the same size.", "The faithful prevail.", "You will burn twice for this."),
    Temper("reveller", "decides everything by whatever happens to be nearest the cup", 1.25, 1.0, 0.5, 0.5, 2, 1, 1, 0.6, 2, 0, True, 0.1,
           tuple(SCHOOLS[:6]), "attack",
           "Who are you? Who am I? Bring wine, we shall find out.", "Did we win something? Splendid.", "Ow. Was that you?"),
)}


# a capable, even-handed manager for a person's own nation. The adventure adjusts it with the priorities they choose.
STEWARD = Temper("steward", "keeps the realm in order", 1.2, 1.0, 0.0, 0.3, 4, 1, 2, 0.35, 5, 1, True, 0.0,
                 ("Construction", "Evocation", "Conjuration", "Alteration"), "hold and attack", "", "", "")


class Bot:
    tried: list | None = None                           # trace.py puts a list here, to hear of every plan that was considered

    def __init__(self, temper: str | Temper | None = None, seed: int = 0, memory: dict | None = None):
        dice = random.Random(seed)
        self.temper = temper if isinstance(temper, Temper) else TEMPERS[temper or dice.choice(list(TEMPERS))]
        self.given: list[dict] = []                     # the orders of the month, as they were given
        self.seed, self.memory = seed, memory if memory is not None else {}
        # the same temperament, but never quite the same person
        self.nerve = self.temper.nerve * dice.uniform(0.85, 1.2)
        self.elite = min(1.0, self.temper.elite * dice.uniform(0.5, 1.8))
        if self.temper.name == "steward":               # steady, and no surprises
            self.nerve, self.elite = self.temper.nerve, self.temper.elite

    def save(self) -> dict:
        return {"temper": self.temper.name, "seed": self.seed, "memory": self.memory}

    # a month

    def turn(self, view, taken: set[int] = frozenset(), apart: set[int] = frozenset()) -> list[str]:
        """A month of orders. Commanders in *taken* already have theirs, and those *apart* get no soldiers from us."""
        self.view, self.f = view, view.orders
        self.dice = random.Random(self.seed * 1000 + self.f.turn)
        self.notes: list[str] = []
        self.saving, self.builder = 0, False
        self.coming: Counter = Counter()                # room for soldiers that comes marching: {land: how many}
        self.moved, self.given = set(taken), []
        steward.remember(view, self.memory)
        self.fights = self._god_fights()
        self._study()
        if self.temper.name != "steward":               # a person speaks for themselves
            self._talk()
        self._faith()
        self._do(*steward.muster(view, self.fights, self._mason(), apart), quiet=True)
        if self.temper.dials.crew:                      # nobody else took them: then the fort waits a month, not the soldiers
            self._do(*[a for a in steward.muster(view, self.fights, 0, apart) if a["who"] == self._mason() and self._crowd(a["who"])], quiet=True)
        self._build()
        self._magic()
        self._war()
        self._errands()
        self._purse()
        return self.notes

    def _do(self, *actions: dict, quiet: bool = False) -> bool:
        """Give orders. True if the first went through."""
        results = brief.apply(self.view, list(actions))
        self.given += [r["do"] for r in results if r["ok"]]
        sent = self.memory.setdefault("sent", {})           # how strong whoever marches somewhere is, for when they do not come back
        for r in results:
            if r["ok"] and r["do"]["do"] == "move" and r["do"]["to"] not in self.view.mine:
                who = [c for c in self.f.commanders if c.number == r["do"]["who"]]
                sent[str(r["do"]["to"])] = sent.get(str(r["do"]["to"]), 0) + steward.strength(self.view, who)
        if not quiet:
            self.notes += [r["said"] for r in results if r["ok"]]
        return bool(results) and results[0]["ok"]

    def _god_fights(self) -> bool:
        """Whether our god is awake, can lead and is worth a company of soldiers. The first year only: later there is more to lose."""
        god = next((c for c in self.f.commanders if c.name == self.view.gods.get(self.f.nation)), None)
        if not god or self.f.turn > 14 or self.temper.name in ("turtle", "sage"):
            return False
        k = gamedata.kind(god.unit.kind)
        return bool(k.leads and k.map_move and steward.worth(k.number) >= GOD_FIGHTS)

    def _crowd(self, who: int) -> bool:
        """Whether a company without a leader stands beside this commander."""
        c = next(c for c in self.f.commanders if c.number == who)
        return len(brief.idle_troops(self.view, c.unit.province)) >= 12

    def _chance(self, p: float) -> bool:
        return self.dice.random() < p

    def _study(self) -> None:
        """Work towards one good spell at a time. memory["goal"] is [its name, school, level]; a person may have picked it."""
        f, goal = self.f, self.memory.get("goal")
        if goal and f.research.get(goal[1], 9) >= goal[2]:
            goal = None
        if not goal:
            best = plans.rank(self.view, self.temper.schools)
            loose = {"steward": 1, "reveller": 8}.get(self.temper.name, 3)
            if best:
                pick = self.dice.choice(best[:loose])
                goal = [pick.name, pick.school, pick.level]
            else:                                       # nothing special in reach: read widely
                school = min((s for s in SCHOOLS[:6] if f.research[s] < 9), key=lambda s: f.research[s], default="")
                goal = ["", school, f.research[school] + 1] if school else None
            self.memory["goal"] = goal
        if goal and f.studying != goal[1]:
            self._do({"do": "study", "schools": [goal[1]] * min(4, max(1, goal[2] - f.research[goal[1]]))}, quiet=True)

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
        if self.memory.get("prophet") not in {c.number for c in f.commanders}:
            fit = [c for c in f.commanders if c.number not in self.moved and c.unit.province in v.mine and c.name != god and not gamedata.kind(c.unit.kind).mage]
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
            if v.reports[here].lab and (self._scholars_item(c) or self._look_from_afar(c)):
                self.moved.add(c.number)
                continue
            looked = self.memory.setdefault("searched", {})
            if looked.get(str(here), 0) < 1 and self._chance(0.5):
                if self._do({"do": "search", "who": c.number}, quiet=True):
                    looked[str(here)] = looked.get(str(here), 0) + 1
                    self.moved.add(c.number)

    def _scholars_item(self, c: Commander) -> bool:
        """Forge something that helps a mage to study, as long as somebody can use one."""
        f = self.f
        if f.why_not(c, codes.FORGE):
            return False
        helps = lambda i: i > 0 and "researchbonus" in gamedata.item(i).abilities                            # noqa: E731
        readers = sum(gamedata.kind(x.unit.kind).mage and bool(self.view.reports.get(x.unit.province)) for x in f.commanders)
        have = sum(map(helps, f.treasury)) + sum(helps(i) for x in f.commanders for i in f.worn(x).values()) + self.memory.get("forging", {}).get(str(f.turn), 0)
        if have >= readers:
            return False
        levels = f.levels(c)
        can = [i for i in gamedata.items() if 0 < i.level <= f.research["Construction"] and not i.nations and i.abilities.get("researchbonus", 0) > 3
               and all(levels.get(p, 0) >= n for p, n in i.needs.items()) and all(f.gems.get(p, 0) >= n for p, n in i.price(f.nation).items())]
        best = max(can, key=lambda i: i.abilities["researchbonus"] / sum(i.price(f.nation).values()), default=None)
        if best and self._do({"do": "forge", "who": c.number, "item": best.number}):
            self.memory["forging"] = {str(f.turn): self.memory.get("forging", {}).get(str(f.turn), 0) + 1}
            return True
        return False

    def _look_from_afar(self, c: Commander) -> bool:
        """Cast a ritual that finds magic sites, once for each path and province."""
        f, v, seen = self.f, self.view, self.memory.setdefault("divined", [])
        if f.why_not(c, codes.CAST):
            return False
        levels = f.levels(c)
        for s in f.rituals:
            path = next(iter(s.needs), "")
            if s.name not in plans.SEARCHES or any(levels.get(p, 0) < n for p, n in s.needs.items()) or f.gems.get(path, 0) < s.gems + 3:
                continue
            way = v.paths(c.unit.province)
            for n in sorted((n for n in v.mine if way.get(n, (99,))[0] <= s.reach and f"{path} {n}" not in seen), key=lambda n: way[n][0]):
                if self._do({"do": "cast", "who": c.number, "spell": s.number, "to": n}, quiet=True):
                    seen.append(f"{path} {n}")
                    return True
                break
        return False

    def _hand_out(self) -> None:
        """Scholars' items go to mages who sit in a laboratory without one."""
        f = self.f
        spare = [i for i in f.treasury if i > 0 and gamedata.item(i).abilities.get("researchbonus", 0) > 0]
        for c in f.commanders:
            if not spare:
                break
            if gamedata.kind(c.unit.kind).mage and not f.army(c) and not any(gamedata.item(i).abilities.get("researchbonus") for i in f.worn(c).values() if i > 0):
                if self._do({"do": "equip", "who": c.number, "item": spare[0]}, quiet=True):
                    spare.pop(0)

    # forts and laboratories

    def _local_builder(self, sites: list[int]) -> bool:
        """Hire a builder among conquered people, near the site: the capital's one commander a month had better be a mage."""
        f, v = self.f, self.view
        if any(not gamedata.kind(k).mage for n in v.mine if not v.reports[n].fort for k, _ in f.provinces[n].commanders):
            return True                                 # already on the way
        way = v.paths(sites[0]) if sites else {}
        for n in sorted((n for n in v.mine if not v.reports[n].fort and v.reports[n].fort_holder == f.nation), key=lambda n: (way.get(n, (99,))[0], n)):
            can = [(price, k) for k, price in brief.hiring(v, n)["commanders"].items() if not gamedata.kind(k).mage and not gamedata.kind(k).stealthy]
            if can and min(can)[0] <= f.gold and self._do({"do": "hire", "at": n, "commanders": {str(min(can)[1]): 1}}):
                return True
        return False

    def _mason(self) -> int:
        """The commander who builds our forts, or 0. They get no soldiers, or they would march off with them."""
        f, v = self.f, self.view
        if len(plans.forts(v)) >= plans.forts_wanted(v, self.temper.forts, self.temper.mages, self.temper.dials):
            return 0
        can = [c for c in f.commanders if c.order != codes.FORT and c.unit.province in v.mine         # who is at it stays there for months
               and not gamedata.kind(c.unit.kind).mage and c.name != v.gods.get(f.nation)
               and c.number != self.memory.get("prophet") and not gamedata.kind(c.unit.kind).stealthy]
        old = self.memory.get("mason", 0)
        if not any(c.number == old and not f.army(c) for c in can):
            free = [c for c in can if not f.army(c)]
            captains = sum(gamedata.kind(c.unit.kind).leads >= 40 for c in can)
            free = [c for c in free if captains > 1 or gamedata.kind(c.unit.kind).leads < 40]       # the only captain leads the army
            old = self.memory["mason"] = min(free, key=lambda c: gamedata.kind(c.unit.kind).leads).number if free else 0
        return old

    def _build(self) -> None:
        """Forts whose circles do not overlap, a laboratory in each, and laboratories where mages live. Sets what to save for."""
        f, v, t = self.f, self.view, self.temper
        self.saving, god = 0, v.gods.get(f.nation)
        free = [c for c in f.commanders if c.number not in self.moved and not f.army(c) and c.unit.province in v.mine and c.name != god
                and c.order != codes.FORT]

        def send(people: list, site: int) -> Commander | None:
            """Whoever is nearest goes there. Returns them once they have arrived."""
            way = v.paths(site)
            who = min((c for c in people if c.unit.province in way and c.number not in self.moved), key=lambda c: (way[c.unit.province][0], c.number), default=None)
            if not who:
                return None
            self.moved.add(who.number)
            if who.unit.province == site:
                return who
            self._do({"do": "move", "who": who.number, "to": way[who.unit.province][1]}, quiet=True)
            return None

        mages = [c for c in free if set(f.levels(c)) - {"holy"}]
        extra = sum(bool(v.reports[n].lab and not v.reports[n].fort) for n in v.mine)
        for site in plans.lab_sites(v):
            fort = bool(v.reports[site].fort)
            if not fort and (f.turn < 6 or extra > f.turn // 7 or f.gold < BUILDING_GOLD + 150
                             or len(plans.forts(v)) < 2 and f.gold < FORT_GOLD + BUILDING_GOLD):
                continue                                    # the second fort comes before shamans
            if len(mages) < 2 and not fort:
                break
            here = send(mages, site)
            if fort and f.gold < BUILDING_GOLD:
                self.saving = BUILDING_GOLD
            if here and f.gold >= BUILDING_GOLD:
                self._do({"do": "build lab", "who": here.number})
            break
        if len(plans.forts(v)) >= plans.forts_wanted(v, t.forts, t.mages, t.dials):
            return
        sites = plans.fort_sites(v)[:3]
        hands = [c for c in free if c.number == self._mason()]
        self.saving = max(self.saving, FORT_GOLD if sites else FORT_GOLD // 2)
        self.builder = not hands and not self._local_builder(sites)       # nobody free: hire someone
        if hands and sites:
            old = self.memory.get("site")
            if old == hands[0].unit.province and f.gold + 0.7 * plans.income(v) >= FORT_GOLD and not (v.reports[old].fort or v.reports[old].building):
                sites = [old, *(n for n in sites if n != old)]          # no second thoughts when it is nearly paid for
            near = lambda n: min((v.paths(n).get(c.unit.province, (99,))[0] for c in hands), default=99)     # noqa: E731
            site = old if old in sites else min(sites, key=lambda n: near(n) + sites.index(n))
            self.memory["site"] = site
            here = send(hands, site)
            if here and f.gold >= FORT_GOLD and self._do({"do": "build fort", "who": here.number}):
                self.saving = 0

    # war

    def _war(self) -> None:
        v, claimed = self.view, set()
        guard = self.memory.setdefault("guard", {})
        self.memory.pop("massing", None)
        self.memory["sent"] = {}
        self._errand_of_the_player(guard, claimed)
        self._watch_forts(guard, claimed)
        teams = [t for team in steward.armies(v, 1) if (t := [c for c in team if c.number not in self.moved]) and not self._besiege(t)]
        parties = [campaign.Party(tuple(some), some[0].unit.province) for team in teams for some in ([[c] for c in team] if self.temper.split else [team])]
        if levy := self._next_levy():
            parties.append(campaign.Party((), v.home, levy))
        self.parties = parties
        options = campaign.plays(v, parties, self._worth(claimed), guard, self.temper.dials, self.nerve / STEWARD.nerve, self.tried)
        for p in campaign.best(prudence.careful(options, self.f.turn, self.temper.dials)):
            self._carry_out(p, [parties[i] for i in sorted(p.party)], claimed)
        for team in teams:
            if sum(len(self.f.army(c)) for c in team) >= 4 and (team := [c for c in team if c.number not in self.moved]):
                self._onward(team, guard, claimed)

    def _besiege(self, team: list[Commander]) -> bool:
        """Whoever stands before the walls of an enemy fort goes on with that."""
        for c in team:
            self.array(c)
        if storm := not self.f.why_not(team[0], codes.STORM):
            self._all(team, "storm" if steward.strength(self.view, team) > 1500 or self._chance(0.4) else "defend")
        return storm

    def _next_levy(self) -> Counter:
        """The soldiers that the capital is likely to have ready next month."""
        v, d = self.view, self.temper.dials
        if v.home not in v.mine:
            return Counter()
        return Counter(steward.levy(v, v.home, int(d.levy * plans.income(v)), self.elite, foes=self._prey(v.home), tailor=d.tailor))

    def _worth(self, claimed: set[int]):
        """What a land is worth to us in gold: what it pays in the months ahead, and more beside a fort, which draws on its resources."""
        v, d, luck = self.view, self.temper.dials, {}
        aim, foes = self.memory.get("aim", 0), self.memory.get("foes", [])

        def worth(t: steward.Target) -> float:
            rival = (t.holder or 0) > 4
            if t.land in claimed or rival and self.temper.name == "steward" and t.holder not in foes and t.land != aim:     # no war that nobody asked for
                return 0.0
            if t.land not in luck:
                now = v.reports[t.land]
                gold = d.land + d.people * d.months * (now.population or 5000) * TAX + (THRONE if t.throne else 0)
                if any(v.reports[n].fort for n in v.near(t.land) if n in v.mine):
                    gold += d.ring * (now.resources or 100)
                gold *= 4 if t.land == aim else 2 if t.holder in foes else 1
                luck[t.land] = gold * (self.temper.spite if rival else 1) * random.Random(1000 * self.seed + t.land).uniform(0.9, 1.1)
            return luck[t.land]
        return worth

    def _carry_out(self, p: campaign.Play, parties: list[campaign.Party], claimed: set[int]) -> None:
        """Attack, or go to where the others will be. Who is there already waits for them."""
        claimed.add(p.land)
        team = [c for x in parties for c in x.team]
        if not p.months:
            return self._attack(team, p.land, claimed)
        way, fetch = self.view.paths(p.meet), any(x.late for x in parties)
        for c in team:
            if c.unit.province == p.meet or fetch and c.unit.province == self.view.home:        # home waits for the recruits
                self.moved.add(c.number)
            else:
                self._all([c], "move", to=way[c.unit.province][1])
        if fetch:
            self.memory["massing"] = [p.land, p.meet, sum(sum(x.recruits.values()) for x in parties), self.f.turn]

    def _onward(self, team: list[Commander], guard: dict, claimed: set[int]) -> None:
        """Where an army goes that has nothing to attack, not even with others."""
        v, f, here, aim = self.view, self.f, team[0].unit.province, self.memory.get("aim", 0)
        if here in v.mine:
            self._mass(team, guard, claimed)
        if aim and aim not in v.near(here) and (step := steward.seek(v, here, lambda p: aim in v.near(p))):
            self._all(team, "move", to=step)                # towards the place we were told to take
        elif (step := steward.seek(v, here, lambda p: any(self._fit(team, guard, claimed, self.nerve, p)))):
            self._all(self._staffed(team), "move", to=step)         # towards the nearest place we can take
        elif self._stuck(here) and (step := self._to_the_others(team)):
            self._all(team, "move", to=step)                # stand by a stronger one
        elif here != v.home and (step := steward.front(v, here)) and not self._at_border(here):
            self._all(team, "move", to=step)
        elif here in v.mine and f.facts(here)["unrest"] > 20:
            self._all(team, "patrol")

    def _mass(self, team: list[Commander], guard: dict, claimed: set[int]) -> None:
        """Choose what to gather for: the place next door that asks for the fewest more soldiers. The scouts' word decides how many."""
        fit = [t for t in self._fit(team, guard, claimed, 0.1) if t.sure]
        if not fit:
            return
        aim = self.memory.get("aim", 0)
        home = self.view.near(self.view.home) if self.view.home else ()
        t = min(fit, key=lambda t: (t.land != aim, steward.wanted(self.view, team, t, self.nerve) - 6 * (t.land in home)))
        more, here = steward.wanted(self.view, team, t, self.nerve), team[0].unit.province
        old = self.memory.get("massing")
        if more and (not old or old[3] != self.f.turn or more < old[2]):
            self.memory["massing"] = [t.land, here, more, self.f.turn]

    def _watch_forts(self, guard: dict, claimed: set[int]) -> None:
        """When a rival's army stands next to the capital or a fort, ours beats it, stays, or comes back."""
        v, f = self.view, self.f
        rival = lambda n: (v.holders.get(n) or 0) > 4 and n not in v.mine and v.treaties.get(v.holders[n], 0) >= 0      # noqa: E731
        teams = [t for t in ([c for c in team if c.number not in self.moved] for team in steward.armies(v, 4)) if t]
        for fort in sorted((n for n in v.mine if v.reports[n].fort), key=lambda n: (n != v.home, n)):
            close = [m for m in v.near(fort) if rival(m) and v.reports[m].scouted and v.reports[m].scouted.units >= 15]
            if not close:
                continue
            threat = max(v.averages.get(m, v.reports[m].scouted.units) for m in close) * steward.UNSEEN * steward.FOE_WORTH
            here = next((t for t in teams if t[0].unit.province == fort), None)
            have = (steward.strength(v, here) if here else 0) + 8 * f.facts(fort)["defence"]
            if here and (goal := next((t for t in steward.targets(v, here, guard, dials=self.temper.dials) if t.land in close and t.odds >= self.nerve
                                       and (self.temper.name != "steward" or t.holder in self.memory.get("foes", []))), None)):
                self._attack(here, goal.land, claimed)
                teams.remove(here)
                continue
            if here:
                here.sort(key=lambda c: steward.strength(v, [c]))
                stay = next((here[:k] for k in range(len(here) + 1) if steward.strength(v, here[:k]) + 8 * f.facts(fort)["defence"] >= threat), here)
                if len(stay) == len(here) and have > 2 * threat and self._fit(here, guard, claimed, self.nerve):
                    stay = []                                       # one strong army: it takes the place next door and is back in time
                for c in stay:                                      # no more than it takes: the others have land to win
                    self.array(c)
                    self.moved.add(c.number)
                teams.remove(here)
            if have < 0.8 * threat and teams:
                way = v.paths(fort)
                if back := min((t for t in teams if way.get(t[0].unit.province, (9,))[0] <= 3), key=lambda t: way[t[0].unit.province][0], default=None):
                    self._all(back, "move", to=way[back[0].unit.province][1])
                    teams.remove(back)

    def _errand_of_the_player(self, guard: dict, claimed: set[int]) -> None:
        """A place the player picked knowing the odds comes before our own judgement: "bold" is that place."""
        v, aim = self.view, self.memory.get("bold", 0)
        teams = [t for t in ([c for c in team if c.number not in self.moved] for team in steward.armies(v, 4)) if t]
        if not aim or aim in v.mine or not teams:
            return

        def odds(team):
            return next((t.odds for t in steward.targets(v, team, guard, dials=self.temper.dials) if t.land == aim), 0)
        near = max(teams, key=odds)
        if odds(near) >= 0.85:
            near.sort(key=lambda c: -steward.strength(v, [c]))
            party = next((near[:n] for n in range(1, len(near) + 1) if odds(near[:n]) >= 1.8), near)    # no more than it needs
            for c in party:
                self.array(c, aim)
            claimed.add(aim)
            self._all(party, "move", to=aim)
        elif aim not in v.near(teams[0][0].unit.province) and (step := steward.seek(v, teams[0][0].unit.province, lambda p: aim in v.near(p))):
            self._all(teams[0], "move", to=step)            # the strongest army goes there
            self.memory["road"] = self.f.turn

    def _to_the_others(self, team: list[Commander]) -> int:
        """The first step towards the strongest other army, or home if we are the strongest."""
        v, here = self.view, team[0].unit.province
        others = [a[0].unit.province for a in steward.armies(v, 4) if a[0].unit.province not in (here, *([v.home] if v.home else []))]
        mine = steward.strength(v, team)
        for goal in [n for n in others if sum(steward.strength(v, a) for a in steward.armies(v, 4) if a[0].unit.province == n) > mine] + [v.home]:
            if goal in v.mine and (way := v.paths(goal).get(here)) and way[0]:
                return way[1]
        return 0

    def _stuck(self, here: int) -> bool:
        """Whether an army has found nothing it dares to attack from here for a second month."""
        waited = self.memory.setdefault("waited", {})
        long = waited.get(str(here), 0) == self.f.turn - 1
        waited[str(here)] = self.f.turn
        return long

    def _at_border(self, here: int) -> bool:
        return any(n not in self.view.mine for n in self.view.near(here)) and not self._chance(0.4)

    def _fit(self, team: list[Commander], guard: dict, claimed: set[int], need: float, start: int = 0) -> list[steward.Target]:
        """What this army dares to attack from where it stands, or from *start*."""
        aim, foes = self.memory.get("aim", 0), self.memory.get("foes", [])
        return [t for t in steward.targets(self.view, team, guard, start, self.temper.dials) if t.land not in claimed
                and t.odds >= need * (1 if t.sure else self.temper.dials.unseen_care) * (0.85 if t.land == aim else 1)
                and (self.temper.name != "steward" or (t.holder or 0) <= 4 or t.holder in foes)]    # no war that nobody asked for

    def _attack(self, team: list[Commander], land: int, claimed: set[int]) -> None:
        claimed.add(land)
        for c in team:
            self.array(c, land)
        self._all(self._staffed(team), "move", to=land)

    def _staffed(self, team: list[Commander]) -> list[Commander]:
        """The team with up to two mages who know something useful in battle, if enough of them stay with their books."""
        f, v, here = self.f, self.view, team[0].unit.province
        if sum(len(f.army(c)) for c in team) < 20 or here not in v.mine:
            return team
        mages = [c for c in f.commanders if gamedata.kind(c.unit.kind).mage and c.name != v.gods.get(f.nation)]
        lab = v.reports[here].lab
        able = [c for c in mages if c.unit.province == here and c.number not in self.moved and not f.army(c) and c not in team]
        able = sorted((c for c in able if plans.battle_magic(v, c) >= 5), key=lambda c: -plans.battle_magic(v, c))[:2]
        if lab and len(mages) - len(able) < 4:
            return team
        self._do(*({"do": "battle place", "who": c.number, "order": "cast spells", "x": -12} for c in able), quiet=True)
        return team + able

    def _all(self, team: list[Commander], do: str, **more) -> None:
        for c in team:
            if self._do({"do": do, "who": c.number, **more}):
                self.moved.add(c.number)

    def array(self, c: Commander, land: int = 0) -> None:
        """Give every sort of soldier its own squad, place and orders, as `lineup` has them. Lines take a commander who can lead 80.

        *land* is where they are going. Riders charge the archers there, or whoever stands at the back: a lance is wasted on a line
        that our own infantry is already fighting.
        """
        f, leads = self.f, gamedata.kind(c.unit.kind).leads
        parts = lineup.squads(f.army(c))
        archers = any(matchup.shoots(k) for k in steward.garrison(self.view, land)) if land else False
        plan = dict(lineup.ORDERS)
        shape = {"raider": "skirmish", "turtle": "double line", "reveller": self.dice.choice(list(codes.FORMATIONS))}.get(self.temper.name, self.temper.dials.shape)
        plan["line"] = plan["line"]._replace(formation=shape)
        if len(parts["shoot"]) < 6:                                     # nobody to wait for
            plan["line"] = plan["line"]._replace(order=self.temper.stance)
        if archers:
            plan["ride"] = plan["ride"]._replace(target="archers")
        groups = {str(u.kind): squad for squad, units in enumerate(parts.values()) for u in units}
        self._do({"do": "arrange", "who": c.number, "groups": groups}, quiet=True)
        for squad, (part, units) in enumerate(parts.items()):
            if units:
                o = plan[part]
                self._do({"do": "battle plan", "who": c.number, "squad": squad, "order": o.order, "target": o.target,
                          "formation": o.formation if leads >= 80 and len(units) >= 12 else "box", "x": o.x, "y": o.y}, quiet=True)
        self._do({"do": "battle place", "who": c.number, "x": -10}, quiet=True)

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
        if self.temper.dials.fetch:
            self._fetch()
        lost = [c for c in f.commanders if c.number not in self.moved and not f.army(c) and gamedata.kind(c.unit.kind).leads
                and not gamedata.kind(c.unit.kind).mage and c.unit.province in v.mine and c.unit.province != v.home
                and c.order == codes.DEFEND and not brief.idle_troops(v, c.unit.province)]
        way = v.paths(v.home) if v.home in v.mine else {}
        for c in lost:                                      # leaders without soldiers go home to fetch some
            if c.unit.province in way:
                self._do({"do": "move", "who": c.number, "to": way[c.unit.province][1]}, quiet=True)
        busy = {c.unit.province for c in f.commanders if f.army(c)}
        for c in f.commanders:                              # mages left behind by an army look for the nearest laboratory
            here = c.unit.province
            if c.number in self.moved or not gamedata.kind(c.unit.kind).mage or f.army(c) or here not in v.mine or v.reports[here].lab \
                    or here in busy or c.order != codes.DEFEND:
                continue
            ways = v.paths(here)
            if labs := [(steps[0], n) for n, steps in ways.items() if v.reports[n].lab]:
                self._do({"do": "move", "who": c.number, "to": v.paths(min(labs)[1])[here][1]}, quiet=True)
        self._hand_out()

    def _fetch(self) -> None:
        trips, self.coming = leading.fetch(self.view, self.moved, self._mason())
        self.moved |= {a["who"] for a in trips if self._do(a, quiet=True)}

    # gold

    def _scouts(self) -> None:
        """Hire scouts away from the forts, whose one commander a month is better spent on a mage or a captain."""
        f, v = self.f, self.view
        self.local_scouts = False
        front = lambda n: -sum(m not in v.mine for m in v.near(n))                                      # noqa: E731
        for n in sorted((n for n in v.mine if not v.reports[n].fort and v.reports[n].fort_holder == f.nation), key=lambda n: (front(n), n)):
            pick = steward.scout(v, n, plain=True)
            if not pick or (v.reports[n].unrest or 0) >= 30:
                continue
            self.local_scouts = True
            if self._spies() < self.temper.scouts and f.turn > 1 and pick[1] <= f.gold - 40 and not f.provinces[n].commanders:
                self._do({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
            return

    def _spies(self) -> int:
        return sum(steward.scouting(gamedata.kind(c.unit.kind)) or gamedata.kind(c.unit.kind).assassin for c in self.f.commanders)

    def _locals(self) -> None:
        """Raise the people of conquered provinces, with a leader of their own where nobody can lead them."""
        f, v = self.f, self.view
        lands = [n for n in v.mine if not v.reports[n].fort and v.reports[n].fort_holder == f.nation and (v.reports[n].unrest or 0) < 30
                 and (v.reports[n].resources or 0) >= 40]
        spare, most = self.temper.dials.locals_spare, self.temper.dials.locals_lands
        for n in sorted(lands, key=lambda n: -v.reports[n].resources)[:most and most + int(f.gold > 900) + int(f.gold > 1800) + int(f.gold > 3000)]:
            if f.gold < spare + self.saving:
                break
            queue, idle = f.provinces[n], len(brief.idle_troops(v, n))
            lot = steward.levy(v, n, f.gold - self.saving - spare // 2, 0.3, None, self._prey(n), self.temper.dials.tailor)
            if sum(lot.values()) + idle + len(queue.troops) < 8:
                continue
            here = [c for c in f.commanders if c.unit.province == n and gamedata.kind(c.unit.kind).leads >= 40]
            if not here and not queue.commanders:
                if not (lead := steward.leader(v, n)) or not self._do({"do": "hire", "at": n, "commanders": {str(lead[0]): 1}}):
                    continue
            if lot and idle + len(queue.troops) < 40:
                self._do({"do": "hire", "at": n, "troops": {str(k): many for k, many in lot.items()}})

    def _purse(self) -> None:
        f, v, t = self.f, self.view, self.temper
        if t.dials.fetch:
            self._do(*leading.hires(v, self.coming))
        self._scouts()
        for n in sorted(v.mine, key=lambda n: (n != v.home, n)):
            if (v.reports[n].fort or v.reports[n].lab) and v.reports[n].fort_holder == f.nation:
                self._recruit(n)
        free = [c for c in v.companies if c.employer < 0 and c.troop and c.troops and c.number not in f.bids]
        if free and v.home in v.mine and f.turn >= self.memory.get("no mercs", 0) and self._chance(max(t.mercs, 0.95 if f.gold - self.saving > 400 or f.turn < 5 and f.gold > 400 else 0)):
            best = max(free, key=lambda c: c.troops * steward.worth(c.troop))
            price = int(best.troops * max(9, gamedata.gold(best.troop)) * self.dice.uniform(0.8, 1.3))
            if price < f.gold - 100 - self.saving:
                self._do({"do": "bid", "company": best.number, "gold": price, "at": v.home})
        self._locals()
        rivals = {n for n, h in v.holders.items() if (h or 0) > 4 and n not in v.mine and v.treaties.get(h, 0) >= 0}
        for n in sorted(v.mine, key=lambda n: (n != v.home, n)):        # local guards where a rival could walk in
            exposed = any(m in rivals for m in v.near(n))
            level = 15 if v.reports[n].fort and f.turn > 7 else 10 if exposed else 0
            level = min(level, (v.reports[n].population or 0) // 10)
            if level > f.facts(n)["defence"] and v.reports[n].fort_holder == f.nation and f.gold > 350 + self.saving // 3:
                self._do({"do": "raise defence", "at": n, "level": level}, quiet=True)
        if t.defence and f.gold > 250 + self.saving:
            for n in sorted(v.mine):
                if any(m not in v.mine for m in v.near(n)) and v.reports[n].fort_holder == f.nation and f.gold > 200:
                    level = min(t.defence, (v.reports[n].population or 0) // 10, 100)
                    if f.facts(n)["defence"] < level:
                        self._do({"do": "raise defence", "at": n, "level": level}, quiet=True)
        self._leftovers(rivals)

    def _leftovers(self, rivals: set[int]) -> None:
        """Gold that lies around does nothing. Beyond what we save for a fort, it becomes soldiers and walls."""
        f, v = self.f, self.view
        spare = lambda: f.gold - self.saving - 60                                                       # noqa: E731
        lands = [n for n in v.mine if v.reports[n].fort_holder == f.nation and (v.reports[n].unrest or 0) < 40]
        front = lambda n: sum(m not in v.mine for m in v.near(n))                                       # noqa: E731
        for n in sorted(lands, key=lambda n: (n != v.home, not v.reports[n].fort, -front(n), n)):
            if spare() < 100:
                return
            waiting = len(brief.idle_troops(v, n))
            heads = [c for c in f.commanders if c.unit.province == n and gamedata.kind(c.unit.kind).leads >= 40]
            if waiting > 60 or not v.reports[n].fort and len(f.provinces[n].troops) > 30:
                continue
            lot = steward.levy(v, n, spare(), self.elite, self._means(n, False), self._prey(n), self.temper.dials.tailor)
            if sum(lot.values()) < 5:
                continue
            if not heads and not f.provinces[n].commanders and not v.reports[n].fort:
                if not (lead := steward.leader(v, n)) or lead[1] > spare() - 60 or not self._do({"do": "hire", "at": n, "commanders": {str(lead[0]): 1}}):
                    continue
                lot = steward.levy(v, n, spare(), self.elite, self._means(n, False), self._prey(n), self.temper.dials.tailor)
            if lot:
                self._do({"do": "hire", "at": n, "troops": {str(k): many for k, many in lot.items()}})
        for step in (10, 15, 20, 25):                       # walls never march, so they come last
            for n in sorted(lands, key=lambda n: (-sum(m in rivals for m in v.near(n)), -front(n), n)):
                if spare() < 150 or not front(n):
                    break
                now, level = f.facts(n)["defence"], min(step, (v.reports[n].population or 0) // 10)
                if now < level and sum(range(now + 1, level + 1)) <= spare():
                    self._do({"do": "raise defence", "at": n, "level": level}, quiet=True)

    def _recruit(self, n: int) -> None:
        """One commander a month in every fort and laboratory, a mage unless something else is needed more. Then soldiers."""
        f, v, t = self.f, self.view, self.temper
        fort, queue, can = bool(v.reports[n].fort), f.provinces[n], brief.hiring(v, n)["commanders"]
        kinds = [gamedata.kind(c.unit.kind) for c in f.commanders]
        count = lambda test: sum(map(test, kinds))                                                      # noqa: E731
        year = min(1.0, 0.3 + f.turn / 12)
        cheapest = lambda test: min(((k, price) for k, price in can.items() if test(gamedata.kind(k))), key=lambda x: x[1], default=None)    # noqa: E731
        if not queue.commanders and f.gold > 40:
            room = sum(max(0, min(gamedata.kind(c.unit.kind).leads, steward.FULL_SQUAD) - len(f.army(c))) for c in f.commanders
                       if not gamedata.kind(c.unit.kind).mage and c.unit.province == n and c.order != codes.MOVE)      # those who march off lead nobody here
            waiting = max(0, len(brief.idle_troops(v, n)) - self.coming[n]) + len(queue.troops)
            if t.dials.crew and fort:                   # and those we are about to recruit, about as many as last month
                waiting += self.memory.get("queued", {}).get(str(n), [0, 0, 0])[2]
            wants = []
            heads = count(lambda k: k.leads >= 40 and not k.mage)
            if fort and self.builder and f.turn > 2:
                wants.append(cheapest(lambda k: not k.stealthy and not k.mage))
                self.builder = False
            elif fort and self.memory.get("led", {}).get(str(n), -9) < f.turn - (1 if waiting < 16 and not t.dials.crew else 0) and (
                    waiting >= t.dials.captain_for and room < waiting or f.turn < 6 and heads < t.dials.captains):
                wants.append(steward.leader(v, n))              # not two months in a row: mages want the place too
            # reports come from next door anyway, so one scout is worth a mage's place, and more only to those who love spying
            if fort and not self.local_scouts and self._spies() < (t.scouts if t.scouts > 2 else min(1, t.scouts)) and f.turn > 1 and self._chance(0.5):
                spies = [k for k in can if gamedata.kind(k).stealthy and (gamedata.kind(k).assassin or gamedata.kind(k).spy)]
                wants.append((spies[0], can[spies[0]]) if spies and t.scouts > 2 and self._chance(0.6) else steward.scout(v, n))
            if fort and count(lambda k: k.priest and not k.mage) < t.priests * year and self._chance(0.4):
                wants.append(cheapest(lambda k: k.priest and not k.mage))
            # for the second fort a mage can wait a month, but not for the ones after it: mages are what forts are for
            near = len(plans.forts(v)) < 2 and self.saving and f.gold < self.saving <= f.gold + 0.9 * plans.income(v)
            if not near and f.turn >= t.dials.mage_month and count(lambda k: k.mage) < 3 + t.mages * f.turn / 6 + 2 * len(plans.forts(v)):
                goal = self.memory.get("goal") or [""]
                needs = next((s.needs for s in gamedata.spells() if s.name == goal[0]), {})
                wants.append(plans.mage(v, n, f.gold, needs))
            if pick := next((w for w in wants if w and w[1] <= f.gold), None):
                self._do({"do": "hire", "at": n, "commanders": {str(pick[0]): 1}})
                if gamedata.kind(pick[0]).leads >= 40 and not gamedata.kind(pick[0]).mage:
                    self.memory.setdefault("led", {})[str(n)] = f.turn
        if not fort:
            return
        have = self._means(n)
        if late := steward.late(v, n, have):
            self._do({"do": "unhire", "at": n, "troops": {str(k): many for k, many in late.items()}}, quiet=True)
        purse = f.gold
        massing = self.memory.get("massing") or [0, 0, 0]
        if self.saving:                                 # a fort is worth more than this month's soldiers, a fight nearly won is not
            purse = min(purse, max(f.gold - self.saving, int((t.dials.fort_share + (0.2 if massing[0] and massing[2] <= 25 or len(plans.forts(v)) > 1 else 0)) * plans.income(v))))
        if troops := steward.levy(v, n, purse, self.elite, have, self._prey(n), self.temper.dials.tailor):
            self._do({"do": "hire", "at": n, "troops": {str(k): many for k, many in troops.items()}})
        self.memory.setdefault("queued", {})[str(n)] = [round(have.arms), round(have.points), len(f.provinces[n].troops)]

    def _prey(self, n: int) -> dict[int, float]:
        return steward.prey(self.view, n, (self.memory.get("massing") or [0])[0])

    def _means(self, n: int, learn: bool = True) -> steward.Means:
        """What this fort can spend, put right by what became of last month's queue: some nations do better than the rules say."""
        have, better = steward.means(self.view, n), self.memory.setdefault("better", {})
        last, now = self.memory.get("queued", {}).get(str(n)), better.get(str(n), 1.05)
        if learn and last and last[2]:
            late = len(self.f.provinces[n].troops)
            now = min(1.5, now * 1.08) if not late else max(0.8, now * 0.93) if late > 0.25 * last[2] else now
        better[str(n)] = round(now, 3)
        return steward.Means(have.arms * now, have.points * now, have.holy)

    # afterwards

    def learn(self, me: int, battles: list, refused: list[str] = ()) -> None:
        """Remember who stood where, and who beat whom. A person sees the same in the battle replay."""
        guard, fought = self.memory.setdefault("guard", {}), self.memory.setdefault("fought", [])
        for b in battles:
            if me not in b.sides:
                continue
            seen = self.memory.setdefault("seen", {})
            seen.pop(str(b.province), None)                 # what stood there before no longer counts
            if left := garrisons.met(b):
                seen[str(b.province)] = left                # whom we met, less the dead
            foe, theirs = (b.defender, "defender") if b.attacker == me else (b.attacker, "attacker")
            if b.winner == me:
                guard.pop(str(b.province), None)
            else:
                if self.temper.name == "steward" and foe > 4 and b.attacker != me and foe not in self.memory.setdefault("foes", []):
                    self.memory["foes"].append(foe)             # they came to us
                left = [r.health[theirs] for r in b.rounds if theirs in r.health]
                guard[str(b.province)] = max(150, left[-1] if left else 0) * 1.15
                if b.attacker == me and (sent := self.memory.get("sent", {}).get(str(b.province))):
                    guard[str(b.province)] = max(guard[str(b.province)], 1.5 * sent / steward.PER_HEALTH)     # never again with so few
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
