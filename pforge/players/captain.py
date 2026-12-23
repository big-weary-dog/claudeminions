"""A simple scripted player: hire infantry, gather armies, take the weakest neighbour.

It sees only its own turn file, the same as a person at the screen. It is meant as a starting
point: write your own class with a ``turn(view)`` method that returns notes for the diary.
"""
from __future__ import annotations

from collections import Counter, deque
from pathlib import Path

from . import orders as o

COMMANDER, SMITH, INFANTRY, PLATE = 114, 325, 67, 69        # Middle Age Ulm
LEADERS = {114, 115, 116, 117, 507}
LINE = {66, 67, 68, 69, *range(71, 81), 417}


class View:
    """What the turn file shows its player, and the orders being written for it."""

    def __init__(self, turn_file: Path, links: dict[int, list[int]], blocked: set[int], names: dict[int, str]):
        data = Path(turn_file).read_bytes()
        self.orders = o.OrderFile(o.from_turn(data))
        self.links, self.blocked, self.names = links, blocked, names
        self.holders, units = o.scene(data)
        me = self.orders.nation
        self.strangers = Counter(u.province for u in units if u.owner != me and u.province > 0)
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

    def __init__(self) -> None:
        self.home = 0
        self.smiths = True
        self.refused: dict[tuple[int, int], int] = {}       # moves the game dropped, and when
        self.sent: dict[int, tuple[int, int]] = {}
        self.guard: dict[int, int] = {}                     # province -> health its defenders had left, as last fought

    def learn(self, me: int, battles: list, refused: list[str]) -> None:
        """Remember what stood in each province we fought over. A person sees the same in the battle replay."""
        if any("Master Smith" in line for line in refused):     # no laboratory: it can burn down
            self.smiths = False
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
        if self.home in view.mine:
            notes += self._hire(view)
        back = view.paths(self.home) if self.home in view.mine else {}
        groups: dict[int, list[o.Commander]] = {}
        for c in f.commanders:
            if c.unit.kind == SMITH and c.unit.province == self.home:
                f.order(c, o.RESEARCH)
            elif c.unit.kind in LEADERS and c.unit.province > 0:
                groups.setdefault(c.unit.province, []).append(c)
        claimed: set[int] = set()
        for here, team in sorted(groups.items(), key=lambda g: -sum(len(f.army(c)) for c in g[1])):
            notes += self._lead(view, here, team, claimed, back)
        return notes

    def _hire(self, view: View) -> list[str]:
        f = view.orders
        queue = f.provinces[self.home]
        waiting = sum(c.unit.kind in LEADERS and c.unit.province == self.home for c in f.commanders)
        smiths = sum(c.unit.kind == SMITH for c in f.commanders)
        heads = []
        if not queue.commanders:
            if waiting < (4 if f.gold > 1000 else 2) and f.gold >= 95:
                heads.append(COMMANDER)
            if self.smiths and smiths < 1 + f.turn // 4 and f.gold >= 95 * len(heads) + 185 + 100:
                heads.append(SMITH)
        gold = f.gold - sum(o.COMMANDER_GOLD[k] for k in heads)
        body = [INFANTRY] * max(0, min(40 - len(queue.troops), gold // o.TROOP_GOLD[INFANTRY]))
        if not heads and not body:
            return []
        f.hire(self.home, heads, body)
        what = {COMMANDER: "a commander", SMITH: "a smith"}
        said = [what[k] for k in heads] + ([f"{len(body)} infantry"] if body else [])
        return [f"Hired {' and '.join(said)}, {f.gold} gold left."]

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
            foes = max(self.guard.get(n, self.unknown), view.strangers[n] * self.body)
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
