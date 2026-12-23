"""Scripted players: order files, and battles read from the game's log."""
import struct
from collections import Counter

import pytest

from pforge.arena.play import ready
from pforge.arena.save import MAGIC, MASK, VERSION
from pforge.players import orders as o
from pforge.players.battle import read_battles, report
from pforge.players.captain import Captain


def masked(text):
    return bytes(c ^ MASK for c in text.encode("latin-1")) + bytes([MASK])


def province(number, name, commanders=(), troops=(), owner=60):
    both = [*commanders, *troops]
    head = struct.pack("<I", number) + masked(name) * 2 + bytes(o.QUEUE - 2)
    counts = struct.pack("<2H", len(commanders), len(troops)) + bytes(4) + struct.pack("<3h", owner, owner, owner) + bytes(16)
    lists = struct.pack(f"<{2 * len(both)}h", *(k for k, _ in both), *(c for _, c in both))
    return head + counts + struct.pack("<2h", 60, 5) + b"\xff\xff" + lists + bytes(40) + b"\x1a\x02"


def unit(number, kind, where, squad=-1, owner=60):
    b = bytearray(o.UNIT)
    struct.pack_into("<I", b, 0, number)
    struct.pack_into("<i3h", b, o.SQUAD, squad, kind, 12, where)
    struct.pack_into("<h", b, o.OWNER, owner)
    return bytes(b)


def commander(number, name, unit_number):
    b = bytearray(o.AFTER_NAME)
    struct.pack_into("<I", b, 0, unit_number)
    struct.pack_into("<5i", b, o.SQUADS, *[-1] * 5)
    return struct.pack("<I", number) + masked(name) + bytes(b)


def order_file(gold=300):
    body = MAGIC + bytes(4) + struct.pack("<II", VERSION, 7) + bytes(8) + struct.pack("<I", 60) + bytes(8)
    body += masked("game") + b"xx" + bytes(4) + b"\x02\x31\0\0"
    body += province(3, "Ulm", troops=[(67, 10)]) + province(9, "Noram") + o.END
    body += struct.pack("<I", 60) + b"\x02\x31" + struct.pack("<i", gold) + bytes(200)
    body += b"".join([unit(50, 114, 3), unit(51, 67, 3), unit(52, 67, 3), unit(60, 67, 9)]) + o.END
    body += commander(4, "Götvid", 50) + commander(5, "Fallen", 0) + o.END * 2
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


def test_moving_an_army():
    f = o.OrderFile(order_file())
    assert (f.turn, f.nation, f.gold) == (7, 60, 300)
    assert [c.name for c in f.commanders] == ["Götvid"]         # the dead one has no unit
    chief = f.commanders[0]
    f.assign(chief, [f.units[51], f.units[52]])
    f.order(chief, o.MOVE, 9)
    again = o.OrderFile(f.data())
    assert {u.number for u in again.army(again.commanders[0])} == {51, 52}
    assert (again.commanders[0].order, again.commanders[0].target) == (o.MOVE, 9)
    with pytest.raises(o.OrderError, match="own province"):
        f.assign(chief, [f.units[60]])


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
    with pytest.raises(o.OrderError, match="not known"):
        f.hire(3, [], [2803])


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


def test_the_same_troops_on_both_sides_are_not_guessed_at():
    log = LOG.replace("Archer", "Infantry of Ulm")
    b, = read_battles(log)
    assert b.side.get("Infantry of Ulm", "") == ""
    assert "side unclear" in report(b)


def test_the_captain_remembers_what_beat_him():
    b, = read_battles(LOG.replace("winner is 60", "winner is 80").replace("30-0", "900-0").replace("10-0", "800-0"))
    captain = Captain()
    captain.learn(60, [b], ["illegal com: Master Smith in que 3 (liberal 0, p 60)"])
    assert captain.guard == {9: 800} and not captain.smiths


@pytest.mark.skipif(bool(ready()), reason="needs Dominions 6 and a saved pretender")
def test_a_real_game_accepts_our_orders(tmp_path):
    from pforge.core.config import MapConfig
    from pforge.dominions import export
    from pforge.pipeline import forge_one
    from pforge.players.headless import play

    world = forge_one(MapConfig(seed=5, players=3, provinces_per_player=8, candidates=1, winter=False))
    folder = export(world, tmp_path / "maps", winter=False).folder
    diary = play(folder, 4, keep=tmp_path / "kept")
    assert not diary.ended and [t["turn"] for t in diary.turns] == [1, 2, 3, 4]
    assert diary.turns[-1]["troops"] > 5
    assert not any(t["cheat"] for t in diary.turns)
