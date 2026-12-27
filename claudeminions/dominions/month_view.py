"""What a player sees of a turn, and the orders being written for it. Which borders can be crossed is part of that."""
from __future__ import annotations

from collections import deque
from collections.abc import Callable
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

from . import order_file as o
from .constants import FOREST
from .monthly_news import read_news
from .player_knowledge import companies, enchantments, gods, hall_of_fame, look, scores, treaties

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


@lru_cache(maxsize=16)
def _shown(data: bytes) -> tuple:
    """What does not change while orders are given. A turn is looked at many times before it ends."""
    return companies(data), enchantments(data), treaties(data), gods(data), hall_of_fame(data), scores(data)


class View:
    """What the turn file shows its player, and the orders being written for it."""

    def __init__(self, turn_file: Path, links: dict[int, list[int]], blocked: set[int], names: dict[int, str],
                 borders: dict[frozenset, int] | None = None, terrain: dict[int, int] | None = None):
        data = Path(turn_file).read_bytes()
        self.orders = o.OrderFile(o.from_turn(data))
        self.links, self.blocked, self.names = links, blocked, names
        self.borders = borders or {}                        # pairs of provinces with a river, a pass or a wall between them
        self.terrain = terrain or {}                        # the kind of ground, as the bits of a map file
        self.orders.forests = frozenset(n for n, bits in self.terrain.items() if bits & FOREST)
        self.far = False                                    # whether orders may name a land more than one step away: see decisions/march_range.py
        self.news = read_news(data)                         # events, scouting, letters, as the game wrote them
        self.reports = look(data, links, self.news)
        # the scores are month by month, and the rivals' only if the game shows them
        self.companies, self.enchantments, self.treaties, self.gods, self.fame, self.scores = deepcopy(_shown(data))
        self.holders = {n: r.holder for n, r in self.reports.items() if r.holder is not None}
        self.mine = set(self.orders.provinces)
        self.silent: set[int] = set()                       # sorts of priests the game has not let preach; from `Match`
        self.averages: dict[int, float] = {}                # enemy units that all reports together make likely; from decisions/remembered_garrisons.py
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
