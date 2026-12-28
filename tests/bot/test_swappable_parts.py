"""The parts of a bot can be told apart, chosen and swapped."""
from __future__ import annotations

import json
import pickle
import re
from collections import Counter
from pathlib import Path

import pytest

from claudeminions.bot.bot_player import Bot
from claudeminions.bot.decisions import buy_for_all_lands, swappable_parts
from claudeminions.bot.decisions.month import Month
from claudeminions.bot.decisions.swappable_parts import PARTS
from claudeminions.bot.decisions.temperament import STEWARD, TEMPERS, setting, tuned
from claudeminions.bot.questions import good_parties, land_production
from claudeminions.bot_lab import measured_game
from claudeminions.dominions import game_tables
from claudeminions.dominions.month_view import View

MONTHS = sorted((Path(__file__).parents[2] / "out" / "same_orders").glob("*.pickle"))           # from scripts/check_same_orders.py record
SHARED = {"sent", "aim", "bold", "foes", "marches"}                                         # written by Month, by Bot and by whoever gives us errands


def test_nothing_set_changes_nothing():
    assert tuned(STEWARD, {}) == STEWARD


def test_unknown_names_say_what_there_is():
    with pytest.raises(ValueError, match="nerve"):
        tuned(STEWARD, {"nonsense": 1})


def test_a_part_asks_the_version_of_the_temper(monkeypatch):
    monkeypatch.setattr(swappable_parts, "PARTS", dict(swappable_parts.PARTS))
    part = swappable_parts.Part("greeting", "what to say")
    part.version("kind")(lambda m, who: f"hello {who}")
    part.version("rude")(lambda m, who: f"off, {who}")
    monkeypatch.setattr("claudeminions.bot.decisions.temperament.PARTS", swappable_parts.PARTS)

    class M:
        temper = STEWARD
    assert part(M, "you") == "hello you" and setting(M.temper, "greeting") == "kind"
    M.temper = tuned(STEWARD, {"greeting": "rude", "nerve": 2})
    assert part(M, "you") == "off, you" and setting(M.temper, "greeting") == "rude" and M.temper.nerve == 2
    with pytest.raises(ValueError, match="kind, rude"):
        tuned(STEWARD, {"greeting": "loud"})
    with pytest.raises(ValueError, match="already"):
        part.version("rude")(print)


def test_the_docs_list_every_part_and_version():
    page = (Path(__file__).parents[2] / "docs" / "bot" / "trying-changes.md").read_text("utf-8")
    for name, part in PARTS.items():
        row = next(line for line in page.splitlines() if line.startswith(f"| `{name}` "))
        assert all(f"`{v}`" in row for v in part.versions)


def test_today_s_bot_has_the_usual_versions():
    assert {name: part.usual for name, part in PARTS.items() if len(part.versions) > 1} == {
        "buyer": "greedy", "credit": "none", "dealing": "stand", "faith": "free", "follow": "none", "formation": "sorted",
        "forecast": "taught", "groups": "nearest", "leading": "fetch", "marching": "full", "mercenaries": "leftover", "officers": "crowd", "plan": "ahead", "prize": "income", "recruiting": "rules",
        "talk": "moody", "unseen": "average", "waiting": "planned"}


@pytest.fixture(scope="module")
def months(tmp_path_factory):
    """Some recorded months: (a new view of it, what the bot remembered, its seed)."""
    if not MONTHS:
        pytest.skip("record months with scripts/check_same_orders.py first")
    file, out = tmp_path_factory.mktemp("months") / "turn.trn", []
    game = pickle.loads(MONTHS[0].read_bytes())
    for month in game["months"][1::4]:
        for turn in list(month["turns"].values())[:3]:
            def look(turn=turn):
                file.write_bytes(turn["file"])
                view = View(file, *game["ground"])
                view.home, view.silent = turn["home"], set(turn["silent"])
                return view
            out.append((look, turn["memory"], turn["seed"]))
    return out


@pytest.mark.parametrize("part, version", [(p.name, v) for p in PARTS.values() for v in p.versions if v != p.usual])
def test_every_version_plays_a_month(months, part, version, monkeypatch):
    long = good_parties.best                                                 # it takes ten seconds with all twelve garrisons
    monkeypatch.setattr(good_parties, "best", lambda *a, **b: long(*a, **b, foes=good_parties.unscouted_lands.garrisons()[:1]))
    keeps = SHARED | {key for p in PARTS.values() for key in p.keeps}
    for look, memory, seed in months:
        view, bot = look(), Bot(tuned(STEWARD, {part: version}), seed, json.loads(json.dumps(memory)))
        bot.turn(view)
        assert bot.month.given and set(json.loads(json.dumps(bot.memory))) <= keeps | set(memory)
        assert view.orders.gold >= 0
        heads: dict[int, list[int]] = {}
        for a in bot.month.given:
            if a["do"] == "hire":
                heads.setdefault(a["at"], []).extend(int(k) for k, many in a.get("commanders", {}).items() for _ in range(many))
        for at, kinds in heads.items():                                 # another is only begun while places are left
            assert len(kinds) < 2 or sum(game_tables.kind(k).place for k in kinds[:-1]) < land_production.places(view, at)


def test_the_part_that_plans_the_shopping_gives_no_orders(months):
    look, memory, seed = months[-1]
    m = Month(look(), STEWARD, json.loads(json.dumps(memory)), seed)
    offers = buy_for_all_lands.shops(m, [m.view.home], {})
    assert offers[0].land == m.view.home and offers[0].fort and offers[0].troops
    assert all(s.fort == bool(m.view.reports[s.land].fort) for s in offers) and len({s.land for s in offers}) == len(offers)
    assert len(buy_for_all_lands.needs(m, offers, 100).foes) <= buy_for_all_lands.FOES and m.given == []


def test_the_steward_gives_no_letters_or_peace_offers(months):
    diplomacy, spoke = {"letter", "offer peace", "answer peace", "declare war"}, Counter()
    for look, memory, seed in months:
        for talk in ("silent", "moody"):
            bot = Bot(STEWARD if talk == "silent" else tuned(STEWARD, {"talk": talk}), seed, json.loads(json.dumps(memory)))
            bot.turn(look())
            spoke[talk] += sum(a["do"] in diplomacy for a in bot.month.given)
    assert not spoke["silent"] and spoke["moody"]                       # there was somebody to talk to


def test_no_behaviour_hangs_on_the_name_of_a_temper():
    names = "|".join([*TEMPERS, STEWARD.name])
    by_name = re.compile(rf"""temper\.name\s*(==|!=|(not\s+)?in\b)|(==|!=)\s*([\w.]*temper\.name\b|["']({names})["'])"""      # compared
                         rf"""|(\.get\(|\[)\s*[\w.]*temper\.name\b|["']({names})["']\s*:""")                                    # or looked up
    for wrong in ('if m.temper.name == "sage":', '{"sage": 0.9}.get(m.temper.name, 0.25)', 'EAGER[m.temper.name]', 'LOOSE = {"reveller": 8}'):
        assert by_name.search(wrong), wrong
    players = Path(__file__).parents[2] / "claudeminions" / "bot"
    found = [f"{f.name}: {line.strip()}" for f in players.rglob("*.py") for line in f.read_text("utf-8").splitlines() if by_name.search(line)]
    assert not found


def test_two_set_ups_share_a_game_and_change_sides():
    who, a, b = [5, 6, 7], {"plan": "alone"}, {}
    first, second = measured_game.sides(who, a, b), measured_game.sides(who, a, b, True)
    assert first == {5: a, 6: b, 7: a} and second == {5: b, 6: a, 7: b}

    def game(settings, lands):
        return {"map": "m", "seed": 1, "settings": {str(n): s for n, s in settings.items()}, "curves": {str(n): [1, lands] for n in who},
                "rows": [{"nation": n, "lands": lands} for n in who], "fights": [{"nation": 6, "sent": lands}], "stopped": "", "seconds": 2}
    one, two = measured_game.sorted_out(game(first, 10), game(second, 20))
    assert set(map(str, one["settings"].values())) == {str(a)} and set(map(str, two["settings"].values())) == {str(b)}
    assert one["curves"] == {"5": [1, 10], "6": [1, 20], "7": [1, 10]} and two["curves"] == {"5": [1, 20], "6": [1, 10], "7": [1, 20]}
    assert sorted(r["lands"] for r in one["rows"]) == [10, 10, 20] and one["fights"] == [{"nation": 6, "sent": 20}]
