"""Do the staged armies that share an ability really share it, at sizes that make open fights?"""
import random

from claudeminions.bot_lab import fight_collection, random_battles
from claudeminions.dominions import game_tables


def test_an_army_mostly_has_the_ability_it_is_drawn_for() -> None:
    lot = fight_collection.armies(random.Random(1), 200, fight_collection.shared)
    has = total = 0
    for b in lot:
        trait = b.group.split(": ")[1]
        kinds = {s.kind for s in b.ours}
        has, total = has + len(kinds & set(fight_collection.bearers(trait))), total + len(kinds)
        assert all(0 < s.count <= random_battles.MOST for s in b.ours) and len(b.captains) == b.leaders
        assert sum(s.count for s in b.ours) <= b.leaders * random_battles.LEADS
    assert has > 0.7 * total


def test_an_army_of_a_nation_is_mostly_its_own_soldiers() -> None:
    pools = [set(p) for p in fight_collection._led().values()]
    lot = [{s.kind for s in b.ours} for b in fight_collection.armies(random.Random(3), 200, fight_collection.national)]
    assert sum(max(len(kinds & p) for p in pools) for kinds in lot) > 0.7 * sum(map(len, lot))


def test_the_same_dice_draw_the_same_armies() -> None:
    assert fight_collection.armies(random.Random(2), 20, fight_collection.shared) == fight_collection.armies(random.Random(2), 20, fight_collection.shared)


def test_a_built_army_keeps_its_types_and_captains() -> None:
    b = fight_collection.built(random.Random(4), {38: 30, 40: 10}, (34, 34))
    assert {s.kind for s in b.ours} <= {38, 40} and b.captains == (34, 34)
    assert sum(s.count for s in b.ours) <= 1.4 * 40 + 1


def test_every_garrison_with_mages_has_one_and_can_be_staged() -> None:
    dice = random.Random(5)
    lot = [fight_collection.mages(dice) for _ in range(300)]
    assert all(any(game_tables.kind(k).mage for k in b.chiefs) and b.fight() for b in lot)
    assert any(not b.theirs for b in lot)
