"""What the game's own window says of a type of unit, as plain data: numbers, weapons, armour, abilities, price."""
from __future__ import annotations

from ..battles.matchups import CHILL, ETHEREAL, HEAT
from ..bot.questions.travel import FLIES, FORESTS, MOUNTAIN, SWAMPS, WASTES
from ..dominions import game_tables
from ..dominions.game_tables import ANIMAL, COLD_BLOODED, DEMON, INANIMATE, UNDEAD, Kind

# flags of a type that no word of its abilities names
MARKS = {21: "Sacred", FLIES: "Flying", 13: "Trample", ETHEREAL: "Ethereal", UNDEAD: "Undead", DEMON: "Demon", 64: "Magic being", ANIMAL: "Animal", INANIMATE: "Inanimate",
         COLD_BLOODED: "Cold-blooded", HEAT: "Heat aura", CHILL: "Chill aura", FORESTS: "Forest survival", MOUNTAIN: "Mountain survival", SWAMPS: "Swamp survival",
         WASTES: "Waste survival", 35: "Slow to recruit"}
# abilities as mods write them -> as the game's window does. Those that only steer the program are left out
WORDS = {
    "coldres": "Cold resistance", "fireres": "Fire resistance", "shockres": "Shock resistance", "poisonres": "Poison resistance", "acidres": "Acid resistance",
    "darkvision": "Darkvision", "spiritsight": "Spirit sight", "truesight": "True sight", "stormimmune": "Storm immunity", "iceprot": "Ice protection",
    "berserk": "Berserker", "undisciplined": "Undisciplined", "researchbonus": "Research bonus", "pillagebonus": "Pillage bonus", "patrolbonus": "Patrol bonus",
    "siegebonus": "Siege bonus", "castledef": "Castle defence", "bodyguard": "Bodyguard", "inspirational": "Inspirational", "beastmaster": "Beast master",
    "taskmaster": "Taskmaster", "regeneration": "Regeneration", "reinvigoration": "Reinvigoration", "fear": "Fear", "awe": "Awe", "sunawe": "Sun awe", "animalawe": "Animal awe",
    "heat": "Heat aura", "cold": "Chill aura", "poisoncloud": "Poison cloud", "poisonskin": "Poison skin", "poisonarmor": "Poison barbs", "fireshield": "Fire shield",
    "invulnerable": "Invulnerability", "ambidextrous": "Ambidextrous", "extralives": "Second life", "standard": "Standard", "skirmisher": "Skirmisher", "supplybonus": "Supply bonus",
    "healer": "Healer", "mason": "Mason", "mastersmith": "Master smith", "forgebonus": "Forge bonus", "resources": "Resource bonus", "stealthboost": "Stealth bonus",
    "darkpower": "Dark power", "coldpower": "Cold power", "firepower": "Fire power", "stormpower": "Storm power", "deathpower": "Death power", "chaospower": "Chaos power",
    "magicpower": "Magic power", "corpseeater": "Corpse eater", "incunrest": "Increases unrest", "skilledrider": "Skilled rider", "mobilearcher": "Mobile archer",
    "plant": "Plant being", "swimming": "Swimming", "snow": "Snow move", "voidsanity": "Void sanity", "unify": "Unify", "seduce": "Seduction", "airshield": "Air shield",
    "formationfighter": "Formation fighter", "woundfend": "Wound resistance", "diseaseres": "Disease resistance", "mindslime": "Mind slime", "douse": "Blood searcher",
    "scalewalls": "Scale walls", "spikes": "Spikes", "swift": "Swift", "unsurr": "Hard to surround", "appetite": "Appetite", "indepmove": "Moves by itself"}


def weapons(kind: Kind) -> list[dict]:
    return [{"name": a.name, "damage": a.damage, "attack": a.attack, "defence": a.defence, "length": a.length, "blows": round(a.pace, 2),
             **({"shots": a.shots, "range": a.reach} if a.far else {}),
             "notes": [word for word, yes in (("piercing", a.stabs), ("blunt", a.crushes), ("slashing", a.cuts), ("armour piercing", a.pierces), ("armour negating", a.negates),
                                              ("only the first charge", a.once)) if yes]} for a in kind.arsenal]


def armour(kind: Kind) -> list[dict]:
    """Protection of the best covered place, and what the piece adds to defence and encumbrance."""
    table = game_tables._start(game_tables.ARMOR, (1, "Buckler"), (3, "Kite Shield"))
    out = []
    for n in game_tables._read("5h", game_tables._units() + kind.number * game_tables.UNIT + game_tables.ARMOR_AT):
        if n > 0:
            at = table + n * game_tables.ARMOR
            row = game_tables._read("14h", at + 36)                    # place and protection by turns, then what it adds to defence
            out.append({"name": game_tables._text(at), "protection": max(row[1:12:2]), "defence": row[13],
                        "encumbrance": game_tables._read("h", at + game_tables.ARMOR_BURDEN)[0], **({"parry": row[12]} if row[0] == 5 else {})})
    return out


def card(number: int, commander: bool = False) -> dict:
    """*commander* asks for the price as one: the same type can be hired as a soldier for another."""
    k = game_tables.kind(number)
    places = k.cover_by_place
    body = round(sum(places[p] for p in ("chest", "chest", "arms", "legs")) / 4)
    stealth = k.value(108)
    has = {**{WORDS[w]: v for w, v in k.abilities.items() if w in WORDS and v}, **({"Stealthy": stealth} if k.stealthy else {}),
           **({"Assassin": 1} if k.assassin else {}), **({"Spy": 1} if k.spy else {})}
    return {"name": k.name, "health": k.health, "size": k.size, "protection": body, "head": places["head"], "strength": k.strength, "attack": k.attack, "defence": k.nimble,
            "parry": k.cover[1], "resistance": k.resistance, "morale": k.morale, "precision": k.precision, "encumbrance": k.tiring, "speed": k.pace, "move": k.march(commander),
            "gold": game_tables.gold(number, commander), "arms": k.arms, "points": k.place if commander else k.points, "holy": k.holy, "leads": k.leads if commander else 0,
            "weapons": weapons(k), "armour": armour(k), "marks": [w for flag, w in MARKS.items() if flag in k.flags], "has": has,
            **({"mount": k.rides.number} if k.rides else {}), **({"crew": k.crew[0].number} if k.crew else {})}
