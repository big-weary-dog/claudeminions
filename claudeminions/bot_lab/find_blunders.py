"""Rules that find known kinds of blunder in a game written down by game_diary.py, so that nobody has to read for them again.

    warnings(game)          # everything they find, as a list of Warning

A warning is a question, not a verdict: an army may stand still for a good reason. To teach it a new kind, write a function here.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Callable, Iterator

from ..battles import unit_roles
from ..dominions import game_tables
from .game_diary import name, size, still, told

CROWD = 20                      # soldiers without a leader that are worth a word
LONG = 3                        # months of doing nothing that are too many


@dataclass(frozen=True)
class Warning:
    kind: str
    nation: int
    month: int
    text: str


RULES: dict[str, Callable[[list[dict], int], Iterator[str]]] = {}


def rule(kind: str):
    """A rule gets a nation's months up to now, the number of the nation, and says what is wrong in the last of them."""
    def add(test):
        RULES[kind] = test
        return test
    return add


def warnings(game: dict) -> list[Warning]:
    return [Warning(kind, int(n), months[i]["month"], text) for n, months in game["nations"].items() for i in range(len(months))
            for kind, test in RULES.items() for text in test(months[:i + 1], int(n))]


def _soldier(c: dict) -> bool:
    return size(c["men"]) > 0


def _marches(s: dict, c: dict) -> bool:
    return bool(c["to"]) and c["order"] == "move" and str(c["to"]) not in s["lands"]


@rule("soldiers without a leader")
def _leaderless(months, me):
    for n, p in months[-1]["lands"].items():
        if size(p["idle"]) >= CROWD:
            yield f"{size(p['idle'])} at {n}"


@rule("undead or magical soldiers without a leader")
def _unled(months, me):
    for n, p in months[-1]["lands"].items():
        if p["odd"] >= CROWD:
            yield f"{p['odd']} at {n}"


@rule("army stands still")
def _still(months, me):
    for c in months[-1]["heads"]:
        if size(c["men"]) >= 10 and still(months, len(months) - 1, c["id"]) >= LONG:
            yield f"{c['name']} with {size(c['men'])} at {c['at']}, {still(months, len(months) - 1, c['id'])} months"


@rule("army walks back and forth")
def _pacing(months, me):
    if len(months) < 3:
        return
    a, b, now = months[-3:]
    for c in now["heads"]:
        way = [next((x["at"] for x in s["heads"] if x["id"] == c["id"] and size(x["men"]) >= 8), 0) for s in (a, b)] + [c["at"]]
        if size(c["men"]) >= 8 and way[0] == way[2] != way[1] and way[1] and not any(x["at"] in way for s in (a, b) for x in s["battles"]):
            yield f"{c['name']} with {size(c['men'])}: {' '.join(map(str, way))}"


@rule("captain has nothing to do")
def _jobless(months, me):
    for c in months[-1]["heads"]:
        k = game_tables.kind(c["kind"])
        if not _soldier(c) and not c["god"] and not k.mage and k.leads >= 40 and still(months, len(months) - 1, c["id"]) >= LONG:
            yield f"{c['name']} ({k.name}) at {c['at']}, {c['order']}, {still(months, len(months) - 1, c['id'])} months"


@rule("captain used as a scout")
def _hidden(months, me):
    for c in months[-1]["heads"]:
        k = game_tables.kind(c["kind"])
        if not _soldier(c) and not k.mage and k.leads >= 40 and (c["order"] in ("hide", "sneak") or str(c["at"]) not in months[-1]["lands"]):
            yield f"{c['name']} ({k.name}) at {c['at']}"


@rule("mage has nothing to do")
def _lazy(months, me):
    for c in months[-1]["heads"]:
        if game_tables.kind(c["kind"]).mage and not c["god"] and not _soldier(c) and still(months, len(months) - 1, c["id"]) >= LONG:
            yield f"{c['name']} ({name(c['kind'])}) at {c['at']}, {still(months, len(months) - 1, c['id'])} months"


@rule("gold lies around")
def _hoard(months, me):
    if len(months) > 1 and all(s["left"] - s["saving"] > max(400, 0.8 * s["income"]) for s in months[-2:]):
        yield f"{months[-1]['left']} left, income {months[-1]['income']}"


@rule("gems lie around")
def _gems(months, me):
    if (total := sum(n for p, n in months[-1]["gems left"].items() if p != "blood")) >= 60:
        yield f"{total} gems"


@rule("unrest")
def _unrest(months, me):
    for n, p in months[-1]["lands"].items():
        if p["unrest"] >= 40:
            yield f"{p['unrest']} at {n}{' with a fort' if p['fort'] else ''}"


@rule("throne not claimed")
def _throne(months, me):
    for n, p in months[-1]["lands"].items():
        if p["throne"] and len(months) > 3 and all(p2 and p2["throne"] for s in months[-4:] for p2 in [s["lands"].get(n)]) and (months[-1]["score"].get("points", 0) == 0):
            yield f"{n}, held for more than three months"


@rule("capital left open")
def _open(months, me):
    s = months[-1]
    if (home := s["lands"].get(str(s["home"]))) and (near := [n for n in home["next"] if (s["beside"].get(str(n), {}).get("holder") or 0) > 4 and (s["beside"][str(n)]["seen"] or 0) >= 15]):
        men = sum(size(c["men"]) for c in s["heads"] if c["at"] == s["home"] and not _marches(s, c)) + size(home["idle"]) + home["defence"]
        if men < 0.7 * max(s["beside"][str(n)]["seen"] for n in near):
            yield f"{men} men and defence against {max(s['beside'][str(n)]['seen'] for n in near)} at {near}"


@rule("capital lost")
def _fallen(months, me):
    if len(months) > 1 and str(months[-1]["home"]) not in months[-1]["lands"] and str(months[-2]["home"]) in months[-2]["lands"]:
        yield "gone this month"


@rule("wounded leader sent to fight")
def _wounded(months, me):
    for c in months[-1]["heads"]:
        full = game_tables.kind(c["kind"]).health
        if _marches(months[-1], c) and (c["health"] < 0.6 * full or "diseased" in c["wounds"]):
            yield f"{c['name']}, {c['health']}/{full}, {', '.join(c['wounds']) or 'no lasting wound'}"


@rule("sick soldiers")
def _sick(months, me):
    for c in months[-1]["heads"]:
        if c["sick"] >= 5:
            yield f"{c['sick']} of {size(c['men'])} with {c['name']} at {c['at']}"


@rule("mage leads soldiers")
def _bookish(months, me):
    for c in months[-1]["heads"]:
        if game_tables.kind(c["kind"]).mage and size(c["men"]) >= 4 and not c["god"]:
            yield f"{c['name']} ({name(c['kind'])}) with {size(c['men'])} at {c['at']}"


@rule("weak attack")
def _weak(months, me):
    for n, a in months[-1]["attacks"].items():
        if 0 < a["odds"] < 0.7:
            yield f"{n} at odds {a['odds']}"


@rule("part of an army goes alone")
def _alone(months, me):
    s = months[-1]
    for n in s["attacks"]:
        for at in {c["at"] for c in s["heads"] if c["to"] == int(n) and _soldier(c)}:
            go = sum(size(c["men"]) for c in s["heads"] if c["at"] == at and c["to"] == int(n))
            rest = sum(size(c["men"]) for c in s["heads"] if c["at"] == at and c["to"] != int(n))
            if rest > go and any(b["at"] == int(n) and b["winner"] != me for b in s["battles"]):
                yield f"{go} went to {n} from {at} and lost, {rest} others did not"


@rule("lost with good odds")
def _surprise(months, me):
    for b in months[-1]["battles"]:
        if b["attacker"] == me and b["winner"] != me and (b["odds"] or 0) >= 1.5:
            yield told(b, me)


@rule("same land attacked in vain again")
def _again(months, me):
    past = Counter(b["at"] for s in months[:-1] for b in s["battles"] if b["attacker"] == me and b["winner"] != me)
    for b in months[-1]["battles"]:
        if b["attacker"] == me and b["winner"] != me and past[b["at"]]:
            yield f"{b['at']} for the {past[b['at']] + 1}. time"


@rule("nobody attacks although strong enough")
def _lazy_war(months, me):
    s = months[-1]
    if not s["attacks"] and (best := max((p["odds"] for p in s["beside"].values() if (p["holder"] or 0) <= 4), default=0)) >= 1.5:
        yield f"odds {best} next door"


@rule("fort left unfinished")
def _ruin(months, me):
    for n, p in months[-1]["lands"].items():
        if p["building"] and not any(c["at"] == int(n) and c["order"] == "build fort" for c in months[-1]["heads"]):
            yield f"{n}, {p['months']} months of work done"


@rule("prophet does nothing but hide")
def _hermit(months, me):
    for c in months[-1]["heads"]:
        if c["id"] == months[-1]["prophet"] and c["order"] == "hide" and still(months, len(months) - 1, c["id"]) >= LONG:
            yield f"{c['name']} ({name(c['kind'])}) at {c['at']}, {still(months, len(months) - 1, c['id'])} months"


@rule("scout sits in our own land")
def _homebody(months, me):
    for c in months[-1]["heads"]:
        if c["order"] == "hide" and str(c["at"]) in months[-1]["lands"] and c["id"] != months[-1]["prophet"] and still(months, len(months) - 1, c["id"]) >= LONG:
            yield f"{c['name']} ({name(c['kind'])}) at {c['at']}, {still(months, len(months) - 1, c['id'])} months"


@rule("hired where nobody stays to lead")
def _orphans(months, me):
    for n, p in months[-1]["lands"].items():
        stay = any(c["at"] == int(n) and c["order"] != "move" and game_tables.kind(c["kind"]).leads >= 40 for c in months[-1]["heads"])
        if size(p["troops"]) >= 5 and not p["fort"] and not p["heads"] and not stay:
            yield f"{size(p['troops'])} at {n}, {size(p['idle'])} there without a leader already"


@rule("laboratory that trains nobody")
def _empty_lab(months, me):
    for n, p in months[-1]["lands"].items():
        old = [s["lands"].get(n) for s in months[-4:]]
        if p["lab"] and not p["fort"] and len(old) == 4 and all(x and x["lab"] and not any(game_tables.kind(k).mage for k in x["heads"]) for x in old):
            yield f"{n}, no mage hired for four months"


@rule("open land of a rival ignored")
def _shy(months, me):
    s = months[-1]
    if not s["attacks"] and (rows := [n for n, p in s["beside"].items() if (p["holder"] or 0) > 4 and p["odds"] >= 3]):
        yield f"odds {max(s['beside'][n]['odds'] for n in rows)} at {', '.join(rows)}"


@rule("no fort hires")
def _nobody(months, me):
    for n, p in months[-1]["lands"].items():
        if p["fort"] and p["holder"] == me and not p["troops"] and not p["heads"] and months[-1]["left"] > 100:
            yield f"{n}, {months[-1]['left']} gold left, unrest {p['unrest']}"


@rule("shooters in front")
def _order_of_battle(months, me):
    for c in months[-1]["heads"]:
        place = {part: q["x"] for q in c["squads"] for part in [unit_roles.role(int(max(q["men"], key=q["men"].get)))]}
        if _marches(months[-1], c) and "shoot" in place and "line" in place and place["shoot"] >= place["line"]:
            yield f"{c['name']} at {c['at']}: archers at {place['shoot']}, infantry at {place['line']}"


@rule("order not carried out")
def _dropped(months, me):
    if len(months) < 2:
        return
    old, now = months[-2:]
    where = {c["id"]: c["at"] for c in now["heads"]}
    for c in old["heads"]:
        if c["order"] in ("move", "hide") and c["to"] and where.get(c["id"]) == c["at"] != c["to"] and not any(b["at"] in (c["at"], c["to"]) for b in old["battles"]):
            yield f"{c['name']} is still at {c['at']} and was told to go to {c['to']}"


@rule("order refused")
def _refused(months, me):
    for line in months[-1]["refused"]:
        yield line[:160]
