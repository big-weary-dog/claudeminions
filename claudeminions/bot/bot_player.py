"""Scripted rivals with minds of their own. They can play any nation that lives on land.

How it thinks is in decisions/, one module for each decision; this puts them in order. What battles teach is in decisions/learn_from_battles.py.

A bot sees only `View` and gives only the actions in plain_orders.py, so it knows and pays exactly what a person would.
Its temperament sets what it values, and a few dice of its own make two bots of one temperament differ.

    rival = Bot("raider", seed=7)
    notes = rival.turn(view)            # gives orders, and says in words what it did
    rival.learn(nation, battles)        # after the month was hosted
"""
from __future__ import annotations

import random
from dataclasses import asdict

from ..dominions import order_codes
from .decisions import (
    assign_leaders, building, choose_attacks, diplomacy, idle_commanders, learn_from_battles, magic, mercenaries,
    prophets_and_thrones, recruiting, remembered_garrisons, research)
from .decisions.month import Month
from .decisions.temperament import TEMPERS, Temper


class Bot:
    def __init__(self, temper: str | Temper | None = None, seed: int = 0, memory: dict | None = None):
        dice = random.Random(seed)
        self.temper = temper if isinstance(temper, Temper) else TEMPERS[temper or dice.choice(list(TEMPERS))]
        self.seed, self.memory = seed, memory if memory is not None else {}
        self.month: Month | None = None                 # the last one we played, with the orders we gave
        # the same temperament, but never quite the same person
        self.nerve = self.temper.nerve * dice.uniform(0.85, 1.2)
        self.elite = min(1.0, self.temper.elite * dice.uniform(0.5, 1.8))
        if self.temper.steady:                          # no surprises
            self.nerve, self.elite = self.temper.nerve, self.temper.elite

    def save(self) -> dict:
        return {"temper": self.temper.name, "seed": self.seed, "memory": self.memory}

    def turn(self, view, taken: set[int] = frozenset(), apart: set[int] = frozenset()) -> list[str]:
        """A month of orders. Commanders in *taken* already have theirs, and those *apart* get no soldiers from us."""
        self.month = m = Month(view, self.temper, self.memory, self.seed, self.nerve, self.elite, taken, apart)
        view.closed = self.unmoved(m.f)
        remembered_garrisons.GARRISONS(m)
        research.STUDY(m)
        diplomacy.TALK(m)
        prophets_and_thrones.FAITH(m)
        m.mark("faith")
        mercenaries.MERCS(m).keep()
        assign_leaders.LEAD(m).fill()
        building.BUILD(m)
        magic.MAGIC(m)
        choose_attacks.war(m)
        idle_commanders.ERRANDS(m)
        recruiting.RECRUIT(m)
        self.memory["marches"] = {str(c.number): [c.unit.province, c.target] for c in m.f.commanders if c.order == order_codes.MOVE}
        return m.notes

    def unmoved(self, f) -> set[frozenset]:
        """The ways that somebody was sent last month who still stands where they were. Whatever stopped them, nobody tries it again this month."""
        sent = self.memory.get("marches", {})
        return {frozenset(sent[str(c.number)]) for c in f.commanders if sent.get(str(c.number), [0])[0] == c.unit.province}

    def learn(self, me: int, battles: list, refused: list[str] = ()) -> None:
        """Remember who stood where, and who beat whom. A person sees the same in the battle replay."""
        learn_from_battles.learn(self.memory, self.temper, me, battles)


def cast(rivals: int, seed: int) -> list[str | None]:
    """Who sits in the other seats: scripted temperaments and None for the game's own player, always both if there is room."""
    dice = random.Random(seed)
    own = max(1, round(rivals / 3)) if rivals > 1 else dice.randint(0, 1)
    out: list[str | None] = [None] * own
    while len(out) < rivals:                                # no temperament twice until all have had a turn
        out += dice.sample(list(TEMPERS), min(len(TEMPERS), rivals - len(out)))
    dice.shuffle(out)
    return out


def describe(name: str) -> dict:
    return asdict(TEMPERS[name])
