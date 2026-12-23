"""The storyteller. It turns the month into a few scenes with a few choices each, and each choice into real orders.

    tale = Tale(Path("out/adventures"), Path("out/Forge_Test"))
    page = tale.begin()             # {"lines": [...], "choices": [...], "status": {...}}
    page = tale.say("1")            # a choice by number, or words such as "attack Mirwood"

Nothing here is simulated. Orders go through `brief.apply`, the game itself hosts the month, and what is told
afterwards comes from the game's own messages and battle log.
"""
from __future__ import annotations

import json
import random
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

from . import chart
from ..core import economy
from ..players import brief, gamedata, steward
from ..players.battle import Battle, report
from ..players.bots import STEWARD, TEMPERS, Bot, Temper, cast
from ..players.match import Ground, Match, MatchError
from ..players.orders import SCHOOLS, OrderError

PEOPLES = {60: "smiths in black steel, slow and hard to kill",
           73: "a jungle empire that pays its gods in blood",
           80: "giants from the frozen north, few but huge",
           61: "crusaders, inquisitors and fire",
           57: "knights, longbows and singing witches",
           71: "winged folk of the high mountains"}
LEVELS = {"easy": "The other gods are half asleep.", "normal": "The other gods are awake.", "mighty": "The other gods are furious."}
LORE = {"Conjuration": "call creatures and find what lies hidden", "Alteration": "harden skin and bend matter",
        "Evocation": "throw fire, ice and lightning", "Construction": "forge magic weapons and build things that walk",
        "Enchantment": "raise the dead and bless whole armies", "Thaumaturgy": "break minds and speak to the stars",
        "Blood": "deal with devils"}
SEASONS = ("early spring", "spring", "late spring", "early summer", "summer", "late summer",
           "early autumn", "autumn", "late autumn", "early winter", "winter", "late winter")
GRAVE = {"Gold": 100, "Unrest": 15, "Population": 300, "Tax": 25, "Dominion": 3}       # an event at least this big gets a line of its own


@dataclass(frozen=True)
class Course:
    doing: str                                          # while it lasts
    offer: str                                          # as a choice
    reply: str
    temper: Temper


COURSES = {
    "balance": Course("a steady hand on everything", "Keep everything in balance", "A little of everything, then.", STEWARD),
    "expand": Course("new land first", "Put new land first", "Every spare soldier is sent to the border.",
                     replace(STEWARD, nerve=1.1, mages=2, mercs=0.9, forts=0)),
    "build": Course("forts and temples first", "Build up: forts, temples and mages", "Masons and scaffolding, everywhere.",
                    replace(STEWARD, nerve=1.5, army=25, mages=5, priests=3, defence=5, forts=3)),
    "study": Course("the mages first", "Put the mages first", "The tower gets the gold, and the cook complains.",
                    replace(STEWARD, nerve=1.35, army=20, mages=9)),
    "guard": Course("safety first", "Guard what you have", "The gates are doubled, and the watch too.",
                    replace(STEWARD, nerve=1.7, army=40, split=False, defence=15, forts=2)),
    "war": Course("the war first", "Put the war first", "The smiths work through the night.",
                  replace(STEWARD, nerve=1.15, spite=2.0, army=25, mercs=1.0, elite=0.5))}
HELP = ("Your steward runs the realm. You only say what matters most: pick a number, or type one of these.",
        "  take X      send the armies to take X next",
        "  first X     what comes first: balance, expand, build, study, guard or war",
        "  study X     set your mages to a school of magic",
        "  wait N      let up to N months pass, unless something happens",
        "  look        where you stand",
        "  map         the land you know, in words",
        "  army        your armies and commanders",
        "  news        every message of this month",
        "  battles     the last battles, blow by blow",
        "  orders      the real orders that were given last month",
        "  attack X, hire N X      give an order yourself; the steward works around it",
        "  undo        forget what you ordered this month",
        "  menu        leave this tale, it is kept")


@dataclass
class Choice:
    label: str
    orders: list[dict] = field(default_factory=list)
    reply: str = ""                                     # said when the orders went through
    then: Callable[[], None] | None = None              # what follows


@dataclass
class Scene:
    lines: list[str]
    choices: list[Choice]


def _clean(text: str, most: int = 0) -> str:
    """One of the game's messages on one line. Its notes on effects go in brackets, and long ones end after a sentence."""
    told, *effects = re.split(r"\s*##EFF\s*", " ".join(re.sub(r"\s*\[[^\]]*\]\s*$", "", text).split()))
    if most and len(told) > most:
        told = told[:most].rpartition(". ")[0] + ". ..." if ". " in told[:most] else told[:most].rpartition(" ")[0] + " ..."
    return told + (f" ({'; '.join(effects)})" if effects else "")


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 or word.endswith(("men", "fantry", "folk")) else "s")


class Tale:
    def __init__(self, folder: Path, map_dir: Path):
        self.folder, self.map_dir = Path(folder), Path(map_dir)
        self.match: Match | None = None
        self.view = None
        self.out: list[dict] = []                       # lines not yet shown: {"kind", "text"}
        self.scene: Scene | None = None
        self.given: list[dict] = []                     # orders the player gave this month
        self.written: list[dict] = []                   # everything that was ordered last month
        self.waiting = False                            # more months are to pass without a question
        self.alarm = False                              # something happened that should not be slept through
        self.battles: list[Battle] = []
        self.picked = 60
        self.nations = {n: row["name"] for n, row in economy.nations().items()}

    # talking

    def tell(self, *lines: str, kind: str = "") -> None:
        self.out += [{"kind": kind, "text": line} for line in lines]

    def page(self) -> dict:
        lines, self.out = self.out, []
        return {"lines": lines, "choices": [c.label for c in self.scene.choices] if self.scene else [], "status": self.status(),
                "map": chart.known(self.view, self.match.folder / "maps" / self.match.about["map"], self.mind.get("aim", 0)) if self.view else None}

    def status(self) -> dict | None:
        if not self.view:
            return None
        f = self.view.orders
        return {"nation": brief.nation_name(f.nation), "month": f.turn, "gold": f.gold, "provinces": len(self.view.mine),
                "soldiers": sum(len(f.army(c)) for c in f.commanders) + sum(len(brief.idle_troops(self.view, n)) for n in self.view.mine),
                "gems": sum(f.gems.values())}

    def begin(self) -> dict:
        self._menu()
        return self.page()

    def say(self, words: str) -> dict:
        """One thing the player typed or clicked."""
        words = " ".join(str(words).split())[:200]
        if not words:
            return self.page()
        try:
            if words.isdigit():
                self._pick(int(words))
            elif not self._command(words):
                self.tell(f'I do not know how to "{words}". Pick a number, or type help.', kind="quiet")
        except (brief.BadAction, OrderError, MatchError) as exc:
            self.tell(str(exc), kind="bad")
        return self.page()

    def _pick(self, n: int) -> None:
        if not self.scene or not 1 <= n <= len(self.scene.choices):
            self.tell("There is no such choice.", kind="quiet")
            return
        choice = self.scene.choices[n - 1]
        if choice.orders and not self._order(choice.orders, bool(choice.reply)):
            return                                      # it was refused: the question stays open
        if choice.reply:
            self.tell(choice.reply)
        if choice.then:
            choice.then()

    def _order(self, orders: list[dict], quiet: bool = False) -> bool:
        """Give real orders. True if the first one, which is the point of the choice, went through."""
        results = brief.apply(self.view, orders)
        self.given += [r["do"] for r in results if r["ok"]]
        for i, r in enumerate(results):
            if not r["ok"] and i == 0:
                self.tell(r["said"], kind="bad")
            elif not quiet:
                self.tell(r["said"])
        self.match.save(self.view)
        return not results or results[0]["ok"]

    # the menu

    def _saves(self) -> list[Path]:
        found = [f.parent for f in self.folder.glob("*/match.json")]
        return sorted(found, key=lambda p: -(p / "match.json").stat().st_mtime)

    def _menu(self) -> None:
        self.match = self.view = None
        self.tell("DOMINIONS", kind="title")
        self.tell("Text Adventure Edition", kind="subtitle")
        self.tell("", "The old god is gone, and the throne of the world stands empty.",
                  "You are a god who wants it. So are the others.", "")
        choices = []
        for save in self._saves()[:3]:
            about = json.loads((save / "match.json").read_text("utf-8"))
            told = self._memory(save)
            choices.append(Choice(f"Go on with {brief.nation_name(about['seats'][0])}, month {told.get('month', 1)}",
                                  then=lambda save=save: self._open(save)))
        choices.append(Choice("Begin a new tale", then=self._peoples))
        self.scene = Scene([], choices)

    def _peoples(self) -> None:
        self.tell("", "Who will worship you?", kind="")

        def choose(n):
            self.picked = n
            self._levels()
        self.scene = Scene([], [Choice(f"{brief.nation_name(n)}: {what}", then=lambda n=n: choose(n)) for n, what in PEOPLES.items()])
        self.tell("(Or type the name of any other people of the Middle Ages.)", kind="quiet")

    def _levels(self) -> None:
        self.tell("", f"{brief.nation_name(self.picked)} it is. How do the other gods feel about that?")
        self.scene = Scene([], [Choice(f"{name.capitalize()}: {what}", then=lambda name=name: self._new(name)) for name, what in LEVELS.items()])

    def _new(self, level: str) -> None:
        number = 1 + max((int(m[1]) for p in self.folder.glob("tale*") if (m := re.fullmatch(r"tale(\d+)", p.name))), default=0)
        self.folder.mkdir(parents=True, exist_ok=True)
        seed = random.randrange(1, 1_000_000)
        rivals = Ground.read(self.map_dir).starts - 1
        self.match = Match.create(self.folder / f"tale{number}", self.map_dir, [self.picked], level, bots=cast(rivals, seed), seed=seed)
        self.match.about["tale"] = seed
        self.memory = {"month": 1}
        self.battles = []
        view = self.match.view()
        self.tell("", f"You open your eyes in {view.names.get(view.home, 'a city')}. The people of {brief.nation_name(self.picked)} are "
                  f"kneeling. They call you {view.gods.get(self.picked, 'Lord')}.")
        minds = self.match.about["bots"]
        self.tell("Travellers tell of the others who want the throne:")
        for n, god in sorted(view.gods.items()):
            if n != self.picked:
                rumour = TEMPERS[minds[str(n)]["temper"]].about if str(n) in minds else "keeps their own counsel"
                self.tell(f"  {god} of {brief.nation_name(n)}, who {rumour}.")
        self._month()

    def _open(self, save: Path) -> None:
        self.match, self.memory = Match.open(save), self._memory(save)
        self.battles = []
        self.tell("", "You remember where you were.")
        self.match.about.pop("saved", None)             # the month is taken up from its start
        self._month()

    @staticmethod
    def _memory(folder: Path) -> dict:
        file = folder / "tale.json"
        return json.loads(file.read_text("utf-8")) if file.exists() else {}

    def _remember(self) -> None:
        self.memory["month"] = self.view.orders.turn
        (self.match.folder / "tale.json").write_text(json.dumps(self.memory, indent=1), "utf-8")

    # a month

    def _month(self, news: bool = True) -> None:
        self.view = self.match.view()
        f = self.view.orders
        self.given = []
        self.memory.setdefault("steward", {k: self.memory[k] for k in ("guard", "prophet") if k in self.memory})
        if self.mind.get("aim") in self.view.mine:
            self.mind.pop("aim")
        year, season = (f.turn - 1) // 12 + 1, SEASONS[(f.turn - 1) % 12]
        self.tell("", f"Month {f.turn}, {season}, year {year}", kind="head")
        if news and f.turn > 1:
            self._news()
        self._remember()
        self.scene = self._peace() or self._council()
        if not self.waiting or self.alarm:
            self.tell("", *self.scene.lines)

    @property
    def mind(self) -> dict:
        """What the steward remembers."""
        return self.memory["steward"]

    def _news(self) -> None:
        """Only what matters by itself gets a line. Small gains and losses are added up, and the rest is left to `news`."""
        told, small, quiet = [], Counter(), 0
        for n in self.view.news:
            text = _clean(n.text)
            if n.sort in (0, 20) and n.sender > 4:
                if "the head of our herald" in text:
                    told.append((0, "bad", f"{self.folk(n.sender)} sent back the head of our herald. They do not want peace."))
                elif n.sort == 0:
                    told.append((0, "letter", f"{self.folk(n.sender)} writes: {_clean(n.text, 180)}"))
            elif n.sort == 21:
                told.append((0, "bad", _clean(n.text, 180)))
                self.alarm = True
            elif n.sort == 7 and (m := re.search(r"Construction|Conjuration|Alteration|Evocation|Enchantment|Thaumaturgy|Blood", text)):
                level = re.search(r"to level (\d+)", text)
                told.append((2, "good", f"Your mages have mastered {m[0]}{' ' + level[1] if level else ''}."))
            elif n.sort == 1 and text.startswith("The construction of"):
                told.append((1, "good", text))
            elif n.sort == 1 and (m := re.match(r"An unexpected event has occured in (.+?)\. (.+?)(?: \((.+)\))?$", text)):
                effects = [(e[1].strip(), int(e[2].replace("+-", "-").replace(" ", ""))) for e in re.finditer(r"([A-Z][A-Za-z ]+?) ([+-]+\s?\d+)", m[3] or "")]
                if any(abs(amount) >= GRAVE.get(what, 10 ** 9) for what, amount in effects):
                    story = m[2].split(". ")[0].rstrip(".")
                    told.append((1, "event", f"{m[1]}: {story} ({m[3]})."))
                elif effects:
                    small.update({(what, amount > 0): amount for what, amount in effects})
                    quiet += 1
                else:
                    quiet += 1
            elif n.sort != 5:
                quiet += 1
        told.sort(key=lambda x: x[0])
        for _, kind, text in told[:4]:
            self.tell(text, kind=kind)
        quiet += len(told[4:])
        if small:
            self.tell("Small things: " + ", ".join(f"{amount:+} {what.lower()}" for (what, _), amount in small.items() if amount) + ".", kind="quiet")
        elif quiet > 5:
            self.tell(f"({quiet} smaller messages. Type news to read them.)", kind="quiet")

    def place(self, n: int) -> str:
        return self.view.names.get(n) or f"province {n}"

    def folk(self, n: int | None) -> str:
        return "free tribes" if n == 0 else "someone unknown" if n is None else brief.nation_name(n)

    # what to ask

    def _peace(self) -> Scene | None:
        answered = {a["nation"] for a in self.given if a["do"] == "answer peace"}
        offers = [n for n in brief.offers(self.view) if n not in answered]
        if not offers:
            return None
        n, name = offers[0], self.folk(offers[0])
        self.alarm = True

        def answer(yes: bool):
            foes = self.mind.setdefault("foes", [])
            if yes and n in foes:
                foes.remove(n)
            self.scene = self._peace() or self._council()
            self.tell("", *self.scene.lines)
        return Scene([f"A herald from {name} waits in the hall. {self.view.gods.get(n, 'Their god')} offers peace."], [
            Choice("Accept", [{"do": "answer peace", "nation": n, "yes": True}], f"There will be peace with {name}.", lambda: answer(True)),
            Choice("Send the herald away", [{"do": "answer peace", "nation": n, "yes": False}], "The herald leaves without a word.",
                   lambda: answer(False))])

    def _council(self) -> Scene:
        """One question a month. The steward does the rest."""
        now, turn = self.memory.get("course", "balance"), self.view.orders.turn
        offered = self.memory.setdefault("offered", {})
        chances = sorted(self._chances(), key=lambda x: -(x[0] - (3 if offered.get(x[1]) == turn - 1 else 0)))[:2]
        rest = sorted((c for c in COURSES if c != now), key=lambda c: -self._fits(c) + (2 if offered.get(c) == turn - 1 else 0))[:1]
        for _, key, _ in chances:
            offered[key] = turn
        offered.update({c: turn for c in rest})

        def steer(course: str):
            self.memory["course"] = course
            self._pass()
        aim = self.mind.get("aim")
        carry = f"Carry on: {COURSES[now].doing}" + (f", and take {self.place(aim)}" if aim else "")
        return Scene(["What matters most this month?"], [Choice(carry, then=self._pass)] + [c for _, _, c in chances]
                     + [Choice(COURSES[c].offer, reply=COURSES[c].reply, then=lambda c=c: steer(c)) for c in rest]
                     + [Choice("Let three months pass, unless something happens", then=lambda: self._wait(3))])

    def _fits(self, course: str) -> float:
        """How sensible it is to suggest this course now."""
        f = self.view.orders
        return {"expand": 3 - f.turn / 8, "build": f.gold / 900, "study": 0.8 + f.turn / 20, "guard": 3.0 if self.memory.get("hurt") else 0.3,
                "war": 2.5 if self.mind.get("foes") else 0, "balance": 1.0}[course]

    def _chances(self) -> list[tuple[float, str, Choice]]:
        """Openings of this month: (how interesting, a key, the choice)."""
        f, v, out = self.view.orders, self.view, []

        def then(change: Callable[[], None] = lambda: None):
            return lambda: (change(), self._pass())
        best = max(steward.armies(v, 1), key=lambda t: steward.strength(v, t), default=None)
        if best:
            seen = {}
            for p in v.mine:
                for t in steward.targets(v, best, self.mind.get("guard", {}), p):
                    if (t.holder or 0) <= 4 or t.holder in self.mind.get("foes", []):
                        seen[t.land] = t
            rich = lambda t: (v.reports[t.land].population or 0) / 8000                      # noqa: E731
            for t in sorted(seen.values(), key=lambda t: -(4 * t.throne + rich(t) + min(t.odds, 2)))[:1]:
                if t.land != self.mind.get("aim"):
                    about = f", about {t.foes} defenders" if t.sure else ""
                    out.append((4 if t.throne else 2.2, "aim", Choice(
                        f"Take {self.place(t.land)} next{', where a throne stands' if t.throne else ''} ({steward.odds_words(t.odds, t.sure)}{about})",
                        reply=f"All eyes turn to {self.place(t.land)}.", then=then(lambda n=t.land: self.mind.update(aim=n)))))
        near = {v.holders.get(m) for n in v.mine for m in v.near(n)}
        foes = self.mind.setdefault("foes", [])
        for n in sorted(h for h in near if h and h > 4 and h in brief.others(v)):
            name, treaty = self.folk(n), v.treaties.get(n, 0)
            if n in foes:
                out.append((2, f"end {n}", Choice(f"Offer {name} peace", [{"do": "offer peace", "nation": n}], "A herald rides out under a white flag.",
                                                  then(lambda n=n: foes.remove(n)))))
                continue

            def march(n=n):
                foes.append(n)
                self.memory["course"] = "war"
            orders = [{"do": "declare war", "nation": n}] if treaty < 0 else []
            out.append((2.4, f"war {n}", Choice(f"Make war on {name}", orders, "The herald carries a broken arrow.", then(march))))
            if treaty >= 0 and f"met {n}" not in self.memory:
                self.memory[f"met {n}"] = f.turn
                out.append((5, f"friend {n}", Choice(f"Offer your new neighbour {name} peace", [{"do": "offer peace", "nation": n}],
                                                     "A herald rides out under a white flag.", then())))
        free = [c for c in v.companies if c.employer < 0 and c.troop and c.troops and c.number not in f.bids]
        if free and v.home in v.mine:
            band = max(free, key=lambda c: c.troops * steward.worth(c.troop))
            price = int(1.2 * band.troops * max(9, gamedata.gold(band.troop)))
            if price <= f.gold:
                out.append((2.6, "hire", Choice(f"Hire {band.name}: {band.troops} {gamedata.kind(band.troop).name} for {price} gold",
                                                [{"do": "bid", "company": band.number, "gold": price, "at": v.home}], "The purse is on the table.", then())))
        levels = dict(f.research)
        if levels != self.memory.get("levels", levels) or f.turn == 1:
            school = next((s for s in random.Random(f.turn).sample(list(LORE), len(LORE)) if levels[s] < 9 and s not in ("Blood", f.studying)), None)
            if school:
                out.append((2.3, "study", Choice(f"Turn the mages to {school}, to {LORE[school]}", [{"do": "study", "schools": [school]}],
                                                 "Old books are closed and others opened.", then())))
        self.memory["levels"] = levels
        return out

    def _again(self) -> None:
        self.match.about.pop("saved", None)
        self.memory = self._memory(self.match.folder)
        self.tell("", "You throw your orders into the fire.")
        self._month(news=False)

    # the month passes

    def _wait(self, months: int) -> None:
        for left in range(months - 1, -1, -1):
            self.waiting = left > 0
            self._pass()
            if self.alarm or not self.view:
                break
        self.waiting = False

    def _pass(self) -> None:
        self.alarm = False
        bot = Bot(COURSES[self.memory.get("course", "balance")].temper, self.match.about.get("tale", 1), self.mind)
        bot.turn(self.view, {a["who"] for a in self.given if "who" in a})
        self.written = self.given + bot.given
        self._deeds(self.written)
        self.match.save(self.view)
        self._remember()
        me, before = self.view.orders.nation, set(self.view.mine)
        done = self.match.host()
        self.battles = done.battles
        if done.ended:
            self._finish(done.ended)
            return
        bot.learn(me, done.battles)
        for line in done.cheat:
            self.tell(f"The game objects: {line}", kind="bad")
        try:
            view = self.match.view()
        except OrderError:
            self._finish("Nobody is left to hear you. Your name fades from the prayers, and then from memory.")
            return
        gained, lost, self.memory["hurt"] = view.mine - before, before - view.mine, False
        for b in done.battles:
            self._fight(b, me, b.province in gained, b.province in lost)
        fought = {b.province for b in done.battles}
        for n in sorted(gained - fought):
            self.tell(f"{view.names.get(n, n)} is yours without a fight.", kind="good")
        for n in sorted(lost - fought):
            self.tell(f"{view.names.get(n, n)} is lost.", kind="bad")
        if lost:
            self.alarm = self.memory["hurt"] = True
        self._month()

    def _deeds(self, orders: list[dict]) -> None:
        """The steward's month in one line."""
        raised, heads, others = Counter(), [], []
        marches: dict[int, int] = {}
        for a in orders:
            if a["do"] == "hire":
                for part, into in (("troops", raised), ("commanders", None)):
                    for k, n in (a.get(part) or {}).items():
                        if into is None:
                            heads.append(gamedata.kind(int(k)).name)
                        else:
                            into[gamedata.kind(int(k)).name] += n
            elif a["do"] == "move" and a["to"] not in self.view.mine:
                c = next((c for c in self.view.orders.commanders if c.number == a["who"]), None)
                marches[a["to"]] = marches.get(a["to"], 0) + (len(self.view.orders.army(c)) if c else 0)
            elif a["do"] in ("build fort", "build temple", "build lab"):
                others.append(f"a {a['do'].split()[1]} is begun")
            elif a["do"] == "become prophet":
                others.append("a prophet is named")
            elif a["do"] == "claim throne":
                others.append("a throne is claimed")
        parts = [f"{men} soldiers march on {self.place(n)}" for n, men in marches.items()]
        if raised:
            parts.append(f"{sum(raised.values())} recruits are called up ({', '.join(name for name, _ in raised.most_common(2))})")
        if heads:
            parts.append(f"{', '.join(heads[:3])} hired")
        parts += dict.fromkeys(others)
        self.tell("Your steward: " + ("; ".join(parts) if parts else "a quiet month, everyone at their work") + ".", kind="quiet")

    def _fight(self, b: Battle, me: int, gained: bool, lost: bool) -> None:
        ours, theirs = ("attacker", "defender") if b.attacker == me else ("defender", "attacker")
        foe, won = b.defender if ours == "attacker" else b.attacker, b.winner == me
        if foe > 4 and not won:
            self.alarm = True
        many = lambda side: sum(b.start.get(side, Counter()).values())              # noqa: E731
        ends = ("is yours" if gained else "holds") if won else "is lost" if lost else "stays out of reach"
        against = f"{many(theirs) or 'the local guard'}{' of ' + self.folk(foe) if foe > 4 else ''}"
        dead = f"{b.lost(ours)} of yours and {b.lost(theirs)} of theirs died"
        self.tell(f"{b.place} {ends}: {many(ours) or 'the guard'} against {against}. {dead}.", kind="good" if won else "bad")

    def _finish(self, how: str) -> None:
        self.tell("", how, kind="head2")
        self.view = None
        self.scene = Scene([], [Choice("Back to the beginning", then=self._menu)])

    # typed words

    def _command(self, words: str) -> bool:
        verb, _, rest = words.partition(" ")
        verb, rest = verb.lower(), rest.strip()
        if verb in ("help", "?"):
            self.tell(*HELP, kind="quiet")
            return True
        if not self.view:
            found = [n for n in self.nations if self.nations[n].lower() == words.lower() and gamedata.nation(n).era == 2]
            if found and (economy.nations()[found[0]].get("home", "land") == "land"):
                self.picked = found[0]
                self._levels()
                return True
            return bool(found) and not self.tell("That people lives under the sea, where this tale does not go.", kind="quiet")
        simple = {"look": self._look, "l": self._look, "map": self._map, "army": self._army, "news": self._all_news, "battles": self._blows,
                  "battle": self._blows, "orders": self._orders, "undo": self._again, "end": self._pass, "menu": self._menu}
        if verb in simple and not rest:
            simple[verb]()
            return True
        if verb == "attack" and rest:
            self._attack(rest)
        elif verb == "take" and rest:
            land = self._find(rest)
            if land in self.view.mine:
                raise brief.BadAction(f"{self.place(land)} is already yours.")
            holder = self.view.holders.get(land) or 0
            if holder > 4 and holder not in self.mind.setdefault("foes", []):
                raise brief.BadAction(f"{self.place(land)} belongs to {self.folk(holder)}. That means war: choose that first.")
            self.mind["aim"] = land
            self._remember()
            self.tell(f"The armies will make for {self.place(land)} as soon as they can win there.")
        elif verb == "first" and rest.lower() in COURSES:
            self.memory["course"] = rest.lower()
            self._remember()
            self.tell(COURSES[rest.lower()].reply)
        elif verb == "wait" and rest.isdigit() and 1 <= int(rest) <= 12:
            self._wait(int(rest))
        elif verb == "hire" and (m := re.fullmatch(r"(\d{1,3})\s+(.+)", rest)):
            self._hire(int(m[1]), m[2])
        elif verb == "study" and rest:
            school = next((s for s in SCHOOLS if s.lower().startswith(rest.lower())), rest)
            self._order([{"do": "study", "schools": [school]}])
        else:
            return False
        return True

    def _find(self, name: str) -> int:
        """A province by name, a part of it is enough."""
        name = name.lower().removeprefix("the ")
        found = [n for n in set(self.view.reports) | set(self.view.names) if name in self.view.names.get(n, "").lower()]
        exact = [n for n in found if self.view.names[n].lower().removeprefix("the ") == name]
        if len(exact or found) != 1:
            raise brief.BadAction(f"I know {len(found)} places like that. Type map to see them." if found else "I know no such place. Type map.")
        return (exact or found)[0]

    def _attack(self, name: str) -> None:
        land = self._find(name)
        team = next((t for t in steward.armies(self.view, 1) if land in self.view.near(t[0].unit.province)), None)
        if not team:
            raise brief.BadAction(f"No army stands next to {self.place(land)} with an open road there.")
        self._order([{"do": "move", "who": c.number, "to": land} for c in team])

    def _hire(self, count: int, name: str) -> None:
        home = self.view.home
        if home not in self.view.mine:
            raise brief.BadAction("You have lost your capital.")
        can = brief.hiring(self.view, home)
        singular = name.lower().removesuffix("s")
        for part in ("troops", "commanders"):
            if kind := next((k for k in can[part] if singular in gamedata.kind(k).name.lower()), None):
                self._order([{"do": "hire", "at": home, part: {str(kind): count}}])
                return
        raise brief.BadAction("Nobody like that lives here. You can hire: "
                              + ", ".join(dict.fromkeys(gamedata.kind(k).name for part in can.values() for k in part)) + ".")

    def _look(self) -> None:
        f = self.view.orders
        self.tell(f"You are {self.view.gods.get(f.nation)}, god of {brief.nation_name(f.nation)}. It is month {f.turn}. "
                  f"You hold {_plural(len(self.view.mine), 'province')}, {f.gold} gold and {brief._bill({p: n for p, n in f.gems.items() if n})} gems.")
        if self.scene and self.scene.lines:
            self.tell(*self.scene.lines)

    def _map(self) -> None:
        self.tell("Yours:", *(f"  {self.place(n)}" + (" (capital)" if n == self.view.home else "")
                              + (f", {fort}" if (fort := self._fort(n)) else "") for n in sorted(self.view.mine)))
        rows = []
        for n, now in sorted(self.view.reports.items()):
            if n not in self.view.mine and now.holder is not None:
                seen = f", about {now.scouted.units} units" if now.scouted else ""
                roads = [self.place(m) for m in self.view.near(n) if m in self.view.mine]
                rows.append(f"  {self.place(n)}: {self.folk(now.holder)}{seen}{', a throne' if now.throne else ''}"
                            + (f"; next to {', '.join(roads[:3])}" if roads else ""))
        self.tell("Known beyond:", *(rows or ["  nothing yet"]))

    def _fort(self, n: int) -> str:
        now = self.view.reports[n]
        return "a fort going up" if now.building else (brief.FORTS[now.fort] if now.fort < len(brief.FORTS) else "fort") if now.fort else ""

    def _kinds(self, team: list) -> str:
        names = Counter(gamedata.kind(u.kind).name for c in team for u in self.view.orders.army(c))
        return ", ".join(f"{n} {name}" for name, n in names.most_common(4))

    def _army(self) -> None:
        f = self.view.orders
        for c in f.commanders:
            magic = ", ".join(f"{p} {n}" for p, n in f.levels(c).items())
            self.tell(f"  {c.name}, {gamedata.kind(c.unit.kind).name}, in {self.place(c.unit.province)}: {brief.order_words(c)}"
                      + (f"; leads {self._kinds([c])}" if f.army(c) else "") + (f"; {magic}" if magic else ""))

    def _all_news(self) -> None:
        said = [_clean(n.text) for n in self.view.news if n.sort != 5]
        self.tell(*(f"  {t}" for t in said or ["Nothing happened that anyone told you about."]))

    def _blows(self) -> None:
        if not self.battles:
            self.tell("No battles were fought last month.")
        for b in self.battles:
            self.tell(*report(b, self.nations).split("\n"), "")

    def _orders(self) -> None:
        self.tell("Ordered by you this month:" if self.given else "Ordered last month:",
                  *(f"  {json.dumps(a, ensure_ascii=False)}" for a in self.given or self.written or ["nothing yet"]))
