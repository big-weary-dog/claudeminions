"""The people of the court and what they hold. Plain data, saved as JSON."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

CROWN = ""                  # holds whatever nobody else does


@dataclass
class Person:
    id: str
    name: str
    house: str
    motto: str
    key: str                # whoever has it plays this person
    number: int             # their colour on the map
    renown: int = 0
    gold: int = 0
    seat: int = 0           # the fort that makes a noble
    style: str = "Warden"   # what they are called as a noble: their own choice
    ready: bool = False

    @property
    def noble(self) -> bool:
        return bool(self.seat)

    @property
    def title(self) -> str:
        return f"{self.style if self.noble else 'Captain'} {self.name} of {self.house}"


@dataclass
class Claim:
    id: int
    land: int
    by: str
    against: str
    way: str                # "court" or "arms"
    plea: str
    month: int
    answer: str = ""        # "", "yield" or "stand"
    reply: str = ""
    voices: dict[str, list] = field(default_factory=dict)       # person -> ["by" or "against", their words]


@dataclass
class Word:
    month: int
    by: str
    to: str                 # a person, or "" for the whole hall
    text: str


@dataclass
class Deed:
    month: int
    kind: str
    text: str


@dataclass
class Call:
    """To arms, against a land that is not ours yet."""
    land: int
    by: str
    text: str


@dataclass
class Court:
    people: dict[str, Person] = field(default_factory=dict)
    officers: dict[int, str] = field(default_factory=dict)      # commander -> who leads them
    lands: dict[int, str] = field(default_factory=dict)         # province -> its noble
    won: dict[int, str] = field(default_factory=dict)           # province -> whose commander took it
    claims: list[Claim] = field(default_factory=list)
    settled: dict[int, int] = field(default_factory=dict)       # province -> the month its last claim was settled
    calls: list[Call] = field(default_factory=list)
    words: list[Word] = field(default_factory=list)
    deeds: list[Deed] = field(default_factory=list)
    orders: dict[str, list[dict]] = field(default_factory=dict)
    levies: list[list] = field(default_factory=list)            # who paid for whom last month: person, place, kind, number
    steward: dict = field(default_factory=dict)                 # what the steward remembers
    count: int = 0

    def of(self, who: str) -> list[int]:
        return sorted(n for n, p in self.officers.items() if p == who)

    def holds(self, who: str) -> list[int]:
        return sorted(n for n, p in self.lands.items() if p == who)

    def next(self) -> int:
        self.count += 1
        return self.count

    def save(self, file: Path) -> None:
        part = file.with_suffix(".part")
        part.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=1), "utf-8")
        part.replace(file)                                      # never half a file

    @classmethod
    def load(cls, file: Path) -> Court:
        d = json.loads(file.read_text("utf-8"))
        for name in ("officers", "lands", "won", "settled"):
            d[name] = {int(k): v for k, v in d.get(name, {}).items()}
        d["people"] = {k: Person(**v) for k, v in d["people"].items()}
        for name, kind in (("claims", Claim), ("words", Word), ("deeds", Deed), ("calls", Call)):
            d[name] = [kind(**v) for v in d.get(name, [])]
        return cls(**d)
