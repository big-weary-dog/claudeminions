"""Turn a recorded game into pages to click through like the game itself: the map, every land and army, every soldier, the gold of each month.

    python scripts/make_after_action.py 71_nuke_b_202.z                  # pages in out/after_action/71_nuke_b_202, open index.html there
    python scripts/make_after_action.py 71_nuke_b_202.z --to somewhere --maps out/mapnuke

The pages hold the game's own pictures: keep them in out/, never in git. A recording can run code when it is read: open only your own.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from claudeminions.after_action import pages  # noqa: E402
from claudeminions.after_action.recording import Recording  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recording", type=Path)
    parser.add_argument("--maps", type=Path, default=Path("out/mapnuke"), help="the folder with the maps")
    parser.add_argument("--to", type=Path, help="the folder to write, out/after_action/<name of the recording> if not given")
    args = parser.parse_args()
    began = time.time()
    page = pages.write(Recording.open(args.recording, args.maps), args.to or Path("out/after_action") / args.recording.stem)
    size = sum(f.stat().st_size for f in page.parent.rglob("*") if f.is_file())
    print(f"{page}  {size / 1e6:.1f} MB, {time.time() - began:.0f} seconds")


if __name__ == "__main__":
    main()
