"""The table everyone sits at: it runs a month from one end to the other, and decides what each player may see."""
from __future__ import annotations

import secrets
import threading
from pathlib import Path

from . import wording
from .realm import Realm, Report
from .rules import calls, claims, purse, ranks, rights, roles
from .state import CROWN, Court, Deed, Person, Word

MOST_PEOPLE = 12
WON, HELD, TOOK = 2, 1, 3       # renown for a battle won, for having been in one, and for a land taken
STYLES = ("Warden", "Lord", "Lady")
SHOWN = 80                      # words and deeds sent to a page


class Refused(ValueError):
    """Something that cannot be done. The text says why."""


class Table:
    def __init__(self, realm: Realm, file: Path):
        self.realm, self.file = realm, Path(file)
        self.court = Court.load(self.file) if self.file.exists() else Court()
        self.lock = threading.RLock()
        self.version, self.closing, self.ended = 1, False, ""
        self._know()

    def _know(self) -> None:
        self.facts, self.can = self.realm.facts(), self.realm.options()

    def _changed(self) -> None:
        self.version += 1
        self.court.save(self.file)

    # seats

    def join(self, name: str, house: str, motto: str, style: str = STYLES[0]) -> str:
        """A new person. Returns the key that plays them."""
        name, house, motto = _line(name, 24), _line(house, 32), _line(motto, 100)
        with self.lock:
            self._open()
            if not name or not house:
                raise Refused("A person at court needs a name, and somewhere to be from.")
            if len(self.court.people) >= MOST_PEOPLE:
                raise Refused("The hall is full.")
            if any(p.name.lower() == name.lower() for p in self.court.people.values()):
                raise Refused("There is someone of that name here already.")
            n = self.court.next()
            p = Person(f"p{n}", name, house, motto or "We shall see.", secrets.token_urlsafe(18), 1000 + n, style=style if style in STYLES else STYLES[0])
            self.court.people[p.id] = p
            self._note("arrives", who=p.id, motto=p.motto)
            self._tell(roles.muster(self.court, self.facts))
            p.gold = min(purse.WAGE * 3, max(0, purse.crown(self.court, self.facts)))
            self._fall_in()
            self._changed()
            return p.key

    def seat(self, key: str) -> str:
        for p in self.court.people.values():
            if key and secrets.compare_digest(p.key.encode(), key.encode()):
                return p.id
        raise Refused("Nobody here has that key.")

    def _open(self) -> None:
        if self.closing:
            raise Refused("The month is passing. Wait for it.")
        if self.ended:
            raise Refused(self.ended)

    # what a player does

    def do(self, who: str, op: str, data: dict) -> None:
        run = {"order": self._order, "cancel": self._cancel, "say": self._say, "claim": self._claim, "answer": self._answer, "summon": self._summon, "speak": self._speak,
               "give": self._give, "ready": self._ready, "call": self._call}.get(op)
        if run is None:
            raise Refused("There is no such thing to do.")
        with self.lock:
            self._open()
            try:
                run(who, data)
            except Refused:
                raise
            except ValueError as exc:
                raise Refused(str(exc)) from None
            self._changed()

    def _order(self, who: str, data: dict) -> None:
        action = data.get("do")
        if not isinstance(action, dict):
            raise Refused("Say what to do.")
        if why := rights.why_not(self.court, self.facts, who, action):
            raise Refused(why)
        if action["do"] == "gather":
            share = ranks.gather(self.court, self.facts, action["who"])
            if not share:
                raise Refused("Nobody waits here for this commander.")
            action = {"do": "gather", "who": action["who"], "troops": {str(k): n for k, n in share.items()}}
        kept = self.court.orders.get(who, [])
        self.court.orders[who] = [o for o in kept if not _same(o["do"], action)]
        said = self.realm.draft(self.court, (who, action))[1]
        if not said["ok"]:
            self.court.orders[who] = kept
            raise Refused(said["said"])
        self.court.orders[who].append({"do": action, "said": said["said"]})

    def _cancel(self, who: str, data: dict) -> None:
        rows, i = self.court.orders.get(who, []), _whole(data, "n")
        if not 0 <= i < len(rows):
            raise Refused("There is no such order.")
        del rows[i]

    def _say(self, who: str, data: dict) -> None:
        to, text = data.get("to", ""), _line(data.get("text"), 600)
        if not text:
            raise Refused("Say something.")
        if to and (to not in self.court.people or to == who):
            raise Refused("There is nobody like that to write to.")
        self.court.words.append(Word(self.facts.month, who, to, text))

    def _claim(self, who: str, data: dict) -> None:
        c = claims.make(self.court, self.facts, who, _whole(data, "land"), data.get("way", ""), _line(data.get("text"), 400))
        self._note("challenges" if c.way == "arms" else "claims", who=who, to=c.against, land=c.land, plea=c.plea)

    def _summon(self, who: str, data: dict) -> None:
        c = calls.make(self.court, self.facts, who, _whole(data, "land"), _line(data.get("text"), 400) or "Who comes with me?")
        self._note("calls", who=who, land=c.land, plea=c.text)

    def _fall_in(self) -> None:
        """The soldiers who wait are shared out anew and join whom they fall to. Anyone may undo it."""
        for who, rows in self.court.orders.items():
            self.court.orders[who] = [o for o in rows if o["do"]["do"] != "gather"]
        for who in self.court.people:
            for n in self.court.of(who):
                if n in self.facts.officers and ranks.gather(self.court, self.facts, n):
                    try:
                        self._order(who, {"do": {"do": "gather", "who": n}})
                    except Refused:
                        pass                                    # their leader cannot take these

    def _answer(self, who: str, data: dict) -> None:
        claims.answer(self.court, who, _whole(data, "claim"), data.get("how", ""), _line(data.get("text"), 400))

    def _speak(self, who: str, data: dict) -> None:
        claims.speak(self.court, who, _whole(data, "claim"), data.get("how", ""), _line(data.get("text"), 400))

    def _give(self, who: str, data: dict) -> None:
        what = {k: _whole(data, k) for k in ("land", "officer", "gold") if k in data}
        if len(what) != 1:
            raise Refused("One gift at a time.")
        spent = self.realm.draft(self.court)[2].get(who, 0)
        if what.get("gold", 0) > self.court.people[who].gold - spent:
            raise Refused("You have not got that much left.")
        self._tell([roles.give(self.court, self.facts, who, data.get("to", CROWN), **what)])
        # orders that are not theirs to give any more
        self.court.orders[who] = [o for o in self.court.orders.get(who, []) if not rights.why_not(self.court, self.facts, who, o["do"])]
        if "officer" in what or "land" in what:
            self._fall_in()

    def _ready(self, who: str, data: dict) -> None:
        self.court.people[who].ready = data.get("yes") is not False
        if all(p.ready for p in self.court.people.values()):
            self._pass()

    def _call(self, who: str, data: dict) -> None:
        if not self.may_call():
            raise Refused("At least half of the court has to be ready.")
        self._pass()

    def may_call(self) -> bool:
        return 2 * sum(p.ready for p in self.court.people.values()) >= len(self.court.people) > 0

    # the month

    def _pass(self) -> None:
        self.closing = True
        threading.Thread(target=self._close, daemon=True).start()

    def _close(self) -> None:
        try:
            self.month()
        except Exception as exc:                                # the court must not stay shut
            import traceback
            traceback.print_exc()
            with self.lock:
                for p in self.court.people.values():
                    p.ready = False
                self.court.deeds.append(Deed(self.facts.month, "bad", f"The month could not pass: {exc}"))
        finally:
            with self.lock:
                self.closing = False
                self._changed()

    def month(self) -> None:
        """Claims first, then the month in Dominions, then what it changes at court. Nobody can do anything meanwhile."""
        court = self.court
        self._tell(claims.settle(court, self.facts, self.realm.duel))
        for who in court.people:                                # what was lost in a claim is not theirs to order about
            court.orders[who] = [o for o in court.orders.get(who, []) if not rights.why_not(court, self.facts, who, o["do"])]
        report = self.realm.close(court, purse.crown(court, self.facts), len(roles.waiting(court, self.facts)),
                                  {c.land: calls.marching(court, c.land) for c in court.calls})
        with self.lock:
            if report.ended:
                self.ended = report.ended
                court.deeds.append(Deed(self.facts.month, "bad", report.ended))
                return
            self._know()
            self._remember(report)
            self._tell([*roles.realm(court, self.facts), *roles.muster(court, self.facts)])
            purse.pay(court, self.facts)
            ranks.levy(court)
            court.orders, court.calls = {}, []
            for p in court.people.values():
                p.ready = False
            self._fall_in()

    def _remember(self, report: Report) -> None:
        """Deeds, and the renown that they bring."""
        court = self.court
        for n in report.hosts:
            self._note("host marches", land=n)
        for n, won, there in report.battles:
            for who in sorted({court.officers[c] for c in there if c in court.officers}):
                court.people[who].renown += HELD + WON * won
                if not won or court.officers.get(report.taken.get(n, 0)) != who:        # taking the land says it already
                    self._note("wins battle" if won else "loses battle", who=who, land=n)
        for n, c in report.taken.items():
            if who := court.officers.get(c):
                court.people[who].renown += TOOK
                court.won[n] = who
                officer = self.facts.officers.get(c)
                self._note("takes", who=who, land=n, officer=officer.name if officer else "A captain")
            else:
                self._note("crown takes", land=n)
        for n, name in report.lost:
            self._note("loses land", land=name)
        for c, name in report.dead.items():
            if who := court.officers.get(c):
                self._note("dies", who=who, officer=name)

    def _tell(self, events: list[tuple]) -> None:
        for kind, names in events:
            self._note(kind, **names)

    def _note(self, kind: str, **names: object) -> None:
        court = self.court
        title = lambda p: court.people[p].title if p in court.people else "the crown"                       # noqa: E731
        shown = {k: title(v) if k in ("who", "to") else self.realm.place(v) if k == "land" and isinstance(v, int) else v for k, v in names.items()}
        turn = self.facts.month + sum(ord(c) for c in str(names.get("who", ""))) + len(court.deeds)
        court.deeds.append(Deed(self.facts.month, kind, wording.tell(kind, turn, **shown)))

    # what a player sees

    def look(self, who: str) -> dict:
        with self.lock:
            court, facts, me = self.court, self.facts, self.court.people[who]
            spent, failed, odds, marches = 0, {}, {}, []
            if not self.closing:
                view, _, bills, wrong = self.realm.draft(court)
                spent, failed, odds = bills.get(who, 0), wrong.get(who, {}), self.realm.odds(court, who, view)
                for c in court.calls:
                    going = calls.marching(court, c.land)
                    marches.append({"land": c.land, "by": c.by, "text": c.text, "going": going} | self.realm.together(court, view, c.land, going))
            mine, lands = court.of(who), court.holds(who)
            return {
                "version": self.version, "nation": self.realm.nation, "month": facts.month, "closing": self.closing, "ended": self.ended,
                "may_call": self.may_call(), "me": who, "gold": me.gold - spent, "worthy": roles.WORTHY,
                "people": [{"id": p.id, "name": p.name, "title": p.title, "motto": p.motto, "number": p.number, "renown": p.renown, "noble": p.noble,
                            "ready": p.ready, "voice": claims.weight(court, p.id), "officers": len(court.of(p.id)), "lands": court.holds(p.id), "seat": p.seat}
                           for p in court.people.values()],
                "officers": [{"id": n, "about": self.can["about"].get(n, {}), "place": self.realm.place(facts.officers[n].at), "at": facts.officers[n].at,
                              "waiting": sum(ranks.gather(court, facts, n).values()), "odds": odds.get(n, {}),
                              "troops": [] if rights.why_not(court, facts, who, {"do": "hire", "at": facts.officers[n].at, "troops": {}})
                              else self.can["lands"].get(facts.officers[n].at, {}).get("hire", {}).get("troops", []),
                              "can": [c for c in self.can["officers"].get(n, []) if not rights.why_not(court, facts, who, {"do": c["do"], "who": n})]}
                             for n in mine if n in facts.officers],
                "lands": [{"id": n, "name": facts.lands[n].name, "income": facts.lands[n].income, "fort": facts.lands[n].fort, "seat": n == me.seat,
                           "hire": self.can["lands"].get(n, {}).get("hire", {})} for n in lands if n in facts.lands],
                "names": {n: self.realm.place(n) for n in {*facts.lands, *(m for land in facts.lands.values() for m in land.near)}},
                "holders": {n: court.lands.get(n, CROWN) for n in facts.lands}, "capital": facts.capital, "forts": [n for n, land in facts.lands.items() if land.fort],
                "claims": [{"id": c.id, "land": c.land, "by": c.by, "against": c.against, "way": c.way, "plea": c.plea, "answer": c.answer, "reply": c.reply,
                            "voices": c.voices, "count": claims.count(court, c)} for c in court.claims],
                "calls": marches, "words": [vars(w) for w in [w for w in court.words if not w.to or who in (w.to, w.by)][-SHOWN:]],
                "deeds": [vars(d) for d in court.deeds[-SHOWN:]],
                "orders": [o | {"wrong": failed.get(i, "")} for i, o in enumerate(court.orders.get(who, []))]}


def _line(text: object, most: int) -> str:
    return " ".join(text.split())[:most] if isinstance(text, str) else ""


def _whole(data: dict, name: str) -> int:
    if type(data.get(name)) is not int:
        raise Refused(f"The {name} has to be a number.")
    return data[name]


def _same(old: dict, new: dict) -> bool:
    """Whether a new order takes the place of an old one: a commander does one thing a month."""
    if old.get("do") == new.get("do"):
        return old.get("who") == new.get("who") and "who" in new and new["do"] != "gather"
    side = {"gather", "arrange", "battle plan", "battle place", "battle script", "give gems", "equip", "unequip", "dismiss", "forge"}
    return "who" in old and old.get("who") == new.get("who") and old["do"] not in side and new["do"] not in side
