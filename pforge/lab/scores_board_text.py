"""The scoreboard for a terminal: the top lines, and with *deep* the tables under each."""
from __future__ import annotations

ARROWS = {True: "higher", False: "lower", None: "-"}


def _aligned(rows: list[list[str]], left: tuple[int, ...] = (0,)) -> list[str]:
    wide = [max(len(x[i]) for x in rows) for i in range(len(rows[0]))]
    return ["  ".join(t.ljust(w) if i in left else t.rjust(w) for i, (t, w) in enumerate(zip(x, wide))).rstrip() for x in rows]


def heading(report: dict) -> str:
    out = f"Run \"{report['run']}\": {report['games']} games from {report['starts']} starts, {report['nations']} nations"
    if report["before"]:
        out += f". Change against \"{report['before']}\" on {report['shared']} shared starts"
    return out + ". Margins are two standard errors, one start counted as one case."


def top(report: dict) -> list[str]:
    head = ["", "value", "±", "target", "change", "±", "", "better if"]
    lines, marks = [head], []
    for i, t in enumerate(report["topics"], 1):
        marks.append((len(lines), f"{i}. {t['name'].upper()}   [{t['modules']}]"))
        lines += [["   " + n["name"], n["shown"] + (" !" if n["short"] else ""), n["shown_margin"], n["target"], n["shown_change"],
                   n["shown_change_margin"],
                   n["verdict"], ARROWS[n["up"]]] for n in t["numbers"]]
    out = _aligned(lines, (0, 6))
    for at, title in reversed(marks):
        out.insert(at, title)
    return out


def below(report: dict) -> list[str]:
    out = []
    for i, t in enumerate(report["topics"], 1):
        out += ["", "", f"== {i}. {t['name']}"]
        for table in t["tables"]:
            out += ["", f"{table['title']}   [{table['module']}]" + (f"  ({table['note']})" if table["note"] else "")]
            if table["rows"]:
                wide = table["head"][-1] == "module"
                out += ["  " + x for x in _aligned([table["head"], *table["rows"]], (0, len(table["head"]) - 1) if wide else (0,))]
            else:
                out.append("  -")
    return out


def text(report: dict, deep: bool = False) -> str:
    out = [heading(report), "", *top(report), "", "! clearly short of the target.  ? the target is our own proposal.  - the record does not hold it."]
    if deep:
        out += below(report)
    return "\n".join(out + ["", "Not recorded, or only roughly", *("  " + x for x in report["missing"])])
