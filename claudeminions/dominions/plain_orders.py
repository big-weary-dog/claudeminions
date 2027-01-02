"""Orders as plain objects, for language models and for scripts in any language: giving them and explaining them.

    apply(view, actions)     carry out a list like [{"do": "move", "who": 45, "to": 12}], and say how each went
    schema()                 the JSON Schema of that list; tool() wraps it as a tool a language model can call
    handbook()               the same in words

Every action is described once, in the table ACTIONS below. The schema, the help and the code that carries it out all
come from there; the orders a commander is given take their names from `commander_orders`. What can be done right now is
`questions/options.py`, how things stand `questions/situation.py`, and both as text `questions/report.py`.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Callable

from ..bot.questions import options, recruitable_units, situation
from . import game_tables, order_codes, order_file as o
from .commander_orders import BUILDING, COMMANDS, PLAIN
from .game_tables import PATHS, DataError
from .special_orders import STAY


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
    "groups": {"type": "object", "description": "unit type id -> squad, 0 to 4, or a list of squads to share them out among",
               "additionalProperties": {"anyOf": [{"type": "integer"}, {"type": "array", "items": {"type": "integer"}}]}},
    "order": {"enum": list(order_codes.BATTLE), "description": "what they do in battle"},
    "target": {"enum": list(order_codes.TARGETS), "description": "whom they go for"},
    "formation": {"enum": list(order_codes.FORMATIONS)},
    "x": INT | {"minimum": -order_codes.SQUAD_X, "maximum": order_codes.SQUAD_X, "description": "place on the field, higher is further forward"},
    "y": INT | {"minimum": -order_codes.SQUAD_Y, "maximum": order_codes.SQUAD_Y, "description": "place on the field, to the side"},
    "steps": {"type": "array", "maxItems": 5, "items": {"anyOf": [INT, {"enum": list(order_codes.SCRIPT)}]},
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
        for n in situation.others(self.view):
            if str(value).strip().lower() in (str(n), game_tables.nation(n).name.lower()):
                return n
        raise BadAction(f"There is no other player {value!r} in this game.")

    def place(self, n: int) -> str:
        return self.view.names.get(n) or f"province {n}"


def _units(words: dict, what: str) -> list[int]:
    out = []
    for kind, count in (words or {}).items():
        try:
            out += [int(kind)] * int(count)
            game_tables.kind(int(kind))
        except (ValueError, DataError):
            raise BadAction(f"{kind!r} is not the id of a unit type for {what}.") from None
        if int(count) < 1 or len(out) > 500:
            raise BadAction(f"{count} is not a sensible number of {what}.")
    return out


# orders for one commander

def _command(name: str, needs: str, may: str = ""):
    """An action that is one of the orders a commander is given."""
    code, help = COMMANDS[name]
    return _action(name, help, needs, may, code)


@_command("move", "who to")
def _move(d, who, to):
    c, n = d.who(who), d.land(to)
    if n not in options.reach(d.view, c):
        way = "the border is closed this month" if n in d.view.links.get(c.unit.province, []) else "it is not next door"
        raise BadAction(f"{c.name} cannot go from {d.place(c.unit.province)} to {d.place(n)}: {way}.")
    d.f.order(c, order_codes.MOVE, n)
    holder = d.view.holders.get(n)
    if n in d.view.mine:
        return f"{c.name} moves to {d.place(n)}."
    pact = " You have a treaty with them." if d.view.treaties.get(holder or 0, 0) < 0 else ""
    return f"{c.name} attacks {d.place(n)} with {len(situation.led(d.view, c))} troops.{pact}"


@_command("sneak", "who to")
def _sneak(d, who, to):
    c, n = d.who(who), d.land(to)
    if n not in options.reach(d.view, c):
        raise BadAction(f"{d.place(n)} cannot be reached from {d.place(c.unit.province)} this month.")
    if loud := next((u for u in d.f.army(c) if not game_tables.kind(u.kind).stealthy), None):
        raise BadAction(f"{c.name} leads troops who cannot hide, such as {game_tables.kind(loud.kind).name}.")
    d.f.do(c, order_codes.HIDE, n)
    return f"{c.name} sneaks into {d.place(n)}."


def _plain(name: str) -> None:
    code = PLAIN[name][0]

    @_command(name, "who")
    def run(d, who):
        c = d.who(who)
        d.f.do(c, code)
        return f"{c.name}: {name}."


for _name in PLAIN:
    _plain(_name)


def _building(name: str) -> None:
    code = BUILDING[name][0]

    @_command(name, "who")
    def run(d, who):
        c = d.who(who)
        paid = d.f.build(c, code)
        return f"{c.name}: {name}, {paid} gold paid."


_building("build lab")
_building("build temple")
_building("build fort")


@_command("cast", "who spell", "to gems monthly")
def _cast(d, who, spell, to=0, gems=0, monthly=False):
    c = d.who(who)
    paid = d.f.cast(c, spell, d.land(to) if to else 0, gems, monthly)
    return f"{c.name} casts {game_tables.spell(spell).name} for {paid} gems."


@_command("forge", "who item", "monthly")
def _forge(d, who, item, monthly=False):
    c = d.who(who)
    bill = d.f.forge(c, item, monthly)
    return f"{c.name} forges {game_tables.item(item).name} for {situation.bill(bill)}."


@_command("empower", "who path")
def _empower(d, who, path):
    c = d.who(who)
    return f"{c.name} is empowered in {path} for {d.f.empower(c, path)} gems."


# armies and what commanders carry

@_action("gather", "Put idle troops in the province under a commander: all that they can lead, or the numbers named.",
         "who", "troops squad")
def _gather(d, who, troops=None, squad=0):
    c = d.who(who)
    idle = situation.idle_troops(d.view, c.unit.province)
    room = situation.leads(d.view, c) - len(situation.led(d.view, c))
    if troops:
        chosen = []
        for kind, count in Counter(_units(troops, "troops")).items():
            some = [u for u in idle + situation.idle_troops(d.view, c.unit.province, True) if u.kind == kind][:count]
            if len(some) < count:
                raise BadAction(f"Only {len(some)} {game_tables.kind(kind).name} stand idle in {d.place(c.unit.province)}.")
            chosen += some
        sorts = Counter(game_tables.kind(u.kind).needs_leader_for for u in chosen)
        for sort, count in sorts.items():
            if count > (free := situation.leads_summoned(d.view, c, sort) if sort else max(room, 0)):
                raise BadAction(f"{c.name} can lead {free} more{f' for whom one needs a gift ({sort})' if sort else ''}.")
    else:
        chosen = idle[:max(room, 0)]
    if not chosen:
        raise BadAction(f"{c.name} can lead no more troops." if idle else f"No idle troops stand in {d.place(c.unit.province)}.")
    d.f.join(c, situation.saddled(chosen, [u for u in d.f.units.values() if u.squad == -1 and u.province == c.unit.province]), squad)
    return f"{len(chosen)} troops join {c.name}, who now leads {len(situation.led(d.view, c))}."


@_action("dismiss", "Send all of a commander's troops to the garrison where they stand.", "who")
def _dismiss(d, who):
    c = d.who(who)
    army = d.f.army(c)
    d.f.release(army)
    return f"{len(situation.counted(army))} troops leave {c.name}."


@_action("arrange", "Sort a commander's troops into squads by type, or share a type out among a list of squads. Types not named stay where they are.", "who groups")
def _arrange(d, who, groups):
    c, by, among = d.who(who), {}, {}
    army = d.f.army(c)
    for kind, squad in groups.items():
        several = squad if isinstance(squad, list) else [squad]
        if not str(kind).isdigit() or not several or any(type(s) is not int or not 0 <= s < 5 for s in several):
            raise BadAction("Groups are unit type ids with a squad from 0 to 4, or a list of such squads.")
        units = situation.counted(u for u in army if u.kind == int(kind))       # horses and crews go with their riders
        if len(several) > 1:
            among.setdefault(tuple(several), []).extend(units)
        else:
            by.setdefault(several[0], []).extend(situation.saddled(units, army))
    for several, men in among.items():                                      # dealt out one by one
        for i, squad in enumerate(several):
            by.setdefault(squad, []).extend(situation.saddled(men[i::len(several)], army))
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
    return f"{c.name} takes {game_tables.item(item).name}."


@_action("unequip", "Put an item a commander carries back into the treasury.", "who item")
def _unequip(d, who, item):
    c = d.who(who)
    d.f.unequip(c, item)
    return f"{c.name} hands back {game_tables.item(item).name}."


# provinces

@_action("hire", "Recruit in one of your provinces. Paid at once.", "at", "commanders troops")
def _hire(d, at, commanders=None, troops=None):
    n = d.land(at)
    heads, bodies = _units(commanders, "commanders"), _units(troops, "troops")
    if not heads and not bodies:
        raise BadAction("Say whom to hire, in commanders or troops.")
    if n not in d.view.mine:
        raise BadAction(f"{d.place(n)} is not yours.")
    can = recruitable_units.hiring(d.view, n)
    for kinds, known in ((heads, can["commanders"]), (bodies, can["troops"])):
        for k in dict.fromkeys(kinds):
            if k not in known:
                raise BadAction(f"{game_tables.kind(k).name} cannot be hired in {d.place(n)}.")
    before = d.f.gold
    d.f.hire(n, heads, bodies)
    return f"Hired in {d.place(n)}: {situation.count_words(heads + bodies)}, for {before - d.f.gold} gold."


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


@_action("bid", "Offer gold for a mercenary company, to arrive in one of your provinces, or to keep your own when its contract ends. 0 withdraws the bid.",
         "company gold", "at")
def _bid(d, company, gold, at=None):
    n = d.land(at) if at else min(d.view.mine)
    free = {c.number: c for c in d.view.companies if c.employer < 0 or c.months <= 1}
    if company not in free:
        raise BadAction(f"Company {company} is not for hire.")
    stays = free[company].employer == d.f.nation
    d.f.bid(company, gold, STAY if stays else n)
    if not gold:
        return "Bid withdrawn."
    return f"Bid {gold} gold for {free[company].name}, " + ("to stay three more months." if stays else f"to arrive in {d.place(n)}.")


@_action("letter", "Write to another player, with at most one present: gold, gems with a path, or an item.", "nation words",
         "gold gems path item")
def _letter(d, nation, words, gold=0, gems=0, path="", item=0):
    n = d.nation(nation)
    if bool(gems) != bool(path):
        raise BadAction("A present of gems needs both gems and path.")
    if gold or gems or item:            # the words that go with a present never arrive, so they get a message of their own
        d.f.message(n, "", gold, item, (path, gems) if gems else None)
    d.f.message(n, words)
    return f"Letter to {situation.nation_name(n)}."


@_action("offer peace", "Propose a treaty.", "nation")
def _peace(d, nation):
    n = d.nation(nation)
    d.f.offer_peace(n)
    return f"Peace offered to {situation.nation_name(n)}."


@_action("answer peace", "Accept or decline an offer you received.", "nation yes")
def _answer(d, nation, yes):
    n = d.nation(nation)
    if n not in situation.offers(d.view):
        raise BadAction(f"{situation.nation_name(n)} has not offered peace.")
    d.f.answer_peace(n, yes)
    return f"Peace with {situation.nation_name(n)} {'accepted' if yes else 'declined'}."


@_action("declare war", "End a treaty, or say what you mean to do.", "nation")
def _war(d, nation):
    n = d.nation(nation)
    d.f.declare_war(n)
    return f"War declared on {situation.nation_name(n)}."


# carrying out

def apply(view, actions: list[dict]) -> list[dict]:
    """Carry out actions in order. One that fails changes nothing and does not stop the rest."""
    if isinstance(actions, dict):
        actions = actions.get("actions", [actions])
    if not isinstance(actions, list):
        raise BadAction("Actions come as a list of objects.")
    return [_one(view, a) for a in actions]


def _one(view, a) -> dict:
    kept, gold = (bytes(view.orders.body), view.orders._sent), view.orders.gold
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
        said = action.run(Desk(view), **given)
        return {"ok": True, "do": a, "said": said, "paid": gold - view.orders.gold}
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
