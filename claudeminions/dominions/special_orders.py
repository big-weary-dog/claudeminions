"""Everything a player can order beyond moving, recruiting and building: magic, gems, items, battle plans,
mercenaries, messages and the special orders. OrderFile takes these in, so use them as its methods.

Paid things are paid the way the game's window does it: what is spent leaves the treasury in the same file.
The game compares the two when it hosts and reports any difference to everyone, so a mistake here shows.
"""
from __future__ import annotations

import struct

from . import game_tables, order_codes  # noqa: F403 - the order names
from .order_codes import *  # noqa: F403 - the order names

PATHS = game_tables.PATHS
SQUADS, ITEMS, ARGUMENT, SCRIPT_AT, LEVELS = 4, 24, 116, 136, 154         # in a commander, after the name
GEMS_CARRIED, PLACE_X, PLACE_Y, SQUAD_ORDER, SQUAD_TARGET = 165, 176, 181, 186, 191
STAND, OWN_ORDER, OWN_TARGET, FORMATION = 196, 198, 199, 200
SLOT_AT = {"hand": (24, 8), "missile weapon": (40, 4), "helmet": (48, 3), "armor": (54, 1), "boots": (56, 1), "misc": (58, 6)}
TREASURY, TREASURY_SIZE, BIDS, BID_LANDS, COMPANIES = 30, 250, 590, 610, 10      # in the nation's page
STAY = -2                       # instead of a land, in a bid for a company that works for us
MESSAGES_END = 9                        # from the end of the file to the end of the message list
FIRST_LEVEL, EACH_LEVEL = 50, 15
WOUNDS, EXPERIENCE, AGE = 4, 40, 62       # in a unit


def masked(text: str) -> bytes:
    """Message text as the game stores it: each letter hides behind a sum of the ones before it."""
    out, key = bytearray(), 0x78
    for c in text.encode("latin-1", "replace") + b"\0":
        out.append(c ^ key)
        key = key + c & 255
    return bytes(out)


def _code(table: dict[str, int], word: str, what: str) -> int:
    if word not in table:
        raise _error(f"There is no {what} called {word!r}. They are {', '.join(table)}.")
    return table[word]


def _error(text: str) -> ValueError:
    from .order_file import OrderError

    return OrderError(text)


class Actions:
    # who can do what

    def experience(self, unit) -> int:
        return struct.unpack_from("<h", self.body, unit.at + EXPERIENCE)[0]

    def afflictions(self, unit) -> list[str]:
        wounds, = struct.unpack_from("<Q", self.body, unit.at + WOUNDS)
        return [name for bit, name in order_codes.AFFLICTIONS.items() if wounds >> bit & 1]

    def march(self, who) -> int:
        """How far this very commander goes in a month: old age and wounds slow it."""
        kind = game_tables.kind(who.unit.kind)
        if not who.at:                      # not hired yet: young and unhurt
            return kind.march(True)
        wounds = self.afflictions(who.unit)
        age, = struct.unpack_from("<h", self.body, who.unit.at + AGE)
        return kind.march(True, kind.ageing(age, self.levels(who)), next((w for w in ("crippled", "limp") if w in wounds), ""))

    def levels(self, who) -> dict[str, int]:
        """The commander's own magic, with what they got at random or by empowering."""
        return {p: n for p, n in zip(PATHS, self.body[who.at + LEVELS:who.at + LEVELS + 10]) if n}

    def skill(self, who) -> dict[str, int]:
        """The same with what his items add, as it counts for rituals, at the forge and in battle."""
        own = self.levels(who)
        for i in self.worn(who).values():
            for p, n in game_tables.item(i).lifts.items():
                if p in own:
                    own[p] += n
        return own

    def battle_gems(self, who) -> dict[str, int]:
        """The gems that he can use in the next battle: those he carries and those that his items give him there."""
        out = self.carried(who)
        for i in self.worn(who).values():
            for p, n in game_tables.item(i).battle_gems.items():
                out[p] = out.get(p, 0) + n
        return out

    def why_not(self, who, what: int) -> str:
        """Why the game would not offer *who* this order, or "" if it would, as far as the file shows."""
        kind, levels = game_tables.kind(who.unit.kind), self.levels(who)
        mage = any(p != "holy" for p in levels)
        if what in order_codes.PRIESTS and not levels.get("holy") and not (what == TEMPLE and kind.sacred):
            return "is not a priest"
        if what in order_codes.MAGES and not mage:
            return "is not a mage"
        if what == SEARCH and not levels and not kind.sacred:
            return "is neither a mage nor a priest"
        if what == CLAIM_THRONE and levels["holy"] < 3:
            return "needs holy magic of level 3 to claim a throne, such as a prophet has"
        if what == SACRIFICE and not any(k == 704 for k, _ in game_tables.nation(self.nation).values):
            return "belongs to a nation without blood sacrifice"
        if what in order_codes.STEALTH and not kind.stealthy:
            return "cannot hide"
        if what in order_codes.ABILITY and not any(kind.value(k) for k in order_codes.ABILITY[what]):
            return "has not got the ability for that"
        here = self.facts(who.unit.province) if who.unit.province in self._land else None
        if what in order_codes.ABROAD and here:
            return "can only do that on somebody else's land"
        if what in order_codes.IN_LAB and not (here and here["lab"]):
            return "has to be in one of your laboratories"
        if what in (SACRIFICE, TRAIN_MONSTER, DEMOLISH_TEMPLE) and not (here and here["temple"]):
            return "has to be in one of your temples"
        if what == DEMOLISH_LAB and not (here and here["lab"]) or what == DEMOLISH and not (here and here["fort"]):
            return "has nothing there to demolish"
        if what == STORM and not self.besieges(who.unit.province):
            return "is not besieging a fort"
        if what == STORM and self.walls(who.unit.province):         # the game would host it, but its window does not offer it
            return "cannot storm: the walls still stand"
        return ""

    def do(self, who, what: int, target: int = 0) -> None:
        """Any order that takes nothing but a target. The others have methods of their own."""
        if what in (CAST, CAST_MONTHLY, FORGE, FORGE_MONTHLY, EMPOWER, LAB, TEMPLE, FORT):
            raise _error("Use cast, forge, empower or build for that: it has to be paid for.")
        if reason := self.why_not(who, what):
            raise _error(f"{who.name} {reason}.")
        self.order(who, what, target)

    def _able_to(self, who, what: int) -> None:
        if reason := self.why_not(who, what):
            raise _error(f"{who.name} {reason}.")
        if who.order in (CAST, CAST_MONTHLY, FORGE, FORGE_MONTHLY, EMPOWER):
            raise _error(f"{who.name} is already busy with magic that has been paid for.")

    def _arguments(self, who, what: int, *values: int) -> None:
        self.order(who, what)
        struct.pack_into("<3i", self.body, who.at + ARGUMENT, *values, *[0] * (3 - len(values)))
        who.target = values[0]

    # gems

    def _gems_at(self) -> int:
        from .order_file import GEMS_AFTER_NAME, MASK, PRETENDER

        return self.body.index(MASK, self._page + PRETENDER) + GEMS_AFTER_NAME

    def _spend(self, bill: dict[str, int]) -> None:
        have = self.gems
        if short := [f"{n} {p}" for p, n in bill.items() if n > have[p]]:
            raise _error(f"There are not enough gems: that takes {' and '.join(short)}.")
        for path, n in bill.items():
            struct.pack_into("<i", self.body, self._gems_at() + 4 * PATHS.index(path), have[path] - n)

    def transmute(self, path: str, amount: int) -> int:
        """Alchemy: turn *amount* gems into half as many astral pearls, or, for "astral", see `make_gems`."""
        if path not in PATHS[:8] or path == "astral" or amount < 2:
            raise _error("Only the seven other kinds of gems can become astral pearls, two for one.")
        return self._alchemy(path, "astral", amount)

    def make_gems(self, path: str, pearls: int) -> int:
        """Alchemy the other way: two astral pearls for one gem of *path*."""
        if path not in PATHS[:8] or path == "astral" or pearls < 2:
            raise _error("Two astral pearls make one gem of another kind, but never a blood slave.")
        return self._alchemy("astral", path, pearls)

    def _alchemy(self, old: str, new: str, amount: int) -> int:
        if not any(self.facts(c.unit.province)["lab"] and set(self.levels(c)) - {"holy"}
                   for c in self.commanders if c.unit.province in self._land):
            raise _error("Alchemy takes a mage in a laboratory.")
        self._spend({old: amount // 2 * 2})
        self._spend({new: -(amount // 2)})
        return amount // 2

    def carried(self, who) -> dict[str, int]:
        return {p: n for p, n in zip(PATHS, self.body[who.at + GEMS_CARRIED:who.at + GEMS_CARRIED + 9]) if n}

    def give_gems(self, who, path: str, amount: int) -> None:
        """Hand gems from the treasury to a commander in a laboratory, for spells in battle. Below zero takes them back."""
        self._in_lab(who)
        if path not in PATHS[:9]:
            raise _error(f"There are no {path} gems.")
        now = self.carried(who).get(path, 0)
        if not 0 <= now + amount <= 255:
            raise _error(f"{who.name} carries {now} of those.")
        self._spend({path: amount})
        self.body[who.at + GEMS_CARRIED + PATHS.index(path)] = now + amount

    def _in_lab(self, who) -> None:
        if who.unit.province not in self._land or not self.facts(who.unit.province)["lab"]:
            raise _error(f"{who.name} has to be in one of your laboratories.")

    # magic outside battle

    @property
    def rituals(self) -> list[game_tables.Spell]:
        """The rituals this nation has learned."""
        return [s for s in self.spells if s.ritual]

    @property
    def spells(self) -> list[game_tables.Spell]:
        """Every spell this nation has learned."""
        known = self.research
        return [s for s in game_tables.spells() if s.school and s.open_to(self.nation)
                and known.get(s.school, 0) >= s.level]

    def _spell(self, number: int, who) -> game_tables.Spell:
        """One that he can cast. In battle a gem lifts him by one level for one spell, never by more, and only in a path that he has."""
        spell = next((s for s in self.spells if s.number == number), None)
        if not spell:
            holy = game_tables.spell(number)
            if holy.school != "Divine" and list(holy.needs) != ["holy"]:
                raise _error(f"{holy.name} has not been learned.")
            spell = holy
        have = self.skill(who)
        gems = {} if spell.ritual else self.battle_gems(who)
        if lacking := [f"{p} {n}" for p, n in spell.needs.items() if have.get(p, 0) + bool(have.get(p) and gems.get(p)) < n]:
            raise _error(f"{who.name} cannot cast {spell.name}: it takes {' and '.join(lacking)}.")
        return spell

    def cast(self, who, spell: int, target: int = 0, gems: int = 0, monthly: bool = False) -> int:
        """Cast a ritual in a laboratory. *target* is a province, if it needs one; extra *gems* strengthen some of them."""
        what = CAST_MONTHLY if monthly else CAST
        self._able_to(who, what)
        ritual = self._spell(spell, who)
        if not ritual.ritual:
            raise _error(f"{ritual.name} can only be cast in battle.")
        if not ritual.castable_on(self.ground.get(who.unit.province, 0)):
            raise _error(f"{ritual.name} cannot be cast on this kind of ground.")
        bill = max(gems, ritual.gems)
        if bill:
            self._spend({next(iter(ritual.needs)): bill})
        self._arguments(who, what, spell, bill, target)
        return bill

    def forge(self, who, item: int, monthly: bool = False) -> dict[str, int]:
        """Make a magic item. It is in the treasury next turn. Returns the gems it cost."""
        what = FORGE_MONTHLY if monthly else FORGE
        self._able_to(who, what)
        thing, have = game_tables.item(item), self.skill(who)
        if thing.level < 0 or thing.nations and self.nation not in thing.nations:
            raise _error(f"{thing.name} cannot be forged by this nation.")
        if thing.level > self.research["Construction"]:
            raise _error(f"{thing.name} needs Construction {thing.level}.")
        if lacking := [f"{p} {n}" for p, n in thing.needs.items() if have.get(p, 0) < n]:
            raise _error(f"{who.name} cannot forge {thing.name}: it takes {' and '.join(lacking)}.")
        bonus = game_tables.kind(who.unit.kind).value(game_tables.FORGE_BONUS) + sum(
            dict(game_tables.item(i).values).get(game_tables.FORGE_BONUS, 0) for i in self.worn(who).values())
        bill = thing.price(self.nation, bonus)
        self._spend(bill)
        self._arguments(who, what, item, *bill.values())
        return bill

    def empower(self, who, path: str) -> int:
        """Teach a mage one more level of a path: 50 gems for the first, then 15 for each level it brings them to."""
        self._able_to(who, EMPOWER)
        if path not in PATHS[:9]:
            raise _error(f"Nobody can be empowered in {path}.")
        now = self.levels(who).get(path, 0)
        bill = EACH_LEVEL * (now + 1) if now else FIRST_LEVEL
        self._spend({path: bill})
        self._arguments(who, EMPOWER, PATHS.index(path))
        return bill

    # items

    @property
    def treasury(self) -> list[int]:
        """Magic items lying in the laboratories."""
        return [i for i in struct.unpack_from(f"<{TREASURY_SIZE}h", self.body, self._page + TREASURY) if i > 0]

    def _put_away(self, old: int, new: int) -> None:
        at = self._page + TREASURY
        spots = struct.unpack_from(f"<{TREASURY_SIZE}h", self.body, at)
        if old not in spots:
            raise _error("The treasury is full." if old < 0 else f"There is no {game_tables.item(old).name} in the treasury.")
        struct.pack_into("<h", self.body, at + 2 * spots.index(old), new)

    def worn(self, who) -> dict[int, int]:
        """What a commander carries: slot -> item. A slot is only a place in the file."""
        end = SLOT_AT["misc"][0] + 2 * SLOT_AT["misc"][1]
        slots = struct.unpack_from(f"<{(end - ITEMS) // 2}h", self.body, who.at + ITEMS)
        return {ITEMS + 2 * i: v for i, v in enumerate(slots) if v > 0}

    def equip(self, who, item: int) -> None:
        """Take an item from the treasury and give it to a commander in a laboratory."""
        self._in_lab(who)
        thing, worn = game_tables.item(item), self.worn(who)
        sort = "hand" if thing.slot in ("one-handed weapon", "two-handed weapon", "shield") else thing.slot
        if sort not in SLOT_AT:
            raise _error(f"{thing.name} is worn by a mount, which is not handled.")
        most, (start, places) = game_tables.kind(who.unit.kind).slots[sort], SLOT_AT[sort]
        mine = {s: i for s, i in worn.items() if start <= s < start + 2 * places}
        size = lambda i: 2 if game_tables.item(i).slot == "two-handed weapon" else 1       # noqa: E731
        if sum(map(size, mine.values())) + size(item) > min(most, places):
            raise _error(f"{who.name} has no room for {thing.name}.")
        self._put_away(item, -1)
        spot = next(s for s in range(start, start + 2 * places, 2) if s not in mine)
        struct.pack_into("<h", self.body, who.at + spot, item)

    def unequip(self, who, item: int) -> None:
        """Put an item a commander carries back into the treasury."""
        self._in_lab(who)
        spot = next((s for s, i in self.worn(who).items() if i == item), None)
        if spot is None:
            raise _error(f"{who.name} does not carry {game_tables.item(item).name}.")
        self._put_away(-1, item)
        struct.pack_into("<h", self.body, who.at + spot, 0)

    # battle plans

    def squads(self, who) -> list[list]:
        """The units in each of a commander's five squads."""
        ids = struct.unpack_from("<5i", self.body, who.at + SQUADS)
        return [[u for u in self.units.values() if n >= 0 and u.squad == n] for n in ids]

    def join(self, who, troops: list, squad: int = 0) -> None:
        """Put units standing in the commander's province into one of their squads, wherever they are now."""
        if not 0 <= squad < 5:
            raise _error("A commander has five squads, numbered 0 to 4.")
        if any(u.province != who.unit.province or u.owner != self.nation for u in troops):
            raise _error("Only your own troops in the commander's province can join.")
        ids = list(struct.unpack_from("<5i", self.body, who.at + SQUADS))
        if ids[squad] < 0:
            ids[squad] = self.new_squad()
            struct.pack_into("<5i", self.body, who.at + SQUADS, *ids)
        self._squad(troops, ids[squad])

    def release(self, troops: list) -> None:
        """Send units to the garrison of the province they stand in."""
        self._squad(troops, -1)

    def _squad(self, troops: list, number: int) -> None:
        from .order_file import SQUAD

        heads = {c.unit.number for c in self.commanders}
        if any(u.number in heads for u in troops):
            raise _error("A commander cannot be put in a squad.")
        for u in troops:
            u.squad, self._squads = number, None
            struct.pack_into("<i", self.body, u.at + SQUAD, number)

    def deploy(self, who, squad: int, order: str = "attack", target: str = "none", formation: str = "box",
               x: int = 0, y: int = 0) -> None:
        """How a squad fights: order, whom it goes for, its formation, and where it stands. A higher x is further forward."""
        if not 0 <= squad < 5:
            raise _error("A commander has five squads, numbered 0 to 4.")
        self._place(x, y)
        for at, value in ((SQUAD_ORDER, _code(order_codes.BATTLE, order, "battle order")),
                          (SQUAD_TARGET, _code(order_codes.TARGETS, target, "target")),
                          (FORMATION, _code(order_codes.FORMATIONS, formation, "formation")), (PLACE_X, x), (PLACE_Y, y)):
            self.body[who.at + at + squad] = value & 255

    def stand(self, who, order: str = "stay behind troops", target: str = "none", x: int = 0, y: int = 0) -> None:
        """How the commander fights once the script is over, and where they stand."""
        self._place(x, y)
        values = x & 255, y & 255, _code(order_codes.BATTLE, order, "battle order"), _code(order_codes.TARGETS, target, "target")
        self.body[who.at + STAND:who.at + STAND + 4] = bytes(values)

    def battle_plan(self, who) -> dict:
        """How a commander and their squads are told to fight, in the words `deploy`, `stand` and `script` take."""
        word = lambda table, code: next((w for w, n in table.items() if n == code), "none")            # noqa: E731
        signed = lambda at: struct.unpack_from("b", self.body, who.at + at)[0]                          # noqa: E731
        return {"squads": [{"order": word(order_codes.BATTLE, signed(SQUAD_ORDER + i)), "target": word(order_codes.TARGETS, signed(SQUAD_TARGET + i)),
                            "formation": word(order_codes.FORMATIONS, signed(FORMATION + i)), "x": signed(PLACE_X + i), "y": signed(PLACE_Y + i)}
                           for i in range(5)],
                "stand": {"order": word(order_codes.BATTLE, signed(OWN_ORDER)), "target": word(order_codes.TARGETS, signed(OWN_TARGET)),
                          "x": signed(STAND), "y": signed(STAND + 1)},
                "script": [next((w for w, n in order_codes.SCRIPT.items() if n == step), step)
                           for step in struct.unpack_from("<5h", self.body, who.at + SCRIPT_AT)]}

    @staticmethod
    def _place(x: int, y: int) -> None:
        if abs(x) > order_codes.SQUAD_X or abs(y) > order_codes.SQUAD_Y:
            raise _error(f"Troops stand within {order_codes.SQUAD_X} forward or back and {order_codes.SQUAD_Y} to either side.")

    def script(self, who, steps: list) -> None:
        """The commander's first five rounds: a spell's number, or a word from codes.SCRIPT."""
        if len(steps) > 5:
            raise _error("A script has at most five steps.")
        out = []
        for step in steps:
            if isinstance(step, str):
                out.append(_code(order_codes.SCRIPT, step, "script step"))
            elif self._spell(step, who).ritual:
                raise _error(f"{game_tables.spell(step).name} is a ritual and cannot be cast in battle.")
            else:
                out.append(step)
        struct.pack_into("<5h", self.body, who.at + SCRIPT_AT, *out, *[-1] * (5 - len(out)))

    # mercenaries

    def bid(self, company: int, gold: int, province: int) -> None:
        """Offer gold for a mercenary company, to appear in *province*. A losing bid is paid back. 0 withdraws it.
        A company of ours whose contract ends stays where it is with `STAY`."""
        if not 0 <= company < COMPANIES or gold < 0 or gold > 30000:
            raise _error("That is not a company or not a bid.")
        if province != STAY and province not in self._land:
            raise _error(f"Province {province} is not yours.")
        at = self._page + BIDS + 2 * company
        old, = struct.unpack_from("<h", self.body, at)
        self._pay(gold - old)
        struct.pack_into("<h", self.body, at, gold)
        struct.pack_into("<h", self.body, self._page + BID_LANDS + 2 * company, province if gold else -1)

    @property
    def bids(self) -> dict[int, tuple[int, int]]:
        """Company -> (gold offered, province)."""
        gold = struct.unpack_from(f"<{COMPANIES}h", self.body, self._page + BIDS)
        where = struct.unpack_from(f"<{COMPANIES}h", self.body, self._page + BID_LANDS)
        return {i: (g, p) for i, (g, p) in enumerate(zip(gold, where)) if g}

    # other players

    def message(self, to: int, text: str, gold: int = 0, item: int = 0, gems: tuple[str, int] | None = None) -> None:
        """Write to another player, with at most one present: gold, an item from the treasury or some gems.
        The game does not deliver the text of a message that carries a present, so send words separately."""
        if sum(map(bool, (gold, item, gems))) > 1:
            raise _error("A message carries one present. Send another message for the next.")
        if gold < 0 or gems and (gems[0] not in PATHS[:9] or gems[1] <= 0):
            raise _error("That is not a present.")
        if gold:
            self._pay(gold)
            self._send(to, GIVE_GOLD, gold, text)
        elif item:
            self._put_away(item, -1)
            self._send(to, GIVE_ITEM, item, text)
        elif gems:
            self._spend({gems[0]: gems[1]})
            self._send(to, GIVE_GEMS + PATHS.index(gems[0]), gems[1], text)
        else:
            self._send(to, TEXT, 0, text)

    def offer_peace(self, to: int) -> None:
        self._send(to, OFFER_PEACE, 0, "We propose peace and a non-aggression treaty")

    def answer_peace(self, to: int, yes: bool) -> None:
        self._send(to, ACCEPT_PEACE if yes else DECLINE_PEACE, 0,
                   f"We {'accept' if yes else 'decline'} the non-aggression treaty")

    def declare_war(self, on: int) -> None:
        self._send(on, DECLARE_WAR, 0, "We hereby declare war upon your unholy nation.")

    def _send(self, to: int, what: int, amount: int, text: str) -> None:
        if to == self.nation or not 4 < to < 500:
            raise _error("That is not another player.")
        if len(text) > 3390:
            raise _error("That message is too long.")
        if self._sent >= 32:
            raise _error("Only 32 messages fit in a turn.")
        at = len(self.body) - MESSAGES_END
        self.body[at:at] = struct.pack("<iHBi", self._sent, to, what, amount) + masked(text)
        self._sent += 1
