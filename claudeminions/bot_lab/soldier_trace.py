"""What every soldier did this month, and why. For finding out where an army's time goes; it changes no order.

    watch = Watch()                         # one for each bot, for the whole game
    bot.turn(view)
    watch.month(bot.month)                  # {"parties": [...], "loose": [...], "heads": [...], "more": {...}}
    report(games, groups)                   # soldier-months by cause, and the lands they may have cost

A *party* is a commander with soldiers. *Loose* soldiers have no leader. *Heads* are leaders without soldiers.
The reasons come from what a `Month` notes about itself: who got orders at which stage, and what the war plan weighed and chose.
`measured_game.play(..., traced=True)` keeps all this for whole games, and `scripts/measure_expansion.py idle` reports on it.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import replace

from ..bot.decisions import army_moves, choose_attacks, win_chances
from ..bot.decisions.march_range import MARCHING
from ..bot.decisions.month import Month
from ..bot.questions import commander_skills, situation, travel, unit_strength
from ..dominions import game_tables, order_codes
from .month_facts import sight

LIKELY = choose_attacks.SURE               # a fight this likely to be won is one that somebody should have fought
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
    "asked": "does what the player asked",
    "site": "its leader builds a fort",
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


class But:
    """The real thing, except for these attributes."""

    def __init__(self, real, **other):
        self.__dict__.update(other, _real=real)

    def __getattr__(self, name):
        return getattr(self._real, name)


def eyes(view, armies: dict[int, list]) -> But:
    """A view in which these commanders have other armies: for asking what else could have been done."""
    real = view.orders
    return But(view, orders=But(real, army=lambda who: armies[who.number] if who.number in armies else real.army(who)))


def supposed(m: Month, view=None, **dials) -> Month:
    """The same month before anybody has orders, seen differently or with some numbers set differently. Nothing done to it changes *m*."""
    return Month(view or m.view, replace(m.temper, dials=replace(m.dials, **dials)), deepcopy(m.memory), m.seed, m.nerve, m.elite)


def reasons(m: Month) -> dict[int, tuple]:
    """Why each commander does what they do: {number: (a word of `DOING`, land, months, meeting place)}."""
    out = {n: (stage if stage in DOING else "other", 0, 0, 0) for n, stage in m.why.items()}
    people = {c.number: c for c in m.f.commanders}
    for p in m.chosen:
        parties = [m.parties[i] for i in p.party]
        late = any(x.late for x in parties)
        for c in (c for x in parties for c in x.team if m.why.get(c.number) == "plan"):
            stays = c.unit.province == p.meet or late and c.unit.province == m.view.home
            what = "attack" if not p.months else ("levy" if late else "wait") if stays else "fetch" if late else "meet"
            out[c.number] = (what, p.land, p.months, p.meet)
    onward = defaultdict(list)
    for n, stage in m.why.items():
        if stage == "faith" and n in people:
            out[n] = ("prophet" if people[n].order == order_codes.PROPHET else "throne", 0, 0, 0)
        elif stage == "onward":
            onward[people[n].unit.province].append(people[n])
    for here, team in onward.items():
        aim = MARCHING(m).seek(team, lambda p: any(army_moves.fit(m, team, m.nerve, p)))
        for c in team:
            out[c.number] = ("patrol" if c.order == order_codes.PATROL else "walk" if c.target == aim else "shuffle", 0, 0, 0)
    return out


class Watch:
    """Notes what a bot does with every soldier, month after month."""

    def __init__(self):
        self.waits, self.were_led = {}, set()           # soldiers without a leader, since which month, and all who ever had one

    def month(self, m: Month, what_if: bool = True) -> dict:
        view, f, whys = m.view, m.f, reasons(m)
        mine = {c.number: i for i, p in enumerate(m.parties) for c in p.team}
        used = {n: p for p in m.chosen for n in p.party}
        near = defaultdict(list)
        for p in m.tried:
            for i in p.party:
                near[i].append(p)
        parties = []
        for c in f.commanders:
            army = f.army(c)
            if not army:
                continue
            i, here = mine.get(c.number), c.unit.province
            options = near.get(i, [])
            why, goal, months, meet = whys.get(c.number) or (_still(options, i), 0, 0, 0)
            health = sum(max(1, game_tables.kind(u.kind).health) for u in army)
            row = {"who": c.number, "name": c.name, "at": here, "men": len(army), "leads": situation.leads(view, c), "health": round(sum(u.health for u in army) / health, 2),
                   "worth": round(sum(unit_strength.worth(u.kind) for u in army)), "why": why, "to": c.target if c.order == order_codes.MOVE else 0, "goal": goal, "months": months, "meet": meet,
                   "free": sum(n not in view.mine and (view.holders.get(n) or 0) <= 4 for n in view.near(here)),
                   "reach": _reach(view, here, i, options), "slow": _slowest(c, army), "wounds": f.afflictions(c.unit),
                   "now": _likeliest([p for p in options if not p.months]), "best": _likeliest(options), "passed": _passed(m, options, i, used)}
            if why == "attack" and what_if:
                row["half"] = _half(m, c, goal, used.get(i))
            parties.append(row)
        led = {u.number for c in f.commanders for u in f.army(c)}
        waits, loose, go = {}, [], MARCHING(m)
        idle = [c for c in f.commanders if not f.army(c) and situation.leads(view, c) >= 10 and not game_tables.kind(c.unit.kind).mage
                and c.name != view.gods.get(f.nation) and c.unit.province in view.mine]
        for n in sorted({u.province for u in f.units.values() if u.squad == -1 and u.owner == f.nation}):
            for special in (False, True):
                units = situation.idle_troops(view, n, special)
                if not units:
                    continue
                for u in units:
                    waits[u.number] = self.waits.get(u.number, f.turn)
                loose.append({"at": n, "men": len(units), "why": "gift" if special else _alone(m, n), "home": n == view.home, "ours": n in view.mine,
                              "lost": sum(u.number in self.were_led for u in units), "nearest": min((go.paths(n, [c]).get(c.unit.province, (99,))[0] for c in idle), default=99),
                              "mage": any(c.unit.province == n and situation.leads(view, c) >= 10 and game_tables.kind(c.unit.kind).mage for c in f.commanders),
                              "fresh": sum(waits[u.number] == f.turn for u in units), "since": min(waits[u.number] for u in units),
                              "worth": round(sum(unit_strength.worth(u.kind) for u in units))})
        self.waits, self.were_led = waits, self.were_led | led
        heads = [{"who": c.number, "at": c.unit.province, "leads": situation.leads(view, c), "to": c.target if c.order == order_codes.MOVE else 0,
                  "why": "mason" if c.number == m.memory.get("mason") else m.why.get(c.number, ""), "order": c.order} for c in idle]
        weighed = _weighed(m)
        out = {"nation": f.nation, "month": f.turn, "home": view.home, "lands": len(view.mine), "gold": f.gold, "sight": sight(view, (n for n, _ in weighed)), "weighed": weighed,
               "beside": sorted({n for x in view.mine for n in view.near(x) if n not in view.mine and (view.holders.get(n) or 0) <= 4}),
               "parties": parties, "loose": loose, "heads": heads,
               "hired": [[a["at"], a.get("commanders", {}), sum(a.get("troops", {}).values())] for a in m.given if a["do"] == "hire"]}
        if what_if:
            out["more"] = _more(m)
            out["need"] = _need(m, out["beside"])
        return out


def _weighed(m: Month) -> list[tuple[int, float]]:
    """The best chance anybody had to win each land this very month, for all lands that the war plan weighed: [(land, chance)]."""
    out: dict[int, float] = {}
    for p in m.tried:
        if not p.months:
            out[p.land] = max(out.get(p.land, 0.0), round(p.win, 2))
    return sorted(out.items())


def _reach(view, here: int, i: int | None, options: list[choose_attacks.Play]) -> list[int]:
    """The lands that party *i* could attack alone this month: next door, of these likely won, farther away, of these likely won."""
    alone = {p.land: p.win >= LIKELY for p in options if p.prize and not p.months and p.party == {i} and p.meet == here}
    beside = {n: won for n, won in alone.items() if n in view.near(here)}
    return [len(beside), sum(beside.values()), len(alone) - len(beside), sum(alone.values()) - sum(beside.values())]


def _slowest(c, army: list) -> list:
    """Whoever holds the army up most, and whether that one flies."""
    march = {k: game_tables.kind(k).march() for k in {u.kind for u in army}} | {c.unit.kind: game_tables.kind(c.unit.kind).march(True)}
    kind = min(march, key=lambda k: (travel.flies(k), march[k], k))
    return [game_tables.kind(kind).name, travel.flies(kind)]


def _likeliest(options: list[choose_attacks.Play]) -> list:
    """The likeliest win among them, on land that we may take: [land, odds, chance, months, parties, worth]."""
    fit = [p for p in options if p.prize]
    if not fit:
        return []
    p = max(fit, key=lambda p: (round(p.win, 2), -len(p.party), p.worth))
    return [p.land, round(p.odds, 2), round(p.win, 2), p.months, len(p.party), round(p.worth)]


def _verdict(m: Month, p: choose_attacks.Play, i: int | None, used: dict) -> str:
    """Why the bot did not do this."""
    if not p.prize:
        return "not ours to take"
    if p.win < 0.5:
        return "too weak"
    if p.worth <= 0:
        return "losses cost more than the land"
    if any(p.land == q.land for q in m.chosen):
        return "others take it"
    if any(j in used for j in p.party if j != i):
        return "the others were needed elsewhere"
    return "something else was worth more"


def _passed(m: Month, options: list[choose_attacks.Play], i: int | None, used: dict) -> list:
    """The three likeliest wins that this party passed over, each on another land, and why."""
    out, took = {}, used.get(i)
    for p in sorted(options, key=lambda p: (-round(p.win, 2), p.months, len(p.party))):
        if p.land not in out and not (took and took.land == p.land):
            out[p.land] = [p.land, p.meet, p.months, len(p.party), round(p.odds, 2), round(p.win, 2), round(p.worth), _verdict(m, p, i, used)]
    return list(out.values())[:3]


def _still(options: list[choose_attacks.Play], i: int | None) -> str:
    """Why a party stands still that nobody gave anything to do."""
    ours = [p for p in options if p.prize]
    if not ours:
        return "rival" if options else "none" if i is not None else "other"
    good = [p for p in ours if p.win >= 0.5]
    if not good:
        return "weak"
    return "dear" if all(p.worth <= 0 for p in good) else "taken"


def _alone(m: Month, n: int) -> str:
    """Why nobody leads the soldiers who stand here."""
    view, f = m.view, m.f
    able = [c for c in f.commanders if c.unit.province == n and situation.leads(view, c) and not game_tables.kind(c.unit.kind).mage and c.name != view.gods.get(f.nation)]
    if able:
        return "busy" if all(c.number == m.memory.get("mason", 0) or c.number in m.on_site for c in able) else "full"
    if n not in view.mine:
        return "nobody"
    hired = [k for k, _ in f.provinces[n].commanders]
    if hired:
        return "coming" if any(game_tables.kind(k).leads >= 10 and not game_tables.kind(k).mage for k in hired) else "slot"
    for_hire = commander_skills.leader(view, n)
    return "nobody" if not for_hire else "gold" if for_hire[1] > f.gold else "unwanted"


def _plain(m: Month):
    """An ordinary captain of ours, to stand in for those we do not have."""
    return min((c for c in m.f.commanders if situation.leads(m.view, c) >= commander_skills.CAPTAIN and not game_tables.kind(c.unit.kind).mage),
               key=lambda c: unit_strength.worth(c.unit.kind), default=None)


def _chances(m: Month, parties: list[choose_attacks.Party]) -> list[tuple[int, float]]:
    """What these parties would attack in this very month, as [(land, chance to win)]: *m* is a month in which nobody waits for anybody."""
    worth = choose_attacks.land_worth.PRIZE(m)
    options = choose_attacks.plays(m, parties, lambda t: 0 if (t.holder or 0) > 4 else worth(t))
    return sorted((p.land, round(p.win, 2)) for p in choose_attacks.best([p for p in options if not p.months]))


def _more(m: Month) -> dict:
    """What could have been attacked this month if one thing had been different. "as is" only forbids to wait for others."""
    view, f, plain = m.view, m.f, _plain(m)
    teams = [choose_attacks.Party((c,), c.unit.province) for c in f.commanders if f.army(c) and c.unit.province > 0]
    armies, extra, split, halves = {}, [], {}, []

    def stand_in(number: int, land: int) -> choose_attacks.Party:
        return choose_attacks.Party((replace(plain, number=number, unit=replace(plain.unit, province=land)),), land)
    for n in sorted(view.mine) if plain else ():
        units = situation.idle_troops(view, n)
        for part in range(0, len(units), commander_skills.FULL_SQUAD):
            armies[number := -1000 * n - part - 1] = units[part:part + commander_skills.FULL_SQUAD]
            extra.append(stand_in(number, n))
    for p in teams:
        who, units = p.team[0].number, sorted(f.army(p.team[0]), key=lambda u: u.kind)
        halves.append(p)
        if len(units) >= 24 and plain:
            split[who], split[other := -who - 1_000_000] = units[::2], units[1::2]
            halves.append(stand_in(other, p.land))
    at_once = lambda armies, **dials: supposed(m, eyes(view, armies), gather=0, **dials)           # noqa: E731
    return {"done": sorted((p.land, round(p.win, 2)) for p in m.chosen if not p.months), "as is": _chances(at_once({}), teams),
            "led": _chances(at_once(armies), teams + extra), "split": _chances(at_once(split), halves),
            "bold": _chances(at_once({}, blood=m.dials.blood / 2), teams), "led, split": _chances(at_once(armies | split), halves + extra)}


def _need(m: Month, lands: list[int]) -> dict[int, int]:
    """The fewest soldiers of our usual mix who would win each land beside ours, if they stood next to it, or 0 if no number of ours would."""
    view, f, plain, out = m.view, m.f, _plain(m), dict.fromkeys(lands, 0)
    pool = sorted((u for c in f.commanders for u in f.army(c)), key=lambda u: u.kind) + [u for n in view.mine for u in situation.idle_troops(view, n)]
    for men in SIZES if plain else ():
        if men > len(pool):
            break
        who, now = replace(plain, number=-1), supposed(m, eyes(view, {-1: [pool[i * len(pool) // men] for i in range(men)]}))
        for start in sorted({x for n in lands if not out[n] for x in view.near(n) if x in view.mine}):
            for t in win_chances.targets(now, [who], start):
                if not out.get(t.land, 1) and t.curve.chance(t.odds / win_chances.care(m, t), men=men) >= LIKELY:
                    out[t.land] = men
    return out


def _half(m: Month, c, land: int, play: choose_attacks.Play | None) -> float:
    """The chance to win with every second soldier only, for a party that went alone; or 0."""
    if not play or len(play.party) > 1:
        return 0.0
    army = sorted(m.f.army(c), key=lambda u: u.kind)[::2]
    t = win_chances.target(supposed(m, eyes(m.view, {c.number: army})), [c], land)
    return round(t.curve.chance(choose_attacks.dared(m, t), (t.holder or 0) > 4, len(army)), 2) if t else 0.0


def settle(months: list[dict], battles: list, views: dict) -> None:
    """Add how each attack ended, once the month was hosted, and who attacked us."""
    fights = {(b.attacker, b.province): b for b in battles}
    for m in months:
        m["raids"] = [{"at": b.province, "foe": b.attacker, "held": b.winner == b.defender, "lost": b.lost("defender"), "slain": b.lost("attacker")} for b in battles if b.defender == m["nation"]]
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
               f"{sum(h['why'] == 'mason' or h['order'] == order_codes.FORT for m in months for h in m['heads']) / len(months):.1f} of them building or going to build.")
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
