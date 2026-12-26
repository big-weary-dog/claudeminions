"""A simple scripted player: make peace where it can, hire, gather armies, take the weakest neighbour, guard the rest.

It is told only what a person at the screen could know (see sight.py). It is meant as a starting
point: write your own class with a ``turn(view)`` method that returns notes for the diary.
"""
from __future__ import annotations

from collections import deque
from collections.abc import Callable
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

from . import forts, gamedata
from . import orders as o
from .gamedata import gold
from .news import PEACE_OFFER, read_news
from .sight import companies, enchantments, gods, hall_of_fame, look, scores, treaties

COMMANDER, SMITH, INFANTRY, PLATE = 114, 325, 67, 69        # Middle Age Ulm
SOLDIERS, CLOCKWORK, LED = 1085, 2321, 30                   # a ritual, what it makes, and how many of those a smith leads
PASS, RIVER, WALL = 1, 2, 4                                 # kinds of border in a map file, as bits
SUMMER, FROZEN = (3, 4), (9, 10, 11)                        # the turn, counted within a year of twelve


def passable(border: int, turn: int) -> bool:
    month = turn % 12
    return not (border & WALL or border & RIVER and month not in FROZEN or border & PASS and month not in SUMMER)


def ways(start: int, near: Callable[[int], list[int]], mine: set[int]) -> dict[int, tuple[int, int]]:
    """Own provinces reachable through own land: province -> (steps, first step from there back to *start*)."""
    out, queue = {start: (0, start)}, deque([start])
    while queue:
        p = queue.popleft()
        for n in near(p):
            if n in mine and n not in out:
                out[n] = out[p][0] + 1, p
                queue.append(n)
    return out
LEADERS = {114, 115, 116, 117, 507}


@lru_cache(maxsize=16)
def _shown(data: bytes) -> tuple:
    """What does not change while orders are given. A turn is looked at many times before it ends."""
    return companies(data), enchantments(data), treaties(data), gods(data), hall_of_fame(data), scores(data)


class View:
    """What the turn file shows its player, and the orders being written for it."""

    def __init__(self, turn_file: Path, links: dict[int, list[int]], blocked: set[int], names: dict[int, str],
                 borders: dict[frozenset, int] | None = None):
        data = Path(turn_file).read_bytes()
        self.orders = o.OrderFile(o.from_turn(data))
        self.links, self.blocked, self.names = links, blocked, names
        self.borders = borders or {}                        # pairs of provinces with a river, a pass or a wall between them
        self.news = read_news(data)                         # events, scouting, letters, as the game wrote them
        self.reports = look(data, links, self.news)
        # the scores are month by month, and the rivals' only if the game shows them
        self.companies, self.enchantments, self.treaties, self.gods, self.fame, self.scores = deepcopy(_shown(data))
        self.holders = {n: r.holder for n, r in self.reports.items() if r.holder is not None}
        self.mine = set(self.orders.provinces)
        self.silent: set[int] = set()                       # sorts of priests the game has not let preach; from `Match`
        self.averages: dict[int, float] = {}                # enemy units that all reports together make likely; from brain/garrisons.py
        self.unsure: dict[int, float] = {}                  # how far off that may be, as a share of it
        self.counted: dict[int, dict[int, int]] = {}        # who stands there, by type, where a battle showed them all
        self.home = 0                                       # where we began; `Match` fills it in

    def near(self, province: int) -> list[int]:
        """The neighbours an ordinary army can walk to this month."""
        return [n for n in self.links.get(province, []) if n not in self.blocked and self.open(province, n)]

    def open(self, one: int, other: int) -> bool:
        """Whether the border can be crossed. The months are those in which the game let our armies through:
        rivers while frozen, mountain passes in high summer. A place much colder or warmer than usual can differ."""
        return passable(self.borders.get(frozenset((one, other)), 0), self.orders.turn)

    def paths(self, start: int) -> dict[int, tuple[int, int]]:
        """Own provinces reachable through own land: province -> (steps, first step from there back to *start*)."""
        return ways(start, self.near, self.mine)


class Captain:
    first_army = 22             # troops before an army leaves home
    odds = 0.42                 # our health for each point of theirs; attacks around this ratio have been won
    unknown = 640               # health to expect in a province nobody has fought in yet
    body = 12                   # health of one infantryman
    soldier = 14                # health to expect of each enemy unit our scouts count
    mercenary = 9               # gold to bid for each soldier in a company
    border_defence = ((200, 10), (1500, 20), (3000, 30))    # with this much gold, this much defence on the border

    def __init__(self) -> None:
        self.home, self.busy = 0, 0                         # the capital, and a commander with an errand this month
        self.builder, self.site = None, 0                   # the commander raising a fort, and where
        self.refused: dict[tuple[int, int], int] = {}       # moves the game dropped, and when
        self.sent: dict[int, tuple[int, int]] = {}
        self.guard: dict[int, int] = {}                     # province -> health its defenders had left, as last fought
        self.prophet = 0
        self.claimed: set[int] = set()                      # thrones we have claimed
        self.asked: dict[int, int] = {}                     # nation -> when we last offered peace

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
        plan = [s for s in ("Construction", "Evocation", "Alteration", "Conjuration") if f.research[s] < 9]
        if plan:
            f.study(*plan)
        notes += self._talk(view)
        for p in sorted(view.mine, key=lambda n: n != self.home):
            if view.reports[p].fort and view.reports[p].fort_holder == f.nation:
                notes += self._hire(view, p)
        notes += self._fortify(view) + self._guard(view)
        notes += self._mercenaries(view)
        back = view.paths(self.home) if self.home in view.mine else {}
        notes += self._faith(view)
        groups: dict[int, list[o.Commander]] = {}
        for c in f.commanders:
            if c.unit.kind == SMITH and c.unit.province in view.mine and not f.army(c):
                here = view.reports[c.unit.province]
                waiting = [u for u in f.units.values() if u.kind == CLOCKWORK and u.squad == -1
                           and u.province == c.unit.province]
                if len(waiting) >= LED:             # other commanders cannot lead magical troops
                    f.join(c, waiting[:LED])
                    f.deploy(c, 0, "attack", "closest", "line", x=10)
                    f.stand(c, "stay behind troops", x=-10)
                    groups.setdefault(c.unit.province, []).append(c)
                    notes.append(f"{c.name} takes command of {LED} clockwork soldiers.")
                    continue
                if here.lab and any(r.number == SOLDIERS for r in f.rituals) and not f.why_not(c, o.CAST) \
                        and f.levels(c).get("earth", 0) >= 2 and f.gems["earth"] >= gamedata.spell(SOLDIERS).gems:
                    paid = f.cast(c, SOLDIERS)
                    notes.append(f"{c.name} builds clockwork soldiers for {paid} earth gems.")
                elif here.lab:
                    f.order(c, o.RESEARCH)
                elif here.fort_holder == f.nation and f.gold >= o.BUILDING_GOLD:    # it can burn down
                    here.lab = True
                    f.build(c, o.LAB)
                    notes.append(f"{c.name} builds a laboratory in {view.names.get(c.unit.province)}.")
            elif (c.number not in (self.builder, self.busy) and c.unit.province > 0 and c.unit.province in view.mine
                  and (c.unit.kind in LEADERS or f.army(c))):
                groups.setdefault(c.unit.province, []).append(c)
        claimed: set[int] = set()
        for here, team in sorted(groups.items(), key=lambda g: -sum(len(f.army(c)) for c in g[1])):
            notes += self._lead(view, here, team, claimed, back)
        return notes

    def _foes(self, view: View, n: int) -> int:
        """The health we expect to meet in a province: from the last battle there, or what the scouts report."""
        seen = view.reports[n].scouted
        return self.guard.get(n) or (max(200, seen.units * self.soldier) if seen else self.unknown)

    def _talk(self, view: View) -> list[str]:
        """Offer peace to every nation we have met, again every eight months, and accept any offer."""
        f, said = view.orders, []
        for letter in view.news:
            if letter.sender > 4 and letter.sort == PEACE_OFFER:
                f.answer_peace(letter.sender, True)
        for n in sorted(set(view.holders.values()) - {f.nation}):
            if n > 4 and view.treaties.get(n, 0) >= 0 and self.asked.get(n, -9) <= f.turn - 8:
                f.offer_peace(n)
                self.asked[n] = f.turn
                said.append(gamedata.nation(n).name)
        return [f"Offered peace to {', '.join(said)}."] if said else []

    def _mercenaries(self, view: View) -> list[str]:
        f = view.orders
        free = [c for c in view.companies if c.employer < 0 and c.troops and c.troops * self.mercenary <= f.gold - 200]
        if not free or self.home not in view.mine:
            return []
        best = max(free, key=lambda c: c.troops)
        price = best.troops * self.mercenary
        f.bid(best.number, price, self.home)
        return [f"Bid {price} gold for {best.name}."]

    def _faith(self, view: View) -> list[str]:
        """Name a prophet, and have them claim the thrones we hold."""
        f, self.busy = view.orders, 0
        who = next((c for c in f.commanders if c.number == self.prophet), None)
        if not who:
            who = next((c for c in f.commanders if c.unit.kind in LEADERS and c.unit.province in view.mine
                        and not f.army(c) and c.number != self.builder), None)
            if not who or f.turn < 2:
                return []
            self.prophet = self.busy = who.number
            f.order(who, o.PROPHET)
            return [f"{who.name} becomes our prophet."]
        thrones = [p for p in view.mine if view.reports[p].throne and p not in self.claimed]
        here = who.unit.province
        if here not in view.mine or not thrones or f.levels(who).get("holy", 0) < 3:
            return []
        if here in thrones:
            self.busy = who.number
            self.claimed.add(here)
            f.do(who, o.CLAIM_THRONE)
            return [f"{who.name} claims the throne in {view.names.get(here, here)}."]
        ways = [(view.paths(p)[here], p) for p in thrones if here in view.paths(p)]
        if not ways:
            return []
        self.busy = who.number
        (_, step), _ = min(ways)
        self._go(view, who, step)
        return [f"{who.name} travels to claim a throne."]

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
            if not who or not sites or f.gold < forts.price(f.nation):
                return []
            self.builder, self.site = who.number, max(sites)[1]
        here, place = who.unit.province, view.names.get(self.site, self.site)
        if here != self.site:
            way = view.paths(self.site).get(here)
            f.order(who, o.MOVE, way[1]) if way else f.order(who, o.DEFEND)
            return [f"{who.name} is on the way to build a fort in {place}."] if way else []
        if not view.reports[here].building and f.gold < forts.price(f.nation):
            f.order(who, o.DEFEND)
            return []
        paid = f.build(who, o.FORT)
        return [f"{who.name} starts a fort in {place} for {paid} gold."] if paid else []

    def _lead(self, view: View, here: int, team: list[o.Commander], claimed: set[int], back: dict) -> list[str]:
        """Orders for everyone in one province: join up, then attack, move to the border or fall back together."""
        f = view.orders
        heads = {c.unit.number for c in f.commanders}
        idle = [u for u in f.units.values() if u.province == here and u.squad == -1 and u.number not in heads
                and u.kind != CLOCKWORK and u.owner == f.nation and gamedata.kind(u.kind).map_move]
        have = sum(len(f.army(c)) for c in team)
        if here != self.home or have + len(idle) >= self.first_army:
            for c in team:
                room = 60 - len(f.army(c))
                if idle and room > 0 and c.unit.kind in LEADERS:
                    f.assign(c, idle[:room])
                    f.deploy(c, 0, "attack", "closest", "line", x=6)
                    f.stand(c, "stay behind troops", x=-8)
                    idle = idle[room:]
        team = [c for c in team if f.army(c)]
        have = sum(len(f.army(c)) for c in team)
        if not team:
            return []
        options = []
        for n in view.near(here):
            if n in view.mine or n in claimed or self.refused.get((here, n), -9) >= f.turn - 5:
                continue
            if view.treaties.get(view.holders.get(n, 0), 0) < 0:        # we gave our word
                continue
            foes = self._foes(view, n)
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
