"""The guessed numbers behind the bots' decisions, in one place, so that they can be tuned instead of argued about.

A `Temper` says what somebody is like. `Dials` hold what is true for everybody, and are part of every temper. `KNOBS` lists what
may be tuned and how far; scripts/tune_bot.py tries thousands of combinations. A better default found there belongs here.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, fields


@dataclass(frozen=True)
class Dials:
    """The usual forecast, `learned`, knows from staged fights what doubt, few men and mages do to an attack on independents. There `unseen_care`,
    `crowding`, `glance`, `mage_fear` and `play` change nothing. They still count against nations and in the other forecasts; `glance` and
    `mage_fear` also where the buyer looks ahead (questions/army_future.py)."""
    unseen_care: float = 1.25       # how much better the odds must be where no scout has looked
    crowding: float = 0.5           # how much a handful of soldiers suffers from being surrounded
    glance: float = 0.35            # how much of our doubt about a garrison is added to its strength, where scouts named no soldiers and no forecast can be asked
    unknown: float = 48             # units to expect where nobody has looked: the average of 138 garrisons
    mage_fear: float = 1.12         # what a spellcaster among them makes of the rest
    months: int = 8                 # how many months of its income a land is worth
    land: float = 400               # gold that any land is worth besides
    blood: float = 2.0              # what a gold piece's worth of soldiers is worth: they would have taken more land
    kept: float = 0.72              # the part of that which is still to come after each month that the plan looks further
    play: float = 1.0               # how far to trust a fight played through over adding up both sides
    ring: float = 6.0               # gold for each resource of a land beside a fort
    people: float = 1.0             # eagerness for big populations
    early: int = 3                  # until this month the plan "careful" wants likely wins
    sure: float = 0.8               # the chance to win that it calls likely
    ahead: int = 4                  # months that the plan "ahead" looks forward
    patience: float = 0.85          # what a gold piece next month is worth now, to the same plan
    gather: int = 4                 # months of marching within which small armies meet up
    first_fort: int = 13            # the month in which the first new fort stands, at the latest
    fort_pace: int = 4              # months between forts after that
    locals_lot: int = 4             # and soldiers that have to come together there, or it is not worth a leader
    captains: int = 2               # captains wanted in the first half-year
    captain_for: int = 8            # leaderless soldiers that are worth another captain
    mage_month: int = 1             # no mages before this month
    shape: str = "line"             # how infantry lines up

    def mourned(self, months: int) -> float:
        """What a gold piece of dead soldiers costs a plan that goes on for so many months after the fight. It misses them in those months itself,
        so only what they would have won later is charged. Without that a short plan throws armies away."""
        return self.blood * self.kept ** max(0, months)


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
    Knob("mages", "mages wanted in the first year", 1, 8),
    Knob("scouts", "scouts to keep", 0, 5),
    Knob("defence", "province defence on the border", 0, 15),
    Knob("separate", "commanders go to different places when each is strong enough", words=(True, False)),
    Knob("stance", "orders of the infantry", words=("hold and attack", "attack")),
    Knob("unseen_care", "extra caution where nobody has looked", 1.0, 2.0),
    Knob("months", "months of income a land is worth", 2, 20),
    Knob("land", "gold any land is worth besides", 0.0, 500.0),
    Knob("blood", "how dearly soldiers are held", 0.1, 8.0),
    Knob("crowding", "how much small numbers count against us", 0.0, 1.0),
    Knob("glance", "distrust of what reports leave open", 0.0, 1.0),
    Knob("unknown", "units expected where nobody has looked", 25.0, 80.0),
    Knob("mage_fear", "respect for enemy spellcasters", 1.0, 2.6),
    Knob("play", "trust in fights played through", 0.0, 1.5),
    Knob("ring", "preference for land around forts", 0.0, 12.0),
    Knob("people", "preference for big populations", 0.0, 6.0),
    Knob("gather", "months of marching to meet up", 0, 7),
    Knob("ahead", "months that the war plan looks forward", 1, 7),
    Knob("patience", "what gold next month is worth now", 0.6, 1.0),
    Knob("early", "months with likely wins only", 0, 8),
    Knob("sure", "the chance to win that this asks for", 0.6, 0.95),
    Knob("first_fort", "month in which the first new fort stands", 9, 19),
    Knob("fort_pace", "months between later forts", 2, 8),
    Knob("locals_lot", "smallest lot of local troops", 1, 16),
    Knob("captains", "captains in the first half-year", 1, 4),
    Knob("captain_for", "leaderless soldiers worth a captain", 4, 24),
    Knob("mage_month", "first month to hire mages", 1, 8),
    Knob("shape", "how infantry lines up", words=("line", "double line", "skirmish", "box")),
)
OWN = {f.name for f in fields(Dials)}
