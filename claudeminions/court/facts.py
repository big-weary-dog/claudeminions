"""The nation this month, as plainly as the rules need it."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Land:
    name: str
    income: int
    fort: bool
    near: tuple[int, ...]


@dataclass(frozen=True)
class Officer:
    name: str
    kind: str
    at: int
    troops: int
    leads: int              # how many they can lead


@dataclass(frozen=True)
class Facts:
    month: int
    gold: int
    capital: int
    lands: dict[int, Land] = field(default_factory=dict)            # our own only
    officers: dict[int, Officer] = field(default_factory=dict)      # without the god, who is nobody's
    waiting: dict[int, dict[int, int]] = field(default_factory=dict)    # soldiers in no army: place -> kind -> how many

    def steps(self, start: int) -> dict[int, int]:
        """How far our other lands are from one of them, through our own land."""
        out, queue = {start: 0}, deque([start])
        while queue:
            p = queue.popleft()
            for n in self.lands[p].near if p in self.lands else ():
                if n in self.lands and n not in out:
                    out[n] = out[p] + 1
                    queue.append(n)
        return out
