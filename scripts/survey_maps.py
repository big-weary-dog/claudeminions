"""Forge many worlds without cherry-picking, score them all, and report the spread.

    python scripts/survey_maps.py --seeds 8 --out survey

writes survey.json and survey.html. Each world uses candidates=1, so this shows
what the generator makes on its own rather than what best-of-N hides.
"""
from __future__ import annotations

import argparse
import html
import json
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool, TimeoutError
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BASE: dict[str, dict] = {
    "standard": {},
    "blitz 4p": {"players": 4, "provinces_per_player": 11},
    "duel": {"players": 2, "provinces_per_player": 16},
    "big 12p": {"players": 12, "provinces_per_player": 16},
    "long 5p": {"players": 5, "provinces_per_player": 24},
    "twin": {"symmetry": "twin"},
    "no wrap": {"wrap": "none"},
    "teams": {"players": 8, "team_size": 2},
    "2 water": {"players": 8, "water_players": 2},
    "underworld": {"underworld": True},
    "caves+water": {"players": 8, "underworld": True, "cave_players": 2, "water_players": 1},
    "no fairness": {"fairness": 0.0},
    "wild": {"layout": "wild"},
    "rugged": {"mountains": 2.2, "rivers": 2.2},
}


def suite(names: str | None) -> dict[str, dict]:
    from claudeminions.map_maker.startup import bootstrap
    from claudeminions.map_maker.world import registry
    bootstrap()
    full = dict(BASE)
    full.update({f"land: {n}": {"landform": n} for n in registry.landforms})
    full.update({f"layout: {n}": {"layout": n} for n in registry.layouts})
    full.update({f"theme: {n}": {"theme": n} for n in registry.themes})
    if not names:
        return full
    want = [n.strip() for n in names.split(",")]
    return {k: v for k, v in full.items() if any(k == w or k.startswith(w + ":") for w in want)}


def run(job: tuple[str, dict, int]) -> dict:
    name, changes, seed = job
    from claudeminions.map_maker.world.config import MapConfig
    from claudeminions.map_maker.judge import evaluate
    from claudeminions.map_maker.make_map import forge_one
    row = {"config": name, "seed": seed}
    try:
        t = time.perf_counter()
        world = forge_one(MapConfig(seed=seed, candidates=1, **changes))
        t1 = time.perf_counter()
        r = evaluate(world)
        row.update(forge_s=t1 - t, eval_s=time.perf_counter() - t1, balance=r.balance, interest=r.interest,
                   total=r.total, hard=r.hard_failures, warnings=r.warnings, notes=world.notes,
                   worst=(r.worst_player or {}).get("reason", ""),
                   metrics={m.key: [round(m.value, 4), round(m.score, 4)] for m in r.metrics},
                   axis={m.key: m.axis for m in r.metrics})
    except Exception as exc:                      # a crash is a finding, not a reason to stop
        row["error"] = f"{type(exc).__name__}: {exc}"
    return row


def collect(jobs: list[tuple], workers: int, stall: float) -> list[dict]:
    """Run every job. One that never comes back is recorded as a hang and left behind."""
    rows = []
    with Pool(workers) as pool:                   # leaving the block terminates any stuck worker
        waiting = [pool.apply_async(run, (j,)) for j in jobs]
        for (name, _, seed), w in zip(jobs, waiting):
            try:
                rows.append(w.get(stall))
            except TimeoutError:
                rows.append({"config": name, "seed": seed, "error": f"Hang: no result within {stall:.0f}s"})
    return rows


def histogram(values: list[float], lo=0.0, hi=100.0, bins=20, w=300, h=60) -> str:
    counts, _ = np.histogram(np.clip(values, lo, hi), bins=bins, range=(lo, hi))
    top, bw = max(1, counts.max()), w / bins
    bars = "".join(f'<rect x="{i * bw + 1:.1f}" y="{h - c / top * h:.1f}" width="{bw - 2:.1f}" height="{c / top * h:.1f}">'
                   f"<title>{lo + i * (hi - lo) / bins:.2f}+: {c}</title></rect>" for i, c in enumerate(counts))
    return f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img">{bars}</svg>'


def write_html(rows: list[dict], path: Path) -> None:
    good = [r for r in rows if "error" not in r]
    esc = html.escape
    keys = list(dict.fromkeys(k for r in good for k in r["metrics"]))
    by = defaultdict(list)
    for r in rows:
        by[r["config"]].append(r)
    parts = [f"<h1>Map survey</h1><p>{len(rows)} worlds, {len(rows) - len(good)} crashes, "
             f"{sum(bool(r['hard']) for r in good)} with hard failures. Scores are design conventions, not win rates.</p>",
             "<h2>Scores</h2><div class=row>"]
    for k in ("balance", "interest"):
        v = [r[k] for r in good]
        parts.append(f"<figure>{histogram(v)}<figcaption>{k}: median {np.median(v):.0f}, "
                     f"5th {np.percentile(v, 5):.0f}, 95th {np.percentile(v, 95):.0f}</figcaption></figure>")
    parts.append("</div><h2>By configuration</h2><table><tr><th>Config<th>Worlds<th>Balance<th>Interest<th>Hard fails<th>Crashes"
                 "<th>Most common failure</tr>")
    for name, rs in by.items():
        ok = [r for r in rs if "error" not in r]
        why = Counter(_shape(t) for r in ok for t in r["hard"]) + Counter(r["error"] for r in rs if "error" in r)
        med = (lambda k: f"{np.median([r[k] for r in ok]):.0f}" if ok else "-")
        parts.append(f"<tr><td>{esc(name)}<td>{len(rs)}<td>{med('balance')}<td>{med('interest')}"
                     f"<td>{sum(bool(r['hard']) for r in ok)}<td>{len(rs) - len(ok)}<td>{esc(why.most_common(1)[0][0]) if why else ''}</tr>")
    parts.append("</table><h2>Metric scores</h2><p>Useful metrics spread out. One stuck at either end tells maps apart badly.</p>"
                 "<table><tr><th>Metric<th>Axis<th>Median value<th>Score spread<th>Mean score</tr>")
    for k in keys:
        rs = [r for r in good if k in r["metrics"]]
        s = [r["metrics"][k][1] for r in rs]
        parts.append(f"<tr><td>{esc(k)}<td>{rs[0]['axis'][k]}<td>{np.median([r['metrics'][k][0] for r in rs]):.3g}"
                     f"<td>{histogram(s, 0, 1, 20, 200, 26)}<td>{np.mean(s):.2f}</tr>")
    parts.append("</table><h2>Lowest balance</h2><table><tr><th>Config<th>Seed<th>Balance<th>Interest<th>Why</tr>")
    for r in sorted(good, key=lambda r: r["balance"])[:20]:
        parts.append(f"<tr><td>{esc(r['config'])}<td>{r['seed']}<td>{r['balance']}<td>{r['interest']}"
                     f"<td>{esc('; '.join(r['hard']) or r['worst'])}</tr>")
    css = ("body{font:15px/1.5 system-ui;max-width:1000px;margin:2rem auto;padding:0 1rem;background:#fbfaf7;color:#24211c}"
           "table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.3rem .6rem;border-bottom:1px solid #ddd6c8;"
           "vertical-align:top}svg{fill:#8a5a2b}.row{display:flex;gap:2rem;flex-wrap:wrap}figure{margin:0}")
    path.write_text(f"<!doctype html><meta charset=utf-8><title>Map survey</title><style>{css}</style>" + "".join(parts),
                    encoding="utf-8")


def _shape(text: str) -> str:
    """Drop numbers so the same kind of failure groups together."""
    return "".join("#" if c.isdigit() else c for c in text)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", type=int, default=6)
    ap.add_argument("--first-seed", type=int, default=1)
    ap.add_argument("--configs", help="comma-separated names, or a group: land, layout, theme")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--stall", type=float, default=30, help="seconds to wait on one world before calling it hung")
    ap.add_argument("--out", type=Path, default=Path("survey"))
    a = ap.parse_args()
    jobs = [(n, c, s) for n, c in suite(a.configs).items() for s in range(a.first_seed, a.first_seed + a.seeds)]
    t = time.perf_counter()
    rows = collect(jobs, a.workers, a.stall)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.with_suffix(".json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    write_html(rows, a.out.with_suffix(".html"))
    good = [r for r in rows if "error" not in r]
    print(f"{len(rows)} worlds in {time.perf_counter() - t:.0f}s, {len(rows) - len(good)} crashes, "
          f"{sum(bool(r['hard']) for r in good)} hard failures")
    for e, c in Counter(r["error"] for r in rows if "error" in r).most_common(5):
        print("  crash", c, e, [(r["config"], r["seed"]) for r in rows if r.get("error") == e][:6])
    if good:
        for k in ("balance", "interest", "forge_s", "eval_s"):
            print(f"  {k:9s} p5/50/95/max", *np.round(np.percentile([r[k] for r in good], [5, 50, 95, 100]), 2))


if __name__ == "__main__":
    main()
