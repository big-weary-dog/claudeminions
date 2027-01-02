"""The orders a commander can be given: name -> (the game's number, what it does), in the order they are offered."""
from __future__ import annotations

from . import order_codes

TRAVEL = {
    "move": (order_codes.MOVE, "Go to a neighbouring province with their army. If it is not yours, they attack it."),
    "sneak": (order_codes.HIDE, "Slip unseen into a neighbouring province and hide there. Not an attack."),
}
PLAIN = {
    "defend": (order_codes.DEFEND, "Stay and guard the province. What everyone does without other orders."),
    "hide": (order_codes.HIDE, "Stay hidden where they are."),
    "patrol": (order_codes.PATROL, "Look for hidden enemies and lower unrest."),
    "research": (order_codes.RESEARCH, "Study magic in a laboratory."),
    "search": (order_codes.SEARCH, "Look for magic sites, which give gems."),
    "search every month": (order_codes.SEARCH_ON, "Keep looking for magic sites."),
    "preach": (order_codes.PREACH, "Strengthen your faith in the province."),
    "become prophet": (order_codes.PROPHET, "Become your one prophet, with holy magic 3."),
    "call god": (order_codes.CALL_GOD, "Help to call your dead god back to life: one point for each level of holy magic, and about 50 bring him home."),
    "claim throne": (order_codes.CLAIM_THRONE, "Claim the throne in this province. Takes holy magic 3."),
    "blood hunt": (order_codes.BLOOD_HUNT, "Hunt for blood slaves. Raises unrest."),
    "sacrifice": (order_codes.SACRIFICE, "Sacrifice carried blood slaves in a temple to spread your faith."),
    "pillage": (order_codes.PILLAGE, "Rob the people for gold."),
    "raid": (order_codes.RAID, "Raid the province."),
    "storm": (order_codes.STORM, "Storm the enemy fort here."),
    "break siege": (order_codes.BREAK_SIEGE, "March out against the besiegers."),
    "attack here": (order_codes.ATTACK_HERE, "Come out of hiding and attack the province."),
    "assassinate": (order_codes.ASSASSINATE, "While hidden abroad: attack one enemy commander alone."),
    "seduce": (order_codes.SEDUCE, "While hidden abroad: win over an enemy commander."),
    "lure": (order_codes.LURE, "While hidden abroad: lure an enemy commander into a trap."),
    "corrupt": (order_codes.CORRUPT, "While hidden abroad: corrupt an enemy commander."),
    "infiltrate": (order_codes.INFILTRATE, "While hidden abroad: spy on the enemy from inside."),
    "stir unrest": (order_codes.UPRISING, "While hidden abroad: stir up the people."),
    "preach in hiding": (order_codes.HIDE_AND_PREACH, "While hidden abroad: preach your faith."),
    "preach heresy": (order_codes.PREACH_HERESY, "Preach against the faith here."),
    "heal": (order_codes.HEAL, "Heal the wounds of others."),
    "summon allies": (order_codes.SUMMON_ALLIES, "Call the creatures that follow this kind of commander."),
    "take slaves": (order_codes.TAKE_SLAVES, "Take slaves from the people here."),
    "raise ghouls": (order_codes.RAISE_GHOULS, "Raise the dead as ghouls."),
    "raise soulless": (order_codes.RAISE_SOULLESS, "Raise the dead as soulless."),
    "raise warriors": (order_codes.RAISE_WARRIORS, "Raise longdead warriors."),
    "raise horsemen": (order_codes.RAISE_HORSEMEN, "Raise longdead horsemen."),
    "train monsters": (order_codes.TRAIN_MONSTER, "Raise the beasts this kind of commander keeps, in a temple."),
    "spread plague": (order_codes.SPREAD_PLAGUE, "Spread disease in the province."),
    "cultivate pearls": (order_codes.CULTIVATE_PEARLS, "Make astral pearls."),
    "collect carcasses": (order_codes.COLLECT_CARCASSES, "Collect the dead."),
    "commune": (order_codes.COMMUNION, "Take part in a communion."),
    "unite": (order_codes.UNIFY, "Join with others of their kind."),
    "fetch mount": (order_codes.FETCH_MOUNT, "Get a new mount."),
    "demolish lab": (order_codes.DEMOLISH_LAB, "Tear down your laboratory here."),
    "demolish temple": (order_codes.DEMOLISH_TEMPLE, "Tear down your temple here."),
    "demolish fort": (order_codes.DEMOLISH, "Tear down your fort here."),
}
BUILDING = {
    "build lab": (order_codes.LAB, "Build a laboratory where they stand. Takes a mage."),
    "build temple": (order_codes.TEMPLE, "Build a temple where they stand. Takes a priest."),
    "build fort": (order_codes.FORT, "Build a fort where they stand, or enlarge the one there. Takes months."),
}
MAGIC = {
    "cast": (order_codes.CAST, "Cast a ritual in a laboratory. Extra gems strengthen some rituals."),
    "forge": (order_codes.FORGE, "Make a magic item in a laboratory. It is in the treasury next month."),
    "empower": (order_codes.EMPOWER, "Teach a mage one more level of a path, for many gems."),
}
COMMANDS = TRAVEL | PLAIN | BUILDING | MAGIC
