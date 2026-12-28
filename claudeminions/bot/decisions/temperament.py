"""What somebody is like: a temperament, the numbers from bot_settings.py, and which version of each part of the bot they use."""
from __future__ import annotations

from dataclasses import dataclass, field, fields, replace

from ...dominions.order_file import SCHOOLS
from ..bot_settings import OWN, Dials
from .swappable_parts import PARTS, checked


@dataclass(frozen=True)
class Temper:
    name: str
    about: str                          # a rumour about them, for people
    nerve: float                        # odds they need before they attack
    spite: float                        # how much sweeter a rival's land is than a free tribe's
    peace: float                        # chance to offer or accept peace
    elite: float                        # share of soldiers hired from the best kind, not the best value
    mages: int                          # how many mages they want by the end of the first year
    priests: int
    scouts: int
    mercs: float                        # chance to bid when a company is free
    defence: int                        # province defence on the border
    forts: int
    split: bool                         # send commanders to different places when each is strong enough
    betray: float                       # chance a month to break a treaty with a weak neighbour
    schools: tuple[str, ...]
    stance: str                         # how their soldiers fight
    first: str                          # what they write when they meet someone
    boast: str                          # after beating someone
    grudge: str                         # after losing to someone
    dials: Dials = Dials()              # what is the same for everybody, until somebody tunes it
    parts: dict[str, str] = field(default_factory=dict)     # parts of the bot that are not the usual version: {"plan": "together"}
    line_shape: str = ""                # how their front line stands: a formation, "any" for whatever comes to mind, empty for as the dials say
    casts: float = 0.25                 # chance a month that a free mage tries a ritual that brings troops
    whim: int = 3                       # how many of the best research goals they pick between, by chance
    only_provoked: bool = False         # fights only rivals who came for us, or whose land the player picked: no war that nobody asked for
    steady: bool = False                # nerve and taste exactly as written here, not a little different for each bot


TEMPERS = {t.name: t for t in (
    Temper("raider", "strikes first and counts later", 1.15, 1.6, 0.1, 0.15, 1, 0, 1, 0.3, 0, 0, True, 0.15,
           ("Alteration", "Evocation", "Construction"), "attack",
           "Nice land you have there. We will be over shortly.", "That was easy. More, please.", "You hit back! Good. I was getting bored.",
           line_shape="skirmish"),
    Temper("turtle", "never leaves home without locking the door twice", 1.8, 0.8, 0.95, 0.5, 2, 1, 1, 0.1, 15, 2, False, 0.0,
           ("Construction", "Enchantment", "Alteration"), "hold and attack",
           "Greetings. Please note the walls. They are for looking at.", "Kindly stay on your own side.", "This will be remembered. In writing.",
           line_shape="double line"),
    Temper("sage", "has not looked up from a book in years", 1.55, 0.9, 0.75, 0.3, 6, 0, 1, 0.1, 5, 1, False, 0.0,
           ("Conjuration", "Evocation", "Thaumaturgy", "Enchantment"), "hold and attack",
           "You are interrupting my research. Is it important?", "An instructive experiment.", "Fascinating. I must have misread a page.",
           casts=0.9),
    Temper("schemer", "smiles at everyone and means none of it", 1.4, 1.5, 1.0, 0.3, 2, 0, 4, 0.8, 5, 0, True, 0.25,
           ("Thaumaturgy", "Conjuration", "Evocation"), "attack",
           "My dear friend! I have heard so much about you. From inside your palace.", "Nothing personal, dear friend.",
           "I am hurt. I thought we had something special.", casts=0.4),
    Temper("zealot", "hears a voice, and it is their own", 1.3, 1.3, 0.35, 0.4, 1, 5, 1, 0.2, 3, 0, False, 0.05,
           ("Enchantment", "Evocation", "Construction"), "attack",
           "Repent! Or do not. The fire is the same size.", "The faithful prevail.", "You will burn twice for this.", casts=0.4),
    Temper("reveller", "decides everything by whatever happens to be nearest the cup", 1.25, 1.0, 0.5, 0.5, 2, 1, 1, 0.6, 2, 0, True, 0.1,
           tuple(SCHOOLS[:6]), "attack",
           "Who are you? Who am I? Bring wine, we shall find out.", "Did we win something? Splendid.", "Ow. Was that you?",
           line_shape="any", casts=0.5, whim=8),
)}


# a capable, even-handed manager for a person's own nation. The adventure adjusts it with the priorities they choose.
# A person speaks for themselves and picks their own wars, so it writes to nobody, and it does the same every time.
STEWARD = Temper("steward", "keeps the realm in order", 1.2, 1.0, 0.0, 0.3, 4, 1, 2, 0.35, 5, 1, True, 0.0,
                 ("Construction", "Evocation", "Conjuration", "Alteration"), "hold and attack", "", "", "",
                 parts={"talk": "silent"}, whim=1, only_provoked=True, steady=True)


def tuned(temper: Temper, settings: dict) -> Temper:
    """The same temper with some things set differently: {"nerve": 1.1, "first_fort": 14, "plan": "together"}."""
    mine = {f.name for f in fields(Temper)} - {"dials", "parts"}
    if unknown := set(settings) - mine - OWN - set(PARTS):
        raise ValueError(f"There is no {', '.join(sorted(unknown))}. Parts: {', '.join(sorted(PARTS))}. Numbers: {', '.join(sorted(mine | OWN))}.")
    return replace(temper, **{k: v for k, v in settings.items() if k in mine},
                   dials=replace(temper.dials, **{k: v for k, v in settings.items() if k in OWN}),
                   parts=temper.parts | checked({k: v for k, v in settings.items() if k in PARTS}))


def setting(temper: Temper, name: str):
    if name in PARTS:
        return temper.parts.get(name) or PARTS[name].usual
    return getattr(temper.dials if name in OWN else temper, name)
