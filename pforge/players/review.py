"""The board of a real game, written down month by month so that a reader can look for blunders, and the known kinds found by itself.

    game = play(world, seed, months)        # every nation-month as plain data: what the bot saw, and what it ordered
    page(game, nation, month)               # one of them in words
    overview(game)                          # the whole game on one page
    warnings(game)                          # everything that a rule can recognise

Used by scripts/review.py. Averages hide blunders: a bug that let nobody be hired in warm lands went unnoticed for months.
"""
from __future__ import annotations

import tempfile
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from . import brief, codes, gamedata, lineup, plans, steward, trial
from .bots import STEWARD, Bot
from .dials import tuned
from .match import Match

CROWD = 20                      # soldiers without a leader that are worth a word
LONG = 3                        # months of doing nothing that are too many
STRAY = {"defend", "hide"}      # orders that ask nobody to do anything


# what is written down

def heads(view) -> list[dict]:
    """Every commander with their army and orders."""
    f, god, out = view.orders, view.gods.get(view.orders.nation), []
    for c in f.commanders:
        if c.unit.province <= 0:                # the dead stay in the file
            continue
        kind, army = gamedata.kind(c.unit.kind), f.army(c)
        plan = f.battle_plan(c) if army else {}
        out.append({
            "id": c.number, "name": c.name, "kind": c.unit.kind, "at": c.unit.province, "order": brief.order_words(c),
            "to": c.target if c.order in (codes.MOVE, codes.HIDE) else 0, "men": dict(Counter(str(u.kind) for u in army)),
            "health": c.unit.health, "wounds": f.afflictions(c.unit), "sick": sum("diseased" in f.afflictions(u) for u in army),
            "worth": round(steward.strength(view, [c])), "leads": brief.leads(view, c), "magic": f.levels(c), "god": c.name == god,
            "squads": [{"men": dict(Counter(str(u.kind) for u in units)), **{k: plan["squads"][i][k] for k in ("order", "target", "x", "y")}}
                       for i, units in enumerate(f.squads(c)) if units] if army else []})
    return out


def lands(view) -> dict[str, dict]:
    """Our own provinces, with who waits there and what limits the recruits."""
    f, out = view.orders, {}
    for n in sorted(view.mine):
        now, queue = view.reports[n], f.provinces[n]
        have = steward.means(view, n)
        rest, can = steward.left(view, n, have), brief.hiring(view, n)
        out[str(n)] = {
            "name": view.names.get(n, ""), "fort": now.fort or 0, "holder": now.fort_holder, "building": now.building or 0, "months": now.months or 0,
            "lab": bool(now.lab), "temple": bool(now.temple), "throne": now.throne, "defence": f.facts(n)["defence"], "unrest": now.unrest or 0,
            "people": now.population or 0, "faith": (now.strength or 0) * (1 if now.faith == f.nation else -1), "resources": now.resources or 0,
            "idle": dict(Counter(str(u.kind) for u in brief.idle_troops(view, n))), "odd": len(brief.idle_troops(view, n, special=True)),
            "heads": [k for k, _ in queue.commanders], "troops": dict(Counter(str(k) for k, _ in queue.troops)),
            "means": [round(have.arms), round(have.points)], "rest": [round(rest.arms), round(rest.points)],
            "offers": [len(can["commanders"]), len(can["troops"])], "next": [m for m in view.near(n) if m not in view.mine]}
    return out


def beside(view, bot) -> dict[str, dict]:
    """The provinces next to ours, how strong they look, and the best odds that all our soldiers next door have together."""
    teams: dict[int, list] = defaultdict(list)
    for team in steward.armies(view, 1):
        teams[team[0].unit.province] += team
    out: dict[str, dict] = {}
    for n in sorted({m for own in view.mine for m in view.near(own)} - set(view.mine)):
        now = view.reports[n]
        seen = now.scouted
        out[str(n)] = {"name": view.names.get(n, ""), "holder": view.holders.get(n), "seen": seen.units if seen else None, "likely": round(view.averages.get(n, 0)),
                       "kinds": [k for k in seen.kinds] if seen else [], "throne": now.throne, "fort": now.fort or 0, "odds": 0.0}
    for team in teams.values():
        for t in steward.targets(view, team, bot.memory.get("guard", {}), dials=bot.temper.dials):
            if str(t.land) in out:
                out[str(t.land)]["odds"] = max(out[str(t.land)]["odds"], round(t.odds, 2))
    return out


def snapshot(view, bot: Bot, gold: int, before: dict[str, int]) -> dict:
    """One nation in one month, after the bot gave its orders. *gold* and the gems *before* are from the start of the month."""
    f, goal = view.orders, bot.memory.get("goal")
    rows = view.scores.get(f.nation)
    return {"month": f.turn, "gold": gold, "left": f.gold, "saving": bot.saving, "income": plans.income(view), "score": asdict(rows[-1]) if rows else {},
            "gems": dict(before), "gems left": dict(f.gems), "research": dict(f.research), "studying": f.studying, "goal": goal,
            "spent": trial.spent(bot.given), "home": view.home, "lands": lands(view), "beside": beside(view, bot), "heads": heads(view),
            "attacks": {str(k): v for k, v in trial._attacks(view, bot).items()}, "idle": trial._idle(view, bot), "notes": list(bot.notes),
            "claimed": list(bot.memory.get("claimed", [])), "foes": list(bot.memory.get("foes", [])), "prophet": bot.memory.get("prophet", 0),
            "news": [[x.sort, x.province, x.text[:300]] for x in view.news if x.sort not in (5,)], "items": list(f.treasury), "battles": [], "refused": []}


def fight(b, month: int, told: dict | None) -> dict:
    """A battle, as both sides can see it afterwards."""
    return {"month": month, "at": b.province, "attacker": b.attacker, "defender": b.defender, "won": b.winner == b.attacker, "winner": b.winner,
            "ours": trial._kinds(b, True), "theirs": trial._kinds(b, False), "guards": dict(b.guards), "lost": [b.lost("attacker"), b.lost("defender")],
            "rounds": len(b.rounds), "odds": told["odds"] if told else None, "seen": told["seen"] if told else None,
            "leaders": [[c.name, c.unit.kind, c.unit.owner] for c in b.leaders]}


def play(world: Path, seed: int, months: int, settings: dict | None = None, folder: Path | None = None, keep: Path | None = None, tell=lambda text, game: None) -> dict:
    """The same game as `trial.play`, written down in full. *keep* is a folder for the turn and order files, to look
    something up later. *tell* gets a line and the game so far after every month, so that a long game can be read while it lasts."""
    began, who, stopped = time.time(), trial.nations(world, seed), ""
    out: dict = {"map": world.name, "seed": seed, "nations": {str(n): [] for n in who}, "cheat": []}
    with tempfile.TemporaryDirectory(prefix="review_", dir=folder, ignore_cleanup_errors=True) as place:
        match = Match.create(Path(place) / "game", world, who, seed=seed, own_god=False)
        bots = {n: Bot(tuned(STEWARD, (settings or {}).get(n, {})), seed + n, {}) for n in who}
        for _ in range(months):
            now = {}
            for n, bot in bots.items():
                view = match.view(n)
                if not view.mine:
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
            tell(f"{world.name} {seed} month {done.turn - 1}: " + ", ".join(f"{gamedata.nation(n).name} {len(s['lands'])}" for n, s in now.items()), out | {"last": {str(n): list(s["lands"]) for n, s in now.items()}, "stopped": "still playing"})
        out["last"] = {str(n): sorted(match.view(n).mine) for n in who}
    return out | {"stopped": stopped, "seconds": round(time.time() - began)}


# in words

def _name(kind) -> str:
    return brief.kind_name(int(kind))


def _men(kinds: dict, most: int = 4) -> str:
    rows = sorted(kinds.items(), key=lambda x: -x[1])
    return ", ".join(f"{n} {_name(k)}" for k, n in rows[:most]) + (f" and {sum(n for _, n in rows[most:])} more" if len(rows) > most else "")


def _size(kinds: dict) -> int:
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
    foe = brief.nation_name(b["defender"] if b["attacker"] == me else b["attacker"])
    return (f"{b['at']} {'WON' if b['winner'] == me else 'LOST'} {'attacking' if b['attacker'] == me else 'defending against'} {foe}"
            + (f" at odds {b['odds']}, {b['seen']} seen" if b.get("odds") is not None else "")
            + f": ours {_size(ours)} ({_men(ours, 3)}), theirs {_size(theirs) + _size(b['guards'])} ({_men(theirs, 3)}), fell {lost[0]} to {lost[1]}")


def page(game: dict, nation: int, month: int) -> str:
    """A nation in one month, about 600 words at most. The numbers in front of places are the game's own."""
    months = game["nations"][str(nation)]
    i = next(i for i, s in enumerate(months) if s["month"] == month)
    s = months[i]
    gems = lambda g: " ".join(f"{p[:2]}{n}" for p, n in g.items() if n) or "none"                       # noqa: E731
    out = [f"{gamedata.nation(nation).name.upper()} ({nation}), month {month}, {game['map']} seed {game['seed']}. {len(s['lands'])} lands, home {s['home']}.",
           f"Gold {s['gold']}, left {s['left']}" + (f", saving for {s['saving']}" if s["saving"] else "") + f", income {s['income']}. Spent " + ", ".join(f"{k} {v}" for k, v in s["spent"].items() if v)
           + f". Gems {gems(s['gems'])}, left {gems(s['gems left'])}.",
           "Research " + " ".join(f"{k[:4]}{v}" for k, v in s["research"].items() if v) + f", studies {s['studying']} for {(s['goal'] or ['nothing'])[0] or 'its own sake'}. "
           + f"{sum(c['order'] == 'research' for c in s['heads'])} read of {sum(gamedata.kind(c['kind']).mage for c in s['heads'])} mages."
           + (f" Rivals at war: {', '.join(gamedata.nation(n).name for n in s['foes'])}." if s["foes"] else ""), "", "LANDS (d defence, u unrest)"]
    quiet = []
    for n, p in s["lands"].items():
        words = [w for w, yes in ((f"FORT{p['fort']}", p["fort"]), (f"fort in work, month {p['months']}", p["building"]), ("lab", p["lab"]), ("temple", p["temple"]), (f"throne{'' if int(n) in s['claimed'] else ' UNCLAIMED'}", p["throne"]),
                                  (f"u{p['unrest']}", p["unrest"] > 10), (f"besieged by {brief.nation_name(p['holder'])}", p["holder"] != nation)) if yes]
        if p["idle"]:
            words.append(f"no leader: {_men(p['idle'])}")
        if p["odd"]:
            words.append(f"{p['odd']} undead or magical without a leader")
        if p["heads"] or p["troops"]:
            scarce = "resources" if p["rest"][0] < 12 else "recruitment" if p["rest"][1] < 12 else "gold"
            words.append(f"hires {', '.join(_name(k) for k in p['heads']) or 'no commander'}; {_men(p['troops']) or 'no soldiers'} (limit {scarce})")
        elif p["fort"]:
            words.append("HIRES NOBODY")
        if words:
            out.append(f"{n} {p['name']} d{p['defence']}: " + ", ".join(words))
        else:
            quiet.append(f"{n} d{p['defence']}")
    if quiet:
        out.append("Nothing at " + ", ".join(quiet))
    out += ["", "NEXT DOOR (odds of the best army that stands beside it)"]
    for n, p in sorted(s["beside"].items(), key=lambda x: (-x[1]["odds"], int(x[0])))[:14]:
        out.append(f"{n} {brief.nation_name(p['holder']) if p['holder'] else 'free'}: " + (f"{p['seen']} seen, {', '.join(_name(k) for k in p['kinds'][:3])}" if p["seen"] is not None else "unknown") + (f", odds {p['odds']}" if p["odds"] else "")
                   + (", THRONE" if p["throne"] else "") + (", fort" if p["fort"] else ""))
    out += ["", "COMMANDERS"]
    same: dict[str, list[str]] = defaultdict(list)
    for c in s["heads"]:
        kind, long = gamedata.kind(c["kind"]), still(months, i, c["id"])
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


def overview(game: dict) -> str:
    """Every nation on one line for each third month, the result, and how often each warning was given."""
    found, out = warnings(game), [f"{game['map']} seed {game['seed']}{', stopped: ' + game['stopped'] if game['stopped'] else ''}", ""]
    for n, months in game["nations"].items():
        out.append(f"{gamedata.nation(int(n)).name} ({n}), {'one of the leaders' if int(n) in trial.LEADERS else 'hard to play' if int(n) in trial.HARD else 'middling'}, ends with {len(game['last'][n])} lands")
        for s in months:
            if s["month"] % 3 == 0:
                men = sum(_size(c["men"]) for c in s["heads"])
                out.append(f"  month {s['month']}: {len(s['lands'])} lands, {sum(bool(p['fort']) for p in s['lands'].values())} forts, {men} led, {sum(_size(p['idle']) for p in s['lands'].values())} without a leader, "
                           f"{sum(gamedata.kind(c['kind']).mage for c in s['heads'])} mages, gold {s['gold']} left {s['left']}, research {sum(s['research'].values())}, gems {sum(s['gems left'].values())}, {len(s['attacks'])} attacks")
        fights = [b for s in months for b in s["battles"]]
        won = sum(b["winner"] == int(n) for b in fights)
        out.append(f"  battles {len(fights)}, won {won}. " + ", ".join(f"{k} {c}" for k, c in Counter(w.kind for w in found if w.nation == int(n)).most_common()))
    return "\n".join([*out, "", "ALL WARNINGS", *(f"{c:4} {k}" for k, c in Counter(w.kind for w in found).most_common())])


# what a rule can recognise

@dataclass(frozen=True)
class Warning:
    kind: str
    nation: int
    month: int
    text: str


RULES: dict[str, object] = {}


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
    return _size(c["men"]) > 0


def _marches(s: dict, c: dict) -> bool:
    return bool(c["to"]) and c["order"] == "move" and str(c["to"]) not in s["lands"]


@rule("soldiers without a leader")
def _leaderless(months, me):
    for n, p in months[-1]["lands"].items():
        if _size(p["idle"]) >= CROWD:
            yield f"{_size(p['idle'])} at {n}"


@rule("undead or magical soldiers without a leader")
def _unled(months, me):
    for n, p in months[-1]["lands"].items():
        if p["odd"] >= CROWD:
            yield f"{p['odd']} at {n}"


@rule("army stands still")
def _still(months, me):
    for c in months[-1]["heads"]:
        if _size(c["men"]) >= 10 and still(months, len(months) - 1, c["id"]) >= LONG:
            yield f"{c['name']} with {_size(c['men'])} at {c['at']}, {still(months, len(months) - 1, c['id'])} months"


@rule("army walks back and forth")
def _pacing(months, me):
    if len(months) < 3:
        return
    a, b, now = months[-3:]
    for c in now["heads"]:
        way = [next((x["at"] for x in s["heads"] if x["id"] == c["id"] and _size(x["men"]) >= 8), 0) for s in (a, b)] + [c["at"]]
        if _size(c["men"]) >= 8 and way[0] == way[2] != way[1] and way[1] and not any(x["at"] in way for s in (a, b) for x in s["battles"]):
            yield f"{c['name']} with {_size(c['men'])}: {' '.join(map(str, way))}"


@rule("captain has nothing to do")
def _jobless(months, me):
    for c in months[-1]["heads"]:
        k = gamedata.kind(c["kind"])
        if not _soldier(c) and not c["god"] and not k.mage and k.leads >= 40 and still(months, len(months) - 1, c["id"]) >= LONG:
            yield f"{c['name']} ({k.name}) at {c['at']}, {c['order']}, {still(months, len(months) - 1, c['id'])} months"


@rule("captain used as a scout")
def _hidden(months, me):
    for c in months[-1]["heads"]:
        k = gamedata.kind(c["kind"])
        if not _soldier(c) and not k.mage and k.leads >= 40 and (c["order"] in ("hide", "sneak") or str(c["at"]) not in months[-1]["lands"]):
            yield f"{c['name']} ({k.name}) at {c['at']}"


@rule("mage has nothing to do")
def _lazy(months, me):
    for c in months[-1]["heads"]:
        if gamedata.kind(c["kind"]).mage and not c["god"] and not _soldier(c) and still(months, len(months) - 1, c["id"]) >= LONG:
            yield f"{c['name']} ({_name(c['kind'])}) at {c['at']}, {still(months, len(months) - 1, c['id'])} months"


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
        men = sum(_size(c["men"]) for c in s["heads"] if c["at"] == s["home"] and not _marches(s, c)) + _size(home["idle"]) + home["defence"]
        if men < 0.7 * max(s["beside"][str(n)]["seen"] for n in near):
            yield f"{men} men and defence against {max(s['beside'][str(n)]['seen'] for n in near)} at {near}"


@rule("capital lost")
def _fallen(months, me):
    if len(months) > 1 and str(months[-1]["home"]) not in months[-1]["lands"] and str(months[-2]["home"]) in months[-2]["lands"]:
        yield "gone this month"


@rule("wounded leader sent to fight")
def _wounded(months, me):
    for c in months[-1]["heads"]:
        full = gamedata.kind(c["kind"]).health
        if _marches(months[-1], c) and (c["health"] < 0.6 * full or "diseased" in c["wounds"]):
            yield f"{c['name']}, {c['health']}/{full}, {', '.join(c['wounds']) or 'no lasting wound'}"


@rule("sick soldiers")
def _sick(months, me):
    for c in months[-1]["heads"]:
        if c["sick"] >= 5:
            yield f"{c['sick']} of {_size(c['men'])} with {c['name']} at {c['at']}"


@rule("mage leads soldiers")
def _bookish(months, me):
    for c in months[-1]["heads"]:
        if gamedata.kind(c["kind"]).mage and _size(c["men"]) >= 4 and not c["god"]:
            yield f"{c['name']} ({_name(c['kind'])}) with {_size(c['men'])} at {c['at']}"


@rule("weak attack")
def _weak(months, me):
    for n, a in months[-1]["attacks"].items():
        if 0 < a["odds"] < 1:
            yield f"{n} at odds {a['odds']}"


@rule("part of an army goes alone")
def _alone(months, me):
    s = months[-1]
    for n in s["attacks"]:
        for at in {c["at"] for c in s["heads"] if c["to"] == int(n) and _soldier(c)}:
            go = sum(_size(c["men"]) for c in s["heads"] if c["at"] == at and c["to"] == int(n))
            rest = sum(_size(c["men"]) for c in s["heads"] if c["at"] == at and c["to"] != int(n))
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
        place = {part: q["x"] for q in c["squads"] for part in [lineup.role(int(max(q["men"], key=q["men"].get)))]}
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
