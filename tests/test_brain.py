"""The parts of a bot's brain can be told apart, chosen and swapped."""
from __future__ import annotations

import json
import pickle
import re
from collections import Counter
from pathlib import Path

import pytest

from pforge.lab import trial
from pforge.players.ask import parties
from pforge.players.bots import Bot
from pforge.players.brain import parts, shopping
from pforge.players.brain.month import Month
from pforge.players.brain.parts import PARTS
from pforge.players.brain.temper import STEWARD, TEMPERS, setting, tuned
from pforge.players.view import View

MONTHS = sorted((Path(__file__).parent.parent / "out" / "same").glob("*.pickle"))           # from scripts/same.py record
SHARED = {"sent", "aim", "bold", "foes"}                                                    # written by Month and by whoever gives us errands


def test_nothing_set_changes_nothing():
    assert tuned(STEWARD, {}) == STEWARD


def test_unknown_names_say_what_there_is():
    with pytest.raises(ValueError, match="nerve"):
        tuned(STEWARD, {"nonsense": 1})


def test_a_part_asks_the_version_of_the_temper(monkeypatch):
    monkeypatch.setattr(parts, "PARTS", dict(parts.PARTS))
    part = parts.Part("greeting", "what to say")
    part.version("kind")(lambda m, who: f"hello {who}")
    part.version("rude")(lambda m, who: f"off, {who}")
    monkeypatch.setattr("pforge.players.brain.temper.PARTS", parts.PARTS)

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
    page = (Path(__file__).parent.parent / "docs" / "PLAYERS.md").read_text("utf-8")
    for name, part in PARTS.items():
        row = next(line for line in page.splitlines() if line.startswith(f"| `{name}` "))
        assert all(f"`{v}`" in row for v in part.versions)


def test_today_s_bot_has_the_usual_versions():
    assert {name: part.usual for name, part in PARTS.items() if len(part.versions) > 1} == {
        "buyer": "greedy", "credit": "none", "dealing": "stand", "faith": "free", "follow": "none", "formation": "sorted",
        "forecast": "taught", "groups": "nearest", "leading": "fetch", "marching": "step", "mercenaries": "leftover", "officers": "crowd", "plan": "ahead", "prize": "income", "recruiting": "rules",
        "talk": "moody", "unseen": "average", "waiting": "planned"}


@pytest.fixture(scope="module")
def months(tmp_path_factory):
    """Some recorded months: (a new view of it, what the bot remembered, its seed)."""
    if not MONTHS:
        pytest.skip("record months with scripts/same.py first")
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
    long = parties.best                                                 # it takes ten seconds with all twelve garrisons
    monkeypatch.setattr(parties, "best", lambda *a, **b: long(*a, **b, foes=parties.unseen.garrisons()[:1]))
    keeps = SHARED | {key for p in PARTS.values() for key in p.keeps}
    for look, memory, seed in months:
        view, bot = look(), Bot(tuned(STEWARD, {part: version}), seed, json.loads(json.dumps(memory)))
        bot.turn(view)
        assert bot.month.given and set(json.loads(json.dumps(bot.memory))) <= keeps | set(memory)
        assert view.orders.gold >= 0
        heads = Counter()
        for a in bot.month.given:
            heads[a.get("at")] += sum(a.get("commanders", {}).values()) if a["do"] == "hire" else 0
        assert max(heads.values()) <= 1                                 # a land hires one commander a month


def test_the_part_that_plans_the_shopping_gives_no_orders(months):
    look, memory, seed = months[-1]
    m = Month(look(), STEWARD, json.loads(json.dumps(memory)), seed)
    offers = shopping.shops(m, [m.view.home], {})
    assert offers[0].land == m.view.home and offers[0].fort and offers[0].troops
    assert all(s.fort == bool(m.view.reports[s.land].fort) for s in offers) and len({s.land for s in offers}) == len(offers)
    assert len(shopping.needs(m, offers, 100).foes) <= shopping.FOES and m.given == []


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
    players = Path(__file__).parent.parent / "pforge" / "players"
    found = [f"{f.name}: {line.strip()}" for f in players.rglob("*.py") for line in f.read_text("utf-8").splitlines() if by_name.search(line)]
    assert not found


def test_two_set_ups_share_a_game_and_change_sides():
    who, a, b = [5, 6, 7], {"plan": "alone"}, {}
    first, second = trial.sides(who, a, b), trial.sides(who, a, b, True)
    assert first == {5: a, 6: b, 7: a} and second == {5: b, 6: a, 7: b}

    def game(settings, lands):
        return {"map": "m", "seed": 1, "settings": {str(n): s for n, s in settings.items()}, "curves": {str(n): [1, lands] for n in who},
                "rows": [{"nation": n, "lands": lands} for n in who], "fights": [{"nation": 6, "sent": lands}], "stopped": "", "seconds": 2}
    one, two = trial.sorted_out(game(first, 10), game(second, 20))
    assert set(map(str, one["settings"].values())) == {str(a)} and set(map(str, two["settings"].values())) == {str(b)}
    assert one["curves"] == {"5": [1, 10], "6": [1, 20], "7": [1, 10]} and two["curves"] == {"5": [1, 20], "6": [1, 10], "7": [1, 20]}
    assert sorted(r["lands"] for r in one["rows"]) == [10, 10, 20] and one["fights"] == [{"nation": 6, "sent": 20}]
