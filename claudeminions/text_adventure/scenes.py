"""What people come to you with. Each situation is there only when the turn file says so, and each answer is a real order
or a change in what the steward does. The storyteller picks which of them come up in a month: see `Tale._plan`.
"""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Iterator

from ..bot.decisions import prophets_and_thrones, research, win_chances
from ..bot.decisions.month import Month
from ..bot.questions import commander_skills, fight_outcome, situation, unit_strength
from ..dominions import game_tables

LORE = {"Conjuration": "call creatures and find what lies hidden", "Alteration": "harden skin and bend matter",
        "Evocation": "throw fire, ice and lightning", "Construction": "forge magic weapons and build things that walk",
        "Enchantment": "raise the dead and bless whole armies", "Thaumaturgy": "break minds and speak to the stars",
        "Blood": "deal with devils"}
URGENT = 100                                            # from here on a matter cannot wait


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
    weight: float = 1.0                                 # how likely it is to come up
    every: int = 6                                      # months before the same matter comes up again


MAKERS: list[Callable] = []


def _maker(run: Callable) -> Callable:
    MAKERS.append(run)
    return run


def find(tale) -> dict[str, Scene]:
    """Everything somebody could come with now. The first word of a key is the kind of matter."""
    out: dict[str, Scene] = {}
    for run in MAKERS:
        for key, scene in run(tale, random.Random(f"{tale.memory.get('month')} {run.__name__} {tale.match.about.get('tale')}")):
            out[key] = scene
    return out


# what the makers look at

def _captains(tale) -> list:
    god = tale.view.gods.get(tale.view.orders.nation)
    return [c for c in tale.view.orders.commanders if c.name != god and c.unit.province in tale.view.mine]


def _within_reach(tale) -> list[win_chances.Target]:
    """What the strongest army could take from any of our borders, the best place first."""
    v = tale.view
    best, seen = next(iter(commander_skills.armies(v, 1)), None), {}
    for p in v.mine if best else ():
        for t in win_chances.targets(Month(v, memory=tale.mind), best, p):
            seen[t.land] = t
    return sorted(seen.values(), key=lambda t: -(4 * t.throne + (v.reports[t.land].population or 0) / 8000 + min(t.odds, 2)))


def _about(t: win_chances.Target) -> str:
    return fight_outcome.odds_words(t.odds, t.sure) + (("" if not t.sure else f", about {t.foes} defenders" if t.foes >= 5 else ", hardly any defenders"))


def _neighbours(tale) -> list[int]:
    v = tale.view
    near = {v.holders.get(m) for n in v.mine for m in v.near(n)}
    return sorted(h for h in near if h and h > 4 and h in situation.others(v))


# matters that cannot wait

@_maker
def _herald(tale, dice) -> Iterator:
    answered = {a["nation"] for a in tale.given if a["do"] == "answer peace"}
    for n in situation.offers(tale.view):
        if n in answered:
            continue
        name, god = tale.folk(n), tale.view.gods.get(n, "Their god")
        yield f"herald {n}", Scene(
            [dice.choice([f"A herald from {name} waits in the hall. {god} offers peace.",
                          f"A rider from {name} has laid down a sword and will not pick it up. {god} wants peace.",
                          f"{god} of {name} has sent a cask of wine and a treaty. The wine has been tested."])],
            [Choice("Accept", [{"do": "answer peace", "nation": n, "yes": True}], f"There will be peace with {name}.", lambda n=n: tale.friend(n)),
             Choice("Send them away", [{"do": "answer peace", "nation": n, "yes": False}], "The road home is long, and quiet.")], URGENT + 2, 0)


@_maker
def _loss(tale, dice) -> Iterator:
    for land in tale.memory.get("lost", [])[:1]:
        who = tale.view.holders.get(land) or 0
        if land in tale.view.mine:
            continue
        name, rival = tale.place(land), who > 4 and who in situation.others(tale.view)
        choices = [Choice(f"Take {name} back", reply="Every map in the camp has the same place circled.", then=lambda: tale.aim(land, war=True)),
                   Choice("Pull in and guard what is left", reply="The gates are doubled, and the watch too.", then=lambda: tale.lean("guard", 5))]
        if rival:
            choices.append(Choice(f"Ask {tale.folk(who)} for terms", [{"do": "offer peace", "nation": who}], "A herald rides out under a white flag.",
                                  lambda: tale.friend(who)))
        yield f"loss {land}", Scene([dice.choice([f"Families from {name} are camped outside the walls. They want to know what you will do.",
                                                  f"{name} is gone, and nobody at the table wants to speak first."])], choices, URGENT + 1, 0)


@_maker
def _drums(tale, dice) -> Iterator:
    for n in {x.sender for x in tale.view.news if x.sort == 21 and x.sender > 4}:
        name, border = tale.folk(n), n in _neighbours(tale)
        yield f"drums {n}", Scene(
            [f"{tale.view.gods.get(n, 'A god')} of {name} wants your head on a gate, and has put it in writing."
             + ("" if border else " Their land does not touch yours, as far as anyone knows.")],
            [Choice("Then we go to them", reply="The herald is given fresh horses, to be polite.", then=lambda n=n: tale.war(n)),
             Choice("Let them come. We will be ready", reply="The gates are doubled, and the watch too.", then=lambda: tale.lean("guard", 6)),
             Choice("Offer peace anyway", [{"do": "offer peace", "nation": n}], "A herald rides out under a white flag.", lambda n=n: tale.friend(n))],
            URGENT + 1, 0)


# one-time questions

@_maker
def _calling(tale, dice) -> Iterator:
    """What sort of god: asked at the start, and again each new year."""
    turn = tale.view.orders.turn
    if turn % 12 != 1:
        return
    now = tale.memory.get("plan", "balance")
    plans = [("expand", "A conqueror. The borders are wherever we stop walking"), ("build", "A builder. Forts, temples, stone upon stone"),
             ("study", "A scholar. The strongest weapon is a book"), ("balance", "A shepherd. A little of everything, and nobody starves")]
    if turn == 1:
        lines = ["The oldest priest finds the courage to ask the first question.", "What kind of god will you be?"]
        choices = [Choice(label, reply=tale.reply(p), then=lambda p=p: tale.plan(p)) for p, label in plans]
    else:
        held = len(tale.view.mine)
        lines = [f"New year. The council counts {held} province{'s' if held != 1 else ''} and argues about the next twelve months."]
        labels = {"expand": "This is the year we grow", "build": "This is the year we build", "study": "This is the year of the mages",
                  "balance": "Steady hands, no grand plans"}
        choices = [Choice("More of the same", reply="The council is relieved.")]
        choices += [Choice(labels[p], reply=tale.reply(p), then=lambda p=p: tale.plan(p)) for p, _ in plans if p != now][:3]
    yield f"calling {turn}", Scene(lines, choices, URGENT, 0)


@_maker
def _prophet(tale, dice) -> Iterator:
    f = tale.view.orders
    if f.turn < 2 or not prophets_and_thrones.vacant(tale.view, tale.mind):
        return
    fit = [c for c in _captains(tale) if not game_tables.kind(c.unit.kind).mage]
    fit = sorted(fit, key=lambda c: (bool(f.levels(c).get("holy")), len(f.army(c)), c.number))
    seen, picks = set(), []
    for c in fit:
        if c.unit.kind not in seen:
            seen.add(c.unit.kind)
            picks.append(c)
    if len(picks) < 2:
        return

    def about(c):
        army = len(f.army(c))
        return f"{c.name}, {game_tables.kind(c.unit.kind).name}" + (f", who leads {army} soldiers and would miss a month's march" if army else "")
    first = "prophet" not in tale.mind
    lines = [dice.choice(["The people want a voice they can hear. Who speaks for you?", "You had the same dream sent to several people. One of them must be the prophet."])
             if first else "Your prophet is dead. The people ask who speaks for you now."]
    yield "prophet", Scene(lines, [Choice(about(c), [{"do": "become prophet", "who": c.number}], f"{c.name} wakes up with a different voice.",
                                          lambda c=c: tale.mind.update(prophet=c.number)) for c in picks[:3]], URGENT, 0)


# neighbours

@_maker
def _stranger(tale, dice) -> Iterator:
    for n in _neighbours(tale):
        if f"met {n}" in tale.memory or n in tale.mind.get("foes", []) or tale.view.treaties.get(n, 0) < 0:
            continue
        name, god = tale.folk(n), tale.view.gods.get(n, "their god")
        met = lambda n=n: tale.memory.update({f"met {n}": tale.view.orders.turn})        # noqa: E731
        yield f"stranger {n}", Scene(
            [dice.choice([f"There are new banners across the border: {name}, who pray to {god}.",
                          f"Your scouts have shared a fire with somebody else's scouts. {name} is your neighbour now, under {god}."])],
            [Choice("Offer them peace", [{"do": "offer peace", "nation": n}], "A herald rides out with bread and salt.", met),
             Choice("Say nothing, and watch the road", reply="Two villages on the border learn to count soldiers.", then=met),
             Choice("Strike before they do", reply="The bread and salt stay home.", then=lambda n=n, met=met: (met(), tale.war(n)))], 9, 99)


@_maker
def _temptation(tale, dice) -> Iterator:
    foes = tale.mind.get("foes", [])
    for t in _within_reach(tale):
        n = t.holder or 0
        if tale.view.orders.turn - tale.memory.get(f"friend {n}", -99) < 6:
            continue                                    # not in the months after we made or offered peace
        if n > 4 and n not in foes and t.sure and t.odds >= 1.5 and n in situation.others(tale.view):
            yield f"temptation {n}", Scene(
                [dice.choice([f"A shepherd swears that {tale.folk(n)} left {tale.place(t.land)} nearly empty.",
                              f"Your spies keep coming back to one place: {tale.place(t.land)}, held for {tale.folk(n)} by very few."]) + f" ({_about(t)})"],
                [Choice("Take it. That means war", reply="Nobody asks whether it is right.", then=lambda t=t: tale.aim(t.land, war=True, bold=True)),
                 Choice("Leave it. We are not thieves", reply="The shepherd is paid, and disappointed.")], 3, 7)
            return


@_maker
def _weary(tale, dice) -> Iterator:
    for n in tale.mind.get("foes", []):
        since = tale.memory.setdefault("wars", {}).setdefault(str(n), tale.view.orders.turn)
        months = tale.view.orders.turn - since
        if months < 4 or n not in situation.others(tale.view):
            continue
        name = tale.folk(n)
        yield f"weary {n}", Scene(
            [dice.choice([f"The war with {name} is {months} months old. A mother asks at the gate how it is going.",
                          f"{months} months of war with {name}. The songs about it are getting shorter."])],
            [Choice("We finish this", reply="The smiths work through the night.", then=lambda: tale.lean("war", 6)),
             Choice("Offer peace", [{"do": "offer peace", "nation": n}], "A herald rides out under a white flag.", lambda n=n: tale.friend(n)),
             Choice("Hold the line, no more than that", reply="Spades are handed out with the spears.", then=lambda: tale.lean("guard", 6))], 3, 6)


# the armies

@_maker
def _roads(tale, dice) -> Iterator:
    if tale.mind.get("aim"):
        return
    ok = [t for t in _within_reach(tale) if (t.holder or 0) <= 4 and t.odds >= 0.9 and not t.throne][:3]
    if len(ok) < 2:
        return

    def about(t):
        people = tale.view.reports[t.land].population
        return f"{tale.place(t.land)}" + (f", {people} people" if people else "") + f" ({_about(t)})"
    yield "roads", Scene([dice.choice(["The army has packed, and the road forks. Which way?", "Two captains have drawn arrows on the same map. They do not agree.",
                                       "The scouts are back with muddy boots and more than one idea."])],
                         [Choice(about(t), reply=f"All eyes turn to {tale.place(t.land)}.", then=lambda t=t: tale.aim(t.land, bold=True)) for t in ok], 3, 3)


@_maker
def _throne(tale, dice) -> Iterator:
    for t in _within_reach(tale):
        if t.throne and t.land != tale.mind.get("aim") and ((t.holder or 0) <= 4 or t.holder in tale.mind.get("foes", [])):
            yield f"throne {t.land}", Scene(
                [f"A throne stands in {tale.place(t.land)}, one of those that make a god the only god. It is within reach. ({_about(t)})"],
                [Choice("That one is ours", reply="Nobody in the camp sleeps well after that.", then=lambda t=t: tale.aim(t.land, bold=t.odds >= 0.85)),
                 Choice("Gather soldiers first, then go", reply="Drums in the villages, every evening.",
                        then=lambda t=t: (tale.aim(t.land), tale.lean("guard", 3))),
                 Choice("Let it stand. Thrones attract trouble", reply="The scouts are told to look elsewhere.")], 6, 8)
            return


@_maker
def _daring(tale, dice) -> Iterator:
    v = tale.view
    for team in commander_skills.armies(v, 10):
        here, busy = team[0].unit.province, {a.get("who") for a in tale.given}
        if here not in v.mine or busy & {c.number for c in team}:
            continue
        t = next((t for t in win_chances.targets(Month(v, memory=tale.mind), team) if t.sure and (t.holder or 0) <= 4 and 0.85 <= t.odds < 1.2), None)
        if t:
            head = max(team, key=lambda c: len(v.orders.army(c)))
            men = sum(len(v.orders.army(c)) for c in team)
            yield "daring", Scene(
                [f"{head.name} asks to speak. " + dice.choice([f"\"Give me the word and I take {tale.place(t.land)} this month.\"",
                                                               f"\"{tale.place(t.land)}, tonight, before they count us.\""]),
                 f"That is {men} soldiers against about {t.foes}: {fight_outcome.odds_words(t.odds, True)}. Your steward would wait."],
                [Choice("Go, and come back", [{"do": "move", "who": c.number, "to": t.land} for c in team], f"{head.name} is gone before the wine is poured.",
                        lambda: tale.memory.update(dared=[head.name, t.land])),
                 Choice("Wait for more soldiers", reply=f"{head.name} bows, not very deeply.")], 3, 5)
            return


# the purse and the people

@_maker
def _company(tale, dice) -> Iterator:
    f, v = tale.view.orders, tale.view
    free = [c for c in v.companies if c.employer < 0 and c.troop and c.troops and c.number not in f.bids]
    if not free or v.home not in v.mine:
        return
    band = max(free, key=lambda c: c.troops * unit_strength.worth(c.troop))
    price = int(1.2 * band.troops * max(9, game_tables.gold(band.troop)))
    if price > f.gold:
        return
    what = f"{band.troops} {game_tables.kind(band.troop).name}"

    def no():
        tale.mind["no mercs"] = f.turn + 3
    yield f"company {band.number}", Scene(
        [dice.choice([f"{band.name} are drinking in your capital and asking who pays: {what}.",
                      f"{band.name} have sent you a price list with one line on it: {what}."]) + f" A bid of {price} gold might get them. You have {f.gold}."],
        [Choice(f"Bid {price} gold", [{"do": "bid", "company": band.number, "gold": price, "at": v.home}], "The purse is on the table."),
         Choice("We fight our own wars", reply="They finish their drinks slowly.", then=no)], 2.5, 7)


@_maker
def _riches(tale, dice) -> Iterator:
    gold = tale.view.orders.gold
    if gold < 1000 or tale.view.orders.turn < 4:
        return
    yield "riches", Scene(
        [dice.choice([f"The treasurer has run out of chests. There are {gold} gold pieces, and some are in a bathtub.",
                      f"{gold} gold is lying in the vault, doing nothing. The treasurer finds this beautiful. The others do not."])],
        [Choice("Walls and temples", reply=tale.reply("build"), then=lambda: tale.lean("build", 5)),
         Choice("Mages, and somewhere to put them", reply=tale.reply("study"), then=lambda: tale.lean("study", 5)),
         Choice("Soldiers, and somewhere to send them", reply=tale.reply("expand"), then=lambda: tale.lean("expand", 5))], 3, 6)


@_maker
def _unrest(tale, dice) -> Iterator:
    v = tale.view
    angry = max(v.mine, key=lambda n: v.reports[n].unrest or 0, default=0)
    level = v.reports[angry].unrest or 0 if angry else 0
    if level < 25:
        return
    busy = {a.get("who") for a in tale.given}
    team = next((t for t in commander_skills.armies(v, 5) if t[0].unit.province == angry and not busy & {c.number for c in t}), None)
    name, guard = tale.place(angry), min(20, (v.reports[angry].population or 0) // 10)
    choices = []
    if team:
        choices.append(Choice("Send the soldiers through the streets", [{"do": "patrol", "who": c.number} for c in team], "Boots on cobbles, all month."))
    if guard > v.orders.facts(angry)["defence"]:
        choices.append(Choice("Arm the loyal ones as a local guard", [{"do": "raise defence", "at": angry, "level": guard}], "Every third door gets a spear behind it."))
    choices.append(Choice("Let them shout", reply="They do."))
    if len(choices) > 1:
        yield f"unrest {angry}", Scene([dice.choice([f"They are throwing vegetables at the tax collectors in {name}. Some of it is not vegetables.",
                                                     f"The tax cart from {name} came back empty, without its horse."]) + f" (unrest {level})"], choices, 4, 5)


def _steps(n: int) -> str:
    return "one level away" if n == 1 else f"{n} levels away"


@_maker
def _books(tale, dice) -> Iterator:
    f = tale.view.orders
    levels = dict(f.research)
    if levels == tale.memory.get("levels", levels) and f.turn > 3:
        return
    now, best = tale.mind.get("goal") or ["", "", 0], {}
    for g in research.rank(tale.view)[:14]:                    # the best of each school, so the choice is a real one
        best.setdefault(g.school, g)
    picks = [g for g in best.values() if g.name != now[0]]
    if len(picks) < 2:
        return
    picks = sorted(dice.sample(picks, min(3 if not now[0] else 2, len(picks))), key=lambda g: g.level)

    def work(g):
        done = "we can forge" if g.name in {i.name for i in game_tables.items()} else "we can cast"
        return Choice(f"{g.name}: {g.school} until {done} it, {_steps(g.level - levels[g.school])}",
                      [{"do": "study", "schools": research.queue(tale.view, g.school, g.level)}], "Old books are closed and others opened.",
                      lambda: tale.mind.update(goal=[g.name, g.school, g.level]))
    who = next((c.name for c in _captains(tale) if game_tables.kind(c.unit.kind).mage), "The eldest mage")
    choices = [work(g) for g in picks]
    if now[0]:
        choices.append(Choice(f"Stay with {now[0]}", reply="A page is turned."))
    yield "books", Scene([dice.choice([f"{who} has ink up to the elbows and wants to know what to read next.", f"The mages are arguing. {who} asks you to end it: what do they study?"])],
                         choices, 2.5, 6)


# when nobody comes

@_maker
def _evening(tale, dice) -> Iterator:
    c = Counter()
    for one in _captains(tale):
        c[one.name] += len(tale.view.orders.army(one))
    who = c.most_common(1)[0][0] if c else "The steward"
    yield "evening", Scene(
        [dice.choice([f"A slow evening. {who} asks what you are thinking about.", f"Nothing on the table but bread. {who} asks, just to say something, what worries you."])],
        [Choice("The land beyond the hills", reply=tale.reply("expand"), then=lambda: tale.lean("expand", 4)),
         Choice("How thin the walls are", reply=tale.reply("guard"), then=lambda: tale.lean("guard", 4)),
         Choice("Nothing. It is a good evening", reply="It is.")], 0, 5)
