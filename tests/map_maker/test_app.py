"""The local server: who may talk to it, and the map maker-look-export round trip."""
import base64
import http.client
import io
import json
import threading
import time
import zipfile
import zlib
from pathlib import Path

import numpy as np
import pytest

from claudeminions.map_maker.app import engine, server as srv, sharing, war_replay
from claudeminions.map_maker.app.jobs import Busy, Runner
from claudeminions.map_maker.world.config import ConfigError, MapConfig, schema

SMALL = {"players": 2, "provinces_per_player": 8, "candidates": 1, "province_px": 90, "seed": 5}


@pytest.fixture(scope="module")
def server():
    s = srv.Server(0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def call(server, method, path, body=None, headers=None, raw=False):
    port = server.server_address[1]
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    h = {"Host": f"127.0.0.1:{port}"}
    if method == "POST":
        h["Content-Type"] = "application/json"
        body = body if isinstance(body, (bytes, str)) else json.dumps(body or {})
    h.update(headers or {})
    c.request(method, path, body, h)
    r = c.getresponse()
    data = r.read()
    c.close()
    return r.status, (data if raw else json.loads(data)), r


def wait(server, job):
    end = time.time() + 120
    while job["state"] == "running" and time.time() < end:
        time.sleep(0.05)
        job = call(server, "GET", f"/api/job/{job['id']}")[1]
    return job


@pytest.fixture(scope="module")
def world(server):
    status, job, _ = call(server, "POST", "/api/forge", {"config": SMALL})
    assert status == 202
    job = wait(server, job)
    assert job["state"] == "done", job["error"]
    return job["result"]


# -- who may talk to it -----------------------------------------------------------
def test_listens_on_this_pc_only(server):
    assert server.server_address[0] == "127.0.0.1"


@pytest.mark.parametrize("host", ["evil.example", "evil.example:80", "127.0.0.1", "127.0.0.1:1", ""])
def test_foreign_host_refused(server, host):
    assert call(server, "GET", "/api/schema", headers={"Host": host})[0] == 403


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://127.0.0.1:1"])
def test_foreign_origin_refused(server, origin):
    assert call(server, "POST", "/api/forge", {"config": SMALL}, {"Origin": origin})[0] == 403


def test_own_origin_and_localhost_accepted(server):
    port = server.server_address[1]
    ok = call(server, "GET", "/api/schema", headers={"Host": f"localhost:{port}", "Origin": f"http://localhost:{port}"})
    assert ok[0] == 200


def test_form_posts_refused(server):
    assert call(server, "POST", "/api/forge", b"{}", {"Content-Type": "text/plain"})[0] == 415


def test_refusals_always_arrive(server):
    for _ in range(150):
        assert call(server, "POST", "/api/forge", b"x" * 5000, {"Content-Type": "text/plain"})[0] == 415


def test_oversized_and_broken_bodies(server):
    assert call(server, "POST", "/api/forge", b"{nope")[0] == 400
    assert call(server, "POST", "/api/forge", b"[]")[0] == 400
    assert call(server, "POST", "/api/forge", b"", {"Content-Length": str(srv.MAX_BODY + 1)})[0] == 413


@pytest.mark.parametrize("path", ["/../server.py", "/..%2fserver.py", "/static/app.js", "/server.py", "/nothing.js", "/C:/x.js"])
def test_only_static_files_are_served(server, path):
    assert call(server, "GET", path)[0] == 404


@pytest.mark.parametrize("path", ["/", "/app.js", "/map.js", "/controls.js", "/style.css", "/icon.svg"])
def test_static_files(server, path):
    status, body, r = call(server, "GET", path, raw=True)
    assert status == 200 and body
    assert "default-src 'none'" in r.getheader("Content-Security-Policy")
    assert b"http://" not in body.replace(b"http://www.w3.org/2000/svg", b"") and b"https://" not in body


# -- forging -------------------------------------------------------------------------
def test_schema_matches_config(server):
    got = call(server, "GET", "/api/schema")[1]
    assert [g["key"] for g in got] == [s["key"] for s in schema()]
    assert "kraken" in [c["name"] for c in next(g for g in got if g["key"] == "landform")["choices"]]


def test_world_details(server, world):
    w = call(server, "GET", f"/api/world/{world}")[1]
    prov = w["planes"][0]["provinces"]
    assert len(prov) == 16 and sorted(p["start"] for p in prov if p["start"] is not None) == [0, 1]
    assert w["report"]["players"] and 0 <= w["report"]["balance"] <= 100
    assert w["config"]["seed"] == 5
    assert world in [s["id"] for s in call(server, "GET", "/api/worlds")[1]]


def test_label_picture_carries_province_ids(server, world):
    from PIL import Image
    status, body, _ = call(server, "GET", f"/api/world/{world}/0/labels", raw=True)
    px = np.asarray(Image.open(io.BytesIO(body))).astype(int)
    ids = px[..., 0] + 256 * px[..., 1]
    assert status == 200 and set(np.unique(ids)) == set(range(1, 17))


def test_paintings(server, world):
    from PIL import Image
    for kind, limit in (("summer", 4000), ("winter", 4000), ("draft_summer", engine.DRAFT_WIDTH), ("thumb", srv.THUMB_WIDTH)):
        status, body, _ = call(server, "GET", f"/api/world/{world}/0/{kind}", raw=True)
        assert status == 200
        assert 100 < Image.open(io.BytesIO(body)).width <= limit
    assert call(server, "GET", f"/api/world/{world}/5/summer")[0] == 404


def test_download_holds_the_map(server, world):
    status, body, r = call(server, "GET", f"/api/world/{world}/download", raw=True)
    assert status == 200 and ".zip" in r.getheader("Content-Disposition")
    names = zipfile.ZipFile(io.BytesIO(body)).namelist()
    assert any(n.endswith(".map") for n in names)
    assert len({n.split("/")[0] for n in names}) == 1
    tga = zipfile.ZipFile(io.BytesIO(body)).read(next(n for n in names if n.endswith(".tga") and "winter" not in n))
    from PIL import Image
    colours = Image.open(io.BytesIO(tga)).convert("RGB").getcolors(1 << 24)
    assert len(colours) > 2000, "the export used the flat placeholder painter"


def test_install_goes_where_the_game_looks(server, world, tmp_path, monkeypatch):
    from claudeminions.dominions import install
    monkeypatch.setattr(install, "user_dir", lambda: tmp_path / "missing")
    status, data, _ = call(server, "POST", f"/api/world/{world}/install")
    assert status == 409 and "Start the game once" in data["error"]
    monkeypatch.setattr(install, "user_dir", lambda: tmp_path)
    monkeypatch.setattr(install, "maps_dir", lambda: tmp_path / "maps")
    status, data, _ = call(server, "POST", f"/api/world/{world}/install")
    assert status == 200 and list((tmp_path / "maps").glob("*/*.map"))


def test_game_check_reports_back(server, world, monkeypatch):
    from claudeminions import dominions
    monkeypatch.setattr(dominions, "check_in_game", lambda folder, turns: dominions.GameCheck(False, "needs_pretender", "Make one"))
    status, job, _ = call(server, "POST", f"/api/world/{world}/check")
    job = wait(server, job)
    assert status == 202 and job["state"] == "done"
    assert job["result"]["ok"] is False and job["result"]["message"] == "Make one"
    assert any("pretender" in s for s in job["result"]["steps"])


def test_hopeless_settings_are_explained(server, monkeypatch):
    from claudeminions.map_maker.make_map import ForgeError

    def no(*a):
        raise ForgeError("No playable world fits.")
    monkeypatch.setattr(engine, "forge", no)
    job = wait(server, call(server, "POST", "/api/forge", {"config": SMALL})[1])
    assert job["state"] == "failed" and job["error"] == "No playable world fits."


def test_bad_settings_are_explained(server):
    status, data, _ = call(server, "POST", "/api/forge", {"config": {"players": 99}})
    assert status == 400 and "players" in data["error"]
    status, data, _ = call(server, "POST", "/api/forge", {"config": {"colour": "red"}})
    assert status == 400 and "colour" in data["error"]


def test_unknown_things_are_404(server):
    assert call(server, "GET", "/api/world/w999")[0] == 404
    assert call(server, "GET", "/api/job/999")[0] == 404


def test_surprise_respects_locks_and_is_valid():
    engine.boot()
    import random
    base = MapConfig(players=7, landform="rift", seed=3)
    rng = random.Random(1)
    seen = set()
    for _ in range(60):
        c = engine.surprise(base, {"landform", "seed", "players"}, rng)
        assert (c.landform, c.seed, c.players) == ("rift", 3, 7)
        c.validate()
        seen.add(c.theme)
    assert len(seen) > 4


def test_first_page_load_boots_once(tmp_path):
    """The page fires several requests at once; a fresh process must survive that."""
    import subprocess
    import sys
    code = ("import threading\nfrom claudeminions.map_maker.app import engine\nbad = []\n"
            "def go():\n    try: engine.boot()\n    except Exception as e: bad.append(e)\n"
            "ts = [threading.Thread(target=go) for _ in range(8)]\n[t.start() for t in ts]; [t.join() for t in ts]\n"
            "raise SystemExit(str(bad) if bad else 0)")
    r = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[2], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_surprise_keeps_named_nations():
    c = engine.surprise(MapConfig(players=2, nations=[50, 57], name="Mine", candidates=2), set())
    assert (c.players, c.nations, c.name, c.candidates) == (2, [50, 57], "Mine", 2)


def test_studio_paints_once_and_hands_out_copies(monkeypatch):
    calls = []

    def slow(world, **kw):
        calls.append(kw)
        time.sleep(0.05)
        return np.zeros((4, 4, 3), np.uint8)
    monkeypatch.setattr(engine, "part", lambda *a: slow)
    s, w, got = engine.Studio(), object(), []
    ts = [threading.Thread(target=lambda: got.append(s.render(w, 0, False, 4, 4))) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    got[0][:] = 9
    assert len(calls) == 1 and not s.render(w, 0, False, 4, 4).any()


def test_missing_part_is_one_sentence():
    with pytest.raises(engine.PartMissing, match="unavailable"):
        engine.part("no_such_part", "anything")


# -- sharing ----------------------------------------------------------------------------
def test_share_code_round_trip():
    engine.boot()
    for c in (MapConfig(), MapConfig(players=9, theme="savannah", seed=123456, name="Caf\u00e9 \"war\"", options={"meteors": 2}),
              MapConfig(players=2, nations=[50, 57])):
        code = sharing.share_code(c)
        assert code.startswith("PF1-") and len(code) < 220 and " " not in code
        assert sharing.read_settings(f"  {code[:20]}\n{code[20:]} ") == c
        assert sharing.read_settings(c.to_json()) == c


def test_bad_codes_are_explained():
    good = sharing.share_code(MapConfig(players=9, seed=77))
    bomb = "PF1-" + base64.urlsafe_b64encode(zlib.compress(b" " * 50_000_000)).decode()
    for text in (good[:-6], "PF1-!!!", "PF1-", bomb):
        with pytest.raises(ConfigError, match="incomplete or mistyped"):
            sharing.read_settings(text)
    for text in ("hello", ""):
        with pytest.raises(ConfigError, match="neither"):
            sharing.read_settings(text)
    with pytest.raises(ConfigError, match="players"):
        sharing.read_settings('{"players": 500}')


def test_share_and_read_over_http(server):
    code = call(server, "POST", "/api/share", {"config": SMALL})[1]["code"]
    assert call(server, "POST", "/api/read", {"text": code})[1]["seed"] == 5
    assert call(server, "POST", "/api/read", {"text": "PF1-x"})[0] == 400


def test_poster(server, world):
    from PIL import Image
    status, body, r = call(server, "GET", f"/api/world/{world}/0/poster_summer_names", raw=True)
    assert status == 200 and ".png" in r.getheader("Content-Disposition")
    img = Image.open(io.BytesIO(body))
    assert img.format == "PNG" and len(body) <= sharing.MAX_POSTER
    plain = Image.open(io.BytesIO(call(server, "GET", f"/api/world/{world}/0/poster_summer", raw=True)[1]))
    assert plain.size == img.size and plain.tobytes() != img.tobytes()


def test_poster_shrinks_to_fit(server, world, monkeypatch):
    monkeypatch.setattr(sharing, "MAX_POSTER", 2_000_000)
    noise = np.random.default_rng(0).integers(0, 250, (900, 1440, 3), np.uint8)
    assert len(sharing.poster(server.app.entry(world).world, noise)) <= 2_000_000


# -- optional parts ------------------------------------------------------------------------
def test_rerolls_and_arena_stay_hidden_until_they_exist(server, world, monkeypatch):
    real = engine.part

    def without(module, attr):
        if attr in ("REROLLS", "reroll", "summary"):
            raise engine.PartMissing(attr)
        return real(module, attr)
    monkeypatch.setattr(engine, "part", without)
    assert call(server, "GET", "/api/state")[1]["rerolls"] == {}
    assert call(server, "GET", f"/api/world/{world}")[1]["arena"] is None
    assert call(server, "POST", "/api/reroll", {"config": SMALL, "part": "rivers"})[0] == 400


def test_rerolls_and_arena_appear_when_they_exist(server, world, monkeypatch):
    real = engine.part
    extra = {"REROLLS": {"names": "names"}, "reroll": lambda c, p: c.replace(seed=99),
             "summary": lambda w: {"headline": "h", "rows": []}}
    monkeypatch.setattr(engine, "part", lambda m, a: extra[a] if a in extra else real(m, a))
    assert call(server, "GET", "/api/state")[1]["rerolls"] == {"names": "names"}
    assert call(server, "POST", "/api/reroll", {"config": SMALL, "part": "names"})[1]["seed"] == 99
    assert call(server, "GET", f"/api/world/{world}")[1]["arena"]["headline"] == "h"


# -- wars --------------------------------------------------------------------------------
def war_log(world):
    caps = [(0, p.index) for p in world.planes[0].provinces if p.start is not None][:2]
    free = [(0, p.index) for p in world.planes[0].provinces if p.passable and p.start is None][:3]
    return {"source": "dominions", "exact": True, "players": [{"id": 50, "nation": "Ulm"}, {"id": 57, "nation": "Man"}], "turns": [
        {"turn": 2, "owners": [[*free[0], 57], [*caps[0], 57]], "events": [
            {"kind": "battle", "plane": 0, "province": caps[0][1], "players": [50, 57]}]},
        {"turn": 0, "owners": [[*caps[0], 50], [*caps[1], 57], [*free[2], 0]]},
        {"turn": 1, "season": "spring", "owners": [[*free[0], 50], [*free[1], 57]]}]}


def test_log_becomes_counts_and_a_story(server, world):
    w = server.app.entry(world).world
    r = war_replay.prepare(war_log(w), w)
    assert r["label"] == "From a real Dominions 6 AI game" and not r["simulated"]
    assert [t["turn"] for t in r["turns"]] == [0, 1, 2]
    assert [t["counts"] for t in r["turns"]] == [[1, 1], [2, 2], [0, 4]]
    assert r["turns"][2]["won"] == [0, 2] and r["turns"][2]["lost"] == [2, 0]
    assert r["turns"][0]["owners"][-1][2] != 0 and len(r["turns"][0]["owners"]) == 2      # independents are nobody
    story = " ".join(r["story"])
    assert "Man held the most land: 4" in story and "Ulm lost their last province on turn 2" in story
    assert "Ulm against Man, with 1 battle between" in story


@pytest.mark.parametrize("source,exact,want", [("dominions", False, "Reconstructed"), ("dominions", "yes", "Reconstructed"),
                                                ("simulation", True, "Simulation"), ("", False, "Reconstructed")])
def test_label_never_overclaims(source, exact, want, server, world):
    w = server.app.entry(world).world
    assert war_replay.prepare({**war_log(w), "source": source, "exact": exact}, w)["label"] == want


def test_log_for_another_world_is_refused(server, world):
    w = server.app.entry(world).world
    for bad in ({"turns": []}, {"players": []}, {"turns": [{"turn": 0, "owners": [[0, 9999, 50]]}]}, {"turns": [{"turn": 0, "owners": [[7, 0, 50]]}]}):
        with pytest.raises(ValueError):
            war_replay.prepare({**war_log(w), **bad}, w)


def test_simulation_matches_the_evaluator(server, world):
    from claudeminions.map_maker.judge import opening_simulation
    from claudeminions.map_maker.judge.context import EvalContext
    w = server.app.entry(world).world
    r = war_replay.prepare(war_replay.simulate(w), w)
    want = opening_simulation._play(EvalContext(w), [0, 1], opening_simulation.TURNS)[0]
    assert np.array_equal(np.array([t["counts"] for t in r["turns"][1:]]).T, want)


def test_war_over_http(server, world, monkeypatch):
    monkeypatch.setattr(engine, "wars", lambda: ["simulation"])
    assert call(server, "GET", f"/api/world/{world}/war/simulation")[0] == 404
    assert call(server, "POST", f"/api/world/{world}/war/real")[0] == 501
    job = wait(server, call(server, "POST", f"/api/world/{world}/war/simulation")[1])
    assert job["state"] == "done", job["error"]
    assert call(server, "GET", f"/api/world/{world}/war/simulation")[1]["label"] == "Simulation"


def test_real_war_waits_until_the_game_is_ready(server, monkeypatch):
    real = engine.part
    monkeypatch.setattr(engine, "part", lambda m, a: (lambda: "Make a god first.") if (m, a) == ("ai_wars", "ready") else real(m, a))
    state = call(server, "GET", "/api/state")[1]
    assert state["wars"] == ["simulation"] and state["war_hint"] == "Make a god first."


def test_recorder_note_and_summary_are_kept(server, world):
    w = server.app.entry(world).world
    log = {**war_log(w), "note": "Read from saves."}
    log["turns"][0]["summary"] = "Man struck."
    r = war_replay.prepare(log, w)
    assert r["note"] == "Read from saves." and r["turns"][2]["summary"] == "Man struck."
    assert war_replay.prepare({**log, "source": "simulation"}, w)["note"] != "Read from saves."


def test_log_that_contradicts_itself_is_not_called_exact(server, world):
    w = server.app.entry(world).world
    log = war_log(w)
    log["turns"][0]["stats"] = {"57": {"provinces": 4}}
    assert war_replay.prepare(log, w)["label"].startswith("From a real")
    log["turns"][0]["stats"] = {57: {"provinces": 7}}
    assert war_replay.prepare(log, w)["label"] == "Reconstructed"


def test_nobody_can_own_solid_rock(server, world, monkeypatch):
    from claudeminions.map_maker.world.model import Province
    w = server.app.entry(world).world
    log = {**war_log(w), "turns": [{"turn": 0, "owners": [[0, 0, 50]]}]}
    monkeypatch.setattr(Province, "passable", property(lambda p: False))
    with pytest.raises(ValueError, match="solid rock"):
        war_replay.prepare(log, w)


def test_real_war_can_be_stopped(server, world, monkeypatch):
    def endless(w, progress):
        while True:
            progress(0.1, "Turn 1")
            time.sleep(0.01)
    real = engine.part
    monkeypatch.setattr(engine, "part", lambda m, a: {("arena.replay", "war"): endless, ("ai_wars", "ready"): lambda: ""}.get((m, a)) or real(m, a))
    assert "real" in call(server, "GET", "/api/state")[1]["wars"]
    job = call(server, "POST", f"/api/world/{world}/war/real")[1]
    call(server, "POST", f"/api/job/{job['id']}/cancel")
    assert wait(server, job)["state"] == "cancelled"


# -- jobs ------------------------------------------------------------------------------
def test_cancel_stops_the_work():
    r, started = Runner(), threading.Event()

    def work(job):
        for _ in range(1000):
            started.set()
            job.tick(0.1, "step")
            time.sleep(0.01)
    job = r.start("forge", work)
    started.wait(5)
    with pytest.raises(Busy):
        r.start("forge", work)
    job.cancel()
    assert job.finished.wait(5) and job.state == "cancelled"
    assert r.current() is None


def test_failure_is_reported(capsys):
    job = Runner().start("forge", lambda j: 1 / 0)
    job.finished.wait(5)
    assert job.state == "failed" and "ZeroDivisionError" in job.error
