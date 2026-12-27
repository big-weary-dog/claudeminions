"""The scoreboard as one page of HTML with its own styles and no scripts: ten topics that open to their tables. Readable on a phone, light
or dark by the reader's setting or by a data-theme attribute.
"""
from __future__ import annotations

from html import escape

from .scores_board_text import heading

# one hue for every bar (the first categorical blue, stepped for each surface), all text in text colours
LIGHT = "--surface:#fcfcfb;--text:#0b0b0b;--muted:#52514e;--line:#e1e0d9;--bar:#2a78d6"
DARK = "--surface:#1a1a19;--text:#ffffff;--muted:#c3c2b7;--line:#383835;--bar:#3987e5"
STYLE = f"""
:root{{{LIGHT};color-scheme:light}}
@media (prefers-color-scheme:dark){{:root{{{DARK};color-scheme:dark}}}}
:root[data-theme="light"]{{{LIGHT};color-scheme:light}}
:root[data-theme="dark"]{{{DARK};color-scheme:dark}}
body{{margin:0 auto;padding:12px;max-width:860px;background:var(--surface);color:var(--text);font:15px/1.4 system-ui,sans-serif}}
h1{{font-size:20px;margin:4px 0}} p,.note{{color:var(--muted);margin:4px 0 8px}} h3{{font-size:15px;margin:18px 0 2px}}
details.topic{{border-top:1px solid var(--line);padding:8px 0}} summary{{cursor:pointer}} summary h2{{display:inline;font-size:16px;margin:0}}
.number{{display:grid;grid-template-columns:auto 1fr;gap:0 10px;margin:6px 0 0 16px}} .value{{font-size:20px;white-space:nowrap}}
.value small,.facts{{font-size:13px;color:var(--muted)}} .facts{{grid-column:1/-1}}
.scroll{{overflow-x:auto}} table{{border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}}
th,td{{text-align:right;padding:3px 6px;border-bottom:1px solid var(--line);white-space:nowrap}} th{{color:var(--muted);font-weight:500}}
th:first-child,td:first-child{{text-align:left;white-space:normal;min-width:96px;padding-left:0}} td.bar{{width:48px;min-width:48px}}
td.bar span{{display:block;height:8px;background:var(--bar);border-radius:0 4px 4px 0}}
"""


def _number(n: dict) -> str:
    facts = [f"target {n['target']}" + (", clearly short" if n["short"] else "") if n["target"] != "-" else ""]
    if n["change"] is not None:
        facts.append(f"change {n['shown_change']} {n['shown_change_margin']} {n['verdict']}")
    if n["up"] is not None:
        facts.append(("higher" if n["up"] else "lower") + " is better")
    return (f"<div class=number><span class=value>{escape(n['shown'])} <small>{escape(n['shown_margin'])}</small></span>"
            f"<span>{escape(n['name'])}</span>"
            f"<span class=facts>{escape(' · '.join(x for x in facts if x))}</span></div>")


def _table(t: dict) -> str:
    out = f"<h3>{escape(t['title'])}</h3><div class=note>{escape(t['module'])}" + (f". {escape(t['note'])}" if t["note"] else "") + "</div>"
    if not t["rows"]:
        return out + "<div class=note>-</div>"
    most = max((abs(b) for b in t["bars"] if b is not None), default=0)
    head = [escape(h) for h in t["head"]]
    if most:
        head.insert(1, "")
    lines = []
    for row, bar in zip(t["rows"], t["bars"]):
        cells = [f"<td>{escape(c)}</td>" for c in row]
        if most:
            width = 0 if bar is None else 100 * abs(bar) / most
            cells.insert(1, f'<td class=bar title="{escape(row[1])}"><span style="width:{width:.0f}%"></span></td>')
        lines.append("<tr>" + "".join(cells) + "</tr>")
    return out + "<div class=scroll><table><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>" + "".join(lines) + "</table></div>"


def html(report: dict) -> str:
    topics = []
    for t in report["topics"]:
        topics.append(f"<details class=topic><summary><h2>{escape(t['name'])}</h2>" + "".join(map(_number, t["numbers"])) + "</summary>"
                      + f"<div class=note>Answered by {escape(t['modules'])}</div>" + "".join(map(_table, t["tables"])) + "</details>")
    missing = "".join(f"<li>{escape(x)}</li>" for x in report["missing"])
    return ("<!DOCTYPE html>\n<html lang=en><head><meta charset=utf-8><meta name=viewport content=\"width=device-width,initial-scale=1\">"
            f"<title>Scoreboard: {escape(report['run'])}</title><style>{STYLE}</style></head><body><h1>How well does the bot play?</h1>"
            f"<p>{escape(heading(report))} Open a line to see what explains it.</p>" + "".join(topics)
            + f"<h3>Not recorded, or only roughly</h3><ul class=note>{missing}</ul></body></html>\n")
