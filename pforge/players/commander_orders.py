"""The orders a commander can be given: name -> (the game's number, what it does), in the order they are offered."""
from __future__ import annotations

from . import codes

TRAVEL = {
    "move": (codes.MOVE, "Go to a neighbouring province with their army. If it is not yours, they attack it."),
    "sneak": (codes.HIDE, "Slip unseen into a neighbouring province and hide there. Not an attack."),
}
PLAIN = {
    "defend": (codes.DEFEND, "Stay and guard the province. What everyone does without other orders."),
    "hide": (codes.HIDE, "Stay hidden where they are."),
    "patrol": (codes.PATROL, "Look for hidden enemies and lower unrest."),
    "research": (codes.RESEARCH, "Study magic in a laboratory."),
    "search": (codes.SEARCH, "Look for magic sites, which give gems."),
    "search every month": (codes.SEARCH_ON, "Keep looking for magic sites."),
    "preach": (codes.PREACH, "Strengthen your faith in the province."),
    "become prophet": (codes.PROPHET, "Become your one prophet, with holy magic 3."),
    "claim throne": (codes.CLAIM_THRONE, "Claim the throne in this province. Takes holy magic 3."),
    "blood hunt": (codes.BLOOD_HUNT, "Hunt for blood slaves. Raises unrest."),
    "sacrifice": (codes.SACRIFICE, "Sacrifice carried blood slaves in a temple to spread your faith."),
    "pillage": (codes.PILLAGE, "Rob the people for gold."),
    "raid": (codes.RAID, "Raid the province."),
    "storm": (codes.STORM, "Storm the enemy fort here."),
    "break siege": (codes.BREAK_SIEGE, "March out against the besiegers."),
    "attack here": (codes.ATTACK_HERE, "Come out of hiding and attack the province."),
    "assassinate": (codes.ASSASSINATE, "While hidden abroad: attack one enemy commander alone."),
    "seduce": (codes.SEDUCE, "While hidden abroad: win over an enemy commander."),
    "lure": (codes.LURE, "While hidden abroad: lure an enemy commander into a trap."),
    "corrupt": (codes.CORRUPT, "While hidden abroad: corrupt an enemy commander."),
    "infiltrate": (codes.INFILTRATE, "While hidden abroad: spy on the enemy from inside."),
    "stir unrest": (codes.UPRISING, "While hidden abroad: stir up the people."),
    "preach in hiding": (codes.HIDE_AND_PREACH, "While hidden abroad: preach your faith."),
    "preach heresy": (codes.PREACH_HERESY, "Preach against the faith here."),
    "heal": (codes.HEAL, "Heal the wounds of others."),
    "summon allies": (codes.SUMMON_ALLIES, "Call the creatures that follow this kind of commander."),
    "take slaves": (codes.TAKE_SLAVES, "Take slaves from the people here."),
    "raise ghouls": (codes.RAISE_GHOULS, "Raise the dead as ghouls."),
    "raise soulless": (codes.RAISE_SOULLESS, "Raise the dead as soulless."),
    "raise warriors": (codes.RAISE_WARRIORS, "Raise longdead warriors."),
    "raise horsemen": (codes.RAISE_HORSEMEN, "Raise longdead horsemen."),
    "train monsters": (codes.TRAIN_MONSTER, "Raise the beasts this kind of commander keeps, in a temple."),
    "spread plague": (codes.SPREAD_PLAGUE, "Spread disease in the province."),
    "cultivate pearls": (codes.CULTIVATE_PEARLS, "Make astral pearls."),
    "collect carcasses": (codes.COLLECT_CARCASSES, "Collect the dead."),
    "commune": (codes.COMMUNION, "Take part in a communion."),
    "unite": (codes.UNIFY, "Join with others of their kind."),
    "fetch mount": (codes.FETCH_MOUNT, "Get a new mount."),
    "demolish lab": (codes.DEMOLISH_LAB, "Tear down your laboratory here."),
    "demolish temple": (codes.DEMOLISH_TEMPLE, "Tear down your temple here."),
    "demolish fort": (codes.DEMOLISH, "Tear down your fort here."),
}
BUILDING = {
    "build lab": (codes.LAB, "Build a laboratory where they stand. Takes a mage."),
    "build temple": (codes.TEMPLE, "Build a temple where they stand. Takes a priest."),
    "build fort": (codes.FORT, "Build a fort where they stand, or enlarge the one there. Takes months."),
}
MAGIC = {
    "cast": (codes.CAST, "Cast a ritual in a laboratory. Extra gems strengthen some rituals."),
    "forge": (codes.FORGE, "Make a magic item in a laboratory. It is in the treasury next month."),
    "empower": (codes.EMPOWER, "Teach a mage one more level of a path, for many gems."),
}
COMMANDS = TRAVEL | PLAIN | BUILDING | MAGIC
