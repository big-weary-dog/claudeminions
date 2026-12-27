import subprocess
import sys
import threading
import time

from claudeminions.dominions import game_limit

HOLD = """import sys, time
from pathlib import Path
from claudeminions.dominions import game_limit
with game_limit.slot(1, Path(sys.argv[1])):
    print("in", flush=True)
    time.sleep(60)
"""


def test_never_more_than_the_slots_allow(tmp_path):
    inside, most, lock = 0, 0, threading.Lock()

    def work():
        nonlocal inside, most
        with game_limit.slot(2, tmp_path):
            with lock:
                inside += 1
                most = max(most, inside)
            time.sleep(0.05)
            with lock:
                inside -= 1

    crowd = [threading.Thread(target=work) for _ in range(6)]
    for t in crowd:
        t.start()
    for t in crowd:
        t.join(20)
    assert most == 2 and inside == 0


def test_a_program_that_dies_gives_its_slot_back(tmp_path):
    other = subprocess.Popen([sys.executable, "-c", HOLD, str(tmp_path)], stdout=subprocess.PIPE)
    try:
        assert other.stdout.readline().strip() == b"in"
        assert game_limit._free(1, tmp_path) is None             # taken by another program
    finally:
        other.kill()
        other.wait()
    with game_limit.slot(1, tmp_path):
        pass
