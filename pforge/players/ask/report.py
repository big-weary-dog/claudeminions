"""How does the month read? How things stand and what can be done, short, as Markdown for a language model."""
from __future__ import annotations

from .options import options
from .situation import bill, state


def _short(rows: list[dict]) -> str:
    return ", ".join(f"{r['count']} {r['name']}" for r in rows)


def _offer(r: dict, part: str) -> str:
    words = f"{r['name']} [{r['id']}] {r['gold']} gold"
    if part == "commanders":
        return words + (f" ({', '.join(f'{p} {n}' for p, n in r['magic'].items())})" if r.get("magic") else "")
    return words + f", {r['resources']} resources, {r['recruitment points']} points ({', '.join(r.get('gear', ['bare hands']))})"


def text(view, most: int = 12) -> str:
    """The turn for a language model: what it knows, then what it can do. *most* limits long lists of choices."""
    s, can, f = state(view), options(view), view.orders
    place = lambda n: f"{view.names.get(n) or 'province'} ({n})"                # noqa: E731
    you = s["you"]
    out = [f"# {you['name']}, month {s['turn']}",
           f"Your god is {you['god']}. Gold {s['gold']}. Gems: {bill(s['gems'])}. "
           f"You hold {len(view.mine)} provinces" + (f", the capital is {place(you['capital'])}." if you["capital"] else " and have lost your capital."),
           "Research: " + ", ".join(f"{k} {v}" for k, v in s["research"]["levels"].items())
           + f". Studying {', then '.join(s['research']['queue']) or 'nothing'}."]
    if s["news"]:
        out += ["", "## News"] + [f"- {n['sort']}{' from ' + n['from'] if 'from' in n else ''}: {' '.join(n['text'].split())[:400]}"
                                  for n in s["news"]]
    out += ["", "## Your commanders", "id, name, type, place, then what they lead and can do"]
    choices = {c["who"]: c for c in can["commanders"]}
    for c in s["commanders"]:
        line = f"- {c['id']} {c['name']}, {c['type']}, at {place(c['at'])}, now: {c['order']}"
        line += f" to {place(c['to'])}" if c.get("to") else ""
        for key, label in (("magic", "magic"), ("gems carried", "carries")):
            line += f"; {label} {', '.join(f'{p} {n}' for p, n in c[key].items())}" if c.get(key) else ""
        line += f"; leads {_short(c['army'])}" if c.get("army") else f"; can lead {c.get('leads up to', 0)}"
        line += f"; items {', '.join(i['name'] for i in c['items'])}" if c.get("items") else ""
        line += f"; {', '.join(c.get('wounds', []))}" if c.get("wounds") else ""
        out.append(line)
        for row in choices[c["id"]]["can"]:
            if row["do"] == "cast":
                listed = [f"{r['name']} [{r['id']}] {bill(r['gems'])}" for r in row["spells"]]
            elif row["do"] == "forge":
                listed = [f"{r['name']} [{r['id']}] {bill(r['gems'])}" for r in row["items"]]
            else:
                continue
            out.append(f"  {row['do']}: {', '.join(listed[:most])}" + (f" and {len(listed) - most} more" if len(listed) > most else ""))
        plain = [r["do"] + (f" ({r['gold']} gold)" if r.get("gold") else "") for r in choices[c["id"]]["can"] if r["do"] not in ("cast", "forge")]
        out.append(f"  can: {', '.join(plain)}")
    out += ["", "## Your provinces"]
    ways = {c["at"]: c for c in can["provinces"]}
    for p in s["provinces"]:
        if p["id"] not in view.mine:
            continue
        bits = [p["fort"]] if p.get("fort", "none") != "none" else []
        bits += [w for w in ("lab", "temple") if p.get(w)]
        bits += [f"defence {p['defence']}", f"unrest {p['unrest']}", f"population {p['population']}", f"resources {p['resources']}"]
        bits += [f"sites {', '.join(x['name'] for x in p['sites'])}"] if p.get("sites") else []
        bits += [f"throne worth {p['throne points']}"] if p.get("throne points") else []
        bits += [f"idle troops: {_short(p['idle troops'])}"] if p.get("idle troops") else []
        key = "idle undead or magical troops"
        bits += [f"{key}: {_short(p[key])}"] if p.get(key) else []
        bits += [f"recruiting {p['recruiting']}"] if p.get("recruiting") else []
        out.append(f"- {place(p['id'])}: {'; '.join(bits)}. Open to {', '.join(map(place, p['open to'])) or 'nowhere'}")
        for part, rows in ways[p["id"]]["hire"].items():
            out.append(f"  hire {part}: " + ", ".join(_offer(r, part) for r in rows))
        if spare := ways[p["id"]].get("left this month"):
            out.append("  left for troops this month, about: " + ", ".join(f"{n} {what}" for what, n in spare.items()))
    out += ["", "## Other land you know about"]
    for p in s["provinces"]:
        if p["id"] in view.mine or "holder" not in p:
            continue
        seen = p.get("scouted")
        bits = [p["holder"] or "holder unknown"] + ([f"about {seen['units']} units ({seen['accuracy percent']}% sure)"] if seen else [])
        bits += [p["fort"]] if p.get("fort", "none") != "none" else []
        bits += [f"throne worth {p['throne points']}"] if p.get("throne points") else []
        out.append(f"- {place(p['id'])}: {', '.join(bits)}")
    out += ["", "## Other players"] + [f"- {p['name']} ({p['nation']}), god {p['god']}, treaty: {p['treaty']}"
                                       + (", offers you peace" if p["nation"] in can["nation"]["answer peace"] else "") for p in s["players"]]
    if hire := can["nation"]["bid"]:
        out += ["", "## Mercenaries for hire"] + [f"- [{m['company']}] {m['name']}: {m['troops'] or 'some'} {m['type']}" for m in hire]
    if s["enchantments"]:
        out += ["", "## Enchantments"] + [f"- {e['spell']} by {e['by']}, {e['months']} months" for e in s["enchantments"]]
    return "\n".join(out)
