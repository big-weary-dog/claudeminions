"""A simple scripted player: hire infantry, gather armies, take the weakest neighbour, guard and fortify the rest.

It is told only what a person at the screen could know (see sight.py). It is meant as a starting
point: write your own class with a ``turn(view)`` method that returns notes for the diary.
"""
from __future__ import annotations

from collections import deque
from pathlib import Path

from . import orders as o
from .gamedata import gold
from .news import read_news
from .sight import companies, enchantments, look, scores, treaties

COMMANDER, SMITH, INFANTRY, PLATE = 114, 325, 67, 69        # Middle Age Ulm
LEADERS = {114, 115, 116, 117, 507}
LINE = {66, 67, 68, 69, *range(71, 81), 417}


class View:
    """What the turn file shows its player, and the orders being written for it."""

    def __init__(self, turn_file: Path, links: dict[int, list[int]], blocked: set[int], names: dict[int, str]):
        data = Path(turn_file).read_bytes()
        self.orders = o.OrderFile(o.from_turn(data))
        self.links, self.blocked, self.names = links, blocked, names
        self.news = read_news(data)                         # events, scouting, letters, as the game wrote them
        self.reports = look(data, links, self.news)
        self.companies, self.enchantments, self.treaties = companies(data), enchantments(data), treaties(data)
        self.scores = scores(data)                          # month by month; the rivals' only if the game shows them
        self.holders = {n: r.holder for n, r in self.reports.items() if r.holder is not None}
        self.mine = set(self.orders.provinces)

    def near(self, province: int) -> list[int]:
        return [n for n in self.links.get(province, []) if n not in self.blocked]

    def paths(self, start: int) -> dict[int, tuple[int, int]]:
        """Own provinces reachable through own land: province -> (steps, first step from there back to *start*)."""
        out, queue = {start: (0, start)}, deque([start])
        while queue:
            p = queue.popleft()
            for n in self.near(p):
                if n in self.mine and n not in out:
                    out[n] = out[p][0] + 1, p
                    queue.append(n)
        return out


class Captain:
    first_army = 22             # troops before an army leaves home
    odds = 0.42                 # our health for each point of theirs; attacks around this ratio have been won
    unknown = 640               # health to expect in a province nobody has fought in yet
    body = 12                   # health of one infantryman
    border_defence = ((200, 10), (1500, 20), (3000, 30))    # with this much gold, this much defence on the border

    def __init__(self) -> None:
        self.home = 0
        self.builder, self.site = None, 0                   # the commander raising a fort, and where
        self.refused: dict[tuple[int, int], int] = {}       # moves the game dropped, and when
        self.sent: dict[int, tuple[int, int]] = {}
        self.guard: dict[int, int] = {}                     # province -> health its defenders had left, as last fought

    def learn(self, me: int, battles: list, refused: list[str]) -> None:
        """Remember what stood in each province we fought over. A person sees the same in the battle replay."""
        for b in battles:
            if me not in b.sides:
                continue
            foe = "defender" if b.attacker == me else "attacker"
            if b.winner == me:
                self.guard.pop(b.province, None)
            else:
                left = [r.health[foe] for r in b.rounds if foe in r.health]
                self.guard[b.province] = max(200, left[-1] if left else 0)

    def turn(self, view: View) -> list[str]:
        f, notes = view.orders, []
        where = {c.number: c for c in f.commanders}
        for number, (a, b) in self.sent.items():
            if number in where and where[number].unit.province == a:
                self.refused[a, b] = f.turn
        self.sent = {}
        if not self.home:                                   # everyone starts in the capital
            self.home = f.commanders[0].unit.province
        f.study("Construction")
        for p in sorted(view.mine, key=lambda n: n != self.home):
            if view.reports[p].fort and view.reports[p].fort_holder == f.nation:
                notes += self._hire(view, p)
        notes += self._fortify(view) + self._guard(view)
        back = view.paths(self.home) if self.home in view.mine else {}
        groups: dict[int, list[o.Commander]] = {}
        for c in f.commanders:
            if c.unit.kind == SMITH and c.unit.province in view.mine:
                here = view.reports[c.unit.province]
                if here.lab:
                    f.order(c, o.RESEARCH)
                elif here.fort_holder == f.nation and f.gold >= o.BUILDING_GOLD:    # it can burn down
                    here.lab = True
                    f.build(c, o.LAB)
                    notes.append(f"{c.name} builds a laboratory in {view.names.get(c.unit.province)}.")
            elif c.number != self.builder and c.unit.kind in LEADERS and c.unit.province > 0:
                groups.setdefault(c.unit.province, []).append(c)
        claimed: set[int] = set()
        for here, team in sorted(groups.items(), key=lambda g: -sum(len(f.army(c)) for c in g[1])):
            notes += self._lead(view, here, team, claimed, back)
        return notes

    def _hire(self, view: View, here: int) -> list[str]:
        f = view.orders
        queue = f.provinces[here]
        waiting = sum(c.unit.kind in LEADERS and c.unit.province == here for c in f.commanders)
        smiths = sum(c.unit.kind == SMITH for c in f.commanders)
        heads = []
        if not queue.commanders:
            if waiting < (4 if f.gold > 1000 and here == self.home else 2) and f.gold >= 95:
                heads.append(COMMANDER)
            if view.reports[here].lab and smiths < 1 + f.turn // 4 and f.gold >= 95 * len(heads) + 185 + 100:
                heads.append(SMITH)
        purse = f.gold - sum(gold(k, True) for k in heads)
        body = [INFANTRY] * max(0, min(40 - len(queue.troops), purse // gold(INFANTRY)))
        if not heads and not body:
            return []
        f.hire(here, heads, body)
        what = {COMMANDER: "a commander", SMITH: "a smith"}
        said = [what[k] for k in heads] + ([f"{len(body)} infantry"] if body else [])
        return [f"Hired {' and '.join(said)} in {view.names.get(here, here)}, {f.gold} gold left."]

    def _guard(self, view: View) -> list[str]:
        """Province defence along the border, with what is left after hiring and saving for a fort."""
        f, spent, places = view.orders, 0, set()
        for enough, level in self.border_defence:
            for p in sorted(view.mine):
                now = view.reports[p]
                most = min(level, now.population // 10)
                if (f.gold >= enough and most > f.facts(p)["defence"] and now.fort_holder == f.nation
                        and any(n not in view.mine for n in view.near(p))):
                    spent += f.defend(p, most)
                    places.add(p)
        return [f"Raised the defence of {len(places)} province{'s' * (len(places) != 1)} for {spent} gold."] if places else []

    def _fortify(self, view: View) -> list[str]:
        """One more fort at a time, as a second place to hire: send a commander, and have them stay until it stands."""
        f = view.orders
        who = next((c for c in f.commanders if c.number == self.builder), None)
        done = self.site not in view.mine or view.reports[self.site].fort
        if not who or done or view.reports[self.site].fort_holder != f.nation:
            self.builder, self.site = None, 0
            who = next((c for c in f.commanders if c.unit.kind == COMMANDER and c.unit.province == self.home
                        and not f.army(c)), None)
            reach = view.paths(self.home) if self.home in view.mine else {}
            sites = [(view.reports[p].resources, p) for p, (steps, _) in reach.items() if steps
                     and not view.reports[p].fort and view.reports[p].fort_holder == f.nation]
            if not who or not sites or f.gold < o.FORT_GOLD:
                return []
            self.builder, self.site = who.number, max(sites)[1]
        here, place = who.unit.province, view.names.get(self.site, self.site)
        if here != self.site:
            way = view.paths(self.site).get(here)
            f.order(who, o.MOVE, way[1]) if way else f.order(who, o.DEFEND)
            return [f"{who.name} is on the way to build a fort in {place}."] if way else []
        if not view.reports[here].building and f.gold < o.FORT_GOLD:
            f.order(who, o.DEFEND)
            return []
        paid = f.build(who, o.FORT)
        return [f"{who.name} starts a fort in {place} for {paid} gold."] if paid else []

    def _lead(self, view: View, here: int, team: list[o.Commander], claimed: set[int], back: dict) -> list[str]:
        """Orders for everyone in one province: join up, then attack, move to the border or fall back together."""
        f = view.orders
        idle = [u for u in f.units.values() if u.province == here and u.squad == -1 and u.kind in LINE]
        have = sum(len(f.army(c)) for c in team)
        if here != self.home or have + len(idle) >= self.first_army:
            for c in team:
                room = 60 - len(f.army(c))
                if idle and room > 0:
                    f.assign(c, idle[:room])
                    idle = idle[room:]
        team = [c for c in team if f.army(c)]
        have = sum(len(f.army(c)) for c in team)
        if not team:
            return []
        options = []
        for n in view.near(here):
            if n in view.mine or n in claimed or self.refused.get((here, n), -9) >= f.turn - 5:
                continue
            foes = self.guard.get(n, self.unknown)
            if have * self.body >= foes * self.odds:
                options.append((view.holders.get(n, 0) > 4, foes, n))
        if options:
            _, foes, target = min(options)
            claimed.add(target)
            for c in team:
                self._go(view, c, target)
            return [f"{' and '.join(c.name for c in team)} attack{'s' if len(team) == 1 else ''} "
                    f"{view.names.get(target, target)} with {have} troops."]
        weak = have < self.first_army and here != self.home and here in back
        step = back[here][1] if weak else self._front(view, here) if have >= self.first_army else 0
        for c in team if step else []:
            self._go(view, c, step)
        return [f"{have} troops fall back towards home."] if weak else []

    def _front(self, view: View, here: int) -> int:
        """The first step towards the nearest own province that touches land we do not hold."""
        first, queue = {here: 0}, deque([here])
        while queue:
            p = queue.popleft()
            if p != here and any(n not in view.mine for n in view.near(p)):
                return first[p]
            for n in view.near(p):
                if n in view.mine and n not in first and self.refused.get((p, n), -9) < view.orders.turn - 5:
                    first[n] = first[p] or n
                    queue.append(n)
        return 0

    def _go(self, view: View, c: o.Commander, target: int) -> None:
        view.orders.order(c, o.MOVE, target)
        self.sent[c.number] = c.unit.province, target
