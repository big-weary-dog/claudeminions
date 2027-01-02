"""Scripted players: order files, and battles read from the game's log."""
import re
import struct
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from claudeminions.ai_wars.play import ready
from claudeminions.ai_wars.save_file import MAGIC, MASK, VERSION
from claudeminions.battles import battle_log
from claudeminions.battles.battle_film import SQUARE, _packed, film
from claudeminions.battles.battle_lines import deploy, ruler
from claudeminions.battles.battle_log import _follow, read_battles, report
from claudeminions.battles.battle_recorder import ASK, BUILD, READ, RECORD, Recording, watching
from claudeminions.battles.recorded_film import _units, attach
from claudeminions.battles.staged_battles import Fight, Squad, Stage, picture
from claudeminions.battles.walked_battle import Act, cost, walk
from claudeminions.bot.questions import land_production, recruitable_units
from claudeminions.bot.simple_player import Captain
from claudeminions.bot_lab import film_checker
from claudeminions.dominions import fort_types, game_tables, month_view, order_codes, order_file as o, special_orders, unit_pictures
from claudeminions.dominions.constants import FOREST, GOOD_START, HIGHLAND, UNDERGROUND
from claudeminions.dominions.install import find_install
from claudeminions.dominions.month_view import View
from claudeminions.dominions.monthly_news import HEAD, read_news
from claudeminions.dominions.order_file import Unit
from claudeminions.dominions.player_knowledge import GRANTS, Report, _score_table, look
from claudeminions.dominions.special_orders import masked as hidden
from claudeminions.map_maker.world import land_value

needs_game = pytest.mark.skipif(find_install() is None, reason="prices and spells are read from the installed game")


def masked(text):
    return bytes(c ^ MASK for c in text.encode("latin-1")) + bytes([MASK])


def province(number, name, commanders=(), troops=(), owner=60, defence=1, fort=0, faith=60, strength=1, people=500, lab=0, ground=0, given=bytes(12)):
    both = [*commanders, *troops]
    head = struct.pack("<I", number) + masked(name) * 2 + bytes(24)
    head += bytes(2) + struct.pack("<2H", len(commanders), len(troops)) + bytes(2) + struct.pack("<H", 96)
    head += struct.pack("<3h", owner, owner, faith) + bytes([0, lab, 0, fort, defence]) + struct.pack("<6b", -2, -3, 0, 0, 0, 3)
    head += b"\x50\0" + bytes([strength])
    lists = struct.pack(f"<{2 * len(both)}h", *(k for k, _ in both), *(c for _, c in both))
    rest = given + struct.pack("<H", people) + bytes(10) + struct.pack("<I", ground) + bytes(16) + o.MARK + bytes(20)
    return head + b"\x63\1\xff\xff" + lists + rest + b"\x1a\x02"


def unit(number, kind, where, squad=-1, owner=60):
    b = bytearray(o.UNIT)
    struct.pack_into("<I", b, 0, number)
    struct.pack_into("<i3h", b, o.SQUAD, squad, kind, 12, where)
    struct.pack_into("<h", b, o.OWNER, owner)
    return bytes(b)


MAGIC_OF = {325: (1, 0, 0, 2, 0, 0, 0, 0, 0, 0), 1973: (0, 0, 0, 1, 0, 0, 0, 0, 0, 2)}


def commander(number, name, unit_number, magic=()):
    b = bytearray(o.AFTER_NAME)
    b[154:154 + len(magic)] = bytes(magic)
    struct.pack_into("<I", b, 0, unit_number)
    struct.pack_into("<5i", b, o.SQUADS, *[-1] * 5)
    return struct.pack("<I", number) + masked(name) + bytes(b)


def nation_page(gold, nation=60):
    b = bytearray(4100)
    struct.pack_into("<I2si", b, 0, nation, b"\x02\x31", gold)
    b[o.PRETENDER:o.PRETENDER + 5] = masked("Bari")
    struct.pack_into("<9i", b, o.PRETENDER + 4 + o.GEMS_AFTER_NAME, *range(9))
    magic = struct.pack("<2H", 0xF4, 0xF5) + b"\xff\xff" + struct.pack("<8H8I", 2, 1, 3, 4, 0, 0, 0, 0, *[0] * 8) + struct.pack("<8h", 0, -1, -1, 0, 0, 0, 0, 0)
    return bytes(b) + b"\x86\x22" + magic


def order_file(gold=300, builder=114, **land):
    body = MAGIC + bytes(4) + struct.pack("<II", VERSION, 7) + bytes(8) + struct.pack("<I", 60) + bytes(8)
    body += masked("game") + b"xx" + bytes(4) + b"\x02\x31\0\0"
    body += province(3, "Ulm", troops=[(67, 10)], **land) + province(9, "Noram") + o.END
    body += nation_page(gold)
    body += b"".join([unit(50, builder, 3), unit(51, 67, 3), unit(52, 67, 3), unit(60, 67, 9)]) + o.END
    body += commander(4, "Götvid", 50, MAGIC_OF.get(builder, ())) + commander(5, "Fallen", 0) + o.END * 2 + b"\0\x02\x31\0\0"
    return body + struct.pack("<H", o.checksum(body))


def test_the_check_is_a_running_sum_over_the_games_own_table():
    assert o.TABLE[:4] == [0x4567, 0x23C6, 0x9869, 0x4873]
    assert o.checksum(b"") == 0
    assert o.checksum(b"\0") == 0x4567
    assert o.checksum(b"\1\2") == (0x23C6 + o.TABLE[(0x23C6 + 2) & 255]) & 0xFFFF


def test_damaged_and_foreign_files_are_refused():
    data = bytearray(order_file())
    assert o.OrderFile(bytes(data)).data() == bytes(data)
    data[60] ^= 1
    with pytest.raises(o.OrderError, match="damaged"):
        o.OrderFile(bytes(data))
    with pytest.raises(o.OrderError, match="version"):
        o.OrderFile(b"something else entirely")


def test_the_dominion_of_our_god_is_read_from_his_record():
    """He is told by the number in the nation's page. Imprisoned or dead he belongs to no unit in any land. Nobody else's counts."""
    plain = order_file()[:-2]
    assert o.OrderFile(order_file()).god_dominion == 5                                          # no god at all
    god = bytearray(commander(77, "Bari", 0))
    god[4 + len(masked("Bari")) + o.DOMINION] = 9
    rival = bytearray(commander(78, "Bari", 0))
    rival[4 + len(masked("Bari")) + o.DOMINION] = 3
    body = bytearray(plain.replace(commander(5, "Fallen", 0), commander(5, "Fallen", 0) + bytes(rival) + bytes(god)))
    struct.pack_into("<H", body, body.index(nation_page(300)[:10]) + o.GOD, 77)
    f = o.OrderFile(bytes(body) + struct.pack("<H", o.checksum(bytes(body))))
    assert f.god_dominion == 9
    f.units = {}                                                                                # while he sleeps we can lose everybody else
    assert f.god_dominion == 9


@pytest.mark.parametrize("god_first", [True, False])
def test_the_capital_is_not_where_a_sleeping_god_is(god_first):
    """He is in land -7. The game lists commanders by their numbers, and his is sometimes lower than the captains'. The numbers are
    those of two first turns of Nidavangr."""
    god, captain = unit(40, 1561, -7), unit(50, 114, 3)
    heads = [commander(256 if god_first else 274, "Bari", 40), commander(259 if god_first else 173, "Götvid", 50)]
    plain = order_file()[:-2].replace(unit(50, 114, 3), god + captain)
    plain = plain.replace(commander(4, "Götvid", 50) + commander(5, "Fallen", 0), b"".join(heads if god_first else heads[::-1]))
    f = o.OrderFile(plain + struct.pack("<H", o.checksum(plain)))
    assert [c.unit.province for c in f.commanders] == ([-7, 3] if god_first else [3, -7])
    assert f.leaders_land == 3
    f.commanders = [c for c in f.commanders if c.unit.province < 0]
    assert f.leaders_land == 0


def test_moving_an_army():
    f = o.OrderFile(order_file())
    assert (f.turn, f.nation, f.gold) == (7, 60, 300)
    assert [c.name for c in f.commanders] == ["Götvid"]         # the dead one has no unit
    chief = f.commanders[0]
    f.assign(chief, [f.units[51], f.units[52]])
    f.order(chief, order_codes.MOVE, 9)
    again = o.OrderFile(f.data())
    assert {u.number for u in again.army(again.commanders[0])} == {51, 52}
    assert (again.commanders[0].order, again.commanders[0].target) == (order_codes.MOVE, 9)
    with pytest.raises(o.OrderError, match="own province"):
        f.assign(chief, [f.units[60]])


def test_a_list_of_nobody_but_the_dead_is_not_the_map():
    real, ghosts = order_file(), unit(70, 67, 3) + o.END + commander(8, "Ghost", 0) + o.END
    at = real.index(unit(50, 114, 3))
    (units, chiefs), = o.armies(real[:at] + ghosts + real[at:], only_map=True)
    assert {u.number for u in units} == {50, 51, 52, 60} and [c.name for c in chiefs] == ["Götvid"]


def test_no_two_nations_ever_use_the_same_squad_number():
    ours, theirs = o.OrderFile(order_file()), o.OrderFile(order_file())
    theirs.nation = 61
    used = ours.new_squad()
    assert used != theirs.new_squad()
    ours.units[51].squad = used
    assert ours.new_squad() != used


@needs_game
@pytest.mark.parametrize("affords", [0, 3, 9])
def test_a_god_gets_the_best_build_the_game_accepts(affords, tmp_path, monkeypatch):
    from claudeminions.dominions import pretender

    monkeypatch.setattr(pretender, "FOUND", tmp_path / "gods.json")
    offer, refused, tries = pretender.Offer(61), pretender.forms(61)[0], 0
    while not offer.settled:
        tries += 1
        offer.hear(offer.forms[0] != refused and offer._next >= affords)        # the first form is not allowed at all
    assert (offer.forms[0], offer.fits) == (pretender.forms(61)[1], affords) and tries <= 7
    pretender.remember([offer])
    again = pretender.Offer(61)
    assert again.settled and (again.forms[0], again.fits) == (offer.forms[0], affords)
    assert not pretender.Offer(61, god="imprisoned").settled                     # another god is asked about by itself
    again.hear(False)                                                            # an update of the game changed its price
    assert not again.settled


@needs_game
def test_the_god_of_our_test_games_sleeps_and_likes_the_climate_his_nation_likes():
    from claudeminions.dominions import pretender

    assert [pretender.climate(n) for n in (80, 63, 60)] == [2, -3, 0]
    for n in (80, 63, 60):
        assert {(b.wakes, b.cold) for b in pretender.builds(n, "imprisoned")} == {(pretender.IMPRISONED, pretender.climate(n))}


@needs_game
def test_our_sleeping_gods_have_only_what_a_player_may_choose():
    from claudeminions.dominions import pretender

    scales, wrong = ("order", "production", "growth", "luck", "magic", "cold"), []
    nations = [n for n, row in land_value.nations().items() if row.get("era") == 2 and pretender.forms(n)]
    assert len(nations) >= 18
    for n in nations:
        for form in (None, *pretender.forms(n)):
            most, least = pretender.limits(n, form), form.value(game_tables.START_DOMINION) if form else 1
            for b in pretender.builds(n, "imprisoned", form) + pretender.builds(n, "imprisoned-rich", form):
                over = [s for s in scales if not most[s][0] <= getattr(b, s) <= most[s][1]]
                if over or not least <= b.dominion <= 10:
                    wrong.append(f"{game_tables.nation(n).name} as {form.name if form else 'the saved god'}: {', '.join(over) or 'dominion'} in {b}")
    assert not wrong, "The game's menu would not give a player these gods, so every measure with them is flattered:\n" + "\n".join(wrong[:20])


@needs_game
def test_the_usual_god_is_middling_and_the_rich_one_has_more():
    from claudeminions.dominions import pretender

    usual, rich = pretender.builds(80, "imprisoned")[0], pretender.builds(80, "imprisoned-rich")[0]
    assert usual == pretender.Build(6, 2, 2, cold=2, wakes=pretender.IMPRISONED) and usual.growth == usual.luck == usual.magic == 0
    assert rich.dominion > usual.dominion and rich.growth == rich.magic == 2
    assert pretender.builds(81, "imprisoned")[0].order == 1                      # Nidavangr is attuned to turmoil: nobody could choose more there


@needs_game
def test_scales_go_further_for_the_attuned_only():
    from claudeminions.dominions import pretender

    ulm = pretender.limits(60)
    assert (ulm["production"], ulm["magic"], ulm["order"]) == ((-1, 3), (-3, 1), (-2, 2))
    assert pretender.limits(71)["cold"] == (-1, 3) and pretender.limits(63)["cold"][0] <= -3        # Caelum likes the cold, Abysia the heat
    forge = game_tables.kind(1230)                                                                 # attuned to production
    assert pretender.limits(60, forge)["production"] == (-1, 3)                                     # as his nation is: that does not add up
    assert pretender.limits(80, forge)["production"] == (-1, 3)
    decay = SimpleNamespace(abilities={"moreprod": -1})
    assert pretender.limits(60, decay)["production"] == (-2, 2) and pretender.limits(80, decay)["production"] == (-3, 1)


@needs_game
def test_only_those_who_need_the_cold_ask_for_it():

    def can(nation, cold, turn=1, home=3):
        here = SimpleNamespace(fort=3, fort_holder=nation, sites=(), people=0, lab=1, temple=1)
        view = SimpleNamespace(reports={3: here}, orders=SimpleNamespace(nation=nation), gods={}, home=home, mine={3, home}, chill=lambda n: month_view.chill(cold, 0, turn))
        out = recruitable_units.hiring(view, 3)
        return out["commanders"].keys() | out["troops"].keys()

    assert can(63, -4) == can(63, 0) == can(63, 3) and {81, 119} <= can(63, -4)         # Abysia, whose own land is hot
    picky = {k for k in can(80, 3) if game_tables.kind(k).value(game_tables.COLD_ONLY)}
    assert can(80, 3) - can(80, -4) == picky == {3399, 3400}
    assert [3400 in can(80, cold, turn) for cold, turn in ((1, 1), (1, 4), (2, 4), (0, 1), (0, 10))] == [True, False, True, False, True]        # spring and autumn count
    giant = 845                                     # on the fort list of both nations, but the game takes it only where Niefelheim's own site offers it
    assert giant not in can(80, 3) and giant in can(33, 2) and giant not in can(33, 3, home=4)
    assert [giant in can(33, cold, turn) for cold, turn in ((2, 4), (3, 4), (1, 10), (1, 1))] == [False, True, True, False]


@needs_game
def test_a_fort_with_nobody_to_offer_does_not_go_unnoticed(monkeypatch):
    from scripts import measure_expansion

    land = lambda **more: SimpleNamespace(**{"fort": 1, "fort_holder": 63, "sites": (), "people": 0, "lab": 0, "temple": 0, "scales": {"cold": -4}} | more)  # noqa: E731
    view = SimpleNamespace(reports={3: land(), 4: land(), 5: land(fort=0), 6: land(fort_holder=60)}, orders=SimpleNamespace(nation=63), home=3, mine={3, 4, 5, 6})
    assert recruitable_units.silent_forts(view) == []
    real = recruitable_units.hiring
    monkeypatch.setattr(recruitable_units, "hiring", lambda v, n: real(v, n) | ({"troops": {}} if n == 4 else {}))
    assert recruitable_units.silent_forts(view) == [4]                      # not 5, which has no fort, nor 6, which is besieged
    assert measure_expansion.silences([{"nation": 63, "silent forts": 1}, {"nation": 63, "silent forts": 2}, {"nation": 60, "silent forts": 0}, {"nation": 57}]) == {63: 3}


@needs_game
def test_hiring_is_always_paid_for():
    f = o.OrderFile(order_file(gold=130))
    f.hire(3, [114], [67, 67])
    again = o.OrderFile(f.data())
    assert again.gold == 130 - 95 - 20
    assert again.provinces[3].commanders == [(114, 95)]
    assert again.provinces[3].troops == [(67, 10)] * 3
    assert again.provinces[9].troops == [] and len(again.units) == 4
    with pytest.raises(o.OrderError, match="there is 15"):
        f.hire(3, [114])
    with pytest.raises(o.OrderError, match="no unit type"):
        f.hire(3, [], [8999])


@needs_game
def test_who_is_hired_now_takes_all_he_needs_also_when_the_orders_are_read_again():
    f = o.OrderFile(order_file(gold=1000))
    f.hire(3, [114, 114])
    again = o.OrderFile(f.data())
    for orders in (f, again):
        assert land_production.captains(SimpleNamespace(orders=orders), 3).arms == 2 * game_tables.kind(114).arms


@needs_game
def test_who_waited_takes_only_what_the_game_has_not_given_him_yet():
    """The game writes down what the first commander and the first soldier have got: resources, places or points, and holy points."""
    given = struct.pack("<6H", 5, 3, 1, 4, 0, 0)
    f = o.OrderFile(order_file(gold=1000, commanders=[(114, 95)], given=given))
    assert f.provinces[3].begun == (o.Given(5, 1, 0), o.Given(3, 4, 0)) and f.facts(3)["population"] == 5000
    f.hire(3, [114], [67])
    again = o.OrderFile(f.data())
    for orders in (f, again):
        view, man = SimpleNamespace(orders=orders), game_tables.kind(67)
        assert land_production.captains(view, 3).arms == 2 * game_tables.kind(114).arms - 5
        assert [(k.arms, k.points) for k in land_production.needs(view, 3)[1]] == [(man.arms - 3, man.points - 4), (man.arms, man.points)]
    again.unhire(3, [114, 114])
    assert again.provinces[3].begun == (o.Given(), o.Given(3, 4, 0))            # nobody else gets what was his
    again.hire(3, [114])
    assert o.OrderFile(again.data()).provinces[3].begun[0] == o.Given()


@needs_game
def test_a_commander_is_still_found_after_somebody_is_hired():
    """The hiring list stands before the commanders in the file. Whoever was looked up earlier read the arms and magic of nobody from then on."""
    f = o.OrderFile(order_file(gold=1000))
    who, before = f.commanders[0], f.commanders[0].at
    f.body[who.at + 154] = 3                                    # some fire
    f.hire(3, [114])
    assert f.commanders[0] is who and who.at > before and f.levels(who)["fire"] == 3 and f.worn(who) == {}


@needs_game
def test_after_hiring_everything_is_where_a_new_reader_finds_it():
    f = o.OrderFile(order_file(gold=1000, commanders=[(114, 95)]))
    for change in (lambda: f.hire(3, [114], [67, 67]), lambda: f.hire(9, [114]), lambda: f.unhire(3, [114], [67]), lambda: f.unhire(3, [114], [67])):
        change()
        again = o.OrderFile(f.data())
        assert (f.units, f.commanders, f.provinces, f._land, f._page) == (again.units, again.commanders, again.provinces, again._land, again._page)


@needs_game
def test_a_province_queues_ten_commanders_and_no_more():
    f = o.OrderFile(order_file(gold=2000))
    f.hire(3, [114] * 9)
    f.hire(3, [114])
    gold = f.gold
    with pytest.raises(o.OrderError, match="10 commanders at most"):
        f.hire(3, [114])
    assert f.gold == gold and len(f.provinces[3].commanders) == 10
    f.hire(3, [], [67])
    f.hire(9, [114])


def test_defence_is_paid_for_level_by_level():
    f = o.OrderFile(order_file(gold=100))
    assert f.defend(3, 10) == 54                    # as in the manual: 2 + 3 + ... + 10
    again = o.OrderFile(f.data())
    assert again.gold == 46 and again.facts(3)["defence"] == 10
    with pytest.raises(o.OrderError, match="cannot be lowered"):
        f.defend(3, 5)
    with pytest.raises(o.OrderError, match="there is 46"):
        f.defend(3, 20)
    assert o.OrderFile(order_file(defence=0)).defend(3, 1) == 0
    with pytest.raises(o.OrderError, match="12 is the most"):       # ten people for each point
        o.OrderFile(order_file(people=12)).defend(3, 13)


@needs_game
@pytest.mark.parametrize("builder, what, right", [
    (325, order_codes.LAB, True), (325, order_codes.TEMPLE, False), (1973, order_codes.TEMPLE, True), (114, order_codes.LAB, False), (114, order_codes.TEMPLE, False)])
def test_only_the_right_people_build(builder, what, right):
    f = o.OrderFile(order_file(gold=700, builder=builder))
    if right:
        assert f.build(f.commanders[0], what) == 600
        assert f.gold == 100 and f.commanders[0].order == what
    else:
        with pytest.raises(o.OrderError):
            f.build(f.commanders[0], what)
        assert f.gold == 700 and f.commanders[0].order == order_codes.DEFEND


@needs_game
def test_forts_are_paid_for_once_and_grow_a_step_at_a_time():
    f = o.OrderFile(order_file(gold=1000))
    assert f.build(f.commanders[0], order_codes.FORT) == 1000
    again = o.OrderFile(f.data())
    assert again.facts(3)["building"] == 1 and (again.commanders[0].order, again.commanders[0].target) == (order_codes.FORT, 1)
    assert again.build(again.commanders[0], order_codes.FORT) == 0
    f = o.OrderFile(order_file(gold=1000, fort=1))
    assert f.build(f.commanders[0], order_codes.FORT) == 600 and f.facts(3)["building"] == 2
    with pytest.raises(o.OrderError, match="bigger"):
        o.OrderFile(order_file(gold=1000, fort=3)).build(f.commanders[0], order_codes.FORT)


@needs_game
def test_the_ground_is_the_one_the_game_has_and_not_the_one_in_the_map_file(tmp_path, monkeypatch):
    """A capital gets the ground its nation comes from: that of Caelum is a highland, whatever the map file says."""
    record = province(1, "Orm", [(20, 40)], [(18, 10), (18, 10)], ground=GOOD_START | HIGHLAND)
    assert o.facts(record)["ground"] == GOOD_START | HIGHLAND
    file = tmp_path / "early_test.trn"
    file.write_bytes(turn_file())
    monkeypatch.setattr(o, "from_turn", lambda data: data)                  # only the reports matter here
    monkeypatch.setattr(o, "OrderFile", lambda data: SimpleNamespace(provinces={1: None}, turn=7))
    monkeypatch.setattr(month_view, "_shown", lambda data: ([],) * 7)
    view = View(file, {1: [2, 3], 2: [1, 4], 3: [1], 4: [2]}, set(), {}, terrain={1: GOOD_START | UNDERGROUND, 4: FOREST})
    assert view.terrain == {1: UNDERGROUND, 2: 0, 3: 0, 4: FOREST}          # land 4 we cannot see: only the map tells of it


def test_orders_opened_again_still_know_where_the_forests_are(tmp_path, monkeypatch):
    """Some nations build cheaper there, also when the month's orders were saved before."""
    from claudeminions.dominions import hosted_game
    fresh = o.OrderFile(order_file())
    fresh.ground = {3: FOREST}
    ground = type("G", (), dict.fromkeys(("links", "blocked", "names", "borders", "terrain")))()
    monkeypatch.setattr(hosted_game.Ground, "read", lambda _: ground)
    monkeypatch.setattr(hosted_game, "View", lambda *_: type("V", (), {"orders": fresh})())
    game = hosted_game.Match(tmp_path, {"seats": [60], "map": "isle", "saved": {"60": fresh.turn}})
    game.order_file(60).parent.mkdir(parents=True)
    fresh.write(game.order_file(60))
    game.turn_file(60).write_bytes(b"")                      # still in the game
    again = game.view(60).orders
    assert again is not fresh and again.ground == {3: FOREST}


@needs_game
def test_forts_cost_more_in_early_pangaea_and_middle_asphodel(monkeypatch):
    assert [fort_types.price(n) for n in (60, 7, 53)] == [1000, 1500, 1500]
    monkeypatch.setattr(o.fort_types, "price", lambda nation, standing=0: 1500)
    f = o.OrderFile(order_file(gold=1600))
    assert f.build(f.commanders[0], order_codes.FORT) == 1500 and f.gold == 100
    f = o.OrderFile(order_file(gold=1400))
    with pytest.raises(o.OrderError):
        f.build(f.commanders[0], order_codes.FORT)


def test_gems_and_research():
    f = o.OrderFile(order_file())
    assert f.gems == dict(zip(o.GEMS, range(9)))
    assert f.research["Construction"] == 4 and f.studying == "Conjuration"
    f.study("Evocation")
    assert o.OrderFile(f.data()).studying == "Evocation"
    with pytest.raises(o.OrderError, match="no school"):
        f.study("Knitting")
    f.study("Evocation", "Blood")
    assert o.OrderFile(f.data()).study_plan == ["Evocation", "Blood"]


def smith(gold=300):
    """An order file with a Master Smith in a laboratory, and what they need to do magic."""
    body = bytearray(order_file(gold=gold, builder=325, lab=1)[:-2])
    f = o.OrderFile(bytes(body) + struct.pack("<H", o.checksum(body)))
    struct.pack_into("<9i", f.body, f._gems_at(), *[30] * 9)
    struct.pack_into(f"<{special_orders.TREASURY_SIZE}h", f.body, f._page + special_orders.TREASURY, *[-1] * special_orders.TREASURY_SIZE)
    return f, f.commanders[0]


@needs_game
def test_magic_is_paid_for_and_needs_the_skill():
    f, who = smith()
    assert f.levels(who) == {"fire": 1, "earth": 2}
    assert f.cast(who, 1085) == 4 and f.gems["earth"] == 26         # Clockwork Soldiers
    with pytest.raises(o.OrderError, match="already busy"):
        f.forge(who, 160)
    f, who = smith()
    before = f.gems
    bill = f.forge(who, 160)
    assert bill and all(f.gems[p] == before[p] - n for p, n in bill.items())
    f, who = smith()
    with pytest.raises(o.OrderError, match="not enough gems"):
        f.empower(who, "earth")                                     # 45 gems for the third level
    assert f.transmute("earth", 7) == 3 and (f.gems["earth"], f.gems["astral"]) == (24, 33)
    with pytest.raises(o.OrderError, match="astral pearls"):
        f.transmute("blood", 1)
    f.give_gems(who, "earth", 5)
    assert f.carried(who) == {"earth": 5} and f.gems["earth"] == 19


@needs_game
def test_a_booster_and_a_gem_lift_a_mage_to_a_great_spell(monkeypatch):
    """He has earth 2 and Marble Army takes earth 4: boots for one level and a gem for the other. Neither gives him a path that he lacks."""
    f, who = smith()
    monkeypatch.setattr(type(f), "research", property(lambda self: dict.fromkeys(o.SCHOOLS, 9)))
    marble = next(s for s in game_tables.spells() if s.name == "Marble Army")
    boots, staff = (next(i.number for i in game_tables.items() if i.name == n) for n in ("Earth Boots", "Thistle Mace"))
    f.give_gems(who, "earth", 4)
    with pytest.raises(o.OrderError, match="cannot cast Marble Army"):
        f.script(who, [marble.number])
    f._put_away(-1, boots)
    f._put_away(-1, staff)
    f.equip(who, boots)
    f.equip(who, staff)
    assert f.levels(who) == {"fire": 1, "earth": 2} and f.skill(who) == {"fire": 1, "earth": 3}
    f.script(who, [marble.number])
    f.give_gems(who, "earth", -4)
    with pytest.raises(o.OrderError, match="cannot cast Marble Army"):
        f.script(who, [marble.number])


@needs_game
def test_items_move_between_the_treasury_and_a_commander():
    f, who = smith()
    with pytest.raises(o.OrderError, match="in the treasury"):
        f.equip(who, 4)
    f._put_away(-1, 4)
    f.equip(who, 4)
    assert f.treasury == [] and list(f.worn(who).values()) == [4]
    f.unequip(who, 4)
    assert f.treasury == [4] and not f.worn(who)


@needs_game
def test_battle_plans_and_squads():
    f, who = smith()
    troops = [f.units[51], f.units[52]]
    f.join(who, troops[:1])
    f.join(who, troops[1:], 3)
    f.deploy(who, 3, "hold and attack", "cavalry", "skirmish", x=-4, y=3)
    f.stand(who, x=-10)
    f.script(who, ["hold", "attack"])
    again = o.OrderFile(f.data())
    chief = again.commanders[0]
    assert [len(q) for q in again.squads(chief)] == [1, 0, 0, 1, 0]
    assert again.body[chief.at + special_orders.PLACE_X + 3] == 252 and again.body[chief.at + special_orders.FORMATION + 3] == 3
    assert struct.unpack_from("<5h", again.body, chief.at + special_orders.SCRIPT_AT) == (-3, -5, -1, -1, -1)
    for wrong in (lambda: f.deploy(who, 0, "dance"), lambda: f.deploy(who, 0, x=40), lambda: f.script(who, ["hold"] * 6),
                  lambda: f.join(who, [f.units[60]]), lambda: f.join(who, [f.units[50]])):
        with pytest.raises(o.OrderError):
            wrong()
    f.release(troops)
    assert not f.army(who)


def test_mercenaries_and_letters():
    f = o.OrderFile(order_file())
    empty = len(f.body)
    f.bid(2, 120, 3)
    f.bid(2, 80, 3)
    assert f.gold == 220 and f.bids[2] == (80, 3)
    f.bid(2, 0, 3)
    assert f.gold == 300 and 2 not in f.bids
    f.bid(2, 50, -2)                                                        # a company of ours that stays where it is
    assert f.bids[2] == (50, -2)
    f.bid(2, 0, -2)
    with pytest.raises(o.OrderError):
        f.bid(2, 301, 3)
    f.message(79, "Hello", gold=50)
    f.offer_peace(80)
    assert f.gold == 250 and hidden("Hello") in f.data() and len(f.body) > empty
    assert o.OrderFile(f.data()).body == f.body
    with pytest.raises(o.OrderError, match="another player"):
        f.message(60, "To myself")


@needs_game
def test_a_fort_is_stormed_only_once_its_walls_are_breached():
    f = o.OrderFile(order_file(builder=114, fort=1))
    who = f.commanders[0]
    end = f._land[3][0] + o._names_end(bytes(f.body[slice(*f._land[3])]))
    assert not f.besieges(3) and "besieging" in f.why_not(who, order_codes.STORM)                   # it is our own
    struct.pack_into("<h", f.body, end + 36, 57)
    struct.pack_into("<h", f.body, end + o.WALLS, 5)
    assert f.besieges(3) and f.walls(3) == 5 and "walls still stand" in f.why_not(who, order_codes.STORM)
    with pytest.raises(o.OrderError, match="walls still stand"):
        f.do(who, order_codes.STORM)
    struct.pack_into("<h", f.body, end + o.WALLS, 0)
    assert f.walls(3) == 0 and f.why_not(who, order_codes.STORM) == ""
    with pytest.raises(o.OrderError, match="not yours"):
        f.walls(1)
    assert not f.besieges(1)


@needs_game
def test_special_orders_need_the_right_person_and_place():
    f, who = smith()
    assert "ability" in f.why_not(who, order_codes.ASSASSINATE) and "priest" in f.why_not(who, order_codes.SACRIFICE)
    assert "holy" in f.why_not(f.commanders[0], order_codes.CLAIM_THRONE) or "priest" in f.why_not(who, order_codes.CLAIM_THRONE)
    assert f.why_not(who, order_codes.RESEARCH) == "" and "hide" in f.why_not(who, order_codes.HIDE)
    spy = o.OrderFile(order_file(builder=428))
    assert "somebody else's land" in spy.why_not(spy.commanders[0], order_codes.ASSASSINATE)
    with pytest.raises(o.OrderError, match="paid for"):
        f.do(who, order_codes.CAST)


def test_rivers_and_passes_open_with_the_season():
    view = View.__new__(View)
    view.orders, view.links, view.blocked = SimpleNamespace(turn=7), {1: [2, 3, 4, 5, 6]}, {5}
    view.borders = {frozenset((1, 2)): 2, frozenset((1, 3)): 33, frozenset((1, 4)): 36}      # river, pass, wall
    view.closed, view.reports, view.terrain = set(), {}, {}
    for turn, near in ((7, [6]), (10, [2, 6]), (15, [3, 6])):
        view.orders.turn = turn
        assert view.near(1) == near


def test_wounds_and_experience():
    f = o.OrderFile(order_file())
    struct.pack_into("<Q", f.body, f.units[51].at + 4, 1 << 18 | 1)
    struct.pack_into("<h", f.body, f.units[51].at + 40, 77)
    assert f.afflictions(f.units[51]) == ["diseased", "limp"] and f.experience(f.units[51]) == 77
    assert f.afflictions(f.units[52]) == []


def told(number, sort, text, *values, to=60, sender=0xFFFF):
    return HEAD.pack(number, *values, *[0] * (8 - len(values)), to, sender if sender < 32768 else sender - 65536, sort) + hidden(text)


def turn_file():
    """Own province 1, a rival next door in 2, one under our dominion in 3, and 4 which we know nothing about."""
    body = MAGIC + bytes(4) + struct.pack("<II", VERSION, 7) + bytes(8) + struct.pack("<I", 60) + bytes(8)
    body += masked("game") + b"xx" + bytes(4) + b"\x02\x31\0\0"
    body += province(1, "Orm") + province(2, "Foe", owner=51, defence=25, fort=3, faith=51)
    body += province(3, "Faithful", owner=51, defence=25) + province(4, "Olden Capital", owner=51, defence=25, fort=3, faith=51) + o.END
    body += nation_page(777, 51) + b"\x86\x22" + nation_page(300)
    body += b"".join([unit(50, 114, 1), unit(70, 2138, 4, owner=51)]) + o.END
    body += commander(4, "Adolf", 50) + commander(5, "Tyrant", 70) + o.END * 2
    body += told(0, 1, "An unexpected event has occured in Orm.", 1) + told(1, 0, "Greetings.", sender=51)
    body += told(2, 5, "The province contains about 20 enemy units.", 2, 50, 20, 40, 0, 0, 0, 21)
    body += told(3, 5, "The province is free from enemy military units.", 3, 50) + o.END
    return body + struct.pack("<H", o.checksum(body))


@needs_game
def test_independents_hidden_by_illusions_count_as_unseen():
    """The game takes 25 off for each Illusionist and then says that nobody is there. The land is still held."""
    def reported(holder, units):
        whole = turn_file()[:-2].replace(province(3, "Faithful", owner=51, defence=25), province(3, "Faithful", owner=holder, defence=25))
        whole = whole.replace(HEAD.pack(3, 3, 50, *[0] * 6, 60, -1, 5), HEAD.pack(3, 3, 50, units, *[0] * 5, 60, -1, 5))
        return look(whole + struct.pack("<H", o.checksum(whole)), {1: [2, 3]})[3].scouted
    assert reported(0, -18) is None and reported(0, 12).units == 12
    assert reported(51, -18).units == 0                                 # a rival's land may really be empty


@needs_game
def test_a_player_sees_only_what_the_manual_grants():
    seen = look(turn_file(), {1: [2, 3], 2: [1, 4], 3: [1], 4: [2]})
    assert {n: r.seen for n, r in seen.items()} == {1: ("own",), 2: ("border",), 3: ("dominion", "border"), 4: ()}
    assert seen[1].defence == 1 and seen[1].population == 5000 and seen[1].scales["drain"] == 3
    assert [seen[n].cold is None for n in (1, 2, 3, 4)] == [False, False, False, True]       # we feel the cold next door
    assert seen[4] == Report(4, ())                                     # a rival capital across the map: not a word
    assert (seen[2].holder, seen[2].defence, seen[2].fort) == (51, None, None)      # next door: the flag, not what is there
    assert (seen[2].scouted.units, seen[2].scouted.kinds) == (20, (40, 21)) and seen[3].scouted.units == 0
    assert (seen[3].population, seen[3].strength, seen[3].defence) == (5000, 1, None)


def test_the_months_news_is_readable():
    news = read_news(turn_file())
    assert [(n.sort, n.sender) for n in news] == [(1, -1), (0, 51), (5, -1), (5, -1)]
    assert news[0].text == "An unexpected event has occured in Orm." and news[0].province == 1
    assert read_news(order_file()) == []


def test_the_checklist_matches_the_code():
    text = (Path(__file__).parents[2] / "docs" / "dominions" / "turn-checklist.md").read_text("utf-8")
    order = o.OrderFile(order_file())
    have = {"OrderFile": lambda n: hasattr(order, n), "Report": lambda n: n in Report.__dataclass_fields__,
            "View": lambda n: re.search(rf"\b{n}\b", View.__init__.__code__.co_varnames.__repr__()) or n in View.__init__.__code__.co_names}
    named = re.findall(r"`(OrderFile|Report|View)\.(\w+)`", text)
    assert len(named) > 30
    assert not [f"{c}.{n}" for c, n in named if not have[c](n)]
    assert not [n for n in re.findall(r"`([A-Z_]{4,})`", text) if not hasattr(o, n)]
    assert all(key in Report.__dataclass_fields__ for keys in GRANTS.values() for key in keys)


LOG = """\
  60 vs 80 in lnr 9 (castlemode 2) lsatt0 lsdef0 xvcr-1
initbattle lnr9 speclnr9 castlemode2 fort0 landowner80 highfarkillrit -1 (check=1)
leftplayer teamhp 24 max 24 (batround 0)
rightplayer teamhp 30-0 max 30 (batround 0)
shootforreal2: Archer at Infantry of Ulm, fired 2, delaypart 75
shootforreal2: Horse at Infantry of Ulm, fired 0, delaypart 75
expirebattleenches Infantry of Ulm (unr 51, hp -1, lnr 9 [-1,-1])
leftplayer teamhp 12 max 24 (batround 1)
rightplayer teamhp 30-0 max 30 (batround 1)
realbatmelee Infantry of Ulm strikes Archer with Battleaxe (reach 1)
expirebattleenches Archer (unr 1, hp -4, lnr 9 [-1,-1])
===== Ratchis the Commander of Ulm cast spell (spellscast 0, ideal 1)
castspell: cnr286 spl221 (Smite) vis0 x47 y26 spldmg10
expirebattleenches Archer (unr 2, hp -2, lnr 9 [-1,-1])
realbatmelee Archer strikes Small Shrub with Dagger (reach 1)
expirebattleenches Small Shrub (unr 90, hp 0, lnr 9 [-1,-1])
morale: squad 7 (Archer) check:___ goodmrl 12+5 badmrl 14+8
morale: break
leftplayer teamhp 12 max 24 (batround 2)
rightplayer teamhp 10-0 max 30 (batround 2)
Army rout (125) for Jotunheim
expirebattleenches Archer (unr 3, hp 10, lnr -9)
_____ the winner is 60 _____
"""


def test_a_battle_blow_by_blow():
    b, = read_battles(LOG, {9: "Noram"})
    assert (b.place, b.attacker, b.defender, b.winner) == ("Noram", 60, 80, 60)
    assert b.kills() == {("Archer", "missiles", "Infantry of Ulm"): 1, ("Infantry of Ulm", "Battleaxe", "Archer"): 1,
                         ("Ratchis the Commander of Ulm", "Smite", "Archer"): 1}
    assert b.side["Infantry of Ulm"] == "attacker" and b.side["Archer"] == "defender"
    assert (b.lost("attacker"), b.lost("defender")) == (1, 2)
    assert b.fled == Counter(Archer=1)
    text = report(b, {60: "Ulm", 80: "Jotunheim"})
    assert "Noram: Ulm attacks Jotunheim. Ulm won" in text
    assert "Archer squad breaks" in text and "Jotunheim's army routs" in text and "Shrub" not in text.split("Strikes")[0]


def test_the_target_of_a_spell_keeps_its_own_name():
    aimed = "spell target anticipation (Ratchis the Commander of Ulm -> Archer (unr 99, hp 10, lnr 9 [51,25]), sm 1) 51,25 -> 55,25\n"
    _, (names,) = _follow(LOG.replace("leftplayer", aimed + "leftplayer", 1))
    assert names[99] == "Archer"


GUARDED = """\
  60 vs 80 in lnr 9 (castlemode 2) lsatt0 lsdef0 xvcr-1
  createvcr to60 lnr9 (own 80/80) def80 att60 cstlmode2 seed1
crvcr: put land 9, owner 80, fortowner 80, pd 20
initbattle lnr9 speclnr9 castlemode2 fort0 landowner80 highfarkillrit -1 (check=1)
autodef: whatPD lnr 9, (0 30 10)  (0 0 0)  (0 0 0) (0 0 0)
Create squad size for 9500001 (=20) hsm0
Create squad size for 40 (=2) hsm1
leftplayer teamhp 20 max 20 (batround 0)
rightplayer teamhp 200-0 max 200 (batround 0)
ensuregoodorders p80
Get an order for Militia, ord 0, (oldord 0)
receiveorder Militia
Saving checksum 1 (5) (batround 0, ticks 1000)
ensuregoodorders p60
Get an order for Militia, ord 0, (oldord 0)
receiveorder Militia
Closest enemy (for Militia, w 0) = Militia, dist 40, evals 84
putgrouporder 501 1 60 9500001
Saving checksum 2 (6) (batround 0, ticks 2000)
leftplayer teamhp 20 max 20 (batround 1)
rightplayer teamhp 200-0 max 200 (batround 1)
realbatmelee Militia strikes Militia with Spear (reach 1)
expirebattleenches Militia (unr 3, hp -4, lnr 9 [-1,-1])
realbatmelee Militia strikes Militia with Spear (reach 1)
expirebattleenches Militia (unr 501, hp -4, lnr 9 [-1,-1])
Saving checksum 3 (7) (batround 1, ticks 3000)
_____ the winner is 60 _____
broken unit: Militia (unr 4, hp 9, lnr -9), canret 1
"""


@needs_game
def test_the_same_troops_on_both_sides_and_the_guard_are_told_apart(monkeypatch):
    units = [Unit(n, 30, 10, 9, 40, 60, 0) for n in (501, 502)]
    monkeypatch.setattr(battle_log, "_muster", lambda turn: [(9, units, [])])
    b, = read_battles(GUARDED, {9: "Noram"}, b"a turn")
    assert b.guards == Counter(Militia=20) and b.start == {"attacker": Counter(Militia=2), "defender": Counter(Militia=20)}
    assert b.fallen() == {("Militia", "attacker"): 1, ("Militia", "defender"): 1} and (b.lost("attacker"), b.lost("defender")) == (1, 1)
    assert b.ran == {("Militia", "defender"): 1}
    told = film(b)
    assert len(told["men"]) == 22 and [s["side"] for s in told["squads"]] == ["attacker", "defender"] and told["squads"][1]["guard"]
    dead = [told["men"][i][0] for m in told["moments"] for i in m.get("dead", [])]
    assert sorted(dead) == [0, 1]
    assert told["clues"]["blows"] == 2 and not film_checker.judge(told)
    first, later = told["moments"][0]["at"], told["moments"][-1]["at"]
    assert first[0][0] < later[0][0] <= later[1][0] <= first[1][0]                         # they walk towards each other
    assert film(read_battles(LOG, {9: "Noram"})[0]) is None                                # without a turn file nobody knows who was there


@needs_game
def test_squads_walk_where_the_log_measured_them(monkeypatch):
    """Twelve moments of coming closer, then the foe breaks: from then on the game counts 50 more."""
    units = [Unit(n, 30, 10, 9, 40, 60, 0) for n in range(501, 509)]
    monkeypatch.setattr(battle_log, "_muster", lambda turn: [(9, units, [])])
    start, end = GUARDED.split("Closest enemy")[0].replace("(=2)", "(=8)"), GUARDED[GUARDED.index("Saving checksum 3"):]
    gaps = [50, 48, 46, 44, 42, 40, 38, 36, 34, 32, 30, 28, 78, 79, 80, 81]
    way = "".join(("morale: squad 9500001 (Militia) check:___ goodmrl 1+1 badmrl 9+9\nmorale: break\n" if d == 78 else "") +
                  f"Closest enemy (for Militia, w 0) = Militia, dist {d}, evals 1\nputgrouporder 501 1 60 9500001\n"
                  f"Saving checksum {n + 2} (6) (batround 1, ticks 2000)\n" for n, d in enumerate(gaps))
    b, = read_battles(start + way + end, {9: "Noram"}, b"a turn")
    told = film(b)
    at = [m["at"] for m in told["moments"]]
    apart = [((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5 for p, q in at]
    assert abs((apart[1] - apart[11]) - 20) < 5 and apart[14] < apart[1]                   # as measured, and not 50 squares farther when they run
    assert not film_checker.judge(told)
    steps = [((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** 0.5 for one, two in zip(at, at[1:]) for p, q in zip(one, two)]
    assert max(steps) < 2.6                                                                # nobody jumps


def _sides(told_left=1, told_right=1, count=9, **more):
    squads = [{"side": 1, "x": 26, "y": 25, "told": told_left}, {"side": -1, "x": 74, "y": 25, "told": told_right}]
    squads = [{"broke": None, "chief": "", "guard": False, "range": 28, "size": 3, "formation": 0} | s | more for s in squads]
    squad_of = np.repeat([0, 1], count)
    members = [np.flatnonzero(squad_of == i) for i in (0, 1)]
    return squads, squad_of, members, np.full(count * 2, 99), np.full(count * 2, 3.0)


def _walk(squads, squad_of, members, dies, sizes, moments=40, acts=None, pace=12):
    start = deploy(squads, members, sizes)
    squads = [s | {"order": {2: 4, 6: 13}.get(s["told"], 12)} for s in squads]
    names = [{"Left"} if i == 0 else {"Right"} for i in squad_of]
    many = len(squad_of)
    return walk(squads, squad_of, names, sizes, np.full(many, pace), np.zeros(many, bool), start, [{} for _ in range(moments)],
                acts or [[] for _ in range(moments)], np.zeros((moments, 2)), {})


def test_soldiers_move_by_their_orders():
    gap = lambda w, t: float(np.hypot(*(w.squares[t][:9].mean(0) - w.squares[t][9:].mean(0))))          # noqa: E731
    fight = _walk(*_sides())
    assert gap(fight, 0) > 45 and gap(fight, 39) < 5
    assert np.abs(np.diff(fight.squares, axis=0)).max() <= 2                                # nobody jumps
    holds = _walk(*_sides(6, 6))
    assert gap(holds, 14) > 46 > 30 > gap(holds, 30)                                        # two rounds on the spot, then they go
    shoots = _walk(*_sides(2, 6), moments=15)
    assert 24 < gap(shoots, 14) < 39                                                        # as near as they have to be, and no nearer
    flees = _walk(*_sides(broke=5))
    assert flees.squares[39][:9, 0].mean() < 10 and flees.squares[39][9:, 0].mean() > 90


def test_a_step_takes_as_long_as_in_the_game():
    assert [cost(v) for v in (12, 11, 13, 6)] == [840, 910, 770, 1670]                      # as logged, on a clock of ten ticks
    assert cost(12, slant=True) == 1250


@needs_game
def test_armour_slows_soldiers_and_a_horse_carries_them():
    pace = {65: 11, 437: 13, 845: 14, 3790: 6, 769: 29, 209: 7, 30: 12}                     # from the logged time of a step
    assert {k: game_tables.kind(k).pace for k in pace} == pace
    knight = game_tables.kind(22)
    assert knight.pace == knight.rides.pace > 12


def test_a_square_holds_ten_points_of_one_side():
    w = _walk(*_sides(count=60))
    _, squad_of, _, _, sizes = _sides(count=60)
    for now in w.squares:
        held = {}
        for man, square in enumerate(map(tuple, now.tolist())):
            held.setdefault(square, []).append(man)
        assert all(sizes[men].sum() <= 10 and len(set(squad_of[men])) == 1 for men in held.values())


def test_a_blow_needs_two_who_stand_side_by_side_and_takes_a_round():
    acts = [[] for _ in range(60)]
    for n in range(12):
        acts[40].append(Act(40, "Left", "Right", "Spear", swing=n + 1))
    acts[45].append(Act(45, "Left", "Right", "Spear", [list(range(9, 18))], swing=99))
    w = _walk(*_sides(), moments=60, acts=acts)
    assert len(w.falls) == 1 and min(w.falls.values()) >= 45_000
    first = {}
    for tick, one, other in w.hits:
        assert tick - first.get(one, -9999) >= 6500
        first[one] = tick
        assert np.abs(w.squares[tick // 1000][one] - w.squares[tick // 1000][other]).max() <= 2
    assert w.missed["blow without a meeting"] == 13 - len(w.hits)                            # what could not be is counted


def _film_of(paths, hits=(), falls=(), sides=("attacker", "defender"), size=3, flies=False):
    """A film by hand: for each soldier (start x, y) and steps (when, dx, dy, how long), in tens of ticks."""
    out = []
    for (x, y), steps in paths:
        out += [0, x, y, 0, len(steps)]
        then = 0
        for when, dx, dy, long in steps:
            out += [when - then, dx, dy, 0, long]
            then = when
    return {"men": [[i % 2, 0] for i in range(len(paths))], "types": [{"name": "Militia", "size": size, "flies": flies, "pace": 12}],
            "squads": [{"side": s, "summoned": False} for s in sides], "walk": _packed(out), "hits": _packed(list(hits)), "falls": list(falls)}


FAR = ((60, 25), [])


@pytest.mark.parametrize("cheat, film_", [
    ("", _film_of([((24, 25), [(0, 1, 0, 84), (84, 1, 1, 125)]), ((27, 26), [])], hits=[210, 0, 1], falls=[[1, 210]])),
    ("a jump", _film_of([((24, 25), [(0, 5, 0, 500)]), FAR])),
    ("", _film_of([((24, 25), [(0, 5, 0, 500)]), FAR], flies=True)),
    ("faster than they can walk", _film_of([((24, 25), [(0, 1, 0, 40)]), FAR])),
    ("faster than they can walk", _film_of([((24, 25), [(0, 1, 1, 84)]), FAR])),
    ("a step before the last was over", _film_of([((24, 25), [(0, 1, 0, 84), (50, 1, 0, 84)]), FAR])),
    ("a step after death", _film_of([((24, 25), [(90, 1, 0, 84)]), FAR], falls=[[0, 50]])),
    ("in a square with a foe", _film_of([((24, 25), [(0, 1, 0, 84)]), ((25, 25), [])])),
    ("too many in a square", _film_of([((24, 25), []), FAR, ((24, 25), []), FAR, ((24, 25), []), FAR, ((24, 25), [])])),
    ("a blow out of reach", _film_of([((24, 25), []), ((26, 25), [])], hits=[10, 0, 1])),
    ("a blow while walking", _film_of([((24, 25), [(0, 1, 0, 84)]), ((26, 25), [])], hits=[40, 0, 1])),
    ("a blow by or at someone who is gone", _film_of([((24, 25), []), ((25, 25), [])], hits=[60, 0, 1], falls=[[1, 50]])),
    ("strikes again too soon", _film_of([((24, 25), []), ((25, 25), [])], hits=[100, 0, 1, 400, 0, 1])),
])
def test_the_referee_catches_every_cheat(cheat, film_):
    assert set(film_checker.judge(film_)) == ({cheat} if cheat else set())


def test_a_box_fills_squares_and_two_squads_on_one_spot_share_it():
    squads, squad_of, members, dies, sizes = _sides(count=30)
    squads[1] = squads[0] | {}
    here = deploy(squads, members, sizes)
    assert max(Counter(map(tuple, np.floor(here).astype(int))).values()) <= 3                # three men to a square
    assert np.abs(here - (26, 25)).max() < 6                                                 # around the spot, and not side by side
    assert abs(here[:30].mean(0) - here[30:].mean(0)).max() < 4


# Where the game itself put twelve men of size 3 (three to a square), told to stand in its square 24, 30: written down in staged fights
LINED_UP = {
    0: [(24, 30), (24, 29), (23, 29), (23, 30)],
    1: [(24, 30), (24, 31), (24, 29), (24, 32)],
    2: [(24, 30), (24, 32), (24, 28), (24, 34)],
    4: [(24, 30), (23, 30), (24, 31), (23, 31)],
}


@pytest.mark.parametrize("formation", LINED_UP)
def test_squads_line_up_as_in_the_game(formation):
    squad = {"side": 1, "x": 24, "y": 30, "chief": "", "formation": formation}
    here = np.floor(deploy([squad], [np.arange(12)], np.full(12, 3.0))).astype(int)
    assert [tuple(p) for p in here.tolist()] == [p for p in LINED_UP[formation] for _ in range(3)]


def test_skirmishers_leave_every_other_square_free():
    squad = {"side": 1, "x": 24, "y": 30, "chief": "", "formation": 3}
    here = np.floor(deploy([squad], [np.arange(10)], np.full(10, 3.0))).astype(int)
    assert [tuple(p) for p in here.tolist()] == [(24, 30)] + [p for p in ((24, 29), (23, 30), (24, 31)) for _ in range(3)]


def test_a_box_is_six_squares_deep_and_then_only_wider():
    squad = {"side": 1, "x": 24, "y": 25, "chief": "", "formation": 0}
    here = np.floor(deploy([squad], [np.arange(50)], np.full(50, 9.0)))
    assert len(set(map(tuple, here))) == 50 and np.ptp(here[:, 0]) == 5 and np.ptp(here[:, 1]) > 6


def test_the_game_reckons_half_of_what_lies_sideways():
    assert ruler(np.array([[14, 24], [-24, 14], [0, 7]])).tolist() == [26, 31, 3.5]         # it read 26 to 28, and 31 to 33


@pytest.mark.game
@pytest.mark.skipif(not (find_install() and Path("out/Forge_Test").is_dir()), reason="fights in the real game, on a map in out/")
def test_a_staged_fight_shows_every_square(tmp_path):
    wardens, giants = Squad(65, 12, "line", 3, 4, "hold and attack"), Squad(437, 5, "skirmish", order="hold and attack")
    result, = Stage(Path("out/Forge_Test"), tmp_path).fight([Fight([wardens], [giants], bless=0)])
    first = {}
    for who, _, x, y in result.squares:
        first.setdefault(who, (x, y))
    assert len(first) == 17 and result.battle.winner in (61, 57) and result.distances
    ours = [first["left", 0, k] for k in range(12)]
    rows = [y for _, y in ours]                                         # now and then a square has room for fewer than three
    assert rows == sorted(rows, key=[29, 30, 28, 31, 27, 32].index) and max(map(rows.count, rows)) == 3 and len({x for x, _ in ours}) == 1
    assert "3" in picture(result) and "A" in picture(result)


@pytest.mark.game
@pytest.mark.skipif(sys.platform != "win32", reason="battles are recorded on Windows only")
@pytest.mark.skipif(not (find_install() and find_install().build == BUILD and Path("out/Forge_Test").is_dir()), reason="records the real game")
def test_a_recording_has_every_square_that_the_game_prints(tmp_path):
    result, = Stage(Path("out/Forge_Test"), tmp_path).fight([Fight([Squad(3790, 12, "line")], [Squad(65, 12, "box")], bless=1)])
    b = result.battle
    units = _units(b.recorded, {b.attacker: "attacker", b.defender: "defender"})
    ticks, tick = [], 0                                         # the game prints its clock every moment, after what happened in it
    for line in reversed(b.lines):
        if m := re.match(r"Saving checksum .*ticks (\d+)", line):
            tick = int(m[1])
        ticks.append(tick)
    printed = [(int(u), (int(x), int(y)), t) for line, t in zip(b.lines, reversed(ticks)) for u, x, y in SQUARE.findall(line) if int(u) in units]
    assert len(printed) >= 12
    for u, square, t in printed:
        assert square in {units[u].at(t - 1000)} | {step[1:3] for step in units[u].steps if t - 1000 <= step[0] <= t}
    steps = [max(abs(p[1] - q[1]), abs(p[2] - q[2])) for u in units.values() for p, q in zip(u.steps, u.steps[1:])]
    assert steps.count(1) > 0.98 * len(steps) > 100
    told = film(b)
    assert told["recorded"] and abs(len(told["falls"]) - sum(b.fallen().values())) <= 1
    assert told["clues"]["missed"].get("blow", 0) <= 0.1 * told["clues"]["blows"]


def _notes(*looks):
    """A recording by hand: for each look the tick and rows of (unit, x, y, health, owner, wait)."""
    out = []
    for tick, *rows in looks:
        r = np.zeros(len(rows), RECORD)
        for i, (_, x, y, health, owner, wait) in enumerate(rows):
            r[i]["x"], r[i]["y"], r[i]["health"], r[i]["owner"], r[i]["wait"], r[i]["kind"], r[i]["province"], r[i]["squad"] = x, y, health, owner, wait, 30, 7, owner
        out.append((tick, np.array([u for u, *_ in rows]), r))
    return out


@needs_game
def test_a_recording_is_read_the_way_the_game_means_it(tmp_path):
    notes = _notes((0, (1, 24, 25, 10, 50, 0), (2, 26, 25, 10, 51, 0), (3, 2, 2, 10, 50, 0), (9, 5, 5, 99, 135, 0)),
                   (100, (1, -1, 25, 10, 50, 0)), (100, (1, 25, 25, 10, 50, 840)),                  # lifted for an instant, and put down
                   (900, (3, -1, -1, 10, 50, 0)),                                                   # left the field
                   (1000, (1, 25, 25, 10, 50, 7125)), (1010, (2, 26, 25, -2, 51, 0)),               # struck, and the other fell
                   (5000, (1, -1, -1, 10, 50, 0)))                                                  # everyone is taken off at the end
    units = _units(notes, {50: "attacker", 51: "defender"})
    assert set(units) == {1, 2, 3}                              # a bush is nobody
    assert units[1].steps == [(0, 24, 25, 0), (100, 25, 25, 840)] and units[1].left is None and [g[:2] for g in units[1].goes] == [(1000, 7125)]
    assert units[2].fell == 1010 and units[3].left == 900
    Recording([notes]).save(tmp_path / "r.npz")
    again = Recording.load(tmp_path / "r.npz").battles
    assert {k: vars(u) for k, u in _units(again[0], {50: "attacker", 51: "defender"}).items()} == {k: vars(u) for k, u in units.items()}
    fights = [SimpleNamespace(province=8, recorded=None), SimpleNamespace(province=7, recorded=None)]
    attach(fights, Recording([notes]))
    assert fights[0].recorded is None and fights[1].recorded is notes


@needs_game
def test_only_those_who_died_are_counted_as_fallen_at_the_last_look():
    def emptied(*units):
        return [(u, -1, -1, 0, -1, 0) for u in units]           # how the game leaves its table behind: no health, and no owner either
    start = [(u, 20 + u, 25, 10, 50, 0) for u in range(1, 7)]
    notes = _notes((0, *start), (500, (1, 21, 25, -3, 50, 0)), (600, (2, -1, -1, 10, 50, 0)), (700, (6, 26, 25, 4, 50, 0)),
                   (900, (3, -1, -1, -2, 50, 0), (4, -1, -1, 10, 50, 0), (6, -1, -1, 4, 50, 0)),
                   (900, *emptied(1, 2, 3, 4, 5, 6)))           # nobody saw 5 being taken off before the table was emptied
    units = _units(notes, {50: "attacker", 51: "defender"})
    assert {k: u.fell for k, u in units.items() if u.fell is not None} == {1: 500, 3: 900}
    assert {k: u.left for k, u in units.items() if u.left is not None} == {2: 600}
    assert [units[k].hurt for k in (4, 5, 6)] == [[], [], [700]]
    dies_last = _units(_notes((0, *start), (900, (3, 23, 25, 0, 50, 0))), {50: "attacker"})
    assert [k for k, u in dies_last.items() if u.fell is not None] == [3]


def test_the_recorder_can_only_read(monkeypatch):
    assert READ | ASK == 0x0410                                 # to read and to ask: no right to write, to stop it or to start anything in it
    monkeypatch.setattr("claudeminions.battles.battle_recorder.find_install", lambda: SimpleNamespace(build="another"))
    seen = []
    with watching(seen)(0):                                     # another build of the game: no recording, and nothing breaks
        pass
    assert seen == []


@needs_game
def test_units_have_the_pictures_of_the_game():
    for name in ("Militia", "Centaur", "Godihuskarl", "Wolf"):
        kind = next(k.number for k in game_tables.kinds() if k.name == name)
        stands, strikes = unit_pictures.unit(kind), unit_pictures.unit(kind, True)
        assert stands[:4] == strikes[:4] == b"\x89PNG" and stands != strikes
        wide, high = (int.from_bytes(stands[i:i + 4], "big") for i in (16, 20))
        assert 8 < wide <= 128 and 8 < high <= 128


def test_the_same_troops_on_both_sides_are_not_guessed_at():
    log = LOG.replace("Archer", "Infantry of Ulm")
    b, = read_battles(log)
    assert b.side.get("Infantry of Ulm", "") == ""
    assert "side unclear" in report(b)


def test_the_captain_remembers_what_beat_him():
    b, = read_battles(LOG.replace("winner is 60", "winner is 80").replace("30-0", "900-0").replace("10-0", "800-0"))
    captain = Captain()
    captain.learn(60, [b], ["illegal com: Master Smith in que 3 (liberal 0, p 60)"])
    assert captain.guard == {9: 800}


@pytest.mark.game
@pytest.mark.skipif(bool(ready()), reason="needs Dominions 6 and a saved pretender")
def test_a_real_game_accepts_our_orders(tmp_path):
    from claudeminions.map_maker.world.config import MapConfig
    from claudeminions.dominions import export
    from claudeminions.map_maker.make_map import forge_one
    from claudeminions.dominions.play_without_window import play

    world = forge_one(MapConfig(seed=5, players=3, provinces_per_player=8, candidates=1, winter=False))
    folder = export(world, tmp_path / "maps", winter=False).folder
    diary = play(folder, 4, keep=tmp_path / "kept")
    assert not diary.ended and [t["turn"] for t in diary.turns] == [1, 2, 3, 4]
    assert diary.turns[-1]["troops"] > 5
    assert not any(t["cheat"] for t in diary.turns)


@pytest.mark.game
@pytest.mark.skipif(bool(ready()), reason="needs Dominions 6 and a saved pretender")
def test_the_game_finds_no_fault_with_the_newer_orders(tmp_path):
    from claudeminions.map_maker.world.config import MapConfig
    from claudeminions.dominions import export
    from claudeminions.map_maker.make_map import forge_one
    from claudeminions.dominions.play_without_window import play

    class Busy:
        """Tries a bit of everything on the first turn."""
        def __init__(self):
            self.seen = []

        def turn(self, view):
            f = view.orders
            self.seen.append(view)
            if f.turn == 1:
                chief = next(c for c in f.commanders if f.army(c) or c.unit.kind == 114)
                idle = [u for u in f.units.values() if u.squad == -1 and u.number not in {c.unit.number for c in f.commanders}]
                f.release(f.army(chief))
                f.join(chief, idle[:5], 1)
                f.deploy(chief, 1, "hold and attack", "closest", "line", x=4)
                f.stand(chief, x=-6)
                f.script(chief, ["hold", "hold"])
                f.bid(0, 60, f.commanders[0].unit.province)
                f.offer_peace(max(n for n in (50, 51, 52) if n != f.nation))
                f.study("Conjuration", "Evocation")
            return []

    world = forge_one(MapConfig(seed=5, players=3, provinces_per_player=8, candidates=1, winter=False))
    folder = export(world, tmp_path / "maps", winter=False).folder
    busy = Busy()
    diary = play(folder, 3, keep=tmp_path / "kept", player=busy)
    assert not diary.ended and not any(t["cheat"] or t["refused"] for t in diary.turns)
    logs = "".join(f.read_text("utf-8", "ignore") for f in (tmp_path / "kept").rglob("log.txt"))
    assert "invalid host_order" not in logs
    last = busy.seen[-1]
    assert last.news and any(r.scouted for r in last.reports.values()) and last.scores[60][-1].income > 0


def test_a_build_says_when_the_god_wakes_and_leaves_the_climate_alone_unless_told():
    from claudeminions.dominions import hosted_game, pretender
    if not (seat := hosted_game._seat()):
        pytest.skip("needs a saved pretender")
    saved, form = seat[0].read_bytes(), pretender.forms(71)[0]
    usual, late, cold = (pretender.reseat(saved, 71, form, build=b) for b in
                         (pretender.Build(), pretender.Build(wakes=pretender.IMPRISONED), pretender.Build(cold=3)))
    assert [(i, y) for i, (x, y) in enumerate(zip(usual, late)) if x != y][0][1] == pretender.IMPRISONED
    assert sum(x != y for x, y in zip(usual[:-2], late[:-2])) == sum(x != y for x, y in zip(usual[:-2], cold[:-2])) == 1


@needs_game
def test_what_a_design_costs():
    """Numbers that the game confirmed: it took gods that cost just the points there are, and refused dearer ones."""
    from claudeminions.dominions import pretender

    dragon, plain = game_tables.kind(266), pretender.Build(2, 0, 0, cold=0)                     # nature 2, dominion 2, a new path costs 80
    assert pretender.cost(60, dragon, plain) == 0
    for change, price in (({"dominion": 8}, 147), ({"order": 1}, 40), ({"luck": -2}, -80), ({"cold": 2}, -80), ({"cold": -3}, -120),
                          ({"paths": {"nature": 5}}, 48), ({"paths": {"earth": 1}}, 80), ({"paths": {"earth": 4}}, 152)):
        assert pretender.cost(60, dragon, pretender.replace(plain, **change)) == price, change


@needs_game
def test_what_no_player_could_choose():
    from claudeminions.dominions import pretender

    assert [pretender.nearest_climate(71, game_tables.kind(form)) for form in (266, 957)] == [3, 2]          # the second form likes heat
    dragon, plain = game_tables.kind(266), pretender.Build(2, 0, 0, cold=0)                     # nature 2, dominion 2
    assert not pretender.faults(60, dragon, pretender.replace(plain, paths={"earth": 10}, dominion=10, order=2, wakes=2))
    for change in ({"cold": -3}, {"order": 3}, {"dominion": 1}, {"dominion": 11}, {"wakes": 3}, {"paths": {"earth": -1}}, {"paths": {"earth": 11}},
                   {"paths": {"nature": 1}}, {"paths": {"erth": 1}}, {"blessing": ("Bigger",)}):
        assert len(pretender.faults(60, dragon, pretender.replace(plain, **change))) == 1, change


@needs_game
def test_blessings_and_who_can_pay_for_them():
    from claudeminions.dominions import pretender

    known, dragon = pretender.blessings(), game_tables.kind(266)
    assert len(known) == 93 and [b.number for b in known.values()] == list(range(93))
    assert (known["Larger"].needs, known["Larger"].awake_only) == ({"earth": 4, "nature": 3}, False)
    assert known["Regeneration"].awake_only and known["Luck"].scales == {"luck": 2} and known["Half Dead"].scales == {"growth": -2}
    assert known["Winter's Gift"].scales == {"cold": 1} and not known["Increased Morale"].needs
    build = pretender.Build(2, paths={"nature": 5, "earth": 3})
    assert [pretender.bless_points(n, dragon, build) for n in (60, 63, 73)] == [6, 7, 9]         # Abysia has one for nothing and Mictlan three


@needs_game
def test_paths_and_a_blessing_go_into_the_file_and_nothing_else_moves():
    from claudeminions.dominions import hosted_game, pretender
    if not (seat := hosted_game._seat()):
        pytest.skip("needs a saved pretender")
    form, saved, plain = game_tables.kind(266), seat[0].read_bytes(), pretender.Build(5)
    before = pretender.reseat(saved, 71, form, build=plain)
    after = pretender.reseat(saved, 71, form, build=pretender.replace(plain, paths={"earth": 4}, blessing=("Larger", "Reinvigoration")))
    assert len(after) == len(before) + 8 and struct.pack("<4i", 2, 0, 40, 35) in after
    assert [(x, y) for x, y in zip(before[:-10], after[:-18]) if x != y][:1] == [(0, 4)]            # earth
    assert repr(plain) == ("Build(dominion=5, order=3, production=3, growth=0, luck=0, magic=0, cold=None, wakes=0)")  # kept first turns are named after it
    assert "paths={'earth': 4}" in repr(pretender.replace(plain, paths={"earth": 4}))


def test_a_god_in_another_form_leaves_the_saved_blessing_behind():
    from claudeminions.dominions import hosted_game, pretender
    if not (seat := hosted_game._seat()):
        pytest.skip("needs a saved pretender")
    form = pretender.forms(71)[0]
    plain = pretender.reseat(seat[0].read_bytes(), 71, form)
    at = plain.index(bytes([MASK]), next(m.start() for m in re.finditer(rb"(?s)(?=\xff{4}..)", plain) if m.start() > 60) - 28 + pretender.UNIT) + 1 + pretender.BLESSING
    assert plain[at:at + 8] == bytes(8)
    blessed = plain[:at] + struct.pack("<4i", 2, 0, 40, 37) + plain[at + 8:]
    assert pretender.reseat(blessed, 71, form) == plain


@pytest.mark.parametrize("lands", [24, 96, 288])
def test_the_score_table_is_found_on_any_map_when_its_mark_turns_up_again_in_a_fight(lands):
    """That hid the table in 31 of 2592 recorded turns."""
    head, mark = bytes(14) + struct.pack("<I", 4), struct.pack("<i", 7761)
    table = struct.pack("<4i", 1, 4, 500, lands + 1)
    assert _score_table(head + mark + b"\xff\xff" + table + b"a fight" + mark + b"\xff\xff" + bytes(40)) == (18, 24)
    assert _score_table(head + mark + b"\xff\xff" + struct.pack("<4i", 1, 3, 500, lands + 1)) == (0, 0)       # of another month
    assert _score_table(head + mark + bytes(40)) == (0, 0)
