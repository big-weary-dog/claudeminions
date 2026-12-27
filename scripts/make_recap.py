"""Make a turn-by-turn page of a game you played. The routine is in docs/playing/recap.md.

    python scripts/make_recap.py keep  SAVE_FOLDER --out out/recap/mygame/saves
    python scripts/make_recap.py shots TRANSCRIPT --out out/recap/mygame
    python scripts/make_recap.py maps  out/recap/mygame --map out/My_Map/My_Map.map --turns turns.json
    python scripts/make_recap.py board out/recap/mygame/saves --map out/My_Map/My_Map.map --game mygame --nations Ulm Pythium
    python scripts/make_recap.py page  mygame.json --map out/My_Map/My_Map.map --out out/war-report
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from claudeminions.recap import align_screenshots, page, saves, screenshots  # noqa: E402

ERAS = {"early": 1, "middle": 2, "late": 3}


def main(argv=None):
    top = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = top.add_subparsers(dest="do", required=True)
    a = sub.add_parser("keep", help="keep a copy of every turn's save while you play; stop with Ctrl+C")
    a.add_argument("save"); a.add_argument("--out", required=True)
    a = sub.add_parser("shots", help="pull screenshots and notes out of a session transcript")
    a.add_argument("transcript"); a.add_argument("--out", required=True)
    a.add_argument("--first", type=int, default=0); a.add_argument("--last", type=int)
    a = sub.add_parser("maps", help="rebuild the map the player saw on each turn")
    a.add_argument("folder"); a.add_argument("--map", required=True)
    a.add_argument("--turns", required=True, help='JSON file: {"1": [first screenshot, last], ...}')
    a = sub.add_parser("board", help="list who held what, from kept saves")
    a.add_argument("saves"); a.add_argument("--map", required=True); a.add_argument("--game", required=True)
    a.add_argument("--nations", nargs="+", required=True); a.add_argument("--era", choices=ERAS, default="middle")
    a = sub.add_parser("page", help="check a game file and build the page")
    a.add_argument("game"); a.add_argument("--map", required=True); a.add_argument("--out", required=True)
    a.add_argument("--state", help="state.json from the maps step"); a.add_argument("--saves", help="folder of kept saves")
    a.add_argument("--save-name", help="the game's name in Dominions"); a.add_argument("--era", choices=ERAS, default="middle")
    o = top.parse_args(argv)
    if o.do == "keep":
        try:
            saves.watch(o.save, o.out)
        except KeyboardInterrupt:
            pass
    elif o.do == "shots":
        print(screenshots.extract(o.transcript, o.out, o.first, o.last), "pictures;", len(screenshots.sheets(o.out)), "contact sheets")
    elif o.do == "maps":
        import json
        align_screenshots.rebuild(o.folder, o.map, json.loads(Path(o.turns).read_text(encoding="utf8")))
    elif o.do == "board":
        found = saves.history(o.saves, Path(o.map).parent, o.game, dict.fromkeys(o.nations, ERAS[o.era]))
        for t, own in found.items():
            for n in o.nations:
                print(f"turn {t} {n}: {sorted(p for p, who in own.items() if who == n)}")
    else:
        truth = None
        if o.saves:
            if not o.save_name:
                top.error("--saves needs --save-name")
            nations = dict.fromkeys(page.load(o.game)["nations"], ERAS[o.era])
            truth = saves.history(o.saves, Path(o.map).parent, o.save_name, nations)
        print(page.build(o.game, o.map, o.state, o.out, truth) / "index.html")


if __name__ == "__main__":
    main()
