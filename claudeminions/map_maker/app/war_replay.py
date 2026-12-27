"""Turns a war log into something the map can play back.

A log is ``{source, exact, players: [{id, nation}], turns: [{turn, season,
owners: [[plane, province, player id]] (changes only), summary?, events: [{kind, plane,
province, players, text}]}], story?, note?}``. Player ids not in the list, such as
independents, count as nobody. ``prepare`` checks it, renumbers players from 0 and
adds the counts, the turn summaries and the closing story.
"""
from __future__ import annotations

from typing import Any, Callable

from ..world.model import Border, World

Progress = Callable[[float, str], None]
NOBODY = -1


def label(source: str, exact: bool) -> tuple[str, str]:
    """(short label, one honest sentence). A simulation is never passed off as a game."""
    if "simul" in source.lower():
        return "Simulation", "The forge's own peaceful land-grab. No battles, magic or nations: it shows where the land leads people."
    if exact:
        return "From a real Dominions 6 AI game", "Every turn was played by the game's own computer players."
    return "Reconstructed", "Pieced together from a Dominions 6 game. Some turns or owners are inferred, not recorded."


def prepare(raw: dict, world: World) -> dict:
    """Raises ValueError with a readable reason when the log does not fit the world."""
    try:
        source, exact = str(raw.get("source", "")), raw.get("exact") is True
        ids = {p["id"]: i for i, p in enumerate(raw["players"])}
        names = [str(p.get("nation") or f"Player {i + 1}") for i, p in enumerate(raw["players"])]
        turns = sorted(raw["turns"], key=lambda t: t["turn"])
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"The war log is missing something: {exc}.") from exc
    if not names or not turns:
        raise ValueError("The war log is empty.")
    if len(set(names)) < len(names):
        names = [f"{n} ({i + 1})" for i, n in enumerate(names)]

    def place(plane: Any, prov: Any) -> tuple[int, int]:
        if not (isinstance(plane, int) and 0 <= plane < len(world.planes)
                and isinstance(prov, int) and 0 <= prov < len(world.planes[plane].provinces)):
            raise ValueError(f"The war log mentions province {prov} on plane {plane}, which this world does not have.")
        return plane, prov

    held: dict[tuple[int, int], int] = {}
    agrees = True
    counts, out = [0] * len(names), []
    for t in turns:
        won, lost, changes = [0] * len(names), [0] * len(names), []
        for plane, prov, who in t.get("owners", []):
            at, new = place(plane, prov), ids.get(who, NOBODY)
            old = held.get(at, NOBODY)
            if old == new:
                continue
            if new != NOBODY and not world.planes[plane].provinces[prov].passable:
                raise ValueError(f"The war log does not fit this map: it gives {names[new]} solid rock on turn {t['turn']}.")
            held[at] = new
            changes.append([*at, new])
            if old != NOBODY:
                counts[old] -= 1
                lost[old] += 1
            if new != NOBODY:
                counts[new] += 1
                won[new] += 1
        for who, s in (t.get("stats") or {}).items():       # the game's own count, where the log has it
            i = ids.get(who, ids.get(int(who)) if str(who).lstrip("-").isdigit() else None)
            if i is not None and isinstance(s, dict) and s.get("provinces", counts[i]) != counts[i]:
                agrees = False
        events = []
        for e in t.get("events", []):
            where = place(e["plane"], e["province"]) if e.get("province") is not None else (None, None)
            who = [ids[p] for p in e.get("players") or [] if p in ids]
            events.append({"kind": str(e.get("kind", "news")), "plane": where[0], "province": where[1], "players": who,
                           "text": str(e.get("text") or _event_words(e, where, who, names, world))})
        out.append({"turn": int(t["turn"]), "season": str(t.get("season") or ""), "owners": changes, "counts": counts[:],
                    "won": won, "lost": lost, "events": events,
                    "summary": str(t.get("summary") or "")})
    text, note = label(source, exact)
    if text != "Simulation" and raw.get("note"):
        note = str(raw["note"])            # the recorder knows best where its owners came from
    if exact and not agrees and text != "Simulation":       # never call it exact when the map disagrees with the game
        text, note = label(source, False)
    told = raw.get("story")
    story = [told] if isinstance(told, str) and told else [str(s) for s in told] if told else tell(names, out)
    return {"label": text, "note": note, "simulated": text == "Simulation", "players": names, "turns": out, "story": story}


def _event_words(e: dict, where: tuple, who: list[int], names: list[str], world: World) -> str:
    spot = f" at {world.planes[where[0]].provinces[where[1]].name}" if where[0] is not None else ""
    people = " and ".join(names[i] for i in who)
    return f"{str(e.get('kind', 'news')).capitalize()}{spot}" + (f": {people}" if people else "") + "."


def tell(names: list[str], turns: list[dict]) -> list[str]:
    """The closing story, using only what the log shows."""
    last, out = turns[-1], []
    final = last["counts"]
    order = sorted(range(len(names)), key=lambda i: -final[i])
    top = [i for i in order if final[i] == final[order[0]]]
    if len(top) > 1:
        out.append(f"After turn {last['turn']}, {_join([names[i] for i in top])} shared the lead with {final[top[0]]} provinces each.")
    else:
        out.append(f"After turn {last['turn']}, {names[top[0]]} held the most land: {final[top[0]]} provinces.")
        lead = 0
        for t in reversed(turns):
            if max(t["counts"]) > t["counts"][top[0]] or t["counts"].count(max(t["counts"])) > 1:
                break
            lead = t["turn"]
        if lead and lead < last["turn"]:
            out.append(f"They took the lead for good on turn {lead}.")
    thrones = [(t["turn"], e) for t in turns for e in t["events"] if e["kind"] == "throne"]
    if thrones:
        out.append(f"The first news of a throne came on turn {thrones[0][0]}: {thrones[0][1]['text']}")
    fights: dict[tuple[int, int], int] = {}
    battles = [e for t in turns for e in t["events"] if e["kind"] == "battle"]
    for e in battles:
        if len(e["players"]) >= 2:
            pair = tuple(sorted(e["players"][:2]))
            fights[pair] = fights.get(pair, 0) + 1
    if fights:
        (a, b), n = max(fights.items(), key=lambda kv: kv[1])
        out.append(f"The fiercest rivalry was {names[a]} against {names[b]}, with {n} battle{'s' if n > 1 else ''} between them.")
    for i in order:
        gone = next((t["turn"] for k, t in enumerate(turns) if t["counts"][i] == 0 and any(u["counts"][i] for u in turns[:k])
                     and not any(u["counts"][i] for u in turns[k:])), None)
        if gone is not None:
            out.append(f"{names[i]} lost their last province on turn {gone}.")
    if len(top) == 1 and len(order) > 1 and final[order[-1]] > 0 and final[order[-1]] < final[top[0]]:
        out.append(f"{names[order[-1]]} finished smallest, with {final[order[-1]]}.")
    return out


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def simulate(world: World, progress: Progress | None = None) -> dict:
    """The evaluator's opening game with a log. Same rules and numbers as
    ``claudeminions.map_maker.judge.opening_simulation``, which keeps only totals; a test holds the two together."""
    from ..judge import opening_simulation as X
    from ..judge.context import EvalContext

    say = progress or (lambda f, m="": None)
    say(0.05, "Marking out the capitals")
    ctx = EvalContext(world)
    n, worth, thrones = len(ctx.players), ctx.worth.tolist(), set(ctx.thrones)
    if not n:
        raise ValueError("Nobody starts on this map.")
    owner, income, budget = [NOBODY] * ctx.n, [X.CAPITAL_INCOME] * n, [0.0] * n
    wet_home, capitals = [q.kind == "water" for q in ctx.players], set(ctx.caps)
    reach: list[dict[int, list]] = [{} for _ in range(n)]

    def spot(node: int) -> tuple[int, int]:
        plane = ctx.plane_of[node]
        return plane, node - ctx.offsets[plane]

    def claim(k: int, node: int, turn: dict) -> None:
        owner[node] = k
        plane, prov = spot(node)
        turn["owners"].append([plane, prov, k])
        if node in thrones:
            turn["events"].append({"kind": "throne", "plane": plane, "province": prov, "players": [k],
                                   "text": f"{names[k]} reaches the throne at {ctx.provs[node].name}."})
        for j, kind in ctx.links[node]:
            if owner[j] < 0 and j not in capitals:
                c = ctx.step[node][j] * (1.0 if ctx.wet[j] == wet_home[k] else X.SHORE_FACTOR)
                reach[k].setdefault(j, []).append((c, kind))

    names = [f"Player {i + 1}" for i in range(n)]
    turns = [{"turn": 0, "season": "", "owners": [], "events": []}]
    for k, q in enumerate(ctx.players):
        claim(k, q.node, turns[0])
    for t in range(X.TURNS):
        say(0.1 + 0.8 * t / X.TURNS, f"Turn {t + 1}")
        winter, now = t in X.WINTER, {"turn": t + 1, "season": "winter" if t in X.WINTER else "", "owners": [], "events": []}
        for k in range(n):
            budget[k] += X.MARCH + X.EFFORT * income[k]
        spin = [(t + k) % n for k in range(n)]
        active = set(spin)
        while active:
            for k in spin:
                if k not in active:
                    continue
                best = None
                for j in list(reach[k]):
                    if owner[j] >= 0:
                        del reach[k][j]
                        continue
                    ways = [c for c, kind in reach[k][j]
                            if not (kind is Border.PASS and winter) and not (kind is Border.RIVER and not winter)]
                    if ways:
                        guard, prize = (X.THRONE_GUARD, 1.5) if j in thrones else (0.0, 0.0)
                        price = X.BASE_COST * (0.4 + 0.6 * min(ways)) + guard
                        best = max(best or (-1.0, 0, 0.0), ((worth[j] + prize) / price, -j, price))
                if best is None or best[2] > budget[k]:
                    active.discard(k)
                    continue
                j = -best[1]
                budget[k] -= best[2]
                del reach[k][j]
                income[k] += worth[j]
                claim(k, j, now)
        budget = [min(b, 4.0) for b in budget]
        turns.append(now)
    return {"source": "simulation", "exact": False, "players": [{"id": i, "nation": names[i]} for i in range(n)], "turns": turns}
