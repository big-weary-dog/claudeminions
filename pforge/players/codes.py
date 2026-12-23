"""The numbers the game uses for orders, battle orders, targets and formations.

They come from the routines in the game's own program that print each one's name, and the conditions
from its own list of who is offered which order.
"""

DEFEND, MOVE, HIDE, PATROL, RESEARCH, EMPOWER, PREACH, SEARCH = range(8)
BLOOD_HUNT, CAST, PROPHET, FORGE, RECRUIT = range(8, 13)
CALL_GOD, DISPEL, HEAL, SUMMON_ALLIES, LAB, TEMPLE, FORT = range(14, 21)
RAISE_GHOULS, RAISE_SOULLESS, RAISE_WARRIORS, RAISE_HORSEMEN, RAISE_LICTORS, RAISE_WYRMS, REANIMATE = range(21, 28)
RAISE_CHARIOTS, CALL_SUPAYAS, PILLAGE, STORM, BREAK_SIEGE, SACRIFICE, UPRISING = range(28, 35)
HIDE_AND_PREACH, DEMOLISH, DEMOLISH_LAB, MOVE_AND_PATROL, ATTACK_HERE, ASSASSINATE, DEATH_MATCH = range(43, 50)
ENTER_SITE, TAKE_SLAVES = 50, 51
CALL_SPIRITS, CALL_SHADOWS, CALL_APPARITIONS, CALL_SHADE_BEASTS, CORRUPT = range(54, 59)
CAST_MONTHLY, LURE, PREACH_HERESY, DEMOLISH_TEMPLE, RAID, GIVE_PROVINCE = 60, 61, 62, 64, 65, 66
INFILTRATE, SNEAK_AND_ATTACK, CLAIM_THRONE, CULTIVATE_PEARLS, FORGE_MONTHLY, SEDUCE, WAIT = range(67, 74)
HIDE_AND_WAIT, CALL_SPECTRES, TRAIN_MONSTER, UNIFY = range(74, 78)
COLLECT_CARCASSES, SPREAD_PLAGUE = 80, 81
FETCH_MOUNT, SEARCH_ON, COMMUNION = 84, 85, 86
EVENT_INVESTIGATE, EVENT_CONTINUE, EVENT_ACCEPT, EVENT_DECLINE, EVENT_WITHDRAW = range(100, 105)
EVENT_ATTACK, EVENT_DIPLOMACY, EVENT_SUBTERFUGE, EVENT_MAGIC = range(105, 109)

# Which special ability an order takes: any one of these keys in the unit's list of values.
ABILITY = {
    ASSASSINATE: (213,), SEDUCE: (210, 298), LURE: (247, 679), CORRUPT: (224,), UPRISING: (214,), INFILTRATE: (214,),
    SPREAD_PLAGUE: (695,), HEAL: (212, 354), SUMMON_ALLIES: (164, 165, 166, 167, 168), TAKE_SLAVES: (642, 686),
    CULTIVATE_PEARLS: (430,), COLLECT_CARCASSES: (658,), UNIFY: (624,), TRAIN_MONSTER: (564,), COMMUNION: (1160,),
    FETCH_MOUNT: (1124,), CALL_SUPAYAS: (511,),
}
STEALTH = {HIDE, HIDE_AND_PREACH, SNEAK_AND_ATTACK, HIDE_AND_WAIT}
PRIESTS = {PREACH, HIDE_AND_PREACH, CALL_GOD, SACRIFICE, CLAIM_THRONE, TEMPLE, PREACH_HERESY,
           RAISE_GHOULS, RAISE_SOULLESS, RAISE_WARRIORS, RAISE_HORSEMEN, RAISE_LICTORS, RAISE_WYRMS, REANIMATE,
           RAISE_CHARIOTS, CALL_SPIRITS, CALL_SHADOWS, CALL_APPARITIONS, CALL_SHADE_BEASTS, CALL_SPECTRES}
MAGES = {RESEARCH, EMPOWER, CAST, FORGE, LAB, CAST_MONTHLY, FORGE_MONTHLY, SEARCH_ON, DISPEL, COMMUNION}
IN_LAB = {RESEARCH, EMPOWER, CAST, FORGE, CAST_MONTHLY, FORGE_MONTHLY, CULTIVATE_PEARLS, COLLECT_CARCASSES, COMMUNION}
ABROAD = {ASSASSINATE, SEDUCE, LURE, CORRUPT, UPRISING, INFILTRATE, HIDE_AND_PREACH}         # only while hiding on somebody else's land

# What can be wrong with a unit: the bit in its record, from the game's own list of wounds
AFFLICTIONS = {0: "diseased", 12: "blind", 18: "limp", 20: "weakened", 21: "battle fright", 22: "mute", 23: "chest wound",
               24: "crippled", 25: "feeble minded", 26: "never healing wound", 31: "lost a head", 37: "dementia",
               49: "slayed soul"}

# In battle, for a commander or a squad
BATTLE = {"none": 0, "attack": 1, "fire": 2, "fly and attack": 3, "guard commander": 4, "cast spells": 5,
          "hold and attack": 6, "retreat": 7, "fire and keep distance": 9, "stay behind troops": 10,
          "hold and fire": 11, "advance and cast": 13}
TARGETS = {"none": 0, "commanders": 1, "archers": 2, "cavalry": 3, "fliers": 4, "closest": 5, "magic users": 7,
           "large monsters": 8, "rearmost": 9}
FORMATIONS = {"box": 0, "line": 1, "sparse line": 2, "skirmish": 3, "double line": 4}
# The first five rounds of a commander's battle. A spell's number casts that spell.
SCRIPT = {"nothing": -1, "cast": 0, "change shape": -2, "hold": -3, "fire": -4, "attack": -5, "fly and attack": -6}

SQUAD_X, SQUAD_Y = 19, 12               # how far from the middle of their side troops can be placed
# What a message to another player can carry
TEXT, GIVE_GOLD, GIVE_ITEM, DECLARE_WAR, OFFER_PEACE, ACCEPT_PEACE, DECLINE_PEACE, GIVE_GEMS = 0, 1, 2, 3, 4, 5, 6, 10
