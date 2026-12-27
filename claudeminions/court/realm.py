"""The nation as Dominions has it. The only part of the court that knows the game."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from ..battles.staged_battles import Fight, Squad, Stage, StageError
from ..bot.bot_player import Bot
from ..bot.decisions import army_moves, remembered_garrisons, win_chances
from ..bot.decisions.month import Month
from ..bot.decisions.temperament import STEWARD
from ..bot.questions import commander_skills, fight_outcome, options, situation, unit_strength
from ..dominions import game_tables, plain_orders
from ..dominions.hosted_game import Match, MatchError
from ..dominions.order_file import OrderError
from .facts import Facts, Land, Officer
from .state import CROWN, Court

SIDE = {"gather", "arrange", "battle plan", "battle place", "battle script", "give gems", "equip", "unequip", "dismiss", "forge"}
GOOD, SURE = 1.25, 2.0          # odds at which the crown's host comes along, and at which nobody needs it
RETINUE = 60                    # soldiers a side brings to a trial by arms


@dataclass
class Report:
    """What a month brought."""
    taken: dict[int, int] = field(default_factory=dict)         # land -> the commander who took it, or 0
    lost: list[tuple[int, str]] = field(default_factory=list)
    battles: list[tuple[int, bool, list[int]]] = field(default_factory=list)       # land, won, the commanders there
    dead: dict[int, str] = field(default_factory=dict)          # commander -> name
    hosts: list[int] = field(default_factory=list)              # lands that the crown's host was called to
    ended: str = ""


class Realm:
    def __init__(self, match: Match):
        self.match = match
        self.fresh()

    def fresh(self) -> None:
        self.match.about.pop("saved", None)             # orders are written anew each time
        self.view = self.match.view()

    @property
    def nation(self) -> str:
        return situation.nation_name(self.view.orders.nation)

    def place(self, n: int) -> str:
        return self.view.names.get(n) or f"province {n}"

    def facts(self) -> Facts:
        v, f = self.view, self.view.orders
        people = {n: max(1, getattr(v.reports[n], "population", 0) or 1) for n in v.mine}
        rows = v.scores.get(f.nation, [])
        income = rows[-1].income if rows else 0
        lands = {n: Land(self.place(n), income * people[n] // sum(people.values()), bool(v.reports[n].fort), tuple(v.links.get(n, ()))) for n in v.mine}
        god = v.gods.get(f.nation)
        officers = {c.number: Officer(c.name, game_tables.kind(c.unit.kind).name, c.unit.province, len(f.army(c)), situation.leads(v, c))
                    for c in f.commanders if c.name != god and c.unit.province > 0 and c.unit.health > 0}
        waiting = {at: dict(Counter(u.kind for u in situation.idle_troops(v, at))) for at in {o.at for o in officers.values()}}
        return Facts(f.turn, f.gold, v.home, lands, officers, waiting)

    # orders

    def draft(self, court: Court, more: tuple[str, dict] | None = None) -> tuple[object, dict | None, dict[str, int], dict[str, dict[int, str]]]:
        """Everyone's orders, each paid from their own purse, on a clean sheet: the sheet, how *more* went, what everybody spent,
        and which orders cannot be carried out any more, with the reason."""
        self.match.about.pop("saved", None)
        view, said, spent, failed = self.match.view(), None, {}, {}
        for who, person in court.people.items():
            todo = [o["do"] for o in court.orders.get(who, [])] + ([more[1]] if more and more[0] == who else [])
            before = view.orders.gold
            with view.orders.only(person.gold):
                results = plain_orders.apply(view, todo)
            spent[who] = before - view.orders.gold
            failed[who] = {i: r["said"] for i, r in enumerate(results) if not r["ok"]}
            if more and more[0] == who:
                said = results[-1]
        return view, said, spent, failed

    def odds(self, court: Court, who: str, view) -> dict[int, dict[int, str]]:
        """What the scouts think of every attack, for each of somebody's commanders alone, with the soldiers they have by now."""
        m = Month(view, memory=court.steward)
        remembered_garrisons.GARRISONS(m)
        return {c.number: {t.land: fight_outcome.odds_words(t.odds, t.sure) for t in win_chances.targets(m, [c])}
                for c in view.orders.commanders if court.officers.get(c.number) == who}

    def options(self) -> dict:
        found = options.options(self.view)
        return {"officers": {c["who"]: c["can"] for c in found["commanders"]}, "lands": {p["at"]: p for p in found["provinces"]},
                "about": {c.number: situation.commander_state(self.view, c) for c in self.view.orders.commanders}}

    def _host(self, court: Court, view, land: int) -> list:
        """The crown's soldiers who could be there this month."""
        god = view.gods.get(view.orders.nation)
        return [c for team in commander_skills.armies(view, 5) for c in team
                if c.number not in court.officers and c.name != god and c.unit.province in view.mine and land in view.near(c.unit.province)]

    def _against(self, court: Court, view, land: int, team: list) -> float:
        """The odds of commanders together, wherever each of them stands."""
        start = next((c.unit.province for c in team if land in view.near(c.unit.province)), 0)
        found = win_chances.targets(Month(view, memory=court.steward), team, start) if start else []
        return next((t.odds for t in found if t.land == land), 0)

    def together(self, court: Court, view, land: int, marching: dict[int, str]) -> dict:
        """How a call to arms stands: soldiers and odds, and whether the crown's host comes."""
        team, host = [c for c in view.orders.commanders if c.number in marching], self._host(court, view, land)
        alone, full = self._against(court, view, land, team), self._against(court, view, land, team + host)
        comes = bool(team and host) and alone < SURE and full >= GOOD
        report = view.reports.get(land)
        return {"soldiers": {c.number: len(view.orders.army(c)) for c in team}, "host": [c.number for c in host] if comes else [],
                "ready": sum(len(view.orders.army(c)) for c in host), "seen": bool(report and report.scouted),
                "odds": fight_outcome.odds_words(full if comes else alone, True) if team else "", "might": fight_outcome.odds_words(full, True) if host else ""}

    # a month

    def close(self, court: Court, crown: int, wanted: int = 0, calls: dict[int, dict[int, str]] | None = None) -> Report:
        """Send everyone's orders. The steward sees to the rest with the crown's gold, and leads for those who are away.
        *wanted* commanders are hired first, for people who have none. The host answers *calls*: a land, and who marches there."""
        view, _, spent, _ = self.draft(court)
        told = {o["do"]["who"] for rows in court.orders.values() for o in rows if "who" in o["do"] and o["do"]["do"] not in SIDE}
        taken = told | {n for n, p in court.officers.items() if court.people[p].ready}
        bot = Bot(STEWARD, self.match.about.get("seed", 1), court.steward)
        with view.orders.only(crown):
            self._hire_captains(view, wanted)
            remembered_garrisons.GARRISONS(Month(view, memory=court.steward))
            hosts = {land: self.together(court, view, land, marching)["host"] for land, marching in (calls or {}).items()}
            for land, host in hosts.items():
                host = [n for n in host if n not in taken]
                plain_orders.apply(view, [{"do": "move", "who": n, "to": land} for n in host])
                taken |= set(host)
            bot.turn(view, taken, set(court.officers))
            lines = {o["do"]["who"] for rows in court.orders.values() for o in rows if o["do"]["do"] in ("arrange", "battle plan", "battle place")}
            for c in view.orders.commanders:                # nobody marches in a heap, unless they drew up their own lines
                if c.number in taken - lines and view.orders.army(c):
                    army_moves.arrange(bot.month, c)
        for who, gold in spent.items():
            court.people[who].gold -= gold
        going: dict[int, list[int]] = {}
        for a in [o["do"] for rows in court.orders.values() for o in rows] + bot.month.given:
            if a["do"] == "move" and a["to"] not in view.mine:
                going.setdefault(a["to"], []).append(a["who"])
        for land, host in hosts.items():
            going.setdefault(land, []).extend(host)
        before, names = set(view.mine), {n: self.place(n) for n in view.mine}
        officers = {n: o for n, o in self.facts().officers.items() if n in court.officers}
        stood: dict[int, list[int]] = {}
        for n, o in officers.items():
            stood.setdefault(o.at, []).append(n)
        self.match.save(view)
        done = self.match.host()
        if done.ended:
            return Report(ended=done.ended)
        me = view.orders.nation
        bot.learn(me, done.battles)
        try:
            self.fresh()
        except OrderError:
            return Report(ended="The nation is no more.")
        now, out = self.facts(), Report(hosts=[land for land, host in hosts.items() if host])
        alive = {c.number for c in self.view.orders.commanders if c.unit.province > 0 and c.unit.health > 0}
        for n in sorted(set(self.view.mine) - before):
            there = [c for c in going.get(n, []) if c in alive]
            out.taken[n] = next((c for c in sorted(there, key=lambda c: -len(self._men(c))) if c in court.officers), there[0] if there else 0)
        out.lost = [(n, names[n]) for n in sorted(before - set(self.view.mine))]
        out.battles = [(b.province, b.winner == me, [c for c in {*going.get(b.province, []), *stood.get(b.province, [])} if c in officers]) for b in done.battles]
        out.dead = {n: o.name for n, o in officers.items() if n not in alive and n not in now.officers}
        return out

    @staticmethod
    def _hire_captains(view, wanted: int) -> None:
        for n in sorted(view.mine, key=lambda n: (not view.reports[n].fort, n)):
            if wanted > 0 and not view.orders.provinces[n].commanders and (kind := commander_skills.leader(view, n)):
                wanted -= plain_orders.apply(view, [{"do": "hire", "at": n, "commanders": {str(kind[0]): 1}}])[0]["ok"]

    def _men(self, number: int) -> list:
        f = self.view.orders
        return next((f.army(c) for c in f.commanders if c.number == number), [])

    # a trial by arms

    def duel(self, one: list[int], other: list[int]) -> str:
        """Copies of two retinues fight in a small world beside this one, by the game's own rules. If it cannot be staged, the stronger side wins."""
        f = self.view.orders
        teams = [[c for c in f.commanders if c.number in side] for side in (one, other)]
        sides = [self._retinue(team) for team in teams]
        try:
            with TemporaryDirectory(prefix="trial_", ignore_cleanup_errors=True) as folder:
                stage = Stage(self.match.folder / "maps" / self.match.about["map"], Path(folder), exact=False, pairs=self.match.about.get("lists"))
                result, = stage.fight([Fight(*sides)])
                self.match.about["lists"] = [list(p) for p in stage.pairs]     # where such fights can be held on this map
            b = result.battle
            return "by" if b.winner == b.attacker else "against" if b.winner == b.defender else ""
        except (StageError, MatchError, OSError) as exc:
            print(f"A trial by arms could not be staged: {exc}", flush=True)
            a, b = (unit_strength.army(self.view, team) for team in teams)
            return "by" if a > b else "against"

    def _retinue(self, team: list) -> list[Squad]:
        kinds = Counter(u.kind for c in team for u in self.view.orders.army(c))
        total = sum(kinds.values())
        share = min(1.0, RETINUE / max(1, total))
        rows = [(k, max(1, round(n * share))) for k, n in kinds.most_common(5)]
        return [Squad(k, n, x=-6 * i, y=0 if i % 2 == 0 else 6) for i, (k, n) in enumerate(rows)]


def holder(court: Court, n: int) -> str:
    return court.lands.get(n, CROWN)
