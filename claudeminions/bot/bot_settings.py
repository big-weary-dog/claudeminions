"""The guessed numbers behind the bots' decisions, in one place, so that they can be tuned instead of argued about.

A `Temper` says what somebody is like. `Dials` hold what is true for everybody, and are part of every temper. `KNOBS` lists what
may be tuned and how far; scripts/tune_bot.py tries thousands of combinations. A better default found there belongs here.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, fields


@dataclass(frozen=True)
class Dials:
    unseen_care: float = 1.25       # how much better the odds must be where no scout has looked
    crowding: float = 0.5           # how much a handful of soldiers suffers from being surrounded
    glance: float = 0.35            # how much of our doubt about a garrison is added to it: see questions/fight_outcome.py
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
    early: int = 3                  # until this month the plan "careful" wants likely wins
    sure: float = 0.8               # the chance to win that it calls likely
    ahead: int = 4                  # months that the plan "ahead" looks forward
    patience: float = 0.85          # what a gold piece next month is worth now, to the same plan
    gather: int = 4                 # months of marching within which small armies meet up
    fort_month: int = 7             # the second fort is saved for from this month
    fort_lands: int = 6             # or from this many lands
    fort_pace: int = 4              # months between forts after that
    fort_gold: int = 1200           # one more fort with more gold than this in hand, whatever the month and the lands
    fort_share: float = 0.3         # share of the income that still goes to soldiers while saving for a fort
    fort_trust: float = 0.5         # share of the income counted on to pay for a fort while its builder is on the way
    band: float = 450               # gold in soldiers that make a party of their own, to the leading "bands"
    pace: float = 0.33              # what speed adds to an army, to the leading "paced": worth x lands within a month ^ this
    locals_lands: int = 2           # conquered lands that raise troops each month
    locals_spare: int = 150         # gold that has to be left for that
    locals_lot: int = 8             # and soldiers that have to come together there, or it is not worth a leader
    locals_iron: int = 40           # and resources that such a land needs
    captains: int = 2               # captains wanted in the first half-year
    captain_for: int = 8            # leaderless soldiers that are worth another captain
    heads: int = 1                  # commanders that a fort may hire in a month, where it has the places
    mage_month: int = 1             # no mages before this month
    mage_pace: float = 0            # with fewer mages than one and this many a month, the next mage goes before a captain and a fort
    shape: str = "line"             # how infantry lines up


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
    Knob("blood", "how dearly soldiers are held", 0.5, 8.0),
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
    Knob("ahead", "months that the war plan looks forward", 1, 7),
    Knob("patience", "what gold next month is worth now", 0.6, 1.0),
    Knob("early", "months with likely wins only", 0, 8),
    Knob("sure", "the chance to win that this asks for", 0.6, 0.95),
    Knob("leading", "big armies shared out among captains, or not", words=("fetch", "bands")),
    Knob("fort_month", "month to start saving for the second fort", 3, 14),
    Knob("fort_lands", "or lands to start saving at", 3, 14),
    Knob("fort_pace", "months between later forts", 2, 8),
    Knob("fort_gold", "gold in hand that asks for one more fort", 600, 4000),
    Knob("fort_share", "income still spent on soldiers while saving", 0.1, 0.9),
    Knob("fort_trust", "income counted on while the builder walks", 0.0, 1.0),
    Knob("band", "gold in soldiers that make a party", 200.0, 1000.0),
    Knob("locals_lands", "conquered lands that raise troops", 0, 12),
    Knob("locals_spare", "gold kept back from local troops", 0, 500),
    Knob("locals_lot", "smallest lot of local troops", 1, 16),
    Knob("locals_iron", "resources a land needs to raise troops", 0, 80),
    Knob("captains", "captains in the first half-year", 1, 4),
    Knob("captain_for", "leaderless soldiers worth a captain", 4, 24),
    Knob("heads", "commanders a fort hires in a month", 1, 3),
    Knob("mage_month", "first month to hire mages", 1, 8),
    Knob("mage_pace", "mages a month below which a mage goes before a captain", 0, 0.6),
    Knob("shape", "how infantry lines up", words=("line", "double line", "skirmish", "box")),
)
OWN = {f.name for f in fields(Dials)}
