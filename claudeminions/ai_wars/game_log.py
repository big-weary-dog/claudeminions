"""Reading what the game writes down: its score page and its debug log.

Both are plain text the game produces on request (``--scoredump`` and ``-d``). The
saved game itself is never opened. The score page is the game's own count. Who owns
each province is not in it, so ownership is rebuilt from the battles in the log and
checked against the score page every turn.
"""
from __future__ import annotations

import html
import re
from dataclasses import asdict, dataclass, field

NOBODY = 0                      # independents, monsters, unclaimed land
FIRST_NATION = 5                # lower ids are independents and special monsters
TABLES = {"Provinces": "provinces", "Forts": "forts", "Income": "income", "Gem Income": "gems",
          "Research": "research", "Dominion": "dominion", "Army Size": "army", "Victory Points": "throne_points"}

FIGHT = re.compile(r"\s*(-?\d+) vs (-?\d+) in lnr (\d+) \(castlemode (\d+)\)")
FIELD = re.compile(r"initbattle lnr(\d+) .*?castlemode(\d+) fort(\d+) landowner(-?\d+)")
WINNER = re.compile(r"_+ the winner is (-?\d+)")
MOVE = re.compile(r"\s*friendly move: (.+?) \(unr \d+, hp -?\d+, lnr \d+\) moving from \d+ to (\d+)")
UNIT = re.compile(r"(?:^|: |landowner )([A-Z][^:()]*? the [^:()]+?) \(unr \d+, hp -?\d+, lnr (\d+)\)")
CLAIMS = re.compile(r"(.+) claiming a throne$")
CLAIMED = re.compile(r"msg to -?\d+: '(.+) has claimed (.+?) in the name of ")
LAPSED = re.compile(r"\s*throne in (\d+) declaimed")
STORM = 1                       # castlemode 1: storming a fort whose land the attacker already holds


@dataclass
class Event:
    kind: str                   # battle, throne, throne_lost, eliminated
    province: int | None        # numbered as in the map file, extra planes counted on from the surface
    nations: list[int]          # winner first for battles; independents are left out
    text: str = ""
    winner: int = NOBODY
    loser: int = NOBODY
    changed_hands: bool = False
    place: str = ""


@dataclass
class Turn:
    turn: int
    stats: dict[int, dict[str, int]]              # nation -> the game's own numbers
    changes: list[tuple[int, int]] = field(default_factory=list)      # (province, new nation)
    events: list[Event] = field(default_factory=list)
    mismatch: dict[int, int] = field(default_factory=dict)            # nation -> ours minus the game's count
    seconds: float = 0.0
    from_save: bool = False                       # owners read from the arena's own save, not rebuilt from battles

    @classmethod
    def from_dict(cls, d: dict) -> "Turn":
        return cls(d["turn"], {int(k): v for k, v in d["stats"].items()}, [tuple(c) for c in d["changes"]],
                   [Event(**e) for e in d["events"]], {int(k): v for k, v in d["mismatch"].items()}, d["seconds"],
                   d.get("from_save", False))


@dataclass
class GameLog:
    map_name: str
    nations: list[int]                            # by start, in the map's #start order
    starts: list[int]                             # the province of each
    names: dict[int, str]
    turns: list[Turn] = field(default_factory=list)
    seed: int = 0
    seconds: float = 0.0
    stopped: str = ""                             # why the game ended early, if it did
    settings: dict = field(default_factory=dict)

    @property
    def matched(self) -> int:
        """Turns whose ownership adds up to the game's own province counts."""
        return sum(not t.mismatch for t in self.turns)

    @property
    def exact(self) -> bool:
        """Every turn's owners came from the save and agree with the game's own totals."""
        return bool(self.turns) and all(t.from_save and not t.mismatch for t in self.turns)

    def series(self, nation: int, stat: str) -> list[int]:
        return [t.stats[nation][stat] for t in self.turns]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "GameLog":
        d = dict(d, names={int(k): v for k, v in d["names"].items()}, turns=[Turn.from_dict(t) for t in d["turns"]])
        return cls(**d)


def read_scores(page: str, ids: dict[str, int]) -> tuple[int, dict[int, dict[str, int]]]:
    """(turn, {nation: numbers}) from scores.html. *ids* maps the nation names we expect."""
    m = re.search(r"Scores, .*? turn (\d+)", page)
    if not m:
        raise ValueError("The game's score page has no turn number.")
    out: dict[int, dict[str, int]] = {n: dict.fromkeys(TABLES.values(), 0) for n in ids.values()}
    seen = set()
    for title, body in re.findall(r"<h4>(.*?)</h4>(.*?)</table>", page, re.S):
        if (key := TABLES.get(html.unescape(title))) is None:
            continue
        seen.add(key)
        for name, value in re.findall(r"<td>([^<]*)</td>\s*<td>(-?\d+)</td>", body):
            if (n := ids.get(html.unescape(name))) is not None:
                out[n][key] = int(value)
    if missing := set(TABLES.values()) - seen:
        raise ValueError(f"The game's score page lacks {', '.join(sorted(missing))}.")
    return int(m.group(1)), out


class Tracker:
    """Follows who owns what from one turn's log to the next."""

    def __init__(self, capitals: dict[int, int], names: dict[int, str], places: dict[int, str]):
        self.owner = dict(capitals)               # province -> nation
        self.names, self.places = names, places
        self.capitals = {p: n for p, n in capitals.items()}
        self.seen: dict[str, int] = {}            # commander -> last known province
        self.last_stats: dict[int, dict[str, int]] = {}

    def place(self, province: int) -> str:
        if (n := self.capitals.get(province)) is not None:
            return f"{self.names[n]}'s capital"
        return self.places.get(province, f"province {province}")

    def side(self, nation: int) -> str:
        return self.names.get(nation, "independents")

    def _give(self, province: int, nation: int, changes: dict[int, int]) -> None:
        nation = nation if nation >= FIRST_NATION else NOBODY
        if self.owner.get(province, NOBODY) != nation:
            self.owner[province] = changes[province] = nation

    def read(self, log: str, turn: int, stats: dict[int, dict[str, int]], saved: dict[int, int] | None = None) -> Turn:
        """*saved* is ownership read from the save; it settles anything the battles leave out."""
        changes: dict[int, int] = {}
        before = dict(self.owner)
        events: list[Event] = []
        fight: tuple[int, int, int, int] | None = None
        for line in log.splitlines():
            if m := FIGHT.match(line):
                fight = tuple(int(x) for x in m.groups())           # attacker, defender, province, mode
            elif m := FIELD.match(line):
                if province := int(m[1]):
                    self._give(province, int(m[4]), changes)        # the log says whose land this is: trust it
            elif m := WINNER.match(line):
                if fight and fight[2]:                              # province 0 is an assassination, not a battle
                    events += self._battle(*fight, int(m[1]), changes)
                fight = None
            elif m := MOVE.match(line):
                self.seen[m[1]] = int(m[2])
            elif m := CLAIMED.match(line):
                events.append(self._claim(m[1], m[2], stats))
            elif m := LAPSED.match(line):
                p = int(m[1])
                events.append(Event("throne_lost", p, [], f"The throne at {self.place(p)} no longer answers to anyone."))
            elif m := UNIT.search(line):
                self.seen[m[1]] = int(m[2])
        for province, nation in (saved or {}).items():
            self._give(province, nation, changes)
        for n, s in stats.items():
            if self.last_stats.get(n, {"provinces": 1})["provinces"] and not s["provinces"] and not s["forts"]:
                events.append(Event("eliminated", None, [n], f"{self.names[n]} lost their last province."))
        self.last_stats = stats
        held = dict.fromkeys(stats, 0)
        for n in self.owner.values():
            if n in held:
                held[n] += 1
        net = [(p, n) for p, n in changes.items() if before.get(p, NOBODY) != n]
        wrong = {n: held[n] - s["provinces"] for n, s in stats.items() if held[n] != s["provinces"]}
        return Turn(turn, stats, net, events, wrong, from_save=saved is not None)

    def _battle(self, attacker: int, defender: int, province: int, mode: int, winner: int, changes) -> list[Event]:
        owner = self.owner.get(province, NOBODY)
        if winner in (attacker, defender) and not (mode == STORM and winner == defender):
            self._give(province, winner, changes)
        now = self.owner.get(province, NOBODY)
        a, d = (x if x >= FIRST_NATION else NOBODY for x in (attacker, defender))
        if a == d:
            return []                                               # independents among themselves
        w = winner if winner >= FIRST_NATION else NOBODY
        lost = d if w == a else a
        place = self.place(province)
        if winner not in (attacker, defender):
            text = f"{self.side(a)} and {self.side(d)} fought at {place} and neither side won."
        elif mode == STORM:
            text = f"{self.side(a)} stormed the fort at {place}." if w == a else f"{self.side(d)} held the fort at {place} against {self.side(a)}."
        elif w == a:
            text = f"{self.side(a)} took {place} from {self.side(d)}." if now != owner else f"{self.side(a)} beat {self.side(d)} at {place}."
        else:
            text = f"{self.side(d)} held {place} against {self.side(a)}."
        text = text[0].upper() + text[1:]
        return [Event("battle", province, [n for n in (w, lost) if n], text, w, lost, now != owner, place)]

    def _claim(self, who: str, throne: str, stats: dict[int, dict[str, int]]) -> Event:
        """The log names the commander, not the nation: find both from where they stand, or from the points."""
        province = self.seen.get(who)
        nation = self.owner.get(province, NOBODY) if province else NOBODY
        gained = [n for n, s in stats.items() if self.last_stats
                  and s["throne_points"] > self.last_stats.get(n, s)["throne_points"]]
        if nation not in gained:
            province, nation = None, gained[0] if len(gained) == 1 else NOBODY
        where = f" at {self.place(province)}" if province else ""
        claimer = self.names.get(nation, who)
        return Event("throne", province, [nation] if nation else [], f"{claimer} claimed {throne}{where}.", nation)
