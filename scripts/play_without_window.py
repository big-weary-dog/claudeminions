"""Let a scripted player play Dominions 6 with no window, and read its battles blow by blow.

    python scripts/play_without_window.py play out/Forge_Test --turns 20 --out out/games
    python scripts/play_without_window.py battles out/games --turn 12
    python scripts/play_without_window.py battles some/log.txt

    python scripts/play_without_window.py new out/mygame out/Forge_Test --nation 73
    python scripts/play_without_window.py show out/mygame                (or --json for state and options as data)
    python scripts/play_without_window.py act out/mygame orders.json     (or - to read them from standard input)
    python scripts/play_without_window.py end out/mygame
    python scripts/play_without_window.py help                           (every order; --json for the schema, --tool for a tool)

play     hosts a new game against the computer: orders go straight into the order file.
battles  breaks down every battle in a kept turn or in any log the game wrote with -d.
new, show, act and end play a kept game one step at a time, from any language or by a language model.
adventure  opens Dominions as a text adventure in your browser.
court      lets several people share one nation, each with a part in it. See docs/playing/court.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from claudeminions.ai_wars.play import AI_LEVELS, plane_files, read_links  # noqa: E402
from claudeminions.battles.battle_log import read_battles, report  # noqa: E402
from claudeminions.bot.questions import options, report, situation  # noqa: E402
from claudeminions.dominions import plain_orders  # noqa: E402
from claudeminions.dominions.hosted_game import Match, MatchError  # noqa: E402
from claudeminions.dominions.play_without_window import play  # noqa: E402
from claudeminions.map_maker.world import land_value  # noqa: E402


def run_play(args) -> None:
    diary = play(args.map, args.turns, level=args.level, keep=args.out, say=lambda text: print(text, flush=True))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "diary.json").write_text(json.dumps(asdict(diary) | {"map": str(args.map)}, indent=1, ensure_ascii=False), "utf-8")
    print(f"\n{diary.ended or 'All turns played.'} Every turn's files, logs and the diary are in {args.out}")


def run_battles(args) -> None:
    nations = {n: row["name"] for n, row in land_value.nations().items()}
    names: dict[int, str] = {}
    diary = args.source / "diary.json"
    if diary.exists() and (folder := Path(json.loads(diary.read_text("utf-8"))["map"])).exists():
        names = read_links([f.read_text("latin-1") for f in plane_files(folder)])[1]
    logs = [args.source] if args.source.is_file() else sorted(args.source.glob("**/log.txt"))
    kinds: dict[int, str] = {}
    shown = 0
    for log in logs:
        turns = list(log.parent.glob("*.trn"))
        found = read_battles(log.read_text("utf-8", "replace"), names, turns[0].read_bytes() if len(turns) == 1 else None, kinds)
        if args.turn and log.parent.name != f"turn{args.turn + 1:03}":       # orders of turn N are fought on the way to N+1
            continue
        for b in found:
            if args.nation is None or args.nation in b.sides:
                print(report(b, nations, not args.short), end="\n\n")
                shown += 1
    print(f"{shown} battles.")


def _print(data) -> None:
    print(json.dumps(data, indent=1, ensure_ascii=False))


def run_new(args) -> None:
    match = Match.create(args.game, args.map, args.nation, args.level, args.goal)
    _print({"game": str(args.game), "you": match.seats, "rivals": match.about["rivals"], "turn": 1})


def run_show(args) -> None:
    view = Match.open(args.game).view(args.nation)
    if args.json:
        _print({"state": situation.state(view), "options": options.options(view)})
    else:
        print(report.text(view))


def run_act(args) -> None:
    match = Match.open(args.game)
    view = match.view(args.nation)
    words = sys.stdin.read() if str(args.orders) == "-" else args.orders.read_text("utf-8-sig")
    try:
        results = plain_orders.apply(view, json.loads(words))
    except json.JSONDecodeError as exc:
        raise plain_orders.BadAction(f"The orders are not valid JSON: {exc}") from None
    match.save(view)
    _print(results)
    if not all(r["ok"] for r in results):
        raise SystemExit(1)


def run_end(args) -> None:
    match = Match.open(args.game)
    done = match.host()
    nations = {n: row["name"] for n, row in land_value.nations().items()}
    _print({"turn": done.turn, "ended": done.ended, "refused": done.refused, "cheat": done.cheat,
            "battles": [{"at": b.province, "place": b.place, "attacker": nations.get(b.attacker, "independent"),
                         "defender": nations.get(b.defender, "independent"), "winner": nations.get(b.winner, "independent"),
                         "report": report(b, nations, args.rounds)} for b in done.battles]})


def run_help(args) -> None:
    if args.json or args.tool:
        _print(plain_orders.tool() if args.tool else plain_orders.schema())
    else:
        print(plain_orders.handbook())


def run_adventure(args) -> None:
    from claudeminions.text_adventure.server import serve

    serve(args.port, args.map, args.games, not args.no_browser)


def run_court(args) -> None:
    from claudeminions.court.server import serve

    serve(args.port, args.map, args.folder, args.nation, args.level, args.alone, not args.no_browser)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("play")
    p.add_argument("map", type=Path, help="a map folder this map maker exported")
    p.add_argument("--turns", type=int, default=20)
    p.add_argument("--level", choices=AI_LEVELS, default="normal")
    p.add_argument("--out", type=Path, default=Path("out/games"))
    p.set_defaults(run=run_play)
    p = sub.add_parser("battles")
    p.add_argument("source", type=Path, help="a folder written by play, or one log file")
    p.add_argument("--turn", type=int, help="only the battles fought when this turn's orders were carried out")
    p.add_argument("--nation", type=int, help="only battles of this nation id (Middle Age Ulm is 60)")
    p.add_argument("--short", action="store_true", help="leave out the round by round part")
    p.set_defaults(run=run_battles)
    p = sub.add_parser("new")
    p.add_argument("game", type=Path, help="a new folder for the game")
    p.add_argument("map", type=Path, help="a map folder this map maker exported")
    p.add_argument("--nation", type=int, action="append", help="a nation you give orders for; repeat it for more (Middle Age Ulm is 60)")
    p.add_argument("--level", choices=AI_LEVELS, default="normal")
    p.add_argument("--goal", choices=("conquest", "thrones"), default="conquest")
    p.set_defaults(run=run_new)
    for name, run in (("show", run_show), ("act", run_act), ("end", run_end)):
        p = sub.add_parser(name)
        p.add_argument("game", type=Path)
        if name == "act":
            p.add_argument("orders", type=Path, help="a JSON file with a list of orders, or -")
        if name == "end":
            p.add_argument("--rounds", action="store_true", help="tell battles round by round")
        else:
            p.add_argument("--nation", type=int, help="whose turn, when you play more than one")
        if name == "show":
            p.add_argument("--json", action="store_true")
        p.set_defaults(run=run)
    p = sub.add_parser("help")
    p.add_argument("--json", action="store_true")
    p.add_argument("--tool", action="store_true")
    p.set_defaults(run=run_help)
    p = sub.add_parser("adventure")
    p.add_argument("--map", type=Path, help="a map folder; without one it makes a world")
    p.add_argument("--games", type=Path, default=Path("out/adventures"))
    p.add_argument("--port", type=int, default=8770)
    p.add_argument("--no-browser", action="store_true")
    p.set_defaults(run=run_adventure)
    p = sub.add_parser("court")
    p.add_argument("--map", type=Path, help="a map folder; without one it makes a world")
    p.add_argument("--folder", type=Path, default=Path("out/court"), help="where this court is kept; it goes on if there is one")
    p.add_argument("--nation", type=int, default=60)
    p.add_argument("--level", choices=AI_LEVELS, default="normal")
    p.add_argument("--alone", type=int, default=3, help="months that the steward plays before anyone comes to court")
    p.add_argument("--port", type=int, default=8780)
    p.add_argument("--no-browser", action="store_true")
    p.set_defaults(run=run_court)
    args = parser.parse_args()
    try:
        args.run(args)
    except (MatchError, plain_orders.BadAction) as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
