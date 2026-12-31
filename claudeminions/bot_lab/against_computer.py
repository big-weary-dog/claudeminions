"""Can the bot win a whole game against the game's own computer players?

    row = play(Path("out/mapnuke/nuke_a"), 60, 1, {}, level="normal", months=100, keep=Path("out/wars/a.zip"))
    row["result"]                   # "won", "lost", or "open" when the months ran out

One seat is ours, the game's players have the others, and whoever is left alone wins. The score graphs are on, for counting only: the bot does not
read them. Our bot starts wars, whatever its temper says. *settings* swaps parts of the bot or changes its numbers (docs/bot/trying-changes.md), so that each part can be tried with and without.
"""
from __future__ import annotations

import json
import shutil
import tempfile
import time
import zipfile
from collections import Counter
from pathlib import Path

from ..bot.bot_player import Bot
from ..bot.decisions.temperament import STEWARD, tuned
from ..dominions import game_tables
from ..dominions.hosted_game import Match

WAR = {"only_provoked": False}   # the steward of the text adventure waits until somebody comes for him: here that would be half a game
MEMORY = "memory.json"           # what the bot remembers, beside a game that was left
RIVAL = 4                       # nations up to this number are independents


def play(world: Path, nation: int, seed: int, settings: dict, level: str = "normal", months: int = 100, god: str = "awake", keep: Path | None = None,
         start: Path | None = None, leave: Path | None = None, luck: str = "") -> dict:
    """*keep* is a file for the turn of every month, to look into the game afterwards.
    The game draws homes and rivals anew whenever it makes a game, so to compare two bots play the first months once, *leave* the game in a folder
    that does not exist yet, and *start* both from there. *luck* names other dice for the months to come."""
    began, rows, result = time.time(), [], "open"
    with tempfile.TemporaryDirectory(prefix="war_", ignore_cleanup_errors=True) as place:
        if start:
            shutil.copytree(start, Path(place) / "game")
            match = Match.open(Path(place) / "game")
        else:
            match = Match.create(Path(place) / "game", world, [nation], level=level, scores=True, seed=seed, god=god)
        match.dice = f"{world.name} {seed} {luck}".strip()
        memory = json.loads((start / MEMORY).read_text("utf-8")) if start else {"month": 1, "bot": {}}
        bot, rivals = Bot(tuned(STEWARD, WAR | settings), seed + nation, memory["bot"]), match.about["rivals"]
        pack = zipfile.ZipFile(keep, "w", zipfile.ZIP_DEFLATED) if keep else None
        for month in range(memory["month"], months + 1):
            view, why = match.look(nation, month)
            if view is None:
                result = why or "lost"
                break
            if pack:
                pack.writestr(f"{month}.trn", match.turn_file(nation).read_bytes())
            rows.append(_row(view, rivals))
            if month > 2 and _beaten(rows[-1]):
                result = "won"
                break
            start = time.time()
            bot.turn(view)
            rows[-1]["thought"] = round(time.time() - start, 1)
            match.save(view)
            done = match.host(replays=False)
            bot.learn(nation, done.battles)
            rows[-1] |= {"hosted": done.seconds, "fights": [_fight(b, nation, {c.name for c in view.orders.commanders}) for b in done.battles]}
            if done.ended:
                result = "won" if _beaten(rows[-1]) else f"month {month}: {done.ended}"
                break
        if pack:
            pack.close()
        if leave and result == "open":
            shutil.copytree(Path(place) / "game", leave)
            (leave / MEMORY).write_text(json.dumps({"month": months + 1, "bot": bot.memory}), encoding="utf-8")
    return {"map": world.name, "nation": nation, "seed": seed, "level": level, "settings": settings, "god": god, "foes": rivals, "result": result,
            "rows": rows, "seconds": round(time.time() - began)}


def _beaten(row: dict) -> bool:
    """Whether no rival has a land or a fort left: one who is shut in his last fort holds no land, and lives."""
    return not any(row["rivals"].values()) and not any(row["their_forts"].values())


def _row(view, rivals: list[int]) -> dict:
    """How we stand, and how many lands everybody had last month."""
    f = view.orders
    last = {n: rows[-1] for n, rows in view.scores.items() if rows}
    return {"month": f.turn, "lands": len(view.mine), "rivals": {str(n): last[n].provinces if n in last and len(view.scores[n]) == len(view.scores.get(f.nation, ())) else 0 for n in rivals},
            "their_forts": {str(n): last[n].forts for n in rivals if n in last},
            "armies": {str(n): s.army for n, s in last.items()}, "incomes": {str(n): s.income for n, s in last.items()}, "studied": {str(n): s.research for n, s in last.items()},
            "gold": f.gold, "gems": sum(f.gems.values()), "soldiers": sum(len(f.army(c)) for c in f.commanders),
            "mages": sum(game_tables.kind(c.unit.kind).mage for c in f.commanders), "forts": sum(bool(view.reports[n].fort) for n in view.mine),
            "home": view.home in view.mine, "research": dict(f.research)}


def _fight(b, me: int, ours: set[str]) -> dict:
    foe = b.defender if b.attacker == me else b.attacker
    return {"land": b.province, "foe": foe if foe > RIVAL else 0, "ours": b.attacker == me, "won": b.winner == me, "cast": Counter(spell for r in b.rounds for who, spell in r.spells if who.split(" the ")[0] in ours),
            "we": b.full_health.get("attacker" if b.attacker == me else "defender", 0), "they": b.full_health.get("defender" if b.attacker == me else "attacker", 0)}
