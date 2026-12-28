"""The board of a real game, written down month by month so that a reader can look for blunders.

    game = play(world, seed, months)        # every nation-month as plain data: what the bot saw, and what it ordered
    page(game, nation, month)               # one of them in words
    overview(game)                          # the whole game on one page

The known kinds of blunder are found by themselves in find_blunders.py. Used by scripts/review_game.py. Averages hide blunders: a bug that
let nobody be hired in warm lands went unnoticed for months.
"""
from __future__ import annotations

import tempfile
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from ..bot.bot_player import Bot
from ..bot.decisions import win_chances
from ..bot.decisions.temperament import STEWARD, tuned
from ..bot.questions import commander_skills, land_production, recruitable_units, situation, unit_strength
from ..dominions import game_tables, order_codes
from ..dominions.hosted_game import Match
from . import measured_game

STRAY = {"defend", "hide"}      # orders that ask nobody to do anything


# what is written down

def heads(view) -> list[dict]:
    """Every commander with their army and orders."""
    f, god, out = view.orders, view.gods.get(view.orders.nation), []
    for c in f.commanders:
        if c.unit.province <= 0 or c.unit.health <= 0:          # the dead stay in the file
            continue
        kind, army = game_tables.kind(c.unit.kind), f.army(c)
        plan = f.battle_plan(c) if army else {}
        out.append({
            "id": c.number, "name": c.name, "kind": c.unit.kind, "at": c.unit.province, "order": situation.order_words(c),
            "to": c.target if c.order in (order_codes.MOVE, order_codes.HIDE) else 0, "men": dict(Counter(str(u.kind) for u in army)),
            "health": c.unit.health, "wounds": f.afflictions(c.unit), "sick": sum("diseased" in f.afflictions(u) for u in army),
            "worth": round(unit_strength.army(view, [c])), "leads": situation.leads(view, c), "magic": f.levels(c), "god": c.name == god,
            "squads": [{"men": dict(Counter(str(u.kind) for u in units)), **{k: plan["squads"][i][k] for k in ("order", "target", "x", "y")}}
                       for i, units in enumerate(f.squads(c)) if units] if army else []})
    return out


def lands(view) -> dict[str, dict]:
    """Our own provinces, with who waits there and what limits the recruits."""
    f, out = view.orders, {}
    for n in sorted(view.mine):
        now, queue = view.reports[n], f.provinces[n]
        have = land_production.means(view, n)
        rest, can = land_production.left(view, n, have), recruitable_units.hiring(view, n)
        out[str(n)] = {
            "name": view.names.get(n, ""), "fort": now.fort or 0, "holder": now.fort_holder, "building": now.building or 0, "months": now.months or 0,
            "lab": bool(now.lab), "temple": bool(now.temple), "throne": now.throne, "defence": f.facts(n)["defence"], "unrest": now.unrest or 0,
            "people": now.population or 0, "faith": (now.strength or 0) * (1 if now.faith == f.nation else -1), "resources": now.resources or 0,
            "idle": dict(Counter(str(u.kind) for u in situation.idle_troops(view, n))), "odd": len(situation.idle_troops(view, n, special=True)),
            "heads": [k for k, _ in queue.commanders], "troops": dict(Counter(str(k) for k, _ in queue.troops)),
            "means": [round(have.arms), round(have.points)], "rest": [round(rest.arms), round(rest.points)],
            "offers": [len(can["commanders"]), len(can["troops"])], "next": [m for m in view.near(n) if m not in view.mine]}
    return out


def beside(view, bot) -> dict[str, dict]:
    """The provinces next to ours, how strong they look, and the best odds that all our soldiers next door have together."""
    teams: dict[int, list] = defaultdict(list)
    for team in commander_skills.armies(view, 1):
        teams[team[0].unit.province] += team
    out: dict[str, dict] = {}
    for n in sorted({m for own in view.mine for m in view.near(own)} - set(view.mine)):
        now = view.reports[n]
        seen = now.scouted
        out[str(n)] = {"name": view.names.get(n, ""), "holder": view.holders.get(n), "seen": seen.units if seen else None, "likely": round(view.averages.get(n, 0)),
                       "kinds": [k for k in seen.kinds] if seen else [], "throne": now.throne, "fort": now.fort or 0, "odds": 0.0}
    for team in teams.values():
        for t in win_chances.targets(bot.month, team):
            if str(t.land) in out:
                out[str(t.land)]["odds"] = max(out[str(t.land)]["odds"], round(t.odds, 2))
    return out


def snapshot(view, bot: Bot, gold: int, before: dict[str, int]) -> dict:
    """One nation in one month, after the bot gave its orders. *gold* and the gems *before* are from the start of the month."""
    f, goal = view.orders, bot.memory.get("goal")
    rows = view.scores.get(f.nation)
    return {"month": f.turn, "gold": gold, "left": f.gold, "saving": bot.month.saving, "income": land_production.income(view), "score": asdict(rows[-1]) if rows else {},
            "gems": dict(before), "gems left": dict(f.gems), "research": dict(f.research), "studying": f.studying, "goal": goal,
            "spent": measured_game.spent(bot.month.given, bot.month.built), "home": view.home, "lands": lands(view), "beside": beside(view, bot), "heads": heads(view),
            "attacks": {str(k): v for k, v in measured_game._attacks(view, bot).items()}, "idle": measured_game._idle(view, bot), "notes": list(bot.month.notes),
            "claimed": list(bot.memory.get("claimed", [])), "foes": list(bot.memory.get("foes", [])), "prophet": bot.memory.get("prophet", 0),
            "news": [[x.sort, x.province, x.text[:300]] for x in view.news if x.sort not in (5,)], "items": list(f.treasury), "battles": [], "refused": []}


def fight(b, month: int, told: dict | None) -> dict:
    """A battle, as both sides can see it afterwards."""
    return {"month": month, "at": b.province, "attacker": b.attacker, "defender": b.defender, "won": b.winner == b.attacker, "winner": b.winner,
            "ours": measured_game._kinds(b, True), "theirs": measured_game._kinds(b, False), "guards": dict(b.guards), "lost": [b.lost("attacker"), b.lost("defender")],
            "rounds": len(b.rounds), "odds": told["odds"] if told else None, "seen": told["seen"] if told else None,
            "leaders": [[c.name, c.unit.kind, c.unit.owner] for c in b.leaders]}


def play(world: Path, seed: int, months: int, settings: dict | None = None, folder: Path | None = None, keep: Path | None = None, tell=lambda text, game: None) -> dict:
    """The same game as `measured_game.play`, written down in full. *keep* is a folder for the turn and order files, to look
    something up later. *tell* gets a line and the game so far after every month, so that a long game can be read while it lasts."""
    began, who, stopped = time.time(), measured_game.nations(world, seed), ""
    out: dict = {"map": world.name, "seed": seed, "nations": {str(n): [] for n in who}, "cheat": []}
    with tempfile.TemporaryDirectory(prefix="review_", dir=folder, ignore_cleanup_errors=True) as place:
        match = Match.create(Path(place) / "game", world, who, seed=seed, god="imprisoned")
        bots = {n: Bot(tuned(STEWARD, measured_game.STANDARD | (settings or {}).get(n, {})), seed + n, {}) for n in who}
        for _ in range(months):
            now = {}
            for n, bot in bots.items():
                view = match.view(n) if match.turn_file(n).exists() else None           # the game takes it away from who is wiped out
                if not view or not view.mine:
                    continue
                gold, gems = view.orders.gold, dict(view.orders.gems)
                bot.turn(view)
                now[n] = snapshot(view, bot, gold, gems)
                out["nations"][str(n)].append(now[n])
                match.save(view)
                if keep:
                    keep.mkdir(parents=True, exist_ok=True)
                    for file in (match.turn_file(n), match.order_file(n)):
                        (keep / f"{view.orders.turn:02}_{n}{file.suffix}").write_bytes(file.read_bytes())
            done = match.host(replays=False)
            if done.ended:
                stopped = f"month {done.turn - 1}: {done.ended}"
                break
            out["cheat"] += done.cheat
            for n, bot in bots.items():
                bot.learn(n, done.battles)
                if n in now:
                    now[n]["battles"] = [fight(b, done.turn - 1, now[n]["attacks"].get(str(b.province)) if b.attacker == n else None) for b in done.battles if n in b.sides]
                    now[n]["refused"] = done.refused.get(n, [])
            tell(f"{world.name} {seed} month {done.turn - 1}: " + ", ".join(f"{game_tables.nation(n).name} {len(s['lands'])}" for n, s in now.items()), out | {"last": {str(n): list(s["lands"]) for n, s in now.items()}, "stopped": "still playing"})
        out["last"] = {str(n): sorted(match.view(n).mine) if match.turn_file(n).exists() else [] for n in who}
    return out | {"stopped": stopped, "seconds": round(time.time() - began)}


# in words

def name(kind) -> str:
    return situation.kind_name(int(kind))


def _men(kinds: dict, most: int = 4) -> str:
    rows = sorted(kinds.items(), key=lambda x: -x[1])
    return ", ".join(f"{n} {name(k)}" for k, n in rows[:most]) + (f" and {sum(n for _, n in rows[most:])} more" if len(rows) > most else "")


def size(kinds: dict) -> int:
    return sum(kinds.values())


def still(months: list[dict], i: int, who: int) -> int:
    """For how many months a commander has now stayed in one place with nothing to do."""
    count, at = 0, None
    for s in reversed(months[:i + 1]):
        c = next((c for c in s["heads"] if c["id"] == who), None)
        if not c or c["order"] not in STRAY or at not in (None, c["at"]):
            break
        at, count = c["at"], count + 1
    return count


def told(b: dict, me: int) -> str:
    """A battle in one line."""
    ours, theirs = (b["ours"], b["theirs"]) if b["attacker"] == me else (b["theirs"], b["ours"])
    lost = b["lost"] if b["attacker"] == me else b["lost"][::-1]
    side = lambda units, count: f"{count} ({_men(units, 3)})" if count else "nobody on record"      # noqa: E731
    foe = situation.nation_name(b["defender"] if b["attacker"] == me else b["attacker"])
    return (f"{b['at']} {'WON' if b['winner'] == me else 'LOST'} {'attacking' if b['attacker'] == me else 'defending against'} {foe}"
            + (f" at odds {b['odds']}, {b['seen']} seen" if b.get("odds") is not None else "")
            + f": ours {side(ours, size(ours))}, theirs {side(theirs, size(theirs) + size(b['guards']))}, fell {lost[0]} to {lost[1]}")


def page(game: dict, nation: int, month: int) -> str:
    """A nation in one month, about 600 words at most. The numbers in front of places are the game's own."""
    months = game["nations"][str(nation)]
    i = next(i for i, s in enumerate(months) if s["month"] == month)
    s = months[i]
    gems = lambda g: " ".join(f"{p[:2]}{n}" for p, n in g.items() if n) or "none"                       # noqa: E731
    out = [f"{game_tables.nation(nation).name.upper()} ({nation}), month {month}, {game['map']} seed {game['seed']}. {len(s['lands'])} lands, home {s['home']}.",
           f"Gold {s['gold']}, left {s['left']}" + (f", saving for {s['saving']}" if s["saving"] else "") + f", income {s['income']}. Spent " + ", ".join(f"{k} {v}" for k, v in s["spent"].items() if v)
           + (f", defence {walls}" if (walls := s["gold"] - s["left"] - sum(s["spent"].values())) > 9 else "") + f". Gems {gems(s['gems'])}, left {gems(s['gems left'])}.",
           "Research " + " ".join(f"{k[:4]}{v}" for k, v in s["research"].items() if v) + f", studies {s['studying']} for {(s['goal'] or ['nothing'])[0] or 'its own sake'}. "
           + f"{sum(c['order'] == 'research' for c in s['heads'])} read of {sum(game_tables.kind(c['kind']).mage for c in s['heads'])} mages."
           + (f" Rivals at war: {', '.join(game_tables.nation(n).name for n in s['foes'])}." if s["foes"] else ""), "", "LANDS (d defence, u unrest)"]
    quiet = []
    for n, p in s["lands"].items():
        words = [w for w, yes in ((f"FORT{p['fort']}", p["fort"]), (f"fort in work, month {p['months']}", p["building"]), ("lab", p["lab"]), ("temple", p["temple"]), (f"throne{'' if int(n) in s['claimed'] else ' UNCLAIMED'}", p["throne"]),
                                  (f"u{p['unrest']}", p["unrest"] > 10), (f"besieged by {situation.nation_name(p['holder'])}", p["holder"] != nation)) if yes]
        if p["idle"]:
            words.append(f"no leader: {_men(p['idle'])}")
        if p["odd"]:
            words.append(f"{p['odd']} undead or magical without a leader")
        if p["heads"] or p["troops"]:
            scarce = "resources" if p["rest"][0] < 12 else "recruitment" if p["rest"][1] < 12 else "gold"
            words.append(f"hires {', '.join(name(k) for k in p['heads']) or 'no commander'}; {_men(p['troops']) or 'no soldiers'} (limit {scarce})")
        elif p["fort"]:
            words.append("HIRES NOBODY")
        if words:
            out.append(f"{n} {p['name']} d{p['defence']}: " + ", ".join(words))
        else:
            quiet.append(f"{n} d{p['defence']}")
    if quiet:
        out.append("Nothing at " + ", ".join(quiet))
    out += ["", "NEXT DOOR (odds of the best army that stands beside it)"]
    rows = sorted(s["beside"].items(), key=lambda x: (-x[1]["odds"], int(x[0])))
    for n, p in rows[:7]:
        out.append(f"{n} {situation.nation_name(p['holder']) if p['holder'] else 'free'}: " + (f"{p['seen']} seen, {', '.join(name(k) for k in p['kinds'][:3])}" if p["seen"] is not None else "unknown") + (f", odds {p['odds']}" if p["odds"] else "")
                   + (", THRONE" if p["throne"] else "") + (", fort" if p["fort"] else ""))
    if rows[7:]:
        out.append("Also " + ", ".join(f"{n}{'' if p['seen'] is None else ' ' + str(p['seen'])}{' ' + situation.nation_name(p['holder']) if (p['holder'] or 0) > 4 else ''}{' THRONE' if p['throne'] else ''}" for n, p in rows[7:]))
    out += ["", "COMMANDERS"]
    same: dict[str, list[str]] = defaultdict(list)
    for c in s["heads"]:
        kind, long = game_tables.kind(c["kind"]), still(months, i, c["id"])
        what = f"{c['at']}: {c['order']}" + (f" to {c['to']}{' ATTACK' if str(c['to']) not in s['lands'] else ''}" if c["to"] else "") + (f", {long} months" if long > 1 else "")
        marks = [w for w, yes in (("god", c["god"]), ("prophet", c["id"] == s["prophet"]), (f"{c['health']}/{kind.health} health", c["health"] < 0.7 * kind.health), (", ".join(c["wounds"]), c["wounds"]), (f"{c['sick']} sick", c["sick"])) if yes]
        if c["men"] or marks:
            out.append(f"{c['name']} ({kind.name}{'; ' + '; '.join(marks) if marks else ''}) {what}" + (f", with {_men(c['men'], 3)}" if c["men"] else ""))
        else:
            same[f"{kind.name} {what}"].append(c["name"])
    out += [f"{len(names)} x {what}" if len(names) > 1 else f"{names[0]}, {what}" for what, names in same.items()]
    if i and months[i - 1]["battles"]:
        out += ["", "LAST MONTH'S BATTLES", *(told(b, nation) for b in months[i - 1]["battles"])]
    if news := [text for sort, _, text in s["news"] if sort in (1, 2)]:
        out += ["", "NEWS", *(x.replace("\n", " ")[:110] for x in news[:5])]
    return "\n".join(out)


def overview(game: dict, found: list) -> str:
    """Every nation on one line for each third month, the result, and how often each warning in *found* was given."""
    out = [f"{game['map']} seed {game['seed']}{', stopped: ' + game['stopped'] if game['stopped'] else ''}", ""]
    for n, months in game["nations"].items():
        out.append(f"{game_tables.nation(int(n)).name} ({n}), {'one of the leaders' if int(n) in measured_game.LEADERS else 'hard to play' if int(n) in measured_game.HARD else 'middling'}, ends with {len(game['last'][n])} lands")
        for s in months:
            if s["month"] % 3 == 0:
                men = sum(size(c["men"]) for c in s["heads"])
                out.append(f"  month {s['month']}: {len(s['lands'])} lands, {sum(bool(p['fort']) for p in s['lands'].values())} forts, {men} led, {sum(size(p['idle']) for p in s['lands'].values())} without a leader, "
                           f"{sum(game_tables.kind(c['kind']).mage for c in s['heads'])} mages, gold {s['gold']} left {s['left']}, research {sum(s['research'].values())}, gems {sum(s['gems left'].values())}, {len(s['attacks'])} attacks")
        fights = [b for s in months for b in s["battles"]]
        won = sum(b["winner"] == int(n) for b in fights)
        out.append(f"  battles {len(fights)}, won {won}. " + ", ".join(f"{k} {c}" for k, c in Counter(w.kind for w in found if w.nation == int(n)).most_common()))
    return "\n".join([*out, "", "ALL WARNINGS", *(f"{c:4} {k}" for k, c in Counter(w.kind for w in found).most_common())])
