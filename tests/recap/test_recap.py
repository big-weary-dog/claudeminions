"""The game recap: finding screenshots on a map, reading kept saves, checking and building the page."""
import json
import struct

import numpy as np
import pytest
from PIL import Image

from claudeminions.ai_wars.save_file import MAGIC, SaveError, game_name, read_save, turn_of
from claudeminions.recap import align_screenshots, page, saves, screenshots
from ai_wars.test_ai_wars import LINKED, make_save, put


def test_your_own_game_opens_only_by_its_name(tmp_path):
    file = put(tmp_path, make_save({1: 50, 2: 57, 3: 0, 4: 50}, name=game_name("mine")))
    assert read_save(file, LINKED, {50, 57}, "mine").owners == {1: 50, 2: 57, 3: 0, 4: 50}
    for other in ("min", "mine2", "yours", None):
        with pytest.raises(SaveError, match="stays closed"):
            read_save(file, LINKED, {50, 57}, other)


def test_each_turn_is_kept_once(tmp_path):
    live = tmp_path / "live"
    live.mkdir()
    for turn in (1, 1, 2):
        (live / "ftherlnd").write_bytes(MAGIC + bytes(4) + struct.pack("<II", 641, turn))
        saves.keep(live, tmp_path / "kept")
    assert sorted(f.name for f in (tmp_path / "kept").iterdir()) == ["turn001", "turn002"]
    assert turn_of(tmp_path / "kept" / "turn002" / "ftherlnd") == 2


@pytest.fixture
def small_map(tmp_path):
    """Two provinces that wrap both ways, on blotchy ground a screenshot can be matched to."""
    rng = np.random.default_rng(3)
    coarse = Image.fromarray(rng.integers(20, 230, (40, 64, 3), np.uint8))
    art = np.array(coarse.resize((1600, 1000), Image.BICUBIC)).clip(0, 254).astype(np.uint8)
    art[500, 400] = art[500, 1200] = 255
    Image.fromarray(art).save(tmp_path / "m.tga")
    rows = "".join(f"#pb 0 {y} 800 1\n#pb 800 {y} 800 2\n" for y in range(1000))
    (tmp_path / "m.map").write_text('#landname 1 "Home"\n#landname 2 "Away <i>"\n' + rows, encoding="utf8")
    return tmp_path / "m.map"


def test_a_screenshot_is_found_across_the_edge_of_the_map(small_map):
    gmap = align_screenshots.GameMap(small_map)
    z, x, y = .235, 330, 200                       # the window hangs over the right and lower edges
    big = np.array(Image.fromarray(gmap.art).resize((int(1600 * z), int(1000 * z)), Image.BOX))
    shot = np.tile(big, (3, 3, 1))[y:y + 289, x:x + align_screenshots.WORK]
    score, zoom, ox, oy = align_screenshots.find(Image.fromarray(shot), gmap)
    assert score > .95 and zoom == z
    assert (ox - x) % big.shape[1] in (0, 1, big.shape[1] - 1) and (oy - y) % big.shape[0] in (0, 1, big.shape[0] - 1)


GAME = {
    "title": "T", "about": "A", "intro": "I </script>", "notes": ["N"], "player": "Us",
    "nations": {"Us": {"color": "#112233", "home": 1}}, "thrones": {}, "claimed": {}, "gates": [], "forts": [],
    "tokens": {}, "moments": [], "graphs": {}, "provinces": {"Us": [1, 2]}, "changes": {"Us": {"1": [1], "2": [2]}},
    "turns": [{"season": "s", "gold": 1, "income": 1, "upkeep": 0, "happened": ["</script><b>x"], "orders": []}] * 2,
    "battles": [{"turn": 2, "at": 2, "won": True, "note": "", "sides": [
        {"nation": "Us", "start": 5, "lost": 1, "units": ["Men 4/0/1"], "guard": ["Chief 1/2/0"]}]}],
}


def written(tmp_path, **change):
    (tmp_path / "g.json").write_text(json.dumps(GAME | change), encoding="utf8")
    return tmp_path / "g.json"


def test_page_is_built_and_text_cannot_break_out(small_map, tmp_path):
    out = page.build(written(tmp_path), small_map, None, tmp_path / "out", {2: {1: "Us", 2: "Us"}})
    assert "</script>" not in (out / "data.js").read_text(encoding="utf8")
    text = (out / "index.html").read_text(encoding="utf8")
    assert "{{" not in text and "I &lt;/script&gt;" in text


@pytest.mark.parametrize("change, why", [
    ({"provinces": {"Us": [1, 3]}}, "the game counted 3"),
    ({"changes": {"Us": {"1": [1], "2": [-2]}}}, "did not hold"),
    ({"battles": [{**GAME["battles"][0], "won": False}]}, "does not fit who holds"),
    ({"battles": [{**GAME["battles"][0], "sides": [{"nation": "Us", "start": 9, "lost": 1, "units": ["Men 4/0/1"]}]}]}, "add up to 4"),
])
def test_a_game_file_that_contradicts_itself_is_refused(small_map, tmp_path, change, why):
    with pytest.raises(ValueError, match=why):
        page.build(written(tmp_path, **change), small_map, None, tmp_path / "out")


def test_a_save_that_disagrees_is_reported(tmp_path):
    bad = page.check(page.load(written(tmp_path)), {1: "Home", 2: "Away"}, {2: {1: "Us"}})
    assert any("in the save" in line for line in bad)


def test_pictures_come_out_of_a_transcript_once(tmp_path):
    import base64
    import io
    f = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(f, "PNG")
    block = {"type": "tool_result", "content": [{"type": "image", "source": {"data": base64.b64encode(f.getvalue()).decode()}}]}
    row = json.dumps({"type": "user", "timestamp": "2026-01-01T10:00:00Z", "message": {"content": [block]}})
    (tmp_path / "t.jsonl").write_text(row + "\n" + row + "\n", encoding="utf8")
    assert screenshots.extract(tmp_path / "t.jsonl", tmp_path / "o") == 1
    assert len(screenshots.sheets(tmp_path / "o")) == 1
