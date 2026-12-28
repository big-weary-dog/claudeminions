"""What explains each top line: the same counts by nation, month, size of party and kind of enemy, the causes of idle armies, and said against
won. Every table comes out as words and bar lengths, so the terminal and the page show the same.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from .. import soldier_trace
from ..part_scores.games import YEAR, _name, group
from ..part_scores.stats import BANDS
from . import observations as obs
from .certainty import Ob, change, found, split

SIZES = (12, 20, 30, 50)        # party sizes where a new band begins: around one, one and a half, two and a half and four squads of 12
SHOWN = 10                      # so many kinds of enemy get a row of their own; the rest are one row

# which module answers for an army that stands or walks for this cause (a word of `soldier_trace.DOING` or `soldier_trace.LOOSE`)
ANSWERS = {
    "guard": "decisions/army_moves.py", "meet": "decisions/choose_attacks.py", "wait": "decisions/choose_attacks.py", "fetch": "decisions/choose_attacks.py", "levy": "decisions/choose_attacks.py",
    "join": "decisions/look_ahead.py", "walk": "decisions/army_moves.py", "shuffle": "decisions/army_moves.py", "patrol": "decisions/idle_commanders.py", "prophet": "decisions/prophets_and_thrones.py", "throne": "decisions/prophets_and_thrones.py",
    "weak": "decisions/choose_attacks.py, decisions/win_chances.py", "dear": "decisions/choose_attacks.py, decisions/land_worth.py", "taken": "decisions/choose_attacks.py", "rival": "decisions/diplomacy.py",
    "none": "decisions/choose_attacks.py", "asked": "decisions/diplomacy.py", "site": "decisions/building.py", "other": "decisions/month.py", "attack": "decisions/choose_attacks.py",
    "siege": "decisions/choose_attacks.py", "loose coming": "decisions/hire_commanders.py", "loose slot": "decisions/hire_commanders.py", "loose gold": "decisions/budget.py",
    "loose unwanted": "decisions/assign_leaders.py", "loose nobody": "decisions/hire_commanders.py", "loose full": "decisions/assign_leaders.py",
    "loose busy": "decisions/building.py", "loose gift": "decisions/assign_leaders.py",
}


def band(size: int) -> int:
    return sum(size >= s for s in SIZES)


def band_name(i: int) -> str:
    edges = (1, *SIZES)
    return f"{edges[i]}+" if i == len(SIZES) else f"{edges[i]}-{edges[i + 1] - 1}"


def shown(value: float | None, form: str) -> str:
    return "-" if value is None else form.format(value)


def plus_minus(value: float | None, form: str) -> str:
    return "?" if value is None else "±" + form.replace("+", "").format(value)


def signed(value: float | None, form: str) -> str:
    return "-" if value is None else ("+" if value >= 0 else "") + form.format(value)


def table(title: str, module: str, head: list[str], rows: list[list[str]], bars: list[float | None] | None = None, note: str = "") -> dict:
    return {"title": title, "module": module, "head": head, "rows": rows, "bars": bars or [None] * len(rows), "note": note}


class Runs:
    """The games of the run that is judged and of the one it is held against, with what was counted in them kept."""

    def __init__(self, now: list[dict], then: list[dict], maps: Path | None):
        self.now, self.then, self.maps = now, then, maps

    def count(self, what) -> tuple[list[Ob], list[Ob]]:
        """*what* takes a game and gives observations."""
        return [o for g in self.now for o in what(g)], [o for g in self.then for o in what(g)]

    def by(self, title: str, module: str, what, key, label, form: str = "{:.1f}", order=None, first: str = "", note: str = "") -> dict:
        """One row for each *key* of the observations of *what*: its value, margin, change and how many cases."""
        now, then = self.count(what)
        lots, old = split(now, key), split(then, key)
        names = sorted(lots, key=order(lots) if order else None)
        rows, bars = [], []
        for name in names:
            got = found(lots[name])
            gap, unsure = change(lots[name], old.get(name, []))
            rows.append([label(name), shown(got.value, form), plus_minus(got.margin, form), signed(gap, form),
                         plus_minus(unsure, form) if gap is not None else "",
                         f"{got.cases:.0f}"])
            bars.append(got.value)
        return table(title, module, [first, "value", "± 2 s.e.", "change", "± 2 s.e.", "cases"], rows, bars, note)

    def nation(self, title: str, module: str, what, form: str = "{:.1f}", up: bool = True, note: str = "") -> dict:
        worst = lambda lots: lambda n: (found(lots[n]).value or 0) * (1 if up else -1)       # noqa: E731
        return self.by(title, module, what, lambda o: o.nation, lambda n: f"{_name(n)} ({group(n)})", form, worst, "nation", note)

    def month(self, title: str, module: str, what, form: str = "{:.1f}") -> dict:
        return self.by(title, module, what, lambda o: o.month, str, form, None, "month")

    def size(self, title: str, module: str, what, form: str = "{:.0%}") -> dict:
        return self.by(title, module, what, lambda o: band(o.size), band_name, form, None, "soldiers in the party")

    def foe(self, title: str, module: str, what, form: str = "{:.0%}") -> dict:
        now, _ = self.count(what)
        often = [name for name, _ in Counter(o.foe for o in now).most_common(SHOWN)]
        order = lambda lots: lambda n: (often.index(n) if n in often else SHOWN)       # noqa: E731
        return self.by(title, module, what, lambda o: o.foe if o.foe in often else "all other kinds", str, form, order, "commonest soldier there")


def _said(runs: Runs, key, label, title: str, first: str) -> dict:
    """Said against won for groups of attacks: the chance the bot acted on beside how often it really won."""
    now, then = runs.count(obs.said)
    old = split(then, key)
    rows, bars = [], []
    for name, lot in sorted(split(now, key).items()):
        gap = lambda some: [o._replace(top=o.top - o.bottom, bottom=1) for o in some]          # noqa: E731
        got, miss = found(gap(lot)), change(gap(lot), gap(old.get(name, [])))
        won, told = sum(o.top for o in lot) / len(lot), sum(o.bottom for o in lot) / len(lot)
        rows.append([label(name), f"{told:.0%}", f"{won:.0%}", signed(got.value, "{:.1%}"), plus_minus(got.margin, "{:.1%}"),
                     signed(miss[0], "{:.1%}"), str(len(lot))])
        bars.append(won)
    head = [first, "said", "won", "won - said", "± 2 s.e.", "change of it", "attacks"]
    return table(title, "questions/fight_outcome.py, decisions/win_chances.py, questions/unit_strength.py", head,
                 rows, bars, "0 is right for won - said; the bar is how often it was won")


def calibration(runs: Runs) -> list[dict]:
    where = lambda o: sum(o.bottom >= b for b in BANDS[1:-1])                                   # noqa: E731
    return [_said(runs, lambda o: band(o.size), band_name, "Said against won, by size of party", "soldiers"),
            _said(runs, where, lambda i: f"{BANDS[i]:.0%}-{BANDS[i + 1]:.0%}", "Said against won, by what was said", "said")]


def causes(runs: Runs, what, whole: str, title: str, note: str) -> dict:
    """The share of all army-months (or soldier-months) by what was done with them, each with the module that answers for it."""
    now, then = runs.count(what)
    if not now:
        return table(title, "decisions/choose_attacks.py", ["what was done", "share"], [], note="not recorded: play with a trace")
    men = whole == "soldiers"
    share = lambda lot, why: [o._replace(top=(o.top if men else 1.0) * (o.foe == why), bottom=o.top if men else 1) for o in lot]   # noqa: E731
    every = sorted({o.foe for o in now}, key=lambda why: -sum(o.top for o in share(now, why)))
    rows, bars = [], []
    for why in every:
        got, (gap, unsure) = found(share(now, why)), change(share(now, why), share(then, why))
        rows.append([soldier_trace.about(why), shown(got.value, "{:.1%}"), plus_minus(got.margin, "{:.1%}"), signed(gap, "{:.1%}"),
                     plus_minus(unsure, "{:.1%}") if gap is not None else "", ANSWERS.get(why, "decisions/month.py")])
        bars.append(got.value)
    return table(title, "by cause, in the last column", ["what was done", "share", "± 2 s.e.", "change", "± 2 s.e.", "module"], rows, bars, note)


def spending(runs: Runs) -> dict:
    """Where each month's gold went. What was called off and ordered again counts twice, so a month can add to a little over 100%."""
    uses = (("soldiers", "soldiers"), ("captains", "captains"), ("mages", "mages"),
            ("mercenaries", "mercen."), ("buildings", "building"), ("left", "unspent"))
    now, _ = runs.count(lambda g: [(r["month"], r) for r in g.get("rows", []) if r["month"] <= YEAR and "gold" in r])
    rows = []
    for month, lot in sorted(split(now, lambda x: x[0]).items()):
        gold = sum(r["gold"] for _, r in lot) or 1
        rows.append([str(month), f"{gold / len(lot):.0f}", *(f"{sum(r.get(key, 0) for _, r in lot) / gold:.0%}" for key, _ in uses)])
    return table("Where the gold went, by month", "decisions/budget.py, decisions/recruiting.py, decisions/choose_soldiers.py, decisions/building.py",
                 ["month", "gold a nation", *(name for _, name in uses)], rows)


def lands_tables(runs: Runs) -> list[dict]:
    module = "decisions/choose_attacks.py, decisions/army_moves.py"
    months = []
    for m in (*range(1, YEAR + 1),):
        both = [runs.count(lambda g, m=m, top=top: obs.lands(g, m, top)) for top in (True, False)]
        top, every = (found(now) for now, _ in both)
        months.append([str(m), shown(top.value, "{:.1f}"), plus_minus(top.margin, "{:.1f}"), signed(change(*both[0])[0], "{:.1f}"),
                       shown(every.value, "{:.1f}"), signed(change(*both[1])[0], "{:.1f}")])
    return [runs.nation("Lands after 12 months, by nation", module, lambda g: obs.lands(g, 12),
                        note="the user's yardstick: a good Jotunheim 20+, up to 30 undisturbed"),
            table("Lands by month", module, ["after month", "top half", "± 2 s.e.", "change", "all", "change"], months,
                  [float(r[1]) for r in months if r[1] != "-"])]


def strong_tables(runs: Runs) -> list[dict]:
    module = "decisions/choose_attacks.py, decisions/look_ahead.py"
    return [runs.nation("Games with 20+ lands, by nation", module, lambda g: obs.lands_of(g, 12, 20), "{:.0%}"),
            runs.nation("Games with 12+ lands, by nation", module, lambda g: obs.lands_of(g, 12, 12), "{:.0%}")]


def pace_tables(runs: Runs) -> list[dict]:
    return [runs.nation("Lands won a month in months 2 to 6, by nation", "decisions/choose_attacks.py", obs.pace, "{:.2f}"),
            runs.nation("Month of the second attack, by nation", "decisions/choose_attacks.py, decisions/assign_leaders.py", lambda g: obs.nth_attack(g, 2), up=False,
                        note=f"{obs.NEVER} stands for never"),
            runs.month("Lands attacked by each nation, by month", "decisions/choose_attacks.py", lambda g: obs.monthly(g, "attacks"), "{:.2f}"),
            runs.month("Parties of 12 or more, by month", "decisions/assign_leaders.py", lambda g: obs.monthly(g, "parties"), "{:.2f}"),
            runs.month("Soldiers led, by month", "decisions/recruiting.py, decisions/assign_leaders.py", lambda g: obs.monthly(g, "army"))]


def wins_tables(runs: Runs) -> list[dict]:
    module = "decisions/choose_attacks.py, decisions/win_chances.py, decisions/formations.py"
    every = lambda g: obs.attacks(g, rivals=True)                                             # noqa: E731
    return [*calibration(runs), runs.size("Attacks won, by size of party", module, obs.attacks),
            runs.foe("Attacks won, by kind of enemy", module, every),
            runs.nation("Attacks won, by nation", module, obs.attacks, "{:.0%}"), runs.month("Attacks won, by month", module, obs.attacks, "{:.0%}")]


def price_tables(runs: Runs) -> list[dict]:
    module = "decisions/formations.py, decisions/choose_soldiers.py, decisions/choose_attacks.py"
    return [runs.foe("Gold lost per land won, by kind of enemy", module, obs.price, "{:.0f}"),
            runs.size("Gold lost per land won, by size of party", module, obs.price, "{:.0f}"),
            runs.nation("Gold lost per land won, by nation", module, obs.price, "{:.0f}", up=False),
            runs.month("Gold lost per land won, by month", module, obs.price, "{:.0f}"),
            runs.nation("Commanders lost, by nation", "decisions/formations.py, decisions/army_moves.py", obs.lost_commanders, "{:.2f}", up=False)]


def idle_tables(runs: Runs) -> list[dict]:
    share = "decisions/choose_attacks.py, decisions/army_moves.py"
    return [causes(runs, obs.army_months, "armies", "Army-months by what the army did", "attacks, sieges and guards count as use; all else as idle"),
            causes(runs, obs.soldier_months, "soldiers", "Soldier-months, with and without a leader", "soldiers without a leader never get an order"),
            runs.size("Idle army-months, by size of the army", share, obs.army_months),
            runs.month("Idle army-months, by month", share, obs.army_months, "{:.0%}"),
            runs.nation("Idle army-months, by nation", share, obs.army_months, "{:.0%}", up=False)]


def rest_tables(runs: Runs) -> dict[str, list[dict]]:
    """Forts, mages, what was left unused and the capital's circle."""
    build, study = "decisions/building.py, decisions/budget.py", "decisions/hire_mages.py, decisions/research.py"
    end = lambda key: lambda g: obs.at_end(g, key)                                             # noqa: E731
    return {
        "forts": [runs.month("Forts finished, by month", build, lambda g: obs.monthly(g, "forts done"), "{:.2f}"),
                  runs.month("Forts under way, by month", build, lambda g: obs.monthly(g, "forts building"), "{:.2f}"),
                  runs.nation("Forts finished, by nation", build, end("forts done"), "{:.2f}")],
        "mages": [runs.nation("Mages, by nation", study, end("scholars")), runs.nation("Research levels, by nation", study, end("research")),
                  runs.month("Mages, by month", study, lambda g: obs.monthly(g, "scholars"), "{:.2f}"),
                  runs.month("Research levels, by month", study, lambda g: obs.monthly(g, "research"))],
        "unused": [spending(runs),
                   runs.nation("Gold unspent a month, by nation", "decisions/budget.py, decisions/recruiting.py", lambda g: obs.monthly(g, "left"), "{:.0f}",
                               up=False)],
        "circle": [runs.nation("Capital's circle after 12 months, by nation", "decisions/choose_attacks.py", lambda g: obs.circle(g, 12, runs.maps), "{:.0%}")],
    }


def tables(runs: Runs) -> dict[str, list[dict]]:
    """The deep tables of each topic, by its key."""
    return {"lands": lands_tables(runs), "strong": strong_tables(runs), "pace": pace_tables(runs),
            "wins": wins_tables(runs), "price": price_tables(runs),
            "idle": idle_tables(runs), **rest_tables(runs)}
