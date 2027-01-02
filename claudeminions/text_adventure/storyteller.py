"""The storyteller. People come with what the month brings (see scenes.py), and each answer becomes real orders.

    tale = Tale(Path("out/adventures"), Path("out/Forge_Test"))
    page = tale.begin()             # {"lines": [...], "choices": [...], "status": {...}}
    page = tale.say("1")            # a choice by number, or words such as "attack Mirwood"

Nothing here is simulated. Orders go through `plain_orders.apply`, the game itself hosts the month, and what is told
afterwards comes from the game's own messages and battle log.
"""
from __future__ import annotations

import json
import random
import re
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from ..battles.battle_film import film
from ..battles.battle_log import Battle, read_battles, report
from ..battles.battle_recorder import Recording
from ..battles.recorded_film import attach
from ..bot.bot_player import cast
from ..bot.decisions import remembered_garrisons, research
from ..bot.decisions.month import Month
from ..bot.decisions.temperament import STEWARD, TEMPERS, Temper
from ..bot.questions import commander_skills, recruitable_units, situation
from ..dominions import game_tables, plain_orders
from ..dominions.hosted_game import RECORD, Ground, Match, MatchError, write_whole
from ..dominions.order_file import SCHOOLS, OrderError
from ..map_maker.world import land_value
from . import kept_battles, order_desk, painted_map, scenes
from .scenes import URGENT, Choice, Scene

PEOPLES = {60: "smiths in black steel, slow and hard to kill",
           73: "a jungle empire that pays its gods in blood",
           80: "giants from the frozen north, few but huge",
           61: "crusaders, inquisitors and fire",
           57: "knights, longbows and singing witches",
           71: "winged folk of the high mountains"}
LEVELS = {"easy": "The other gods are half asleep.", "normal": "The other gods are awake.", "mighty": "The other gods are furious."}
SEASONS = ("early spring", "spring", "late spring", "early summer", "summer", "late summer",
           "early autumn", "autumn", "late autumn", "early winter", "winter", "late winter")
GRAVE = {"Gold": 100, "Unrest": 15, "Population": 300, "Tax": 25, "Dominion": 5}       # an event at least this big gets a line of its own

STALE = 12                  # months before the same sort of event is worth telling again


@dataclass(frozen=True)
class Course:
    doing: str                                          # while it lasts
    offer: str                                          # as a choice
    reply: str
    temper: Temper


REALM = replace(STEWARD, only_provoked=True)             # the player picks the wars
COURSES = {
    "balance": Course("a steady hand on everything", "Keep everything in balance", "A little of everything, then.", REALM),
    "expand": Course("new land first", "Put new land first", "Every spare soldier is sent to the border.",
                     replace(REALM, nerve=1.1, mages=2, mercs=0.9)),
    "build": Course("forts and temples first", "Build up: forts, temples and mages", "Masons and scaffolding, everywhere.",
                    replace(REALM, nerve=1.5, mages=5, priests=3, defence=5)),
    "study": Course("the mages first", "Put the mages first", "The tower gets the gold, and the cook complains.",
                    replace(REALM, nerve=1.35, mages=9)),
    "guard": Course("safety first", "Guard what you have", "The gates are doubled, and the watch too.",
                    replace(REALM, nerve=1.7, separate=False, defence=15)),
    "war": Course("the war first", "Put the war first", "The smiths work through the night.",
                  replace(REALM, nerve=1.15, spite=2.0, mercs=1.0))}
HELP = ("Your steward runs the realm. People come to you when something needs a god: pick a number, or type one of these.",
        "  end         leave the rest to the steward and let the month pass",
        "  take X      send the armies to take X next",
        "  first X     what comes first from now on: balance, expand, build, study, guard or war",
        "  study X     set your mages to a spell worth having, or to a school of magic",
        "  wait N      let up to N months pass, unless something happens",
        "  look        where you stand",
        "  map         the land you know, in words",
        "  army        your armies and commanders",
        "  news        every message of this month, small ones too",
        "  battles     the last battles, blow by blow",
        "  orders      the real orders that were given last month",
        "  attack X, hire N X      give an order yourself; the steward works around it",
        "  undo        forget what you ordered this month",
        "  menu        leave this tale, it is kept")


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
        self.queue: list[str] = []                      # matters still to come up this month: keys of scenes.find
        self.given: list[dict] = []                     # orders the player gave this month
        self.vetoed: set[str] = set()                   # what the steward would order and the player does not want: keys of desk.key
        self.thought, self.laid_out = None, None        # the steward's plans and the desk as they are now, kept by order_desk.py
        self.written: list[dict] = []                   # everything that was ordered last month
        self.waiting = False                            # more months are to pass without a question
        self.alarm = False                              # something happened that should not be slept through
        self.battles: list[Battle] = []
        self.picked = 60
        self.nations = {n: row["name"] for n, row in land_value.nations().items()}

    # talking

    def tell(self, *lines: str, kind: str = "") -> None:
        self.out += [{"kind": kind, "text": line} for line in lines]

    def page(self) -> dict:
        lines, self.out = self.out, []
        return {"lines": lines, "choices": [c.label for c in self.scene.choices] if self.scene else [], "status": self.status(),
                "map": painted_map.known(self.view, self.match.folder / "maps" / self.match.about["map"], self.mind.get("aim", 0)) if self.view else None}

    def status(self) -> dict | None:
        if not self.view:
            return None
        f = self.view.orders
        return {"nation": situation.nation_name(f.nation), "month": f.turn, "gold": f.gold, "provinces": len(self.view.mine),
                "soldiers": sum(len(f.army(c)) for c in f.commanders) + sum(len(situation.idle_troops(self.view, n)) for n in self.view.mine),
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
        except (plain_orders.BadAction, OrderError, MatchError) as exc:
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
        results = plain_orders.apply(self.view, orders)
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
            choices.append(Choice(f"Go on with {situation.nation_name(about['seats'][0])}, month {told.get('month', 1)}",
                                  then=lambda save=save: self._open(save)))
        choices.append(Choice("Begin a new tale", then=self._peoples))
        self.scene = Scene([], choices)

    def _peoples(self) -> None:
        self.tell("", "Who will worship you?", kind="")

        def choose(n):
            self.picked = n
            self._levels()
        self.scene = Scene([], [Choice(f"{situation.nation_name(n)}: {what}", then=lambda n=n: choose(n)) for n, what in PEOPLES.items()])
        self.tell("(Or type the name of any other people of the Middle Ages.)", kind="quiet")

    def _levels(self) -> None:
        self.tell("", f"{situation.nation_name(self.picked)} it is. How do the other gods feel about that?")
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
        self.tell("", f"You open your eyes in {view.names.get(view.home, 'a city')}. The people of {situation.nation_name(self.picked)} are "
                  f"kneeling. They call you {view.gods.get(self.picked, 'Lord')}.")
        minds = self.match.about["bots"]
        self.tell("Travellers tell of the others who want the throne:")
        for n, god in sorted(view.gods.items()):
            if n != self.picked:
                rumour = TEMPERS[minds[str(n)]["temper"]].about if str(n) in minds else "keeps their own counsel"
                self.tell(f"  {god} of {situation.nation_name(n)}, who {rumour}.")
        self._month()
        self._go()

    def _open(self, save: Path) -> None:
        self.match, self.memory = Match.open(save), self._memory(save)
        self.battles = []
        self._last_battles()
        self.tell("", "You remember where you were.")
        self.match.about.pop("saved", None)             # the month is taken up from its start
        self._month()
        self._go()

    @staticmethod
    def _memory(folder: Path) -> dict:
        file = folder / "tale.json"
        return json.loads(file.read_text("utf-8")) if file.exists() else {}

    def _remember(self) -> None:
        self.memory["month"] = self.view.orders.turn
        write_whole(self.match.folder / "tale.json", json.dumps(self.memory, indent=1))

    keep = _remember

    def _last_battles(self) -> None:
        """A tale from before battles were kept, or kept less of them, still has the log of its last month."""
        folder = self.match.folder
        if not (folder / "log.txt").exists():
            return
        try:
            view = self.match.view()
            if kept_battles.fresh(folder, view.orders.turn - 1):
                return
            found = read_battles((folder / "log.txt").read_text("utf-8", "replace"), self.match.ground.names, self.match.turn_file().read_bytes(), {})
            if (folder / RECORD).exists():
                attach(found, Recording.load(folder / RECORD))
            me = view.orders.nation
            self._keep_battles([b for b in found if me in b.sides], me, view.orders.turn - 1)
        except (OrderError, OSError):
            pass

    def _keep_battles(self, battles: list[Battle], me: int, month: int) -> None:
        films = []
        for b in battles:
            try:
                films.append(film(b))
            except (LookupError, ValueError, TypeError):        # a battle told in an unknown way still has its numbers
                films.append(None)
        kept_battles.keep(self.match.folder, month, [kept_battles.data(b, me, self.nations) for b in battles], films)

    # the desk: every order of the month, before it is sent

    def redo(self) -> str:
        """Start the month's orders afresh with those the player gave. What was refused first, or nothing."""
        self.match.about.pop("saved", None)
        self.view = self.match.view()
        remembered_garrisons.GARRISONS(Month(self.view, memory=self.mind))
        results = plain_orders.apply(self.view, self.given)
        self.given = [r["do"] for r in results if r["ok"]]
        if self.given:
            self.match.save(self.view)
        return next((r["said"] for r in results if not r["ok"]), "")

    def desk(self, op: str = "", data: dict | None = None) -> dict:
        if not self.view:
            raise plain_orders.BadAction("There is no tale open. Begin one first.")
        if op:
            order_desk.change(self, op, data or {})
        return {"desk": order_desk.page(self), "status": self.status()}

    def options(self, who: int) -> dict:
        if not self.view:
            raise plain_orders.BadAction("There is no tale open. Begin one first.")
        return order_desk.options(self, who)

    def fights(self, month: int | None = None) -> dict:
        return kept_battles.read(self.match.folder, month) if self.match and self.view else {"months": [], "month": None, "battles": []}

    # a month

    def _month(self, news: bool = True) -> None:
        self.view = self.match.view()
        f = self.view.orders
        self.given, self.vetoed = [], set()
        self.memory.setdefault("plan", "balance")
        self.memory.setdefault("steward", {})
        remembered_garrisons.GARRISONS(Month(self.view, memory=self.mind))
        if self.mind.get("aim") in self.view.mine or f.turn - self.memory.get("aimed", f.turn) > 5:
            self.mind.pop("aim", None)                  # done, or there was no way to do it
            self.mind.pop("bold", None)
        year, season = (f.turn - 1) // 12 + 1, SEASONS[(f.turn - 1) % 12]
        self.tell("", f"Month {f.turn}, {season}, year {year}", kind="head")
        if news and f.turn > 1:
            self._news()
        self._remember()
        self.scene, self.queue = None, self._plan()

    @property
    def mind(self) -> dict:
        """What the steward remembers."""
        return self.memory["steward"]

    def _news(self) -> None:
        """Only what matters by itself gets a line, and nothing is told twice. The rest is left to `news`."""
        told, learned, turn = [], {}, getattr(getattr(self.view, "orders", None), "turn", 0)
        heard = getattr(self, "memory", {}).setdefault("heard", {})             # the opening of an event -> when it was last told
        for n in self.view.news:
            text = _clean(n.text)
            if n.sort in (0, 20) and n.sender > 4:
                if "the head of our herald" in text:
                    told.append((0, "bad", f"{self.folk(n.sender)} sent back the head of our herald. They do not want peace."))
                elif n.sort == 0:
                    told.append((0, "letter", f"{self.folk(n.sender)} writes: {re.sub(r"^A messenger has arrived from [^.]+[.] *", "", _clean(n.text, 180))}"))
            elif n.sort == 21:
                told.append((0, "bad", f"{self.folk(n.sender)} has declared war on you."))
                self.alarm = True
            elif n.sort == 7 and (m := re.search(r"Construction|Conjuration|Alteration|Evocation|Enchantment|Thaumaturgy|Blood", text)):
                level = re.search(r"to level (\d+)", text)
                learned[m[0]] = max(learned.get(m[0], 0), int(level[1]) if level else 0)
            elif n.sort == 1 and text.startswith("The construction of"):
                told.append((1, "good", text))
            elif n.sort == 1 and (m := re.match(r"An unexpected event has occured in (.+?)\. (.+?)(?: \((.+)\))?$", text)):
                effects = [(e[1].strip(), int(e[2].replace("+-", "-").replace(" ", ""))) for e in re.finditer(r"([A-Z][A-Za-z ]+?) ([+-]+\s?\d+)", m[3] or "")]
                if any(abs(amount) >= GRAVE.get(what, 10 ** 9) for what, amount in effects):
                    story = m[2].split(". ")[0].rstrip(".")
                    opening = " ".join(story.split()[:5])
                    if turn - heard.get(opening, -99) >= STALE:         # the tenth festival is not a story any more
                        heard[opening] = turn
                        told.append((1, "event", f"{m[1]}: {story} ({m[3].replace('+-', '-')})."))
        if learned:
            told.append((2, "good", f"Your mages have mastered {' and '.join(f'{s} {n}' if n else s for s, n in learned.items())}."))
        told = sorted(dict.fromkeys(told), key=lambda x: x[0])
        for _, kind, text in told[:4]:
            self.tell(text, kind=kind)

    def place(self, n: int) -> str:
        return self.view.names.get(n) or f"province {n}"

    def folk(self, n: int | None) -> str:
        return "free tribes" if n == 0 else "someone unknown" if n is None else situation.nation_name(n)

    # what comes up

    def _plan(self) -> list[str]:
        """Who comes to you this month. What cannot wait always does. Of the rest it is none, one, or a few, and not the same as lately."""
        f, asked, found = self.view.orders, self.memory.setdefault("asked", {}), scenes.find(self)
        dice = random.Random(f"{self.match.about.get('tale')} {f.turn}")
        out = sorted((k for k, s in found.items() if s.weight >= URGENT), key=lambda k: -found[k].weight)[:3]
        self.alarm = self.alarm or bool(out)
        if self.waiting:
            return out

        def rested(key: str) -> bool:                   # an answer from this very month does not count: it was undone
            last = asked.get(key.split()[0], -99)
            return last == f.turn or f.turn - last >= found[key].every
        rest = {k: s.weight for k, s in found.items() if 0 < s.weight < URGENT and rested(k)}
        many = max(0, dice.choices((0, 1, 2, 3), (15, 45, 30, 10))[0] - len(out))
        if not out and not many and self.memory.get("quiet", 0) >= 1:
            many = 1                                    # two silent months in a row are enough
        while rest and many and f.turn > 1:
            key = dice.choices(list(rest), list(rest.values()))[0]
            out.append(key)
            many -= 1
            rest = {k: w for k, w in rest.items() if k.split()[0] != key.split()[0]}
        if not out and self.memory.get("quiet", 0) >= 1:
            out = ["evening"]
        self.memory["quiet"] = 0 if out else self.memory.get("quiet", 0) + 1
        return out

    def _go(self) -> None:
        """On to the next matter, or through the months in which there is none."""
        while self.view:
            while self.queue:
                key = self.queue.pop(0)
                scene = scenes.find(self).get(key)      # looked at again: an earlier answer may have settled it
                if scene:
                    self.memory["asked"][key.split()[0]] = self.view.orders.turn
                    self.scene = Scene(scene.lines, [replace(c, then=lambda c=c: self._answered(c)) for c in scene.choices])
                    self.tell("", *scene.lines)
                    return
            self._pass()

    def _answered(self, choice: Choice) -> None:
        self.scene = None
        if choice.then:
            choice.then()
        self._go()

    # what an answer can change

    def reply(self, course: str) -> str:
        return COURSES[course].reply

    def course(self) -> str:
        """What comes first now: something for a while, or else the plan."""
        if self.view.orders.turn <= self.memory.get("until", 0):
            return self.memory["course"]
        return self.memory.get("plan", "balance")

    def plan(self, course: str) -> None:
        self.memory.update(plan=course, until=0)

    def lean(self, course: str, months: int) -> None:
        self.memory.update(course=course, until=self.view.orders.turn + months - 1)

    def aim(self, land: int, war: bool = False, bold: bool = False) -> None:
        """Where the armies go next. *bold*: now, at the odds the player was told, and not when the steward likes them."""
        self.mind.update(aim=land, bold=land if bold else 0)
        self.memory["aimed"] = self.view.orders.turn
        holder = self.view.holders.get(land) or 0
        if war and holder > 4:
            self.war(holder)

    def war(self, n: int) -> None:
        if n not in self.mind.setdefault("foes", []):
            self.mind["foes"].append(n)
            self.memory.setdefault("wars", {})[str(n)] = self.view.orders.turn
        if self.view.treaties.get(n, 0) < 0:
            self._order([{"do": "declare war", "nation": n}], quiet=True)
        self.lean("war", 6)

    def friend(self, n: int) -> None:
        if n in self.mind.get("foes", []):
            self.mind["foes"].remove(n)
        self.memory.get("wars", {}).pop(str(n), None)
        self.memory[f"friend {n}"] = self.view.orders.turn
        if self.view.holders.get(self.mind.get("aim", 0)) == n:
            self.mind.pop("aim")

    def _again(self) -> None:
        self.match.about.pop("saved", None)
        self.memory = self._memory(self.match.folder)
        self.tell("", "You throw your orders into the fire.")
        self._month(news=False)
        self._go()

    # the month passes

    def _end(self) -> None:
        self._pass()
        self._go()

    def _wait(self, months: int) -> None:
        for left in range(months - 1, -1, -1):
            self.waiting = left > 0
            self._pass()
            if self.alarm or not self.view:
                break
        self.waiting = False
        self._go()

    def _pass(self) -> None:
        self.alarm, self.scene, self.queue = False, None, []
        self.memory["levels"] = dict(self.view.orders.research)
        month = order_desk.draft(self, self.mind)
        bot, self.view = month.bot, month.view
        self.written = [r["do"] for r in month.rows if r["ok"] and not r["off"]]
        self._deeds(self.written)
        works = {n for n in self.view.mine if self.view.reports[n].building}
        if self.mind.pop("road", 0) == self.view.orders.turn:
            self.tell(f"The army is on the road to {self.place(self.mind['bold'])}.", kind="quiet")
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
        self._keep_battles(done.battles, me, view.orders.turn - 1)
        for n in sorted(view.mine):
            now = view.reports[n]
            if n in works and not now.building and now.fort:
                self.tell(f"The fort in {self.place(n)} is finished. It can now train mages and soldiers of our own.", kind="good")
            elif now.building and n not in works:
                self.tell(f"Masons are at work on a fort in {self.place(n)}. It takes some months.", kind="good")
        gained, lost = view.mine - before, before - view.mine
        self.memory["lost"] = sorted(lost)
        for b in done.battles:
            self._fight(b, me, b.province in gained, b.province in lost)
        fought = {b.province for b in done.battles}
        if self.mind.get("bold") in fought:
            self.mind.pop("bold")                       # it was tried
        who, land = self.memory.pop("dared", ("", 0))
        if land in gained:
            self.tell(f"{who} does not say \"I told you so\". It is visible, though.")
        elif land in fought:
            alive = who in {c.name for c in view.orders.commanders}
            self.tell(f"{who} comes back with fewer friends, and no speech." if alive else f"{who} does not come back.")
        for n in sorted(gained - fought):
            self.tell(f"{view.names.get(n, n)} is yours without a fight.", kind="good")
        for n in sorted(lost - fought):
            self.tell(f"{view.names.get(n, n)} is lost.", kind="bad")
        if lost:
            self.alarm = True
        self._month()

    def _deeds(self, orders: list[dict]) -> None:
        """The steward's month in one line. Recruiting goes on every month, so only the Orders page has it."""
        others = []
        marches: dict[int, int] = {}
        for a in orders:
            if a["do"] == "move" and a["to"] not in self.view.mine:
                c = next((c for c in self.view.orders.commanders if c.number == a["who"]), None)
                marches[a["to"]] = marches.get(a["to"], 0) + (len(self.view.orders.army(c)) if c else 0)
            elif a["do"] in ("build temple", "build lab"):          # forts are told about when the masons are there
                others.append(f"a {a['do'].split()[1]} is begun")
            elif a["do"] == "become prophet":
                others.append("a prophet is named")
            elif a["do"] == "claim throne":
                others.append("a throne is claimed")
        parts = [f"{men} soldiers march on {self.place(n)}" for n, men in marches.items()]
        parts += dict.fromkeys(others)
        if parts:
            told = "; ".join(parts) + "."
            self.tell(told[0].upper() + told[1:], kind="quiet")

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
            found = [n for n in self.nations if self.nations[n].lower() == words.lower() and game_tables.nation(n).era == 2]
            if found and (land_value.nations()[found[0]].get("home", "land") == "land"):
                self.picked = found[0]
                self._levels()
                return True
            return bool(found) and not self.tell("That people lives under the sea, where this tale does not go.", kind="quiet")
        simple = {"look": self._look, "l": self._look, "map": self._map, "army": self._army, "news": self._all_news, "battles": self._blows,
                  "battle": self._blows, "orders": self._orders, "undo": self._again, "end": self._end, "menu": self._menu}
        if verb in simple and not rest:
            simple[verb]()
            return True
        if verb == "attack" and rest:
            self._attack(rest)
        elif verb == "take" and rest:
            land = self._find(rest)
            if land in self.view.mine:
                raise plain_orders.BadAction(f"{self.place(land)} is already yours.")
            holder = self.view.holders.get(land) or 0
            if holder > 4 and holder not in self.mind.setdefault("foes", []):
                raise plain_orders.BadAction(f"{self.place(land)} belongs to {self.folk(holder)}. That means war: choose that first.")
            self.aim(land)
            self._remember()
            self.tell(f"The armies will make for {self.place(land)} as soon as they can win there.")
        elif verb == "first" and rest.lower() in COURSES:
            self.plan(rest.lower())
            self._remember()
            self.tell(COURSES[rest.lower()].reply)
        elif verb == "wait" and rest.isdigit() and 1 <= int(rest) <= 12:
            self._wait(int(rest))
        elif verb == "hire" and (m := re.fullmatch(r"(\d{1,3})\s+(.+)", rest)):
            self._hire(int(m[1]), m[2])
        elif verb == "study" and rest:
            goal = next((g for g in research.goals(self.view) if g.name.lower().startswith(rest.lower())), None)
            school = goal.school if goal else next((s for s in SCHOOLS if s.lower().startswith(rest.lower())), rest)
            if self._order([{"do": "study", "schools": research.queue(self.view, goal.school, goal.level) if goal else [school]}]):
                level = goal.level if goal else self.view.orders.research[school] + 1
                self.mind["goal"] = [goal.name if goal else "", school, level]          # the steward works towards the same
        else:
            return False
        return True

    def _find(self, name: str) -> int:
        """A province by name, a part of it is enough."""
        name = name.lower().removeprefix("the ")
        found = [n for n in set(self.view.reports) | set(self.view.names) if name in self.view.names.get(n, "").lower()]
        exact = [n for n in found if self.view.names[n].lower().removeprefix("the ") == name]
        if len(exact or found) != 1:
            raise plain_orders.BadAction(f"I know {len(found)} places like that. Type map to see them." if found else "I know no such place. Type map.")
        return (exact or found)[0]

    def _attack(self, name: str) -> None:
        land = self._find(name)
        team = next((t for t in commander_skills.armies(self.view, 1) if land in self.view.near(t[0].unit.province)), None)
        if not team:
            raise plain_orders.BadAction(f"No army stands next to {self.place(land)} with an open road there.")
        self._order([{"do": "move", "who": c.number, "to": land} for c in team])

    def _hire(self, count: int, name: str) -> None:
        home = self.view.home
        if home not in self.view.mine:
            raise plain_orders.BadAction("You have lost your capital.")
        can = recruitable_units.hiring(self.view, home)
        singular = name.lower().removesuffix("s")
        for part in ("troops", "commanders"):
            if kind := next((k for k in can[part] if singular in game_tables.kind(k).name.lower()), None):
                self._order([{"do": "hire", "at": home, part: {str(kind): count}}])
                return
        raise plain_orders.BadAction("Nobody like that lives here. You can hire: "
                              + ", ".join(dict.fromkeys(game_tables.kind(k).name for part in can.values() for k in part)) + ".")

    def _look(self) -> None:
        f = self.view.orders
        self.tell(f"You are {self.view.gods.get(f.nation)}, god of {situation.nation_name(f.nation)}. It is month {f.turn}. "
                  f"You hold {_plural(len(self.view.mine), 'province')}, {f.gold} gold and {situation.bill({p: n for p, n in f.gems.items() if n})} gems.")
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
        return f"a fort going up, month {now.months or 1} of the work" if now.building else (situation.FORTS[now.fort] if now.fort < len(situation.FORTS) else "fort") if now.fort else ""

    def _kinds(self, team: list) -> str:
        names = Counter(game_tables.kind(u.kind).name for c in team for u in self.view.orders.army(c))
        return ", ".join(f"{n} {name}" for name, n in names.most_common(4))

    def _army(self) -> None:
        f = self.view.orders
        for c in f.commanders:
            magic = ", ".join(f"{p} {n}" for p, n in f.levels(c).items())
            self.tell(f"  {c.name}, {game_tables.kind(c.unit.kind).name}, in {self.place(c.unit.province)}: {situation.order_words(c)}"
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
