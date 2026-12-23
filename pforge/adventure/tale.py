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
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..core import economy
from ..players import brief, codes, gamedata, steward
from ..players.battle import Battle, report
from ..players.bots import TEMPERS, cast
from ..players.match import Ground, Match, MatchError
from ..players.orders import FORT_GOLD, SCHOOLS, Commander, OrderError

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
HELP = ("Pick a number, or type one of these:",
        "  look       the month so far and where you stand",
        "  map        the land you know, and who holds it",
        "  army       your armies and commanders",
        "  news       this month's messages again",
        "  battles    the last battles, blow by blow",
        "  attack X   send the nearest army against X",
        "  hire N X   hire N of a kind of soldier at home",
        "  study X    set your mages to a school of magic",
        "  orders     the real orders I have written so far",
        "  undo       tear up this month's orders and start it again",
        "  end        let the month pass now",
        "  menu       leave this tale, it is kept")


@dataclass
class Choice:
    label: str
    orders: list[dict] = field(default_factory=list)
    reply: str = ""                                     # said when the orders went through
    then: Callable[[], None] | None = None              # anything the tale has to remember
    leave: bool = False                                 # do not come back to this scene


@dataclass
class Scene:
    lines: list[str]
    choices: list[Choice]
    again: str = ""                                     # the name of a scene to return to afterwards


def _clean(text: str, most: int = 0) -> str:
    """One of the game's messages on one line. Its notes on effects go in brackets, and long ones end after a sentence."""
    told, *effects = re.split(r"\s*##EFF\s*", " ".join(re.sub(r"\s*\[[^\]]*\]\s*$", "", text).split()))
    if most and len(told) > most:
        told = told[:most].rpartition(". ")[0] + ". ..." if ". " in told[:most] else told[:most].rpartition(" ")[0] + " ..."
    return told + (f" ({'; '.join(effects)})" if effects else "")


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 or word.endswith(("men", "fantry", "folk")) else "s")


class Tale:
    ORDER = ("peace", "throne", "prophet", "war", "purse", "magic", "envoy", "seal")

    def __init__(self, folder: Path, map_dir: Path):
        self.folder, self.map_dir = Path(folder), Path(map_dir)
        self.match: Match | None = None
        self.view = None
        self.out: list[dict] = []                       # lines not yet shown: {"kind", "text"}
        self.scene: Scene | None = None
        self.left: list[str] = []                       # scenes still to come this month
        self.given: list[dict] = []                     # orders of this month, as they were given
        self.battles: list[Battle] = []
        self.picked = 60
        self.nations = {n: row["name"] for n, row in economy.nations().items()}

    # talking

    def tell(self, *lines: str, kind: str = "") -> None:
        self.out += [{"kind": kind, "text": line} for line in lines]

    def page(self) -> dict:
        lines, self.out = self.out, []
        return {"lines": lines, "choices": [c.label for c in self.scene.choices] if self.scene else [], "status": self.status()}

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
        choice, again = self.scene.choices[n - 1], self.scene.again
        if choice.orders and not self._order(choice.orders, bool(choice.reply)):
            return                                      # it was refused: the scene stays open
        if choice.reply:
            self.tell(choice.reply)
        if again and not choice.leave:
            self.left.insert(0, again)
        scene = self.scene
        if choice.then:
            choice.then()
        if self.scene is scene:
            self._next()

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
        self.given, self.left = [], list(self.ORDER)
        self._remember()
        year, season = (f.turn - 1) // 12 + 1, SEASONS[(f.turn - 1) % 12]
        self.tell("", f"Month {f.turn}, {season}, year {year}", kind="head")
        if news:
            self._news()
        mine = len(self.view.mine)
        self.tell(f"You hold {_plural(mine, 'province')} and {f.gold} gold.")
        grown = len(brief.idle_troops(self.view, self.view.home)) if self.view.home in self.view.mine else 0
        if orders := steward.muster(self.view):
            if self._order(orders, True) and grown:
                self.tell(f"{_plural(grown, 'new soldier')} answered the call and fell in line.")
        if not f.study_plan:
            self._order([{"do": "study", "schools": [s for s in ("Construction", "Evocation", "Conjuration") if f.research[s] < 9] or
                          [next(s for s in SCHOOLS if f.research[s] < 9)]}], True)
        wandered = self.memory.setdefault("wandered", {})
        house = steward.household(self.view, wandered)
        if house:
            self._order(house, True)
            for a in house:
                if a["do"] == "sneak":
                    wandered[str(a["to"])] = f.turn
        self._next()

    def _news(self) -> None:
        kinds = {1: "event", 2: "event", 0: "letter", 7: "event", 20: "letter", 21: "bad"}
        shown = [n for n in self.view.news if n.sort in kinds]
        for n in shown[:9]:
            self.tell(_clean(n.text, 420), kind=kinds[n.sort])
        if len(shown) > 9:
            self.tell(f"There are {len(shown) - 9} more messages. Type news to read them all.", kind="quiet")

    def _next(self) -> None:
        """The next scene that has anything to ask."""
        while self.left:
            name = self.left.pop(0)
            if scene := getattr(self, f"_scene_{name}")():
                self.tell("", *scene.lines)
                self.scene = scene
                return
        self._pass()

    def place(self, n: int) -> str:
        return self.view.names.get(n) or f"province {n}"

    def folk(self, n: int | None) -> str:
        return "free tribes" if n == 0 else "someone unknown" if n is None else brief.nation_name(n)

    # the scenes

    def _scene_peace(self) -> Scene | None:
        answered = {a["nation"] for a in self.given if a["do"] == "answer peace"}
        offers = [n for n in brief.offers(self.view) if n not in answered]
        if not offers:
            return None
        n = offers[0]
        name = self.folk(n)
        return Scene([f"A herald from {name} waits in the hall. {self.view.gods.get(n, 'Their god')} offers peace."], [
            Choice("Accept", [{"do": "answer peace", "nation": n, "yes": True}], f"The herald bows. There will be peace with {name}."),
            Choice("Send the herald away", [{"do": "answer peace", "nation": n, "yes": False}], "The herald leaves without a word.")],
            "peace")

    def _scene_throne(self) -> Scene | None:
        f = self.view.orders
        for c in f.commanders:
            now = self.view.reports.get(c.unit.province)
            if c.unit.province in self.view.mine and now.throne and f.levels(c).get("holy", 0) >= 3 \
                    and str(c.unit.province) not in self.memory.get("claimed", []):
                here = c.unit.province

                def claimed(here=here):
                    self.memory.setdefault("claimed", []).append(str(here))
                return Scene([f"{c.name} stands before an ancient throne in {self.place(here)}. It hums."], [
                    Choice("Claim it in your name", [{"do": "claim throne", "who": c.number}], f"{c.name} kneels, and the throne answers.", claimed),
                    Choice("Leave it for now")])
        return None

    def _scene_prophet(self) -> Scene | None:
        f = self.view.orders
        if f.turn < 2 or self.memory.get("prophet") in {c.number for c in f.commanders}:
            return None
        fit = [c for c in f.commanders if c.unit.province in self.view.mine and c.name != self.view.gods.get(f.nation)
               and not gamedata.kind(c.unit.kind).mage]
        if not fit or self.memory.get("asked prophet", -9) > f.turn - 6:
            return None
        self.memory["asked prophet"] = f.turn
        fit = sorted(fit, key=lambda c: -len(f.army(c)))[:3]

        def chosen(c):
            self.memory["prophet"] = c.number
        return Scene(["The people want a prophet, someone to speak with your voice."],
                     [Choice(f"{c.name}, {gamedata.kind(c.unit.kind).name}" + (f", who leads {len(f.army(c))} soldiers" if f.army(c) else ""),
                             [{"do": "become prophet", "who": c.number}],
                             f"{c.name} hears you, and will never sleep well again.", lambda c=c: chosen(c)) for c in fit]
                     + [Choice("Nobody is worthy yet")])

    def _scene_war(self) -> Scene | None:
        f = self.view.orders
        busy = {a["who"] for a in self.given if a["do"] in ("move", "become prophet", "claim throne", "build fort", "storm", "defend")}
        for team in steward.armies(self.view):
            team = [c for c in team if c.number not in busy]
            if not team:
                continue
            here, men = team[0].unit.province, sum(len(f.army(c)) for c in team)
            who = " and ".join(c.name for c in team[:3])
            each = lambda do, **more: [{"do": do, "who": c.number, **more} for c in team]           # noqa: E731
            if not f.why_not(team[0], codes.STORM):
                return Scene([f"{who} and {men} soldiers stand under the walls of {self.place(here)}. The gates are shut."], [
                    Choice("Storm the walls", each("storm"), "The ladders are ready. At dawn they go up."),
                    Choice("Wait them out", each("defend"), "Nobody gets in. Nobody gets out.")], "war")
            found = steward.targets(self.view, team, self.memory.get("guard", {}))
            choices = []
            for t in self._varied(found):
                gone = f", held by {self.folk(t.holder)}" if t.holder != 0 else ""
                label = f"Attack {self.place(t.land)}{gone}: {steward.odds_words(t.odds, t.sure)}"
                label += f" (about {t.foes} defenders)" if t.sure and str(t.land) not in self.memory.get("guard", {}) else ""
                label += ". There is a throne" if t.throne else ""
                choices.append(Choice(label, each("move", to=t.land), f"{who} march{'es' if len(team) == 1 else ''} on {self.place(t.land)}."))
            step = steward.front(self.view, here)
            if not found and step:
                choices.append(Choice(f"March to {self.place(step)}, towards the border", each("move", to=step), "The column sets out."))
            home = self.view.home
            if here != home and here in self.view.mine and home in self.view.mine and (way := self.view.paths(home).get(here)):
                waiting = len(brief.idle_troops(self.view, home)) + len(f.provinces[home].troops)
                more = f" to meet {waiting} new soldiers" if waiting else ""
                choices.append(Choice(f"Turn back towards {self.place(home)}{more}", each("move", to=way[1]), "They turn for home."))
            choices.append(Choice("Stay and guard", each("defend"), "They dig in."))
            leaders = "stands" if len(team) == 1 else "stand"
            return Scene([f"{who} {leaders} in {self.place(here)} with {men} soldiers: {self._kinds(team)}."
                          + (" Every road out is closed or peaceful this month." if not found else " Where to?")], choices, "war")
        return None

    @staticmethod
    def _varied(found: list[steward.Target]) -> list[steward.Target]:
        """At most three targets: the easiest, then a throne or a rival's land, then the next easiest."""
        special = next((t for t in found[1:] if t.throne or (t.holder or 0) > 4), None)
        out = found[:1] + ([special] if special else [])
        return (out + [t for t in found if t not in out])[:3]

    def _kinds(self, team: list[Commander]) -> str:
        names = Counter(gamedata.kind(u.kind).name for c in team for u in self.view.orders.army(c))
        return ", ".join(f"{n} {name}" for name, n in names.most_common(4))

    def _scene_purse(self) -> Scene | None:
        f, home = self.view.orders, self.view.home
        done = self.memory.get("bought", [0, 0])
        done = done if done[0] == f.turn else [f.turn, 0]
        if home not in self.view.mine or f.gold < 100 or done[1] >= 4:
            return None
        waiting = len(f.provinces[home].troops)
        heads = f.provinces[home].commanders
        choices: list[Choice] = []

        def spent():
            self.memory["bought"] = [f.turn, done[1] + 1]
        if waiting < 40:
            for kind, price in steward.soldiers(self.view, home):
                count = min(40 - waiting, 25 if price < 20 else 12, f.gold // price)
                if count >= 3:
                    k = gamedata.kind(kind)
                    gear = f", with {', '.join(k.gear[:3])}" if k.gear else ""
                    choices.append(Choice(f"Raise {count} {k.name}{gear} ({count * price} gold)",
                                          [{"do": "hire", "at": home, "troops": {str(kind): count}}],
                                          "The drums go round the villages.", spent))
        if not heads:
            if (lead := steward.leader(self.view, home)) and lead[1] <= f.gold:
                k = gamedata.kind(lead[0])
                choices.append(Choice(f"Hire a {k.name} who can lead {k.leads} soldiers ({lead[1]} gold)",
                                      [{"do": "hire", "at": home, "commanders": {str(lead[0]): 1}}], "A new banner is sewn.", spent))
            if wise := steward.mage(self.view, home, min(f.gold, 400)):
                k = gamedata.kind(wise[0])
                paths = ", ".join(f"{p} {n}" for p, n in k.levels.items() if p != "holy") or "magic of a random kind"
                choices.append(Choice(f"Invite a {k.name}, a mage of {paths} ({wise[1]} gold)",
                                      [{"do": "hire", "at": home, "commanders": {str(wise[0]): 1}}], "A light goes on in the tower.", spent))
            eyes = steward.scout(self.view, home)
            if eyes and eyes[1] <= f.gold and not any(gamedata.kind(c.unit.kind).stealthy for c in f.commanders):
                choices.append(Choice(f"Hire a {gamedata.kind(eyes[0]).name} to look around ({eyes[1]} gold)",
                                      [{"do": "hire", "at": home, "commanders": {str(eyes[0]): 1}}], "Someone you will not notice joins you.", spent))
        weak = [n for n in sorted(self.view.mine) if self.view.reports[n].fort_holder == f.nation and f.facts(n)["defence"] < 10
                and (self.view.reports[n].population or 0) >= 200 and any(m not in self.view.mine for m in self.view.near(n))][:3]
        bill = sum(sum(range(max(2, f.facts(n)["defence"] + 1), 11)) for n in weak)
        if weak and bill <= f.gold:
            choices.append(Choice(f"Arm the villagers on the border: {', '.join(map(self.place, weak))} ({bill} gold)",
                                  [{"do": "raise defence", "at": n, "level": 10} for n in weak], "Pitchforks are handed out.", spent))
        free = [c for c in self.view.companies if c.employer < 0 and c.troop and c.troops and c.number not in f.bids]
        if free:
            best = max(free, key=lambda c: c.troops * steward.worth(c.troop))
            price = int(best.troops * max(9, gamedata.gold(best.troop)))
            if price <= f.gold:
                choices.append(Choice(f"Bid for {best.name}, {best.troops} {gamedata.kind(best.troop).name} for hire ({price} gold)",
                                      [{"do": "bid", "company": best.number, "gold": price, "at": home}], "The purse is on the table.", spent))
        moving = {a["who"] for a in self.given if a["do"] in ("move", "become prophet", "claim throne")}
        if f.gold >= FORT_GOLD and not any(self.view.reports[n].building for n in self.view.mine):
            for c in f.commanders:
                now = self.view.reports.get(c.unit.province)
                if c.unit.province in self.view.mine and c.number not in moving and not now.fort and now.fort_holder == f.nation \
                        and c.name != self.view.gods.get(f.nation):
                    choices.append(Choice(f"Have {c.name} build a fort in {self.place(c.unit.province)} ({FORT_GOLD} gold, takes months)",
                                          [{"do": "build fort", "who": c.number}], "The first stones are laid.", spent))
                    break
        if not choices:
            return None
        queue = f" {waiting} soldiers are already training." if waiting else ""
        return Scene([f"The treasurer opens the chest: {f.gold} gold.{queue}" if not done[1] else f"{f.gold} gold left.{queue}"],
                     choices[:5] + [Choice("Close the chest", leave=True)], "purse")

    def _scene_magic(self) -> Scene | None:
        f = self.view.orders
        mages = [c for c in f.commanders if c.unit.province in self.view.mine and not f.army(c)
                 and any(p != "holy" for p in f.levels(c))]
        if not mages:
            return None
        levels = dict(f.research)
        grown = [s for s, n in levels.items() if n > self.memory.get("levels", {}).get(s, 0)]
        spells = []
        for c in mages:
            can = {r["do"]: r for r in brief.commander_options(self.view, c)["can"]}
            spells += [(s, c) for s in can.get("cast", {}).get("spells", [])
                       if s["reach"] == 0 and gamedata.spell(s["id"]).effect in steward.SUMMONS]
        if not (grown or spells) and f.turn % 4 != 1:
            return None
        self.memory["levels"] = levels
        choices = []
        for s, c in sorted(spells, key=lambda x: -gamedata.spell(x[0]["id"]).level)[:2]:
            choices.append(Choice(f"Have {c.name} cast {s['name']} ({brief._bill(s['gems'])} gems)",
                                  [{"do": "cast", "who": c.number, "spell": s["id"]}], "Candles are lit, and the doors are barred."))
        searched = self.memory.setdefault("searched", {})
        for c in mages:
            here = c.unit.province
            if searched.get(str(here), 0) < 2 and not f.why_not(c, codes.SEARCH):
                def looked(here=here):
                    searched[str(here)] = searched.get(str(here), 0) + 1
                choices.append(Choice(f"Send {c.name} to search {self.place(here)} for places of power",
                                      [{"do": "search", "who": c.number}], f"{c.name} packs a lantern.", looked))
                break
        now = f.studying
        for school in [s for s in SCHOOLS if f.research[s] < 9 and s != now and (s != "Blood" or f.nation == 73)][:]:
            if len(choices) >= 4:
                break
            if school in ("Evocation", "Conjuration", "Construction", "Enchantment", "Alteration"):
                choices.append(Choice(f"Turn the mages to {school}, to {LORE[school]}", [{"do": "study", "schools": [school]}], "Old books are closed and others opened."))
        news = f"Your mages have reached {' and '.join(f'{s} {levels[s]}' for s in grown)}. " if grown and f.turn > 1 else ""
        return Scene([f"{news}The tower is studying {now}, to {LORE.get(now, 'learn')}."], choices + [Choice("Let them work")])

    def _scene_envoy(self) -> Scene | None:
        f, asked = self.view.orders, self.memory.setdefault("asked", {})
        met = [n for n in sorted({h for h in self.view.holders.values() if h and h > 4} - {f.nation})
               if self.view.treaties.get(n, 0) >= 0 and asked.get(str(n), -9) <= f.turn - 6 and n in brief.others(self.view)]
        if not met:
            return None
        n = met[0]
        asked[str(n)] = f.turn
        return Scene([f"Your borders touch the land of {self.folk(n)}, who follow {self.view.gods.get(n, 'another god')}."], [
            Choice("Offer them peace", [{"do": "offer peace", "nation": n}], "A herald rides out under a white flag."),
            Choice("Declare war", [{"do": "declare war", "nation": n}], "The herald carries a broken arrow."),
            Choice("Say nothing")], "envoy")

    def _scene_seal(self) -> Scene:
        return Scene(["The orders are written."], [Choice("Let the month pass", then=self._pass),
                                                   Choice("Tear them up and think again", then=self._again)])

    def _again(self) -> None:
        self.match.about.pop("saved", None)
        self.memory = self._memory(self.match.folder)
        self.tell("", "You throw the orders into the fire.")
        self._month(news=False)

    # the month passes

    def _pass(self) -> None:
        self.match.save(self.view)
        me, before = self.view.orders.nation, set(self.view.mine)
        self._remember()
        done = self.match.host()
        self.battles = done.battles
        if done.ended:
            self._finish(done.ended)
            return
        for b in done.battles:
            self._fight(b, me)
        for line, n in Counter(done.refused.get(me, [])).items():
            who = re.match(r"illegal (?:unit|com): (.+) in que", line)
            self.tell(f"{n} {who[1]} would not come, and the gold is back in the chest." if who
                      else f"One order could not be carried out: {line[:160]}", kind="quiet")
        for line in done.cheat:
            self.tell(f"The game objects: {line}", kind="bad")
        try:
            view = self.match.view()
        except OrderError:
            self._finish("Nobody is left to hear you. Your name fades from the prayers, and then from memory.")
            return
        for n in sorted(view.mine - before):
            self.tell(f"{view.names.get(n, n)} is yours.", kind="good")
        for n in sorted(before - view.mine):
            self.tell(f"{view.names.get(n, n)} is lost.", kind="bad")
        self._month()

    def _fight(self, b: Battle, me: int) -> None:
        ours, theirs = ("attacker", "defender") if b.attacker == me else ("defender", "attacker")
        foe, won = b.defender if ours == "attacker" else b.attacker, b.winner == me
        guard = self.memory.setdefault("guard", {})
        if won:
            guard.pop(str(b.province), None)
        else:
            left = [r.health[theirs] for r in b.rounds if theirs in r.health]
            guard[str(b.province)] = max(150, left[-1] if left else 0) * 1.15
        many = lambda side: sum(b.start.get(side, Counter()).values())              # noqa: E731
        self.tell("", f"The battle of {b.place}", kind="head2")
        self.tell(f"Your {many(ours) or 'few'} against {many(theirs) or 'the local guard'} of {self.folk(foe)}.")
        for r in [r for r in b.rounds if r.broke or r.routed or r.spells][:4]:
            if r.spells:
                (who, spell), n = Counter(r.spells).most_common(1)[0]
                self.tell(f"  Round {r.number}: {who} casts {spell}{f', {n} times' if n > 1 else ''}.", kind="quiet")
            elif r.broke:
                self.tell(f"  Round {r.number}: {Counter(r.broke).most_common(1)[0][0]} squad breaks and runs.", kind="quiet")
        best = next(((killer, how, victim, n) for (killer, how, victim), n in b.kills().most_common(5) if killer), None)
        if best:
            self.tell(f"  Deadliest: {best[0]}{f' with {best[1]}' if best[1] else ''}, who killed {best[3]} {best[2]}.", kind="quiet")
        self.tell(f"After {len(b.rounds)} rounds you {'won' if won else 'lost'}. {b.lost(ours)} of yours died, and {b.lost(theirs)} of theirs.",
                  kind="good" if won else "bad")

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
        if self.scene and self.scene.again == "war":            # that army is spoken for now
            self.left.insert(0, "war")
            self._next()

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
        self.tell("What I have written for the game so far:", *(f"  {json.dumps(a, ensure_ascii=False)}" for a in self.given or ["nothing"]))
