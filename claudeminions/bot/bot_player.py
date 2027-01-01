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
    arming, assign_leaders, battle_mages, building, choose_attacks, diplomacy, idle_commanders, learn_from_battles, lone_fighters, lone_mages, magic, mercenaries, merge_armies,
    split_armies, prophets_and_thrones, recruiting, remembered_forts, remembered_garrisons, research, spying)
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
        if self.temper.steady:                          # no surprises
            self.nerve = self.temper.nerve

    def save(self) -> dict:
        return {"temper": self.temper.name, "seed": self.seed, "memory": self.memory}

    def turn(self, view, taken: set[int] = frozenset(), apart: set[int] = frozenset(), asks: bool = False) -> list[str]:
        """A month of orders. Commanders in *taken* already have theirs, and those *apart* get no soldiers from us. If somebody *asks* a person
        who the first prophet shall be, we name none in month 1."""
        self.month = m = Month(view, self.temper, self.memory, self.seed, self.nerve, taken, apart)
        m.closed = self.unmoved(m.f)
        self.memory["sent"] = {}                           # who marches this month: `Month.do` fills it, for what battles teach
        remembered_forts.remember(m)
        remembered_garrisons.GARRISONS(m)
        lone_fighters.LONE_FIGHTERS(m)
        battle_mages.BATTLE_MAGES(m)
        research.STUDY(m)
        diplomacy.TALK(m)
        prophets_and_thrones.FAITH(m)
        m.mark("faith")
        mercenaries.MERCS(m).keep()
        assign_leaders.fill(m)
        merge_armies.MERGE(m)
        split_armies.SPLIT(m)
        building.BUILD(m)
        arming.arm(m)
        spying.SPYING(m)
        choose_attacks.WAR(m)
        battle_mages.follow(m)
        magic.MAGIC(m)                                  # whom no fight needs: a ritual never takes a battle mage from an army
        if not asks:
            prophets_and_thrones.first(m)
            m.mark("faith")
        idle_commanders.ERRANDS(m)
        recruiting.RECRUIT(m)
        lone_mages.LONE_MAGES(m)
        self.memory["marches"] = {str(c.number): [c.unit.province, c.target] for c in m.f.commanders if c.order == order_codes.MOVE}
        return m.notes

    def unmoved(self, f) -> set[tuple[int, int]]:
        """(from, to): the ways that somebody was sent last month who still stands where they were. Whatever stopped them, nobody is sent that way
        this month. Not if there was a battle at either end: they may have lost it and come back, or been held up at home."""
        sent, fields = self.memory.get("marches", {}), set(self.memory.get("fields", ()))
        ways = [(c, sent[str(c.number)]) for c in f.commanders if str(c.number) in sent]
        return {(start, goal) for c, (start, goal) in ways if start == c.unit.province and not fields & {start, goal}}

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
