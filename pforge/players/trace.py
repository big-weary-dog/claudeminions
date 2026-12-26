"""What every soldier did this month, and why. For finding out where an army's time goes; it changes no order.

    bot = Watched(STEWARD, seed, {})        # a Bot that also writes down what it does
    bot.turn(view)
    bot.month(view)                         # {"parties": [...], "loose": [...], "heads": [...], "more": {...}}
    report(games, groups)                   # soldier-months by cause, and the lands they may have cost

A *party* is a commander with soldiers. *Loose* soldiers have no leader. *Heads* are leaders without soldiers.
`trial.play(..., traced=True)` keeps all this for whole games, and `scripts/growth.py idle` reports on it.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import replace

from . import brief, campaign, codes, gamedata, steward
from .bots import STEWARD, Bot

LIKELY = 0.7                    # a fight this likely to be won is one that somebody should have fought
SIZES = (8, 12, 16, 22, 30, 40, 55, 75, 100, 140)

# what a party does, and whether that is a month without use
DOING = {
    "attack": "attacks",
    "siege": "stands before a fort",
    "guard": "guards a fort against a rival next door",
    "meet": "marches to meet others",
    "wait": "waits for others to come",
    "fetch": "marches home for next month's recruits",
    "levy": "waits at home for next month's recruits",
    "walk": "marches to where there is something to attack",
    "shuffle": "marches to the front or to a stronger army, with nothing in mind",
    "patrol": "patrols",
    "prophet": "its leader is busy becoming the prophet",
    "throne": "goes to claim a throne",
    "weak": "stands still: too weak for all that is near",
    "dear": "stands still: would win, but the dead are priced above the land",
    "taken": "stands still: others take the land it could",
    "rival": "stands still: only a rival's land is near, and we are at peace",
    "none": "stands still: no free land within reach",
    "other": "something else",
}
# why soldiers have no leader
LOOSE = {
    "coming": "no leader here, one was hired this month",
    "slot": "no leader here, a mage or somebody else was hired instead",
    "gold": "no leader here, and no gold left for one",
    "unwanted": "no leader here, and nobody hired one though we could",
    "nobody": "no leader here, and none for hire",
    "full": "the leaders here have as many as they can lead",
    "busy": "the only leader here builds a fort",
    "gift": "undead or magical: only a mage or priest could lead them, and nobody asks one",
}
USEFUL = ("attack", "siege", "guard")


class Eyes:
    """A view in which some armies are different from what they are: for asking what else could have been done."""

    def __init__(self, view, armies: dict[int, list]):
        self._view, self._armies, self.orders = view, armies, self

    def __getattr__(self, name):
        return getattr(self._view, name)

    def army(self, who) -> list:
        return self._armies[who.number] if who.number in self._armies else self._view.orders.army(who)


class Watched(Bot):
    """A bot that notes what it does with every soldier. It gives the same orders as one that is not watched."""

    def __init__(self, *args, **more):
        super().__init__(*args, **more)
        self.waits, self.were_led = {}, set()           # soldiers without a leader, since which month, and all who ever had one

    def turn(self, view, taken=frozenset(), apart=frozenset()) -> list[str]:
        self.why, self.tried, self.parties, self.chosen = {}, [], [], []
        return super().turn(view, taken, apart)

    def _note(self, before: set[int], why: str, goal: int = 0, months: int = 0, meet: int = 0) -> None:
        for n in self.moved - before:
            self.why[n] = (why, goal, months, meet)

    def _faith(self) -> None:
        super()._faith()
        for c in self.f.commanders:
            if c.number in self.moved:
                self.why[c.number] = ("prophet" if c.order == codes.PROPHET else "throne", 0, 0, 0)

    def _watch_forts(self, guard, claimed) -> None:
        before = set(self.moved)
        super()._watch_forts(guard, claimed)
        self._note(before, "guard")

    def _besiege(self, team) -> bool:
        before = set(self.moved)
        out = super()._besiege(team)
        self._note(before, "siege")
        return out

    def _carry_out(self, p, parties, claimed) -> None:
        self.chosen.append(p)
        before, late = set(self.moved), any(x.late for x in parties)
        super()._carry_out(p, parties, claimed)
        for x in parties:
            for c in x.team:
                if c.number in self.moved - before:
                    stays = c.unit.province == p.meet or late and c.unit.province == self.view.home
                    what = "attack" if not p.months else ("levy" if late else "wait") if stays else "fetch" if late else "meet"
                    self.why[c.number] = (what, p.land, p.months, p.meet)

    def _onward(self, team, guard, claimed) -> None:
        here, before = team[0].unit.province, set(self.moved)
        aim = steward.seek(self.view, here, lambda p: any(self._fit(team, guard, claimed, self.nerve, p)))
        super()._onward(team, guard, claimed)
        for c in team:
            if c.number in self.moved - before:
                self.why[c.number] = ("patrol" if c.order == codes.PATROL else "walk" if c.target == aim else "shuffle", 0, 0, 0)

    # afterwards

    def month(self, view, what_if: bool = True) -> dict:
        f = view.orders
        mine = {c.number: i for i, p in enumerate(self.parties) for c in p.team}
        used = {n: p for p in self.chosen for n in p.party}
        ways, near = {}, defaultdict(list)
        for x in self.tried:
            for i in x[0].party:
                near[i].append(x)
        parties = []
        for c in f.commanders:
            army = f.army(c)
            if not army:
                continue
            i, here = mine.get(c.number), c.unit.province
            options = near.get(i, [])
            why, goal, months, meet = self.why.get(c.number) or (self._still(options, i, used), 0, 0, 0)
            moves = c.order == codes.MOVE
            now = [x for x in options if not x[0].months]
            health = sum(max(1, gamedata.kind(u.kind).health) for u in army)
            row = {"who": c.number, "name": c.name, "at": here, "men": len(army), "leads": brief.leads(view, c), "health": round(sum(u.health for u in army) / health, 2),
                   "worth": round(sum(steward.worth(u.kind) for u in army)), "why": why, "to": c.target if moves else 0, "goal": goal, "months": months, "meet": meet,
                   "free": sum(n not in view.mine and (view.holders.get(n) or 0) <= 4 for n in view.near(here)),
                   "now": self._best(now), "best": self._best(options), "passed": self._passed(options, i, used)}
            if why == "attack" and what_if:
                row["half"] = self._half(view, c, goal, i, used.get(i))
            parties.append(row)
        led = {u.number for c in f.commanders for u in f.army(c)}
        waits, loose = {}, []
        idle = [c for c in f.commanders if not f.army(c) and brief.leads(view, c) >= 10 and not gamedata.kind(c.unit.kind).mage
                and c.name != view.gods.get(f.nation) and c.unit.province in view.mine]
        for n in sorted({u.province for u in f.units.values() if u.squad == -1 and u.owner == f.nation}):
            for special in (False, True):
                units = brief.idle_troops(view, n, special)
                if not units:
                    continue
                for u in units:
                    waits[u.number] = self.waits.get(u.number, f.turn)
                why = "gift" if special else self._alone(view, n)
                lost = sum(u.number in self.were_led for u in units)
                ways[n] = ways.get(n) or view.paths(n)
                nearest = min((ways[n].get(c.unit.province, (99,))[0] for c in idle), default=99)
                loose.append({"at": n, "men": len(units), "why": why, "home": n == view.home, "ours": n in view.mine, "lost": lost, "nearest": nearest,
                              "mage": any(c.unit.province == n and brief.leads(view, c) >= 10 and gamedata.kind(c.unit.kind).mage for c in f.commanders),
                              "fresh": sum(waits[u.number] == f.turn for u in units), "since": min(waits[u.number] for u in units),
                              "worth": round(sum(steward.worth(u.kind) for u in units))})
        self.waits, self.were_led = waits, self.were_led | led
        heads = [{"who": c.number, "at": c.unit.province, "leads": brief.leads(view, c), "to": c.target if c.order == codes.MOVE else 0,
                  "why": self.why.get(c.number, ("mason" if c.number == self.memory.get("mason") else "",))[0], "order": c.order} for c in idle]
        out = {"nation": f.nation, "month": f.turn, "home": view.home, "lands": len(view.mine), "gold": f.gold,
               "beside": sorted({n for m in view.mine for n in view.near(m) if n not in view.mine and (view.holders.get(n) or 0) <= 4}),
               "parties": parties, "loose": loose, "heads": heads,
               "hired": [[a["at"], a.get("commanders", {}), sum(a.get("troops", {}).values())] for a in self.given if a["do"] == "hire"]}
        if what_if:
            out["more"] = self._more(view)
            out["need"] = self._need(view, out["beside"])
        return out

    @staticmethod
    def _best(options: list) -> list:
        """The likeliest win among them, on land that we may take: [land, odds, chance, months, parties, worth]."""
        fit = [x for x in options if x[1]]
        if not fit:
            return []
        p, _, win, _ = max(fit, key=lambda x: (round(x[2], 2), -len(x[0].party), x[0].worth))
        return [p.land, round(p.odds, 2), round(win, 2), p.months, len(p.party), round(p.worth)]

    def _verdict(self, x: tuple, i: int | None, used: dict) -> str:
        """Why the bot did not do this."""
        p, land, win, _ = x
        if not land:
            return "not ours to take"
        if win < 0.5:
            return "too weak"
        if p.worth <= 0:
            return "losses cost more than the land"
        if any(p.land == q.land for q in self.chosen):
            return "others take it"
        if any(j in used for j in p.party if j != i):
            return "the others were needed elsewhere"
        return "something else was worth more"

    def _passed(self, options: list, i: int | None, used: dict) -> list:
        """The three likeliest wins that this party passed over, each on another land, and why."""
        out, took = {}, used.get(i)
        for x in sorted(options, key=lambda x: (-round(x[2], 2), x[0].months, len(x[0].party))):
            p = x[0]
            if p.land not in out and not (took and took.land == p.land):
                out[p.land] = [p.land, p.meet, p.months, len(p.party), round(p.odds, 2), round(x[2], 2), round(p.worth), self._verdict(x, i, used)]
        return list(out.values())[:3]

    def _still(self, options: list, i: int | None, used: dict) -> str:
        """Why a party stands still that nobody gave anything to do."""
        ours = [x for x in options if x[1]]
        if not ours:
            return "rival" if options else "none" if i is not None else "other"
        good = [x for x in ours if x[2] >= 0.5]
        if not good:
            return "weak"
        return "dear" if all(x[0].worth <= 0 for x in good) else "taken"

    def _alone(self, view, n: int) -> str:
        """Why nobody leads the soldiers who stand here."""
        f, god = view.orders, view.gods.get(view.orders.nation)
        able = [c for c in f.commanders if c.unit.province == n and brief.leads(view, c) and not gamedata.kind(c.unit.kind).mage and c.name != god]
        if able:
            return "busy" if all(c.number == self.memory.get("mason", 0) for c in able) else "full"
        if n not in view.mine:
            return "nobody"
        hired = [k for k, _ in f.provinces[n].commanders]
        if hired:
            return "coming" if any(gamedata.kind(k).leads >= 10 and not gamedata.kind(k).mage for k in hired) else "slot"
        for_hire = steward.leader(view, n)
        return "nobody" if not for_hire else "gold" if for_hire[1] > f.gold else "unwanted"

    def _chances(self, view, parties: list, blood: float = 1.0, apart: bool = False) -> list[tuple[int, float]]:
        """What could be attacked this very month by these parties, as [(land, chance to win)]: nobody waits for anybody."""
        dials = replace(self.temper.dials, gather=0, blood=self.temper.dials.blood * blood)
        rival, guard = lambda t: (t.holder or 0) > 4, self.memory.get("guard", {})                                    # noqa: E731
        lands, tried = self._worth(set()), []
        campaign.plays(view, parties, lambda t: 0 if rival(t) else lands(t), guard, dials, self.nerve / STEWARD.nerve, tried)
        wins = {(x[0].land, x[0].party): x[2] for x in tried}
        plays = [x[0] for x in tried if x[1] and x[0].worth > 0 and not x[0].months]
        return sorted((p.land, round(wins[p.land, p.party], 2)) for p in campaign.best(sorted(plays, key=lambda p: (-p.worth, p.land, sorted(p.party)))))

    def _more(self, view) -> dict:
        """What could have been attacked this month if one thing had been different. "as is" only forbids to wait for others."""
        f = view.orders
        teams = [campaign.Party((c,), c.unit.province) for c in f.commanders if f.army(c) and c.unit.province > 0]
        armies, extra, halves = {}, [], []
        plain = min((c for c in f.commanders if brief.leads(view, c) >= 40 and not gamedata.kind(c.unit.kind).mage), key=lambda c: steward.worth(c.unit.kind), default=None)
        for n in sorted(view.mine):
            units = brief.idle_troops(view, n)
            for part in range(0, len(units), steward.FULL_SQUAD) if units and plain else ():
                number = -1000 * n - part - 1
                armies[number] = units[part:part + steward.FULL_SQUAD]
                extra.append(campaign.Party((replace(plain, number=number, unit=replace(plain.unit, province=n)),), n))
        split = {}
        for p in teams:
            units, c = sorted(f.army(p.team[0]), key=lambda u: u.kind), p.team[0]
            if len(units) >= 24 and plain:
                other = replace(plain, number=-c.number - 1_000_000, unit=replace(plain.unit, province=p.land))
                split[c.number], split[other.number] = units[::2], units[1::2]
                halves += [p, campaign.Party((other,), p.land)]
            else:
                halves.append(p)
        both = Eyes(view, armies)
        wins = {(x[0].land, x[0].meet, x[0].party): x[2] for x in self.tried}
        return {"done": sorted((p.land, round(wins[p.land, p.meet, p.party], 2)) for p in self.chosen if not p.months), "as is": self._chances(view, teams), "led": self._chances(both, teams + extra),
                "split": self._chances(Eyes(view, split), halves), "bold": self._chances(view, teams, 0.5),
                "led, split": self._chances(Eyes(view, armies | split), halves + extra)}

    def _need(self, view, lands: list[int]) -> dict[int, int]:
        """The fewest soldiers of our usual mix who would win each land beside ours, if they stood next to it, or 0 if no number of ours would."""
        f, out = view.orders, dict.fromkeys(lands, 0)
        pool = sorted((u for c in f.commanders for u in f.army(c)), key=lambda u: u.kind) + [u for n in view.mine for u in brief.idle_troops(view, n)]
        plain = min((c for c in f.commanders if brief.leads(view, c) >= 40 and not gamedata.kind(c.unit.kind).mage), key=lambda c: steward.worth(c.unit.kind), default=None)
        for men in SIZES if plain else ():
            if men > len(pool):
                break
            some = [pool[i * len(pool) // men] for i in range(men)]
            who = replace(plain, number=-1)
            for start in sorted({m for n in lands if not out[n] for m in view.near(n) if m in view.mine}):
                for t in steward.targets(Eyes(view, {-1: some}), [who], self.memory.get("guard", {}), start, self.temper.dials):
                    if not out.get(t.land, 1) and campaign.chance(t.odds / (1 if t.sure else self.temper.dials.unseen_care), men=men) >= LIKELY:
                        out[t.land] = men
        return out

    def _half(self, view, c, land: int, i: int | None, play) -> float:
        """The chance to win with every second soldier only, for a party that went alone; or 0."""
        if not play or len(play.party) > 1:
            return 0.0
        army = sorted(view.orders.army(c), key=lambda u: u.kind)[::2]
        dials = self.temper.dials
        t = next((t for t in steward.targets(Eyes(view, {c.number: army}), [c], self.memory.get("guard", {}), dials=dials) if t.land == land), None)
        return round(campaign.chance(t.odds * STEWARD.nerve / self.nerve / (1 if t.sure else dials.unseen_care), (t.holder or 0) > 4, len(army)), 2) if t else 0.0


def settle(months: list[dict], battles: list, views: dict) -> None:
    """Add how each attack ended, once the month was hosted."""
    fights = {(b.attacker, b.province): b for b in battles}
    for m in months:
        for p in m["parties"]:
            if p["why"] == "attack":
                b = fights.get((m["nation"], p["to"]))
                p["end"] = ("won" if b.winner == b.attacker else "lost") if b else "walked in" if p["to"] in views[m["nation"]].mine else "never arrived"


# the report

def ideal(month: dict, leaders: bool = False) -> int:
    """How many lands beside ours all our soldiers could win at once if each stood in the right place. With *leaders*, no more than there are leaders."""
    pool = sum(p["men"] for p in month["parties"]) + sum(x["men"] for x in month["loose"] if x["why"] != "gift")
    most, out = len(month["parties"]) + len(month["heads"]) if leaders else 99, 0
    for men in sorted(n for n in month["need"].values() if n):
        if men > pool or out >= most:
            break
        pool, out = pool - men, out + 1
    return out


def causes(months: list[dict]) -> dict[str, list[int]]:
    """Soldier-months by cause and quarter of the year: {"meet": [q1, q2, q3, q4], "loose slot": [...]}."""
    out: dict[str, list[int]] = defaultdict(lambda: [0] * 4)
    for m in months:
        q = min(3, (m["month"] - 1) // 3)
        for p in m["parties"]:
            out[p["why"]][q] += p["men"]
        for x in m["loose"]:
            out["loose " + x["why"]][q] += x["men"]
    return dict(out)


def about(cause: str) -> str:
    return LOOSE[cause[6:]] if cause.startswith("loose ") else DOING[cause]


def plans_kept(months: list[dict]) -> Counter:
    """What became of each march to a meeting: the soldiers attacked the land it was for, another one, or nothing, within the three months after."""
    by = defaultdict(dict)
    for m in months:
        for p in m["parties"]:
            by[m["game"], m["nation"], p["who"]][m["month"]] = p
    out: Counter = Counter()
    for diary in by.values():
        for month, p in diary.items():
            if p["why"] in ("meet", "wait", "levy", "fetch") and diary.get(month - 1, {}).get("why") not in ("meet", "wait", "levy", "fetch"):
                later = [diary[k] for k in range(month + 1, month + 5) if k in diary]
                hit = next(((i + 1, x) for i, x in enumerate(later) if x["why"] == "attack"), None)
                out["ran out of year" if not hit and month > 8 else "never attacked" if not hit else
                    "attacked the land it was for" if hit[1]["to"] == p["goal"] else "attacked another land"] += 1
                if hit:
                    out["months on the way"] += hit[0]
    return out


def cost(months: list[dict]) -> dict[str, tuple[float, float]]:
    """Lands that each cause may have cost all of them together, as (at least, at most).

    At most: these soldiers would have attacked in the same month, as many to an attack and won as often as those who did. It leaves out that
    somebody has to march at times. At least: a likely win lay next door that very month, and nobody took it. Each land counts once for a nation,
    even if it was passed over for months, and not at all if it was won later on. For soldiers without a leader there is no such floor."""
    hits = {(m["game"], m["nation"], m["month"], p["to"]): p.get("end") in ("won", "walked in") for m in months for p in m["parties"] if p["why"] == "attack"}
    fought = sum(p["men"] for m in months for p in m["parties"] if p["why"] == "attack")
    won = {(g, n, land) for (g, n, _, land), good in hits.items() if good}
    each = sum(hits.values()) / max(1, fought)
    floor: dict[str, dict] = defaultdict(dict)
    for m in months:
        for p in m["parties"]:
            if p["why"] not in USEFUL and p["now"] and p["now"][2] >= LIKELY and p["now"][5] > 0:
                key = m["game"], m["nation"], p["now"][0]
                if key not in won:
                    floor[p["why"]][key] = max(p["now"][2], floor[p["why"]].get(key, 0))
    return {c: (sum(floor[c].values()), sum(row) * each) for c, row in causes(months).items() if c not in USEFUL}


def gather(games: list[dict]) -> list[dict]:
    """All traced months of some games, each with the game it is from."""
    return [m | {"game": f"{g['map']} {g['seed']}"} for g in games for m in g.get("trace", [])]


def report(games: list[dict], groups: dict[str, set[int]]) -> str:
    """Where the soldiers' time went, for people."""
    months = gather(games)
    seats = len({(m["game"], m["nation"]) for m in months})
    if not seats:
        return "Nothing was traced. Play with --trace."
    out = [f"{len(games)} games, {seats} nations, {len(months)} months. Soldiers in an average month, by what they do:\n",
           f"{'':74}" + "".join(f"{h:>8}" for h in ("m 1-3", "4-6", "7-9", "10-12", "share", *groups))]
    table = causes(months)
    count = [sum(min(3, (m["month"] - 1) // 3) == q for m in months) or 1 for q in range(4)]
    part = {g: causes([m for m in months if m["nation"] in who]) for g, who in groups.items()}
    line = lambda name, row, shares: f"{name:74}" + "".join(f"{x / c:8.1f}" for x, c in zip(row, count)) + "".join(f"{100 * s:7.0f}%" for s in shares)      # noqa: E731
    for loose in (False, True):
        some = sorted((c for c in table if c.startswith("loose ") == loose), key=lambda c: -sum(table[c]))
        rows = [("WITH A LEADER" if not loose else "WITHOUT A LEADER", some)] + [("  " + about(c), [c]) for c in some]
        for name, keys in rows:
            shares = [sum(sum(t.get(k, [0])) for k in keys) / max(1, sum(map(sum, t.values()))) for t in (table, *part.values())]
            out.append(line(name, [sum(table[k][q] for k in keys) for q in range(4)], shares))
    parties = [(m, p) for m in months for p in m["parties"]]
    hits = [p for _, p in parties if p["why"] == "attack"]
    lands = len({(m["game"], m["nation"], m["month"], p["to"]) for m, p in parties if p["why"] == "attack"})
    ends = Counter(p.get("end", "") for p in hits)
    out.append(f"\nAttacks: {lands / seats:.1f} for each nation, with {sum(p['men'] for p in hits) / max(1, lands):.0f} soldiers on average. "
               f"Parties that " + ", ".join(f"{k}: {n}" for k, n in ends.most_common() if k) + ".")
    alone = [p for p in hits if p.get("half")]
    out.append(f"Half of the party would still have won with {100 * LIKELY:.0f}% or more in {sum(p['half'] >= LIKELY for p in alone)} of {len(alone)} attacks by a single party.")
    off = [p for _, p in parties if p["why"] not in USEFUL and p["men"] >= 8]
    had = [p for p in off if p["now"] and p["now"][2] >= LIKELY]
    out.append(f"Parties of 8 or more that did not attack: {len(off)}. In {len(had)} cases there was a fight next door that they would have won with {100 * LIKELY:.0f}% or more "
               f"({sum(p['men'] for p in had)} of {sum(p['men'] for p in off)} soldier-months).")
    none = [p for p in off if not p["free"]]
    out.append(f"No free land lay next to {len(none)} of them ({sum(p['men'] for p in none)} soldier-months), and {sum(p['men'] < 8 for _, p in parties)} parties were smaller than 8.")
    kept = plans_kept(months)
    on = kept.pop("months on the way", 0)
    out.append("Marches to meet, or to fetch recruits: " + ", ".join(f"{k} {n}" for k, n in kept.most_common())
               + (f"; {on / max(1, sum(n for k, n in kept.items() if k.startswith('attacked'))):.1f} months until they fought." if on else "."))
    loose = [(m, x) for m in months for x in m["loose"] if x["why"] != "gift"]
    many = sum(x["men"] for _, x in loose) or 1
    share = lambda test: f"{100 * sum(x['men'] for m, x in loose if test(m, x)) / many:.0f}%"                        # noqa: E731
    out.append(f"Soldiers without a leader: {share(lambda m, x: x['home'])} in the capital; {share(lambda m, x: x['mage'])} beside a mage who could lead them; "
               f"{share(lambda m, x: x['nearest'] <= 1)} no more than one march from a leader without soldiers; {share(lambda m, x: x['since'] < m['month'])} have waited since an earlier month; "
               f"{sum(x['lost'] for _, x in loose) * 100 // many}% had a leader before.")
    out.append(f"Leaders without soldiers: {sum(len(m['heads']) for m in months) / len(months):.1f} in an average month, "
               f"{sum(h['why'] == 'mason' or h['order'] == codes.FORT for m in months for h in m['heads']) / len(months):.1f} of them building or going to build.")
    out.append("\nLands this may have cost each nation in the year. At least: a likely win next door that nobody ever took. At most: had these soldiers fought like the others.")
    for c, (least, most) in sorted(cost(months).items(), key=lambda x: -x[1][1]):
        if most / seats >= 0.05:
            out.append(f"  {('without a leader: ' if c.startswith('loose ') else '') + about(c):88}{'?' if c.startswith('loose ') else f'{least / seats:.1f}':>6}{most / seats:7.1f}")
    if months[0].get("more"):
        out += ["\nWhat could have been attacked in the very same months, if one thing had been different (it does not add up over the year: the same land may be counted many times):",
                f"{'':54}{'attacks':>9}{'hoped wins':>12}{'lands never taken':>19}   for each nation"]
        final = {(m["game"], m["nation"]): set() for m in months}
        for m in months:
            final[m["game"], m["nation"]] |= {p["to"] for p in m["parties"] if p.get("end") in ("won", "walked in")}
        for key, name in (("done", "what the bot did"), ("as is", "nobody waits for anybody"), ("led", "... and all soldiers had a leader"),
                          ("split", "... or big parties split in two"), ("led, split", "... or both"), ("bold", "... or soldiers were held half as dear")):
            all_ = [(m["game"], m["nation"], land, win) for m in months for land, win in m["more"][key]]
            new = {(g, n, land) for g, n, land, win in all_ if land not in final[g, n] and win >= 0.5}
            out.append(f"  {name:52}{len(all_) / seats:9.1f}{sum(x[3] for x in all_) / seats:12.1f}{len(new) / seats:19.1f}")
        for leaders, name in ((True, "every soldier stood in the best place, one leader each"), (False, "... and leaders without number")):
            out.append(f"  {name:52}{sum(ideal(m, leaders) for m in months) / seats:9.1f}")
        needs = sorted(n for m in months for n in m["need"].values() if n)
        out.append(f"  Free lands beside us: {sum(len(m['beside']) for m in months) / len(months):.1f} in an average month, of which some army of ours could win "
                   f"{len(needs) / len(months):.1f}. Half of those need {needs[len(needs) // 2] if needs else 0} soldiers or fewer.")
    return "\n".join(out)


def diary(games: list[dict], nation: int, who: int = 0) -> str:
    """Month by month what one nation's parties did, or one of them."""
    out = []
    for m in gather(games):
        if m["nation"] != nation:
            continue
        out.append(f"{m['game']}, month {m['month']}: {m['lands']} lands, {len(m['beside'])} free ones beside them, {m['gold']} gold left")
        for p in m["parties"]:
            if who and p["who"] != who:
                continue
            to = f" -> {p['to']}" if p["to"] else ""
            plan = f", for {p['goal']} in {p['months']} months by way of {p['meet']}" if p["months"] else ""
            here = f" Next door: {p['now'][0]} at {100 * p['now'][2]:.0f}%." if p["now"] and p["why"] != "attack" else ""
            out.append(f"  {p['name']} ({p['who']}) in {p['at']}{to} with {p['men']} of {p['leads']}: {about(p['why'])}{plan}. {p.get('end', '').capitalize()}{here}")
            out += [f"      passed over {land} from {meet} in {months} months with {n} parties, {100 * win:.0f}%, worth {worth}: {why}"
                    for land, meet, months, n, _, win, worth, why in p["passed"] if who]
        if not who:
            out += [f"  {x['men']} soldiers in {x['at']}: {about('loose ' + x['why'])}, since month {x['since']}, an idle leader is {x['nearest']} marches away" for x in m["loose"]]
            out += [f"  leader {h['who']} without soldiers in {h['at']}" + (f" -> {h['to']}" if h["to"] else "") + (f", {h['why']}" if h["why"] else "") for h in m["heads"]]
    return "\n".join(out)
