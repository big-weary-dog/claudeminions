"""The guessed numbers behind the bots' decisions, in one place, so that they can be tuned instead of argued about.

A `Temper` says what somebody is like. `Dials` hold what is true for everybody, and are part of every temper. `KNOBS` lists what
may be tuned and how far; scripts/tune.py tries thousands of combinations. A better default found there belongs here.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, fields, replace


@dataclass(frozen=True)
class Dials:
    unseen_care: float = 1.25       # how much better the odds must be where no scout has looked
    crowding: float = 0.5           # how much a handful of soldiers suffers from being surrounded
    glance: float = 0.35            # how much of our doubt about a garrison is added to it: see garrisons.py
    unknown: float = 48             # units to expect where nobody has looked: the average of 138 garrisons
    mage_fear: float = 1.12         # what a spellcaster among them makes of the rest
    tailor: float = 1.0             # how far recruiting follows the enemies around: 0 buys what is good against anybody
    months: int = 8                 # how many months of its income a land is worth
    land: float = 400               # gold that any land is worth besides
    blood: float = 2.0              # what a gold piece's worth of soldiers is worth: they would have taken more land
    levy: float = 0.6               # share of the income that next month's recruits are expected to cost
    play: float = 1.0               # how far to trust a fight played through over adding up both sides
    ring: float = 1.5               # gold for each resource of a land beside a fort
    people: float = 1.0             # eagerness for big populations
    gather: int = 4                 # months of marching within which small armies meet up
    fort_month: int = 7             # the second fort is saved for from this month
    fort_lands: int = 6             # or from this many lands
    fort_pace: int = 4              # months between forts after that
    fort_share: float = 0.3         # share of the income that still goes to soldiers while saving for a fort
    locals_lands: int = 2           # conquered lands that raise troops each month
    locals_spare: int = 150         # gold that has to be left for that
    captains: int = 2               # captains wanted in the first half-year
    captain_for: int = 8            # leaderless soldiers that are worth another captain
    mage_month: int = 1             # no mages before this month
    shape: str = "line"             # how infantry lines up
    first: bool = False             # trial switch: who can win alone or with neighbours right now does not march to a meeting instead
    crew: bool = False              # trial switch: leaders are hired along with the recruits, and the fort builder takes them if nobody else can
    fetch: bool = False             # trial switch: leaders without soldiers go to soldiers without a leader: see leading.py
    early: int = 0                  # trial switch: up to this month only attacks that are likely to be won: see prudence.py
    mates: bool = False             # trial switch: parties in one place may go together without the strongest of them
    promise: float = 1.0            # trial switch: what a march to a later attack is worth beside an attack now. 0.7 of them come to it


@dataclass(frozen=True)
class Knob:
    name: str
    about: str
    low: float = 0
    high: float = 1
    words: tuple = ()               # the choices, where it is not a number

    def draw(self, dice: random.Random):
        if self.words:
            return dice.choice(self.words)
        return self.fit(dice.uniform(self.low, self.high))

    def fit(self, x: float):
        x = min(self.high, max(self.low, x))
        return round(x) if isinstance(self.low, int) and isinstance(self.high, int) else round(x, 3)


KNOBS = (                           # the first ones belong to the temper
    Knob("nerve", "odds needed before attacking", 0.8, 2.0),
    Knob("elite", "few good soldiers rather than many", 0.0, 1.0),
    Knob("mages", "mages wanted in the first year", 1, 8),
    Knob("mercs", "eagerness to hire mercenaries", 0.0, 1.0),
    Knob("scouts", "scouts to keep", 0, 5),
    Knob("defence", "province defence on the border", 0, 15),
    Knob("split", "armies split up when each is strong enough", words=(True, False)),
    Knob("stance", "orders of the infantry", words=("hold and attack", "attack")),
    Knob("unseen_care", "extra caution where nobody has looked", 1.0, 2.0),
    Knob("months", "months of income a land is worth", 2, 20),
    Knob("land", "gold any land is worth besides", 0.0, 500.0),
    Knob("blood", "how dearly soldiers are held", 1.0, 20.0),
    Knob("levy", "income expected to go into the next recruits", 0.0, 1.2),
    Knob("crowding", "how much small numbers count against us", 0.0, 1.0),
    Knob("glance", "distrust of what reports leave open", 0.0, 1.0),
    Knob("unknown", "units expected where nobody has looked", 25.0, 80.0),
    Knob("mage_fear", "respect for enemy spellcasters", 1.0, 2.6),
    Knob("tailor", "recruiting against the enemies around", 0.0, 1.0),
    Knob("play", "trust in fights played through", 0.0, 1.5),
    Knob("ring", "preference for land around forts", 0.0, 4.0),
    Knob("people", "preference for big populations", 0.0, 6.0),
    Knob("gather", "months of marching to meet up", 0, 7),
    Knob("fort_month", "month to start saving for the second fort", 3, 14),
    Knob("fort_lands", "or lands to start saving at", 3, 14),
    Knob("fort_pace", "months between later forts", 2, 8),
    Knob("fort_share", "income still spent on soldiers while saving", 0.1, 0.9),
    Knob("locals_lands", "conquered lands that raise troops", 0, 6),
    Knob("locals_spare", "gold kept back from local troops", 0, 500),
    Knob("captains", "captains in the first half-year", 1, 4),
    Knob("captain_for", "leaderless soldiers worth a captain", 4, 24),
    Knob("mage_month", "first month to hire mages", 1, 8),
    Knob("shape", "how infantry lines up", words=("line", "double line", "skirmish", "box")),
)
OWN = {f.name for f in fields(Dials)}


def tuned(temper, settings: dict):
    """The same temper with some knobs set differently: {"nerve": 1.1, "fort_month": 9}."""
    dials = replace(temper.dials, **{k: v for k, v in settings.items() if k in OWN})
    return replace(temper, dials=dials, **{k: v for k, v in settings.items() if k not in OWN})


def setting(temper, name: str):
    return getattr(temper.dials if name in OWN else temper, name)
