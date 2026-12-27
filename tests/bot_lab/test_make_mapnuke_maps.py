"""The parts of scripts/make_mapnuke_maps.py that are ours. No network, no .NET."""
import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "make_mapnuke_maps.py"
spec = importlib.util.spec_from_file_location("make_mapnuke_maps", SCRIPT)
maker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(maker)


def spots(layout, kind):
    return [(int(s.findtext("X")), int(s.findtext("Y"))) for s in layout.iter("Spawn") if s.findtext("SpawnType") == kind]


def around(layout, spot, others):
    """Where the others lie, seen from this spot, on a map without edges."""
    wide, high = int(layout.findtext("XSize")), int(layout.findtext("YSize"))
    return sorted(((x - spot[0]) % wide, (y - spot[1]) % high) for x, y in others)


@pytest.mark.parametrize("players", [2, 4, 6, 8, 12, 24])
def test_every_start_of_our_layout_has_24_lands_and_the_same_surroundings(players):
    layout = maker.lattice(players)
    assert maker.size(layout) == (players, players, 24)
    starts, thrones = spots(layout, "PLAYER"), spots(layout, "THRONE")
    assert len({*starts, *thrones}) == 2 * players
    assert len({str((around(layout, s, starts), around(layout, s, thrones))) for s in starts}) == 1


def small(name):
    text = "<Layout><Name>{}</Name><XSize>4</XSize><YSize>8</YSize>{}</Layout>"
    return ET.fromstring(text.format(name, "".join(f"<Spawn><X>{i}</X><Y>1</Y><SpawnType>PLAYER</SpawnType></Spawn>" for i in range(2))))


def test_mapnukes_own_layout_comes_before_ours():
    known = [small("Plain"), small("Hexagonal")]
    assert maker.chosen(known, 2, 16).findtext("Name") == "Plain"
    assert maker.chosen(known, 2, 24, "Hexagonal").findtext("Name") == "Hexagonal"
    assert "cut down" in maker.chosen(known, 2, 24).findtext("Name")
    with pytest.raises(SystemExit, match="16 .Hexagonal., 16 .Plain."):
        maker.chosen(known, 2, 20)
    with pytest.raises(SystemExit, match="nothing"):
        maker.chosen(known, 5, 24)


def test_a_method_is_cut_out_whole():
    text = "class A\n{\n    private int one(int n)\n    {\n        if (n > 0)\n        {\n            n = 1;\n        }\n    }\n\n    private void two()\n    {\n    }\n}\n"
    cut = maker.cut_out(text, ("one",))
    assert "n = 1;" in cut and "two" not in cut and cut.count("{") == cut.count("}")
    with pytest.raises(SystemExit, match="three"):
        maker.cut_out(text, ("three",))


def test_a_stopped_run_leaves_no_half_folder(tmp_path, monkeypatch):
    made, there = tmp_path / "made", tmp_path / "there"
    made.mkdir()
    (made / "a").write_text("a")

    def stopped(made, to):
        Path(to).mkdir()
        raise KeyboardInterrupt
    with monkeypatch.context() as m, pytest.raises(KeyboardInterrupt):
        m.setattr(maker.shutil, "copytree", stopped)
        maker.keep(made, there)
    assert not there.exists()
    maker.keep(made, there)
    assert (there / "a").read_text() == "a" and sorted(p.name for p in tmp_path.iterdir()) == ["made", "there"]
