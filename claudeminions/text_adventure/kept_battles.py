"""Battles as data for the page, and kept with the tale so that old ones can be looked at again."""
from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

from ..battles.battle_log import LEFT, RIGHT, SCENERY, Battle
from ..dominions import game_tables

KEEP = 36                   # months of battles
VERSION = 7


def data(b: Battle, me: int, nations: dict[int, str]) -> dict:
    """One battle: both sides, every sort of soldier, and every round."""
    called = lambda n: nations.get(n, "local guard" if n == 0 else f"nation {n}")                      # noqa: E731
    by_weapon, blows, kills = Counter(), Counter(), Counter()
    fallen, rounds, spells = b.fallen(), [], []

    def side_of(who: str, against: str = "") -> str:
        """Soldiers of one type can fight on both sides; then whoever they struck tells which these are."""
        both = len(b.told.get(who, ())) > 1 or sum(bool(b.start.get(s, {}).get(who)) for s in (LEFT, RIGHT)) > 1
        return {LEFT: RIGHT, RIGHT: LEFT}.get(against, "") if both else b.whose(who)

    for r in b.rounds:
        for (who, whom, how), n in r.strikes.items():
            blows[who, side_of(who, side_of(whom)), how] += n
        shots: Counter = Counter()
        for (who, whom), n in r.shots.items():
            shots[who] += n
            blows[who, side_of(who, side_of(whom)), "missiles"] += n
        cast = Counter(r.spells)
        for (who, what), n in cast.items():
            blows[who, side_of(who), what] += n
        lost: Counter = Counter()
        for name, number, who, how in r.deaths:
            if not SCENERY.search(name):
                side = b.whose(name, number)
                lost[name, side, who, how] += 1
                kills[who, side_of(who, side)] += 1
                by_weapon[who, side_of(who, side), how] += 1
        rounds.append({"n": r.number, "health": [r.health.get(LEFT, 0), r.health.get(RIGHT, 0)],
                       "strikes": sum(r.strikes.values()), "shots": sum(shots.values()),
                       "spells": [{"who": who, "what": what, "n": n} for (who, what), n in cast.most_common()],
                       "deaths": [{"who": name, "side": side, "by": who, "with": how, "n": n}
                                  for (name, side, who, how), n in lost.most_common()],
                       "broke": dict(Counter(r.broke)), "routed": r.routed})
    began = {(name, side): n for side in (LEFT, RIGHT) for name, n in b.start.get(side, {}).items()}
    units = [{"name": name, "side": side, "start": began.get((name, side)), "died": fallen[name, side], "ran": b.ran[name, side],
              "kills": kills[name, side], "guard": min(b.guards[name], began.get((name, side), 0)) if side == RIGHT else 0,
              "kind": _kind(name)}
             for name, side in dict.fromkeys([*began, *fallen, *b.ran]) if not SCENERY.search(name)]
    tools = [{"who": who, "side": side, "how": how, "used": blows[who, side, how], "kills": by_weapon[who, side, how]}
             for who, side, how in {*blows, *by_weapon} if how]
    mine = LEFT if b.attacker == me else RIGHT if b.defender == me else ""
    return {"version": VERSION, "province": b.province, "place": b.place, "attacker": called(b.attacker), "defender": called(b.defender),
            "mine": mine, "won": b.winner == me, "winner": LEFT if b.winner == b.attacker else RIGHT if b.winner == b.defender else "",
            "certain": b.certain, "health": [b.full_health.get(LEFT, 0), b.full_health.get(RIGHT, 0)],
            "start": [sum(b.start.get(s, {}).values()) if b.certain else None for s in (LEFT, RIGHT)], "lost": [b.lost(LEFT), b.lost(RIGHT)],
            "ran": [sum(n for (_, side), n in b.ran.items() if side == s) for s in (LEFT, RIGHT)], "guards": sum(b.guards.values()),
            "unclear": sum(n for (_, side), n in fallen.items() if not side), "units": units,
            "tools": sorted(tools, key=lambda t: (-t["kills"], -t["used"]))[:40], "rounds": rounds}


@lru_cache(maxsize=4000)
def _kind(name: str) -> int:
    """The number of a type, for its picture."""
    plain = name.split(" the ", 1)[-1]
    return next((k.number for k in game_tables.kinds() if k.name == plain), 0)


def keep(folder: Path, month: int, battles: list[dict], films: list[dict | None] = ()) -> None:
    if not battles:
        return
    home = Path(folder) / "battles"
    home.mkdir(exist_ok=True)
    for i, f in enumerate(films):
        battles[i]["film"] = bool(f)
        if f:
            (home / f"{month}-{i}.film").write_text(json.dumps(f, separators=(",", ":")), "utf-8")
    (home / f"{month}.json").write_text(json.dumps(battles), "utf-8")
    for old in months(folder)[KEEP:]:
        for file in [home / f"{old}.json", *home.glob(f"{old}-*.film")]:
            file.unlink()


def film(folder: Path, month: int, i: int) -> bytes:
    file = Path(folder) / "battles" / f"{int(month)}-{int(i)}.film"
    return file.read_bytes() if file.exists() else b"null"


def fresh(folder: Path, month: int) -> bool:
    """Whether a month's battles are kept the way they are told now."""
    return month in months(folder) and all(b.get("version") == VERSION for b in read(folder, month)["battles"])


def months(folder: Path) -> list[int]:
    """Months with battles, latest first."""
    return sorted((int(f.stem) for f in (Path(folder) / "battles").glob("*.json") if f.stem.isdigit()), reverse=True)


def read(folder: Path, month: int | None = None) -> dict:
    have = months(folder)
    month = month if month in have else have[0] if have else None
    return {"months": have, "month": month,
            "battles": json.loads((Path(folder) / "battles" / f"{month}.json").read_text("utf-8")) if month else []}
