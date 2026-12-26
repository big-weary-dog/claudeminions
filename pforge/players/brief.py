"""One turn as data or as text, and orders as plain objects: for language models, and for scripts in any language.

    state(view)              everything the player knows, as plain data (JSON)
    options(view)            everything they can do right now, with prices, and why not where they cannot
    text(view)               both again, short, as Markdown for a language model
    apply(view, actions)     carry out a list like [{"do": "move", "who": 45, "to": 12}], and say how each went
    schema()                 the JSON Schema of that list; tool() wraps it as a tool a language model can call

Every action is described once, in the table ACTIONS below. The options, the schema, the help and the code that
carries it out all come from there. What the player knows comes only from `View`, which holds nothing hidden.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

from . import codes, forts, gamedata
from . import orders as o
from .gamedata import DataError, PATHS

VERSION = 1
SORTS = {0: "letter", 1: "event", 2: "personal", 4: "battle", 5: "scouting", 7: "research", 10: "retreat",
         20: "peace offer", 21: "war declared"}
FORTS = ("none", "palisade", "fortress", "castle", "citadel")
UNDEAD_PRIESTS = 210            # in a nation's list of values


class BadAction(ValueError):
    """An action that cannot be carried out. The text says why, for whoever asked for it."""


# what an action can be given: type, and what it means
INT, STR, BOOL = {"type": "integer"}, {"type": "string"}, {"type": "boolean"}
UNITS = {"type": "object", "additionalProperties": {"type": "integer", "minimum": 1}}
FIELDS = {
    "who": {"type": ["integer", "string"], "description": "a commander: the id, or the name if only one has it"},
    "to": {"type": ["integer", "string"], "description": "a province: its number or name"},
    "at": {"type": ["integer", "string"], "description": "one of your own provinces: its number or name"},
    "nation": {"type": ["integer", "string"], "description": "another player: the number or name"},
    "commanders": UNITS | {"description": "unit type id -> how many"},
    "troops": UNITS | {"description": "unit type id -> how many"},
    "level": INT | {"description": "the new level of province defence"},
    "schools": {"type": "array", "items": {"enum": list(o.SCHOOLS)}, "minItems": 1, "maxItems": 5,
                "description": "what to research, first to last"},
    "spell": INT | {"description": "a spell's id"},
    "item": INT | {"description": "an item's id"},
    "gems": INT | {"description": "how many"},
    "path": {"enum": list(PATHS[:9]), "description": "a kind of gem; blood means slaves"},
    "monthly": BOOL | {"description": "repeat it every month while it can be paid"},
    "squad": INT | {"minimum": 0, "maximum": 4, "description": "which of the commander's five squads"},
    "groups": {"type": "object", "description": "unit type id -> squad, 0 to 4", "additionalProperties": {"type": "integer"}},
    "order": {"enum": list(codes.BATTLE), "description": "what they do in battle"},
    "target": {"enum": list(codes.TARGETS), "description": "whom they go for"},
    "formation": {"enum": list(codes.FORMATIONS)},
    "x": INT | {"minimum": -codes.SQUAD_X, "maximum": codes.SQUAD_X, "description": "place on the field, higher is further forward"},
    "y": INT | {"minimum": -codes.SQUAD_Y, "maximum": codes.SQUAD_Y, "description": "place on the field, to the side"},
    "steps": {"type": "array", "maxItems": 5, "items": {"anyOf": [INT, {"enum": list(codes.SCRIPT)}]},
              "description": "the first five rounds: a known battle spell's id, or a word"},
    "company": INT | {"description": "a mercenary company's id"},
    "gold": INT | {"minimum": 0},
    "words": STR | {"description": "the letter"},
    "yes": BOOL | {"description": "true to accept"},
}


@dataclass(frozen=True)
class Action:
    name: str
    help: str
    needs: tuple[str, ...]
    may: tuple[str, ...]
    run: Callable               # (desk, **fields) -> what happened, in words
    code: int | None = None     # for orders a commander is given: the game's number


ACTIONS: dict[str, Action] = {}


def _action(name: str, help: str, needs: str = "", may: str = "", code: int | None = None):
    def add(run):
        ACTIONS[name] = Action(name, help, tuple(needs.split()), tuple(may.split()), run, code)
        return run
    return add


class Desk:
    """Looks up what an action names, and says so in words when there is no such thing."""

    def __init__(self, view):
        self.view, self.f = view, view.orders

    def who(self, value) -> o.Commander:
        found = [c for c in self.f.commanders if value in (c.number, str(c.number))
                 or isinstance(value, str) and c.name.lower() == value.strip().lower()]
        if len(found) == 1:
            return found[0]
        if found:
            raise BadAction(f"{len(found)} commanders are called {value}. Use an id: {', '.join(str(c.number) for c in found)}.")
        raise BadAction(f"You have no commander {value!r}.")

    def land(self, value) -> int:
        names = self.view.names
        known = set(self.view.reports) | set(names)
        if isinstance(value, str) and not value.strip().isdigit():
            found = [n for n, name in names.items() if name.lower() == value.strip().lower()]
            if len(found) == 1:
                return found[0]
            raise BadAction(f"{len(found)} provinces are called {value}. Use a number: {found}." if found
                            else f"There is no province called {value!r}.")
        if int(value) not in known:
            raise BadAction(f"There is no province {value}.")
        return int(value)

    def nation(self, value) -> int:
        for n in others(self.view):
            if str(value).strip().lower() in (str(n), gamedata.nation(n).name.lower()):
                return n
        raise BadAction(f"There is no other player {value!r} in this game.")

    def place(self, n: int) -> str:
        return self.view.names.get(n) or f"province {n}"


def others(view) -> list[int]:
    """The other players. Everyone can look up who they are."""
    return sorted(n for n in view.gods if n != view.orders.nation)


def nation_name(n: int | None) -> str | None:
    if n is None:
        return None
    try:
        return "independent" if n == 0 else gamedata.nation(n).name
    except DataError:
        return f"nation {n}"


def kind_name(number: int) -> str:
    """A unit type in words. A few entries have the number 0, and we do not know why."""
    try:
        return gamedata.kind(number).name
    except DataError:
        return "unknown"


def _units(words: dict, what: str) -> list[int]:
    out = []
    for kind, count in (words or {}).items():
        try:
            out += [int(kind)] * int(count)
            gamedata.kind(int(kind))
        except (ValueError, DataError):
            raise BadAction(f"{kind!r} is not the id of a unit type for {what}.") from None
        if int(count) < 1 or len(out) > 500:
            raise BadAction(f"{count} is not a sensible number of {what}.")
    return out


# orders for one commander

def reach(view, who: o.Commander) -> list[int]:
    return view.near(who.unit.province)


@_action("move", "Go to a neighbouring province with their army. If it is not yours, they attack it.", "who to", code=codes.MOVE)
def _move(d, who, to):
    c, n = d.who(who), d.land(to)
    if n not in reach(d.view, c):
        way = "the border is closed this month" if n in d.view.links.get(c.unit.province, []) else "it is not next door"
        raise BadAction(f"{c.name} cannot go from {d.place(c.unit.province)} to {d.place(n)}: {way}.")
    d.f.order(c, codes.MOVE, n)
    holder = d.view.holders.get(n)
    if n in d.view.mine:
        return f"{c.name} moves to {d.place(n)}."
    pact = " You have a treaty with them." if d.view.treaties.get(holder or 0, 0) < 0 else ""
    return f"{c.name} attacks {d.place(n)} with {len(d.f.army(c))} troops.{pact}"


@_action("sneak", "Slip unseen into a neighbouring province and hide there. Not an attack.", "who to", code=codes.HIDE)
def _sneak(d, who, to):
    c, n = d.who(who), d.land(to)
    if n not in reach(d.view, c):
        raise BadAction(f"{d.place(n)} cannot be reached from {d.place(c.unit.province)} this month.")
    if loud := next((u for u in d.f.army(c) if not gamedata.kind(u.kind).stealthy), None):
        raise BadAction(f"{c.name} leads troops who cannot hide, such as {gamedata.kind(loud.kind).name}.")
    d.f.do(c, codes.HIDE, n)
    return f"{c.name} sneaks into {d.place(n)}."


def _plain(name: str, code: int, help: str) -> None:
    @_action(name, help, "who", code=code)
    def run(d, who):
        c = d.who(who)
        d.f.do(c, code)
        return f"{c.name}: {name}."


for _row in (
    ("defend", codes.DEFEND, "Stay and guard the province. What everyone does without other orders."),
    ("hide", codes.HIDE, "Stay hidden where they are."),
    ("patrol", codes.PATROL, "Look for hidden enemies and lower unrest."),
    ("research", codes.RESEARCH, "Study magic in a laboratory."),
    ("search", codes.SEARCH, "Look for magic sites, which give gems."),
    ("search every month", codes.SEARCH_ON, "Keep looking for magic sites."),
    ("preach", codes.PREACH, "Strengthen your faith in the province."),
    ("become prophet", codes.PROPHET, "Become your one prophet, with holy magic 3."),
    ("claim throne", codes.CLAIM_THRONE, "Claim the throne in this province. Takes holy magic 3."),
    ("blood hunt", codes.BLOOD_HUNT, "Hunt for blood slaves. Raises unrest."),
    ("sacrifice", codes.SACRIFICE, "Sacrifice carried blood slaves in a temple to spread your faith."),
    ("pillage", codes.PILLAGE, "Rob the people for gold."),
    ("raid", codes.RAID, "Raid the province."),
    ("storm", codes.STORM, "Storm the enemy fort here."),
    ("break siege", codes.BREAK_SIEGE, "March out against the besiegers."),
    ("attack here", codes.ATTACK_HERE, "Come out of hiding and attack the province."),
    ("assassinate", codes.ASSASSINATE, "While hidden abroad: attack one enemy commander alone."),
    ("seduce", codes.SEDUCE, "While hidden abroad: win over an enemy commander."),
    ("lure", codes.LURE, "While hidden abroad: lure an enemy commander into a trap."),
    ("corrupt", codes.CORRUPT, "While hidden abroad: corrupt an enemy commander."),
    ("infiltrate", codes.INFILTRATE, "While hidden abroad: spy on the enemy from inside."),
    ("stir unrest", codes.UPRISING, "While hidden abroad: stir up the people."),
    ("preach in hiding", codes.HIDE_AND_PREACH, "While hidden abroad: preach your faith."),
    ("preach heresy", codes.PREACH_HERESY, "Preach against the faith here."),
    ("heal", codes.HEAL, "Heal the wounds of others."),
    ("summon allies", codes.SUMMON_ALLIES, "Call the creatures that follow this kind of commander."),
    ("take slaves", codes.TAKE_SLAVES, "Take slaves from the people here."),
    ("raise ghouls", codes.RAISE_GHOULS, "Raise the dead as ghouls."),
    ("raise soulless", codes.RAISE_SOULLESS, "Raise the dead as soulless."),
    ("raise warriors", codes.RAISE_WARRIORS, "Raise longdead warriors."),
    ("raise horsemen", codes.RAISE_HORSEMEN, "Raise longdead horsemen."),
    ("train monsters", codes.TRAIN_MONSTER, "Raise the beasts this kind of commander keeps, in a temple."),
    ("spread plague", codes.SPREAD_PLAGUE, "Spread disease in the province."),
    ("cultivate pearls", codes.CULTIVATE_PEARLS, "Make astral pearls."),
    ("collect carcasses", codes.COLLECT_CARCASSES, "Collect the dead."),
    ("commune", codes.COMMUNION, "Take part in a communion."),
    ("unite", codes.UNIFY, "Join with others of their kind."),
    ("fetch mount", codes.FETCH_MOUNT, "Get a new mount."),
    ("demolish lab", codes.DEMOLISH_LAB, "Tear down your laboratory here."),
    ("demolish temple", codes.DEMOLISH_TEMPLE, "Tear down your temple here."),
    ("demolish fort", codes.DEMOLISH, "Tear down your fort here."),
):
    _plain(*_row)
# never offered in passing: they undo what the player has
COSTLY = {"demolish lab", "demolish temple", "demolish fort"}
RAISING = {codes.RAISE_GHOULS, codes.RAISE_SOULLESS, codes.RAISE_WARRIORS, codes.RAISE_HORSEMEN}


def _building(name: str, code: int, help: str) -> None:
    @_action(name, help, "who", code=code)
    def run(d, who):
        c = d.who(who)
        paid = d.f.build(c, code)
        return f"{c.name}: {name}, {paid} gold paid."


_building("build lab", codes.LAB, "Build a laboratory where they stand. Takes a mage.")
_building("build temple", codes.TEMPLE, "Build a temple where they stand. Takes a priest.")
_building("build fort", codes.FORT, "Build a fort where they stand, or enlarge the one there. Takes months.")


@_action("cast", "Cast a ritual in a laboratory. Extra gems strengthen some rituals.", "who spell", "to gems monthly", codes.CAST)
def _cast(d, who, spell, to=0, gems=0, monthly=False):
    c = d.who(who)
    paid = d.f.cast(c, spell, d.land(to) if to else 0, gems, monthly)
    return f"{c.name} casts {gamedata.spell(spell).name} for {paid} gems."


@_action("forge", "Make a magic item in a laboratory. It is in the treasury next month.", "who item", "monthly", codes.FORGE)
def _forge(d, who, item, monthly=False):
    c = d.who(who)
    bill = d.f.forge(c, item, monthly)
    return f"{c.name} forges {gamedata.item(item).name} for {_bill(bill)}."


@_action("empower", "Teach a mage one more level of a path, for many gems.", "who path", code=codes.EMPOWER)
def _empower(d, who, path):
    c = d.who(who)
    return f"{c.name} is empowered in {path} for {d.f.empower(c, path)} gems."


# armies and what commanders carry

@_action("gather", "Put idle troops in the province under a commander: all that they can lead, or the numbers named.",
         "who", "troops squad")
def _gather(d, who, troops=None, squad=0):
    c = d.who(who)
    idle = idle_troops(d.view, c.unit.province)
    room = leads(d.view, c) - len(d.f.army(c))
    if troops:
        chosen = []
        for kind, count in Counter(_units(troops, "troops")).items():
            some = [u for u in idle + idle_troops(d.view, c.unit.province, True) if u.kind == kind][:count]
            if len(some) < count:
                raise BadAction(f"Only {len(some)} {gamedata.kind(kind).name} stand idle in {d.place(c.unit.province)}.")
            chosen += some
        if len(chosen) > room and not any(gamedata.kind(u.kind).undead or gamedata.kind(u.kind).magical for u in chosen):
            raise BadAction(f"{c.name} can lead {max(room, 0)} more.")
    else:
        chosen = idle[:max(room, 0)]
    if not chosen:
        raise BadAction(f"{c.name} can lead no more troops." if idle else f"No idle troops stand in {d.place(c.unit.province)}.")
    d.f.join(c, chosen, squad)
    return f"{len(chosen)} troops join {c.name}, who now leads {len(d.f.army(c))}."


@_action("dismiss", "Send all of a commander's troops to the garrison where they stand.", "who")
def _dismiss(d, who):
    c = d.who(who)
    army = d.f.army(c)
    d.f.release(army)
    return f"{len(army)} troops leave {c.name}."


@_action("arrange", "Sort a commander's troops into squads by type. Types not named stay where they are.", "who groups")
def _arrange(d, who, groups):
    c, by = d.who(who), {}
    for kind, squad in groups.items():
        if not str(kind).isdigit() or type(squad) is not int or not 0 <= squad < 5:
            raise BadAction("Groups are unit type ids with a squad from 0 to 4.")
        by.setdefault(squad, []).extend(u for u in d.f.army(c) if u.kind == int(kind))
    for squad, units in by.items():
        if units:
            d.f.join(c, units, squad)
    return f"{c.name}'s troops stand in {sum(map(bool, d.f.squads(c)))} squads."


@_action("battle plan", "How one squad fights.", "who", "squad order target formation x y")
def _plan(d, who, squad=0, order="attack", target="closest", formation="box", x=0, y=0):
    c = d.who(who)
    d.f.deploy(c, squad, order, target, formation, x, y)
    return f"{c.name}'s squad {squad}: {order}, {target}, {formation}."


@_action("battle place", "Where the commander stands in battle and what they do there.", "who", "order target x y")
def _stand(d, who, order="stay behind troops", target="none", x=0, y=0):
    c = d.who(who)
    d.f.stand(c, order, target, x, y)
    return f"{c.name} in battle: {order}."


@_action("battle script", "What the commander does in the first five rounds.", "who steps")
def _script(d, who, steps):
    c = d.who(who)
    d.f.script(c, steps)
    return f"{c.name} has a script of {len(steps)} rounds."


@_action("give gems", "Hand gems to a commander in a laboratory. Below zero takes them back.", "who path gems")
def _give(d, who, path, gems):
    c = d.who(who)
    d.f.give_gems(c, path, gems)
    return f"{c.name} carries {d.f.carried(c).get(path, 0)} {path}."


@_action("equip", "Give an item from the treasury to a commander in a laboratory.", "who item")
def _equip(d, who, item):
    c = d.who(who)
    d.f.equip(c, item)
    return f"{c.name} takes {gamedata.item(item).name}."


@_action("unequip", "Put an item a commander carries back into the treasury.", "who item")
def _unequip(d, who, item):
    c = d.who(who)
    d.f.unequip(c, item)
    return f"{c.name} hands back {gamedata.item(item).name}."


# provinces

@_action("hire", "Recruit in one of your provinces. Paid at once.", "at", "commanders troops")
def _hire(d, at, commanders=None, troops=None):
    n = d.land(at)
    heads, bodies = _units(commanders, "commanders"), _units(troops, "troops")
    if not heads and not bodies:
        raise BadAction("Say whom to hire, in commanders or troops.")
    if n not in d.view.mine:
        raise BadAction(f"{d.place(n)} is not yours.")
    can = hiring(d.view, n)
    for kinds, known in ((heads, can["commanders"]), (bodies, can["troops"])):
        for k in dict.fromkeys(kinds):
            if k not in known:
                raise BadAction(f"{gamedata.kind(k).name} cannot be hired in {d.place(n)}.")
    before = d.f.gold
    d.f.hire(n, heads, bodies)
    return f"Hired in {d.place(n)}: {_count(heads + bodies)}, for {before - d.f.gold} gold."


@_action("unhire", "Take units out of a province's queue again and get the gold back.", "at", "commanders troops")
def _unhire(d, at, commanders=None, troops=None):
    n = d.land(at)
    if n not in d.view.mine:
        raise BadAction(f"{d.place(n)} is not yours.")
    return f"{d.f.unhire(n, _units(commanders, 'commanders'), _units(troops, 'troops'))} gold returned."


@_action("raise defence", "Raise the province defence. Each level costs its own number in gold.", "at level")
def _defence(d, at, level):
    n = d.land(at)
    return f"Defence of {d.place(n)} is now {level}, for {d.f.defend(n, level)} gold."


# the nation

@_action("study", "Choose what your mages research.", "schools")
def _study(d, schools):
    d.f.study(*schools)
    return f"Research goes to {', then '.join(schools)}."


@_action("alchemy", "Two gems make one astral pearl; two pearls make one gem of a path.", "path gems", "to_path")
def _alchemy(d, path, gems, to_path="astral"):
    if path == "astral":
        return f"Made {d.f.make_gems(to_path, gems)} {to_path} gems."
    return f"Made {d.f.transmute(path, gems)} astral pearls."


FIELDS["to_path"] = {"enum": list(PATHS[:8]), "description": "what the pearls become, when path is astral"}


@_action("bid", "Offer gold for a mercenary company, to arrive in one of your provinces. 0 withdraws the bid.", "company gold", "at")
def _bid(d, company, gold, at=None):
    n = d.land(at) if at else min(d.view.mine)
    free = {c.number: c for c in d.view.companies if c.employer < 0}
    if company not in free:
        raise BadAction(f"Company {company} is not for hire.")
    d.f.bid(company, gold, n)
    return f"Bid {gold} gold for {free[company].name}, to arrive in {d.place(n)}." if gold else "Bid withdrawn."


@_action("letter", "Write to another player, with at most one present: gold, gems with a path, or an item.", "nation words",
         "gold gems path item")
def _letter(d, nation, words, gold=0, gems=0, path="", item=0):
    n = d.nation(nation)
    if bool(gems) != bool(path):
        raise BadAction("A present of gems needs both gems and path.")
    if gold or gems or item:            # the words that go with a present never arrive, so they get a message of their own
        d.f.message(n, "", gold, item, (path, gems) if gems else None)
    d.f.message(n, words)
    return f"Letter to {nation_name(n)}."


@_action("offer peace", "Propose a treaty.", "nation")
def _peace(d, nation):
    n = d.nation(nation)
    d.f.offer_peace(n)
    return f"Peace offered to {nation_name(n)}."


@_action("answer peace", "Accept or decline an offer you received.", "nation yes")
def _answer(d, nation, yes):
    n = d.nation(nation)
    if n not in offers(d.view):
        raise BadAction(f"{nation_name(n)} has not offered peace.")
    d.f.answer_peace(n, yes)
    return f"Peace with {nation_name(n)} {'accepted' if yes else 'declined'}."


@_action("declare war", "End a treaty, or say what you mean to do.", "nation")
def _war(d, nation):
    n = d.nation(nation)
    d.f.declare_war(n)
    return f"War declared on {nation_name(n)}."


# carrying out

def apply(view, actions: list[dict]) -> list[dict]:
    """Carry out actions in order. One that fails changes nothing and does not stop the rest."""
    if isinstance(actions, dict):
        actions = actions.get("actions", [actions])
    if not isinstance(actions, list):
        raise BadAction("Actions come as a list of objects.")
    return [_one(view, a) for a in actions]


def _one(view, a) -> dict:
    kept = bytes(view.orders.body), view.orders._sent
    try:
        if not isinstance(a, dict) or a.get("do") not in ACTIONS:
            name = a.get("do") if isinstance(a, dict) else a
            raise BadAction(f"There is no action {name!r}. They are: {', '.join(ACTIONS)}.")
        action = ACTIONS[a["do"]]
        given = {k: v for k, v in a.items() if k != "do" and v is not None}
        if missing := [k for k in action.needs if k not in given]:
            raise BadAction(f"{action.name!r} also needs {' and '.join(missing)}.")
        if extra := [k for k in given if k not in action.needs + action.may]:
            raise BadAction(f"{action.name!r} takes no {' or '.join(extra)}.")
        for k, v in given.items():
            if reason := _wrong(FIELDS[k], v):
                raise BadAction(f"{k} {reason}.")
        return {"ok": True, "do": a, "said": action.run(Desk(view), **given)}
    except (BadAction, o.OrderError, DataError, KeyError, ValueError) as exc:
        view.orders.body[:], view.orders._sent = kept
        view.orders._read()
        return {"ok": False, "do": a, "said": str(exc) if not isinstance(exc, KeyError) else f"There is no {exc}."}


TYPES = {"integer": int, "string": str, "boolean": bool, "array": list, "object": dict}


def _wrong(rule: dict, value) -> str:
    """What is wrong with a value, by the small part of JSON Schema used in FIELDS."""
    kinds = rule.get("type", [])
    kinds = [kinds] if isinstance(kinds, str) else kinds
    fits = [k for k in kinds if isinstance(value, TYPES[k]) and not (k == "integer" and isinstance(value, bool))]
    if kinds and not fits:
        return f"has to be {' or '.join(kinds)}, not {value!r}"
    if "enum" in rule and value not in rule["enum"]:
        return f"cannot be {value!r}, only one of {', '.join(map(str, rule['enum']))}"
    if isinstance(value, int) and not rule.get("minimum", value) <= value <= rule.get("maximum", value):
        return f"is out of range: {value}"
    if isinstance(value, list) and not rule.get("minItems", 0) <= len(value) <= rule.get("maxItems", 99):
        return f"has {len(value)} entries, which is not allowed"
    if isinstance(value, list) and "enum" in rule.get("items", {}):
        return next((r for v in value if (r := _wrong(rule["items"], v))), "")
    return ""


def schema() -> dict:
    """JSON Schema of a list of actions."""
    each = [{"type": "object", "title": a.name, "description": a.help,
             "properties": {"do": {"const": a.name}} | {k: FIELDS[k] for k in a.needs + a.may},
             "required": ["do", *a.needs], "additionalProperties": False} for a in ACTIONS.values()]
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Dominions 6 orders",
            "type": "array", "items": {"anyOf": each}}


def tool(name: str = "give_orders") -> dict:
    """The same as a tool for a language model: name, description, input_schema."""
    actions = {k: v for k, v in schema().items() if not k.startswith("$")}
    return {"name": name, "description": "Give orders for this month in Dominions 6. They are tried one after the other and "
            "the answer says how each went. Nothing is final until the month is ended.",
            "input_schema": {"type": "object", "properties": {"actions": actions}, "required": ["actions"]}}


# what there is to do

def leads(view, c: o.Commander) -> int:
    return gamedata.kind(c.unit.kind).leads


def idle_troops(view, province: int, special: bool = False) -> list[o.Unit]:
    """Ordinary troops in no army, fastest first. Or, with *special*, the undead and magical ones, who need leaders
    with a gift for them: necromancers and priests, or mages."""
    f = view.orders
    heads = {c.unit.number for c in f.commanders}
    out = [u for u in f.units.values() if u.province == province and u.squad == -1 and u.number not in heads
           and u.owner == f.nation and gamedata.kind(u.kind).map_move
           and special == (gamedata.kind(u.kind).undead or gamedata.kind(u.kind).magical)]
    return sorted(out, key=lambda u: (-gamedata.kind(u.kind).map_move, u.kind))


def capital(view) -> int:
    """The home province, or 0 once it is lost."""
    if view.home:
        return view.home if view.home in view.mine else 0
    ours = set(gamedata.nation(view.orders.nation).sites)
    return next((n for n in sorted(view.mine) if ours & set(view.reports[n].sites)), 0)


def hiring(view, province: int) -> dict[str, dict[int, int]]:
    """Whom one of your provinces can recruit: {"commanders": {type: gold}, "troops": {type: gold}}.

    The nation's own lists, those of known magic sites, and what the local people offer. The game has the last word when it hosts.
    """
    now, own = view.reports[province], gamedata.nation(view.orders.nation)
    heads, bodies = list(own.open_commanders), list(own.open_troops)
    if now.fort and now.fort_holder == view.orders.nation:
        heads += own.commanders
        bodies += own.troops
        if province == capital(view):
            heads += own.home_commanders
            bodies += own.home_troops
    for number in now.sites:
        here = _site(number)
        if here:
            heads += here.commanders
            bodies += here.troops
    if province not in (capital(view), view.home):              # the game refuses them there
        troops, leaders = gamedata.locals_of(now.people or 0)
        heads += leaders
        bodies += troops
    if now.fort_holder not in (None, view.orders.nation):
        heads, bodies = [], []
    out: dict[str, dict[int, int]] = {"commanders": {}, "troops": {}}
    for part, kinds in (("commanders", heads), ("troops", bodies)):
        for k in dict.fromkeys(kinds):
            kind = gamedata.kind(k)
            if (cold := kind.value(gamedata.COLD_ONLY)) and (now.scales or {}).get("cold", 0) < cold - 10:
                continue        # frost giants and the like. Everybody else is hired in any climate
            if part == "commanders" and kind.mage and not now.lab or kind.sacred and not now.temple:
                continue
            out[part][k] = gamedata.gold(k, part == "commanders")
    return out


def silent_forts(view) -> list[int]:
    """Our forts where `hiring` finds no soldiers or no commanders at all. Hardly any nation is like that, so it is
    most likely our own mistake, and nothing else would tell: the bot just saves its gold."""
    ours = [n for n in sorted(view.mine) if view.reports[n].fort and view.reports[n].fort_holder == view.orders.nation]
    return [n for n in ours if not all(hiring(view, n).values())]


@lru_cache(None)
def _site(number: int):
    try:
        return gamedata.site(number)
    except DataError:
        return None


def offers(view) -> list[int]:
    from .news import PEACE_OFFER

    return [n.sender for n in view.news if n.sort == PEACE_OFFER and n.sender > 4]


def commander_options(view, c: o.Commander) -> dict:
    """What one commander can be told this month, and why not for what they cannot."""
    f, can, cannot = view.orders, [], {}
    here = c.unit.province
    busy = c.order in (codes.CAST, codes.CAST_MONTHLY, codes.FORGE, codes.FORGE_MONTHLY, codes.EMPOWER)
    for a in ACTIONS.values():
        if a.code is None or a.name in COSTLY:
            continue
        if reason := f.why_not(c, a.code):
            cannot[a.name] = reason
            continue
        row: dict = {"do": a.name}
        if a.name in ("move", "sneak"):
            row["to"] = reach(view, c)
            if not row["to"]:
                cannot[a.name] = "has no way out this month"
                continue
        elif a.name in ("storm", "break siege", "attack here", "raid", "pillage", "claim throne", "blood hunt", "become prophet",
                        "build lab", "build temple", "build fort", "sacrifice"):
            if reason := _here(view, c, a.name):
                cannot[a.name] = reason
                continue
            if a.name.startswith("build"):
                row["gold"] = 0 if view.reports[here].building else forts.price(f.nation) if a.name == "build fort" and not view.reports[here].fort \
                    else o.BUILDING_GOLD
        elif a.code in RAISING and f.levels(c).get("holy", 0) and not _raises(view):
            cannot[a.name] = "belongs to a nation that does not raise the dead"
            continue
        elif a.name == "cast":
            row["spells"] = [] if busy else [
                {"id": s.number, "name": s.name, "gems": {next(iter(s.needs), "astral"): s.gems}, "reach": s.reach}
                for s in f.rituals if _strong(f, c, s.needs) and s.gems <= f.gems.get(next(iter(s.needs), "astral"), 0)]
            if not row["spells"]:
                cannot[a.name] = "is busy with paid magic already" if busy else "knows no ritual you can pay for"
                continue
        elif a.name == "forge":
            row["items"] = [] if busy else [{"id": i.number, "name": i.name, "gems": i.price(f.nation), "slot": i.slot}
                                            for i in _forgeable(f.nation, f.research["Construction"])
                                            if _strong(f, c, i.needs) and all(f.gems[p] >= n for p, n in i.price(f.nation).items())]
            if not row["items"]:
                cannot[a.name] = "is busy with paid magic already" if busy else "can make nothing you can pay for"
                continue
        elif a.name == "empower":
            levels = f.levels(c)
            row["paths"] = {p: price for p in PATHS[:9]
                            if (price := 15 * (levels[p] + 1) if levels.get(p) else 50) <= f.gems[p]}
            if not row["paths"]:
                cannot[a.name] = "would need more gems than you have"
                continue
        can.append(row)
    if idle := idle_troops(view, here):
        room = leads(view, c) - len(f.army(c))
        if room > 0:
            can.append({"do": "gather", "idle": _kinds(idle), "room": room})
    return {"who": c.number, "name": c.name, "at": here, "can": can, "cannot": cannot}


def _here(view, c, name: str) -> str:
    """Why an order does not fit the place, where `why_not` does not look."""
    f, here = view.orders, c.unit.province
    now, ours = view.reports.get(here), here in view.mine
    if name == "claim throne" and not (now and now.throne):
        return "is not at a throne"
    if name == "break siege" and not (now and ours is False and now.fort_holder == f.nation):
        return "is not besieged"
    if name in ("attack here", "raid") and ours:
        return "is on your own land"
    if name in ("pillage", "blood hunt") and not ours or name.startswith("build") and not ours:
        return "is not on your own land"
    if name == "become prophet" and c.name == view.gods.get(f.nation):
        return "is your god"
    if name == "become prophet" and any(f.levels(x).get("holy", 0) >= 3 and not gamedata.kind(x.unit.kind).priest for x in f.commanders):
        return "cannot, you have a prophet"
    if name == "sacrifice" and not f.carried(c).get("blood"):
        return "carries no blood slaves"
    if name.startswith("build"):
        if now.fort_holder != f.nation:
            return "cannot build while someone else holds the fort"
        if name == "build lab" and now.lab or name == "build temple" and now.temple:
            return "stands where there is one already"
        if name == "build fort" and (now.fort or 0) >= o.CASTLE:
            return "stands in a fort that cannot grow"
        price = forts.price(f.nation) if name == "build fort" and not now.fort else o.BUILDING_GOLD
        if f.gold < price and not (name == "build fort" and now.building):
            return f"would need {price} gold"
    return ""


def _raises(view) -> bool:
    """Whether the nation's priests can raise the dead: Ermor, Sceleria, C'tis and a few others share this value."""
    return any(k == UNDEAD_PRIESTS for k, _ in gamedata.nation(view.orders.nation).values)


def _strong(f, c, needs: dict[str, int]) -> bool:
    have = f.levels(c)
    return all(have.get(p, 0) >= n for p, n in needs.items())


@lru_cache(None)
def _forgeable(nation: int, construction: int) -> tuple:
    return tuple(i for i in gamedata.items() if 0 <= i.level <= construction and (not i.nations or nation in i.nations))


def _recruit(k: int, price: int) -> dict:
    kind = gamedata.kind(k)
    row = {"id": k, "name": kind.name, "gold": price, "most a month": max(0, kind.value(gamedata.LIMIT)) or None,
           "resources": kind.arms, "recruitment points": kind.points, "gear": kind.gear, "health": kind.health, "attack": kind.attack,
           "defence": kind.defence, "protection": kind.protection, "morale": kind.morale, "moves": kind.map_move, "magic": kind.levels}
    return {key: v for key, v in row.items() if v not in ({}, [], None)}


def options(view) -> dict:
    """Everything that can be done right now. Orders already given are taken into account."""
    from .brain import buying                                               # it uses this module too
    f = view.orders
    lands = []
    for n in sorted(view.mine):
        now, row = view.reports[n], {"at": n, "name": view.names.get(n, "")}
        hire = hiring(view, n)
        row["hire"] = {part: [_recruit(k, price) for k, price in kinds.items()]
                       for part, kinds in hire.items() if kinds}
        if hire["troops"]:
            month = buying.left(view, n, buying.means(view, n))         # what soldiers can still use: gold is only one of three limits
            row["left this month"] = {"resources": max(0, round(month.arms)), "recruitment points": max(0, round(month.points)),
                                      "sacred": max(0, month.holy)}
        level, most = f.facts(n)["defence"], min(100, (now.population or 0) // 10)
        if level < most and now.fort_holder == f.nation:
            row["raise defence"] = {"now": level, "next costs": max(1, level + 1) if level else 0, "most": most}
        lands.append(row)
    free = [c for c in view.companies if c.employer < 0]
    return {
        "commanders": [commander_options(view, c) for c in f.commanders],
        "provinces": lands,
        "nation": {
            "study": [s for s in o.SCHOOLS if f.research[s] < 9],
            "bid": [{"company": c.number, "name": c.name, "troops": c.troops, "type": kind_name(c.troop)} for c in free],
            "offer peace": [n for n in others(view) if view.treaties.get(n, 0) >= 0],
            "answer peace": offers(view),
            "declare war": others(view),
            "letter": others(view),
        },
    }


# what is known

def _count(kinds: list[int]) -> str:
    return ", ".join(f"{n} {gamedata.kind(k).name}" for k, n in Counter(kinds).items())


def _kinds(units) -> list[dict]:
    return [{"id": k, "name": gamedata.kind(k).name, "count": n} for k, n in Counter(u.kind for u in units).most_common()]


def _bill(gems: dict[str, int]) -> str:
    return " and ".join(f"{n} {p}" for p, n in gems.items()) or "nothing"


ORDER_WORDS = {a.code: a.name for a in ACTIONS.values() if a.code is not None and a.name != "sneak"}


def order_words(c: o.Commander) -> str:
    return ORDER_WORDS.get(c.order) or next(
        (k.lower().replace("_", " ") for k, v in vars(o).items() if k.isupper() and v == c.order and k in vars(codes)), str(c.order))


def commander_state(view, c: o.Commander) -> dict:
    f, kind = view.orders, gamedata.kind(c.unit.kind)
    row = {"id": c.number, "name": c.name, "type": kind.name, "type id": kind.number, "at": c.unit.province,
           "order": order_words(c), "to": c.target if c.order in (codes.MOVE, codes.HIDE) else 0,
           "health": c.unit.health, "full health": kind.health, "leads up to": leads(view, c),
           "army": _kinds(f.army(c)), "magic": f.levels(c), "gems carried": f.carried(c),
           "items": [{"id": i, "name": gamedata.item(i).name} for i in f.worn(c).values()],
           "wounds": f.afflictions(c.unit), "experience": f.experience(c.unit),
           "traits": [w for w, yes in (("stealthy", kind.stealthy), ("flies", kind.flies), ("spy", kind.spy),
                                       ("assassin", kind.assassin), ("sacred", kind.sacred)) if yes]}
    return {k: v for k, v in row.items() if v not in ([], {}, 0, "") or k in ("health",)}


def province_state(view, n: int) -> dict:
    now = view.reports.get(n)
    row = {"id": n, "name": view.names.get(n, ""), "next to": sorted(view.links.get(n, [])),
           "open to": view.near(n)}
    if n in view.blocked:
        row["impassable"] = True
    if now is None or not now.seen and not now.scouted:
        return row
    row["holder"] = nation_name(now.holder)
    if now.fort_holder is not None and now.fort_holder != now.holder:
        row["fort held by"] = nation_name(now.fort_holder)
    row["seen by"] = list(now.seen)
    if now.fort is not None:
        row["fort"] = FORTS[now.fort] if now.fort < len(FORTS) else "fort of a kind we have no name for"
    if now.building:
        row["building"] = {"fort": FORTS[now.building] if now.building < len(FORTS) else "fort", "months so far": now.months}
    for key in ("lab", "temple", "defence", "unrest", "population", "resources"):
        if getattr(now, key) is not None:
            row[key] = getattr(now, key)
    if n in view.mine:
        row["defence"] = view.orders.facts(n)["defence"]        # with what was raised this month
    if now.faith is not None:
        row["faith"] = {"of": nation_name(now.faith) if now.strength else None, "strength": now.strength}
    if now.scales:
        row["scales"] = now.scales
    if now.sites:
        row["sites"] = [{"id": s, "name": _site(s).name if _site(s) else str(s)} for s in now.sites]
    if now.throne:
        row["throne points"] = now.throne
    if now.scouted:
        row["scouted"] = {"units": now.scouted.units, "accuracy percent": now.scouted.accuracy, "report": now.scouted.text}
    if n in view.mine:
        queue = view.orders.provinces[n]
        if queue.commanders or queue.troops:
            row["recruiting"] = _count([k for k, _ in queue.commanders + queue.troops])
        if idle := idle_troops(view, n):
            row["idle troops"] = _kinds(idle)
        if idle := idle_troops(view, n, True):
            row["idle undead or magical troops"] = _kinds(idle)
    return row


def state(view) -> dict:
    """Everything the player knows this month. A missing key means it is not known, or there is none."""
    f = view.orders
    mine = view.scores.get(f.nation, [])
    known = [n for n in sorted(set(view.reports) | set(view.links)) if n > 0]
    out = {
        "format": VERSION, "turn": f.turn,
        "you": {"nation": f.nation, "name": nation_name(f.nation), "god": view.gods.get(f.nation), "capital": capital(view)},
        "gold": f.gold, "gems": {p: n for p, n in f.gems.items() if n},
        "treasury": [{"id": i, "name": gamedata.item(i).name, "slot": gamedata.item(i).slot} for i in f.treasury],
        "research": {"levels": f.research, "queue": f.study_plan},
        "income": vars(mine[-1]) if mine else None,
        "scores": {nation_name(n): vars(rows[-1]) for n, rows in view.scores.items() if n != f.nation and any(vars(rows[-1]).values())},
        "commanders": [commander_state(view, c) for c in f.commanders],
        "provinces": [province_state(view, n) for n in known],
        "news": [{"sort": SORTS.get(n.sort, str(n.sort)), "text": n.text} | ({"from": nation_name(n.sender)} if n.sender > 0 else {})
                 for n in view.news if n.sort != 5],
        "players": [{"nation": n, "name": nation_name(n), "god": view.gods[n],
                     "treaty": "peace" if view.treaties.get(n, 0) < 0 else "war" if view.treaties.get(n, 0) > 0 else "none"}
                    for n in others(view)],
        "mercenaries": [{"id": c.number, "name": c.name, "type": kind_name(c.troop), "troops": c.troops,
                         "works for": nation_name(c.employer) if c.employer >= 0 else None, "months left": c.months}
                        for c in view.companies],
        "enchantments": [{"spell": gamedata.spell(e.spell).name if e.spell else "an event", "by": nation_name(e.owner), "months": e.months,
                          "at": e.province} for e in view.enchantments],
        "hall of fame": [{"name": h.name, "type": kind_name(h.kind), "nation": nation_name(h.nation)} for h in view.fame],
    }
    return out


# the same for reading

def _short(rows: list[dict]) -> str:
    return ", ".join(f"{r['count']} {r['name']}" for r in rows)


def _offer(r: dict, part: str) -> str:
    words = f"{r['name']} [{r['id']}] {r['gold']} gold"
    if part == "commanders":
        return words + (f" ({', '.join(f'{p} {n}' for p, n in r['magic'].items())})" if r.get("magic") else "")
    return words + f", {r['resources']} resources, {r['recruitment points']} points ({', '.join(r.get('gear', ['bare hands']))})"


def text(view, most: int = 12) -> str:
    """The turn for a language model: what it knows, then what it can do. *most* limits long lists of choices."""
    s, can, f = state(view), options(view), view.orders
    place = lambda n: f"{view.names.get(n) or 'province'} ({n})"                # noqa: E731
    you = s["you"]
    out = [f"# {you['name']}, month {s['turn']}",
           f"Your god is {you['god']}. Gold {s['gold']}. Gems: {_bill(s['gems'])}. "
           f"You hold {len(view.mine)} provinces" + (f", the capital is {place(you['capital'])}." if you["capital"] else " and have lost your capital."),
           "Research: " + ", ".join(f"{k} {v}" for k, v in s["research"]["levels"].items())
           + f". Studying {', then '.join(s['research']['queue']) or 'nothing'}."]
    if s["news"]:
        out += ["", "## News"] + [f"- {n['sort']}{' from ' + n['from'] if 'from' in n else ''}: {' '.join(n['text'].split())[:400]}"
                                  for n in s["news"]]
    out += ["", "## Your commanders", "id, name, type, place, then what they lead and can do"]
    choices = {c["who"]: c for c in can["commanders"]}
    for c in s["commanders"]:
        line = f"- {c['id']} {c['name']}, {c['type']}, at {place(c['at'])}, now: {c['order']}"
        line += f" to {place(c['to'])}" if c.get("to") else ""
        for key, label in (("magic", "magic"), ("gems carried", "carries")):
            line += f"; {label} {', '.join(f'{p} {n}' for p, n in c[key].items())}" if c.get(key) else ""
        line += f"; leads {_short(c['army'])}" if c.get("army") else f"; can lead {c.get('leads up to', 0)}"
        line += f"; items {', '.join(i['name'] for i in c['items'])}" if c.get("items") else ""
        line += f"; {', '.join(c.get('wounds', []))}" if c.get("wounds") else ""
        out.append(line)
        for row in choices[c["id"]]["can"]:
            if row["do"] == "cast":
                listed = [f"{r['name']} [{r['id']}] {_bill(r['gems'])}" for r in row["spells"]]
            elif row["do"] == "forge":
                listed = [f"{r['name']} [{r['id']}] {_bill(r['gems'])}" for r in row["items"]]
            else:
                continue
            out.append(f"  {row['do']}: {', '.join(listed[:most])}" + (f" and {len(listed) - most} more" if len(listed) > most else ""))
        plain = [r["do"] + (f" ({r['gold']} gold)" if r.get("gold") else "") for r in choices[c["id"]]["can"] if r["do"] not in ("cast", "forge")]
        out.append(f"  can: {', '.join(plain)}")
    out += ["", "## Your provinces"]
    ways = {c["at"]: c for c in can["provinces"]}
    for p in s["provinces"]:
        if p["id"] not in view.mine:
            continue
        bits = [p["fort"]] if p.get("fort", "none") != "none" else []
        bits += [w for w in ("lab", "temple") if p.get(w)]
        bits += [f"defence {p['defence']}", f"unrest {p['unrest']}", f"population {p['population']}", f"resources {p['resources']}"]
        bits += [f"sites {', '.join(x['name'] for x in p['sites'])}"] if p.get("sites") else []
        bits += [f"throne worth {p['throne points']}"] if p.get("throne points") else []
        bits += [f"idle troops: {_short(p['idle troops'])}"] if p.get("idle troops") else []
        key = "idle undead or magical troops"
        bits += [f"{key}: {_short(p[key])}"] if p.get(key) else []
        bits += [f"recruiting {p['recruiting']}"] if p.get("recruiting") else []
        out.append(f"- {place(p['id'])}: {'; '.join(bits)}. Open to {', '.join(map(place, p['open to'])) or 'nowhere'}")
        for part, rows in ways[p["id"]]["hire"].items():
            out.append(f"  hire {part}: " + ", ".join(_offer(r, part) for r in rows))
        if spare := ways[p["id"]].get("left this month"):
            out.append("  left for troops this month, about: " + ", ".join(f"{n} {what}" for what, n in spare.items()))
    out += ["", "## Other land you know about"]
    for p in s["provinces"]:
        if p["id"] in view.mine or "holder" not in p:
            continue
        seen = p.get("scouted")
        bits = [p["holder"] or "holder unknown"] + ([f"about {seen['units']} units ({seen['accuracy percent']}% sure)"] if seen else [])
        bits += [p["fort"]] if p.get("fort", "none") != "none" else []
        bits += [f"throne worth {p['throne points']}"] if p.get("throne points") else []
        out.append(f"- {place(p['id'])}: {', '.join(bits)}")
    out += ["", "## Other players"] + [f"- {p['name']} ({p['nation']}), god {p['god']}, treaty: {p['treaty']}"
                                       + (", offers you peace" if p["nation"] in can["nation"]["answer peace"] else "") for p in s["players"]]
    if hire := can["nation"]["bid"]:
        out += ["", "## Mercenaries for hire"] + [f"- [{m['company']}] {m['name']}: {m['troops'] or 'some'} {m['type']}" for m in hire]
    if s["enchantments"]:
        out += ["", "## Enchantments"] + [f"- {e['spell']} by {e['by']}, {e['months']} months" for e in s["enchantments"]]
    return "\n".join(out)


def handbook() -> str:
    """Every action with its fields, for a language model that has no tool calls."""
    out = ["# Orders", 'Answer with a JSON list, such as [{"do": "move", "who": 45, "to": 12}, {"do": "study", "schools": ["Evocation"]}].',
           "Fields in brackets can be left out.", ""]
    for a in ACTIONS.values():
        fields = [*a.needs, *(f"[{k}]" for k in a.may)]
        out.append(f"- **{a.name}** {', '.join(fields)}: {a.help}")
    out += ["", "## Fields", ""]
    used = dict.fromkeys(k for a in ACTIONS.values() for k in a.needs + a.may)
    for k in used:
        rule = FIELDS[k]
        words = rule.get("enum") or rule.get("items", {}).get("enum") or rule.get("items", {}).get("anyOf", [{}])[-1].get("enum")
        out.append(f"- **{k}**: {rule.get('description', '')}" + (f" One of: {', '.join(words)}." if words else ""))
    return "\n".join(out)
