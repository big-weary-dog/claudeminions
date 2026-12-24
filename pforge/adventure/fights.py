"""Battles as data for the page, and kept with the tale so that old ones can be looked at again."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from ..players.battle import LEFT, RIGHT, SCENERY, Battle

KEEP = 36                   # months of battles


def data(b: Battle, me: int, nations: dict[int, str]) -> dict:
    """One battle: both sides, every sort of soldier, and every round."""
    called = lambda n: nations.get(n, "local guard" if n == 0 else f"nation {n}")                      # noqa: E731
    kills, by_weapon, blows, arrows, spells = Counter(), Counter(), Counter(), Counter(), Counter()
    dead = b.deaths()
    for (who, how, _), n in b.kills().items():
        kills[who] += n
        by_weapon[who, how] += n
    rounds = []
    for r in b.rounds:
        arrow: Counter = Counter()
        for (who, _, how), n in r.strikes.items():
            blows[who, how] += n
        for (who, whom), n in r.shots.items():
            arrow[who] += n
            arrows[who, "missiles"] += n
        cast = Counter(r.spells)
        for (who, what), n in cast.items():
            spells[who, what] += n
        lost = Counter((name, who, how) for name, _, who, how in r.deaths if not SCENERY.search(name))
        rounds.append({"n": r.number, "health": [r.health.get(LEFT, 0), r.health.get(RIGHT, 0)],
                       "strikes": sum(r.strikes.values()), "shots": sum(arrow.values()),
                       "spells": [{"who": who, "what": what, "n": n} for (who, what), n in cast.most_common()],
                       "deaths": [{"who": name, "side": b.side.get(name, ""), "by": who, "with": how, "n": n}
                                  for (name, who, how), n in lost.most_common()],
                       "broke": dict(Counter(r.broke)), "routed": r.routed})
    names = [n for side in (LEFT, RIGHT) for n in b.start.get(side, {})] + list(b.side) + list(dead) + list(kills)
    units = []
    for name in dict.fromkeys(n for n in names if n and not SCENERY.search(n)):
        sides = [s for s in (LEFT, RIGHT) if b.start.get(s, {}).get(name)] or [b.side.get(name, "")]
        start = sum(b.start.get(s, {}).get(name, 0) for s in sides)
        if len(sides) > 1 and not dead[name]:           # nobody of either side died, so both can be told apart after all
            units += [{"name": name, "side": s, "start": b.start[s][name], "died": 0, "fled": 0, "kills": 0} for s in sides]
            continue
        units.append({"name": name, "side": sides[0] if len(sides) == 1 else "", "start": start or None, "died": dead[name],
                      "fled": b.fled.get(name, 0), "kills": kills[name]})
    tools = [{"who": who, "how": how, "used": blows[who, how] + arrows[who, how] + spells[who, how], "kills": by_weapon[who, how],
              "side": b.side.get(who, "")} for who, how in {*blows, *arrows, *spells, *by_weapon} if how]
    mine = "attacker" if b.attacker == me else "defender" if b.defender == me else ""
    return {"province": b.province, "place": b.place, "attacker": called(b.attacker), "defender": called(b.defender), "mine": mine,
            "won": b.winner == me, "winner": "attacker" if b.winner == b.attacker else "defender" if b.winner == b.defender else "",
            "certain": b.certain, "health": [b.full_health.get(LEFT, 0), b.full_health.get(RIGHT, 0)],
            "start": [sum(b.start.get(s, {}).values()) if b.start else None for s in (LEFT, RIGHT)], "lost": [b.lost(LEFT), b.lost(RIGHT)],
            "unclear": sum(n for name, n in dead.items() if not b.side.get(name)), "units": units,
            "tools": sorted(tools, key=lambda t: (-t["kills"], -t["used"]))[:40], "rounds": rounds}


def keep(folder: Path, month: int, battles: list[dict]) -> None:
    if not battles:
        return
    home = Path(folder) / "battles"
    home.mkdir(exist_ok=True)
    (home / f"{month}.json").write_text(json.dumps(battles), "utf-8")
    for old in months(folder)[KEEP:]:
        (home / f"{old}.json").unlink()


def months(folder: Path) -> list[int]:
    """Months with battles, latest first."""
    return sorted((int(f.stem) for f in (Path(folder) / "battles").glob("*.json") if f.stem.isdigit()), reverse=True)


def read(folder: Path, month: int | None = None) -> dict:
    have = months(folder)
    month = month if month in have else have[0] if have else None
    return {"months": have, "month": month,
            "battles": json.loads((Path(folder) / "battles" / f"{month}.json").read_text("utf-8")) if month else []}
