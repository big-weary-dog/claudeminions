"""One measured game: our bot plays every nation, each with settings of its own, and everything that explains the result is noted.

Used by scripts/measure_expansion.py, which compares two versions of the bot, and by scripts/tune_bot.py, which searches for better settings.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from ..battles.battle_log import SCENERY, Battle
from ..bot.bot_player import Bot
from ..bot.decisions import win_chances
from ..bot.decisions.temperament import STEWARD, tuned
from ..bot.questions import commander_skills, land_production, recruitable_units, situation
from ..dominions import game_tables, pretender, run_game
from ..dominions.hosted_game import Ground, Match
from . import soldier_trace

# Middle Age nations on land that recruit their armies, a third of them in each game
NATIONS = [[60, 80, 57, 50, 52, 61], [56, 62, 63, 64, 69, 73], [68, 70, 71, 75, 76, 81]]
# By lands after a year in 24 earlier games. We judge ourselves by the first group; the second is hard to play. Fixed, so that runs compare.
LEADERS = (70, 80, 60, 81, 52, 57, 64, 69, 62)
HARD = (61, 56, 76, 50, 71, 63)
IDLE = ("no army", "no free land beside us", "army too weak", "strong enough, but stayed")
STANDARD = {"mercenaries": "none"}      # how the test games differ from the usual bot, unless their settings say otherwise
GOD = "imprisoned"      # whom all nations get in a test game: he sleeps through the first year, so nobody expands with his help
# Runs up to 27 December began with awake gods in the climate of the god that was saved, Heat 3 for all. Their kept first turns: {map: name}
AWAKE_STARTS = {"95669b2a": "27e73783", "35e6312d": "5dc422e0", "11f9d8a9": "3a45b485", "74a8916d": "318b51ea", "e2f60ba4": "7222f0dc",
                "37bed3f5": "e616c057", "8e1d0f8e": "4cc51a80", "f6a71d2b": "3b4fb6db", "6cb307a2": "9cf83949"}
ARMY = 4                # soldiers that make an army, as `commander_skills.armies(view, 4)` counts one: fewer dying is no lost army
LOSSES = ("soldiers lost", "commanders lost", "armies lost")


def nations(world: Path, seed: int) -> list[int]:
    """Who plays on this map with this seed. Each map sees all of them in turn. Nations that the map gives a
    start of their own always play; the others fill the starts that are left."""
    own = list(dict.fromkeys(map(int, re.findall(r"^#specstart (\d+) ", (world / f"{world.name}.map").read_text("latin-1"), re.M))))
    group = NATIONS[(sum(world.name.encode()) + seed) % len(NATIONS)]
    return [*own, *(n for n in group if n not in own)][:Ground.read(world).starts]


def spent(given: list[dict], built: int = 0) -> dict[str, int]:
    """Where a month's gold went. What was called off again counts as well, so it can be a little too much. *built* is the gold for buildings."""
    out = dict.fromkeys(("soldiers", "captains", "mages", "mercenaries", "buildings"), 0)
    for a in given:
        if a["do"] == "hire":
            out["soldiers"] += sum(game_tables.gold(int(k)) * n for k, n in a.get("troops", {}).items())
            for k, n in a.get("commanders", {}).items():
                out["mages" if game_tables.kind(int(k)).mage else "captains"] += game_tables.gold(int(k), True) * n
        elif a["do"] == "bid":
            out["mercenaries"] += a["gold"]
    return out | {"buildings": built}


def _attacks(view, bot: Bot) -> dict[int, dict]:
    """The lands attacked this month, with the odds we believed in and what the scouts said about them."""
    sent = defaultdict(set)
    for a in bot.month.given:
        if a["do"] == "move" and a["to"] not in view.mine:
            sent[a["to"]].add(a["who"])
    out = {}
    for land, who in sent.items():
        team = [c for c in view.orders.commanders if c.number in who]
        t = win_chances.target(bot.month, team, land) if team else None
        seen = view.reports[land].scouted if land in view.reports else None
        out[land] = {"odds": round(t.odds, 2) if t else 0, "seen": seen.units if seen else 0,
                     "likely": round(view.averages.get(land, 0), 1), "unsure": round(view.unsure.get(land, 0), 3), "counted": land in view.counted,
                     "kinds": [game_tables.kind(k).name for k in seen.kinds] if seen else []}
    return out


def _kinds(b, ours: bool) -> dict[str, int]:
    """How many of each type an attacker brought, or met."""
    return dict(Counter(str(u.kind) for u in b.units if (u.owner == b.attacker) == ours))


def _fell(b) -> dict[str, int]:
    """How many of the attacker's soldiers died, by the name of their type."""
    return {name: n for (name, whose), n in b.fallen().items() if whose == "attacker"}


def _chiefs(b) -> list[int]:
    """The types of the defender's commanders, who are in *_kinds* as well. The turn file lists commanders by themselves."""
    return sorted(c.unit.kind for c in b.leaders if c.unit.owner != b.attacker)


def lost(battles: list[Battle], nation: int) -> dict[str, int]:
    """What a nation lost in one month's battles, attacking or defending. Province defence is not counted as soldiers. An army
    is lost whole when not one of the soldiers it brought is left. Where the game's list of who took part could not be matched
    to a battle, only the soldiers can be told."""
    out = dict.fromkeys(LOSSES, 0)
    for b in (b for b in battles if nation in b.sides):
        side = "attacker" if nation == b.attacker else "defender"
        dead = {number: name for r in b.rounds for name, number, *_ in r.deaths if not SCENERY.search(name) and b.whose(name, number) == side}
        heads = {c.unit.number for c in b.leaders if c.unit.owner == nation}
        soldiers = {u.number for u in b.units if u.owner == nation} - heads
        out["commanders lost"] += len(heads & set(dead))
        out["soldiers lost"] += sum(number not in heads and not (side == "defender" and name in b.guards) for number, name in dead.items())
        out["armies lost"] += len(soldiers) >= ARMY and soldiers <= set(dead)
    return out


def _idle(view, bot: Bot) -> str:
    """Why nobody attacked this month."""
    free = [n for m in view.mine for n in view.near(m) if n not in view.mine and (view.holders.get(n) or 0) <= 4]
    teams = commander_skills.armies(view, 4)
    if not teams or not free:
        return IDLE[0] if not teams else IDLE[1]
    odds = [t.odds for team in teams for m in view.mine for t in win_chances.targets(bot.month, team, m)
            if (t.holder or 0) <= 4]
    return IDLE[2] if max(odds, default=0) < bot.nerve else IDLE[3]


def _ring(view) -> set[int]:
    """The lands next to the capital that an army could ever walk to."""
    return set(view.links.get(view.home, [])) - view.blocked


def _home(view) -> dict[str, int]:
    """For the scoreboard: how much of the capital's circle is ours, and what the capital could raise this month and did not."""
    ring = _ring(view)
    out = {"circle": len(ring), "circle owned": len(ring & view.mine)}
    if view.home in view.mine:
        have = land_production.means(view, view.home)
        free = land_production.left(view, view.home, have)
        out |= {"home arms": round(have.arms), "arms free": max(0, round(free.arms)),
                "home points": round(have.points), "points free": max(0, round(free.points))}
    return out


def sides(who: list[int], a: dict, b: dict, swapped: bool = False) -> dict[int, dict]:
    """Settings for a game in which every other nation plays *a* and the rest *b*. In the *swapped* one each has the other."""
    return {n: a if (i % 2 == 0) != swapped else b for i, n in enumerate(who)}


def sorted_out(first: dict, swapped: dict) -> tuple[dict, dict]:
    """The two games of `sides` from the same start, put together again as one game where all played *a* and one where all played *b*."""
    who = [int(n) for n in first["curves"]]

    def one(home: dict[int, dict]) -> dict:
        """*home* says in which of the games each nation played these settings."""
        mine = {key: [x for one_of in (first, swapped) for x in one_of.get(key, []) if home[x["nation"]] is one_of]
                for key in ("rows", "fights", "trace", "gaps")}
        return {"map": first["map"], "seed": first["seed"], "start": first.get("start"), **{key: {str(n): home[n][key][str(n)] for n in who} for key in ("settings", "curves")}, **mine,
                "stopped": first["stopped"] or swapped["stopped"], "seconds": first["seconds"] + swapped["seconds"]}
    return one(sides(who, first, swapped)), one(sides(who, first, swapped, True))


def kept_start(world: Path, seed: int, god: str = GOD) -> Path:
    """Where the first turn on this map with this seed and this god is kept. A changed map or other scales give a new one."""
    ground = (world / f"{world.name}.map").read_bytes()
    made_of = f"{god}_{hashlib.sha256(ground + repr(pretender.GODS[god]).encode()).hexdigest()[:8]}"
    if god == "awake":
        made_of = AWAKE_STARTS.get(hashlib.sha256(ground).hexdigest()[:8], made_of)
    return world.parent.with_name("starts") / f"{world.name}_{seed}_{made_of}.zip"


def begin(world: Path, seed: int, folder: Path, god: str = GOD) -> Match:
    """The first turn on this map with this seed, laid out in *folder*. The game draws homes, independents and sites anew for every
    game it makes, so two versions of the bot can only be compared from one and the same first turn. It is made once and kept, packed
    and without the map, in "starts" beside the folder of maps. Another folder or computer that makes its own gets other homes."""
    kept = kept_start(world, seed, god)
    if not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="new_", ignore_cleanup_errors=True) as place:
            made = Match.create(Path(place) / "game", world, nations(world, seed), seed=seed, god=god)
            whole = kept.with_name(f"{kept.stem}.{os.getpid()}")
            with zipfile.ZipFile(whole, "w", zipfile.ZIP_DEFLATED) as pack:
                for file in [made.folder / "match.json", *(f for f in (made.folder / "savedgames").rglob("*") if f.is_file())]:
                    pack.write(file, file.relative_to(made.folder))
        if kept.exists():                                       # another worker was quicker; then theirs is the one
            whole.unlink()
        else:
            whole.replace(kept)
    run_game.make_profile(folder)
    shutil.copytree(world, folder / "maps" / world.name)
    with zipfile.ZipFile(kept) as pack:
        pack.extractall(folder)
    return Match.open(folder)


def play(world: Path, seed: int, months: int, settings: dict[int, dict], folder: Path | None = None, traced: bool = False, god: str = GOD) -> dict:
    """*settings* gives the knobs and parts of each nation that differ from the usual ones. With *traced*, "trace" says what every party did and why.
    A turn that cannot be read ends the game and is noted in "gaps": such a game must not be counted."""
    began, rows, fights, stopped, tracks, gaps, month = time.time(), [], [], "", [], [], 0
    who = nations(world, seed)
    with tempfile.TemporaryDirectory(prefix="trial_", dir=folder, ignore_cleanup_errors=True) as place:
        match = begin(world, seed, Path(place) / "game", god)
        match.dice = f"{world.name} {seed}"
        start = hashlib.sha256(kept_start(world, seed, god).read_bytes()).hexdigest()[:12]
        bots = {n: Bot(tuned(STEWARD, STANDARD | settings.get(n, {})), seed + n, {}) for n in who}
        watches = {n: soldier_trace.Watch() for n in who if traced}
        for _ in range(months):
            going = {}
            views = {n: match.look(n, month) for n in who}
            gaps += [{"nation": n, "month": month or 1, "why": why} for n, (_, why) in views.items() if why]
            if gaps:
                break
            for n, bot in bots.items():
                view = views[n][0]
                if view is None:
                    continue
                f, gold = view.orders, view.orders.gold
                bot.turn(view)
                sent = _attacks(view, bot)
                going |= {(n, land): told for land, told in sent.items()}
                armies = [len(f.army(c)) for c in f.commanders if f.army(c)]
                rows.append({"nation": n, "month": f.turn, "lands": len(view.mine), "army": sum(armies), "parties": sum(a >= 12 for a in armies),
                             "attacks": len(sent), **spent(bot.month.given, bot.month.built), "gold": gold, "left": f.gold,
                             "kept": min(f.gold, bot.month.saving), "unspent": bot.month.unspent,
                             "forts": sum(bool(view.reports[x].fort or view.reports[x].building) for x in view.mine),
                             "silent forts": len(recruitable_units.silent_forts(view)),
                             "forts done": sum(bool(view.reports[x].fort) for x in view.mine),
                             "forts building": sum(bool(view.reports[x].building and not view.reports[x].fort) for x in view.mine),
                             "scholars": sum(game_tables.kind(c.unit.kind).mage for c in f.commanders), "research": sum(f.research.values()),
                             "waiting": sum(len(situation.idle_troops(view, x)) for x in view.mine), "idle": "" if sent else _idle(view, bot), **_home(view)})
                if traced:
                    tracks.append(watches[n].month(bot.month))
                match.save(view)
            done = match.host(replays=False)
            month = done.turn
            gaps += done.gaps
            if done.ended:
                stopped = f"month {done.turn - 1}: {done.ended}"
                break
            for n, bot in bots.items():
                bot.learn(n, done.battles)
            for r in rows:
                if r["month"] == done.turn - 1:
                    r.update(lost(done.battles, r["nation"]))
            for b in done.battles:
                if told := going.get((b.attacker, b.province)):
                    fights.append({"nation": b.attacker, "foe": b.defender, "won": b.winner == b.attacker, "sent": b.full_health["attacker"],
                                   "month": done.turn - 1, "land": b.province, "rounds": len(b.rounds), "slain": b.lost("defender"), "ours": _kinds(b, True), "theirs": _kinds(b, False), "chiefs": _chiefs(b),
                                   "fell": _fell(b), **told})
            if traced:
                soldier_trace.settle([t for t in tracks if t["month"] == done.turn - 1], done.battles, {n: match.look(n)[0] for n in who})
        ends = {n: match.look(n, 0 if gaps or stopped else month) for n in who}
        gaps += [{"nation": n, "month": month, "why": why} for n, (_, why) in ends.items() if why]
        last = {n: len(view.mine) if view else 0 for n, (view, _) in ends.items()}
        for r in rows:
            if r["month"] == months and (view := ends[r["nation"]][0]):
                r["end circle owned"] = len(_ring(view) & view.mine)
    if gaps and not stopped:
        stopped = f"month {gaps[0]['month']}: a turn could not be read"
    curves = {str(n): [r["lands"] for r in rows if r["nation"] == n] + [last[n]][:last[n]] for n in who}
    return {"map": world.name, "seed": seed, "start": start, "settings": {str(n): settings.get(n, {}) for n in who}, "curves": curves, "rows": rows, "fights": fights,
            "stopped": stopped, "gaps": gaps, **({"trace": tracks} if traced else {}), "seconds": round(time.time() - began)}
