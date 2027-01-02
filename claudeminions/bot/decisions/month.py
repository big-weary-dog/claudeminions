"""One month as the parts of the bot share it: what we see, who we are, what we remember, and the only place that gives orders."""
from __future__ import annotations

import pickle
import random
from collections import Counter
from copy import copy, deepcopy

from ...dominions import order_codes, plain_orders
from ..questions import unit_strength
from .temperament import STEWARD, Temper


class Month:
    """Parts read all of this. They change only the lines under "as it goes", and their own keys of *memory* (`Part.keeps`)."""

    def __init__(self, view, temper: Temper = STEWARD, memory: dict | None = None, seed: int = 0, nerve: float | None = None,
                 taken: set[int] = frozenset(), apart: set[int] = frozenset()):
        self.view, self.f = view, view.orders
        self.temper, self.dials, self.seed = temper, temper.dials, seed
        self.nerve = temper.nerve if nerve is None else nerve           # a little different for each bot of one temper
        self.memory = {} if memory is None else memory                  # kept between months, so everything in it has to fit into JSON
        self.dice = random.Random(seed * 1000 + self.f.turn)
        self.taken = taken                                              # and those who had their orders before we came
        self.apart = apart                                              # commanders who get no soldiers from us
        self.on_site = {c.number for c in self.f.commanders if c.order == order_codes.FORT}       # a fort takes months, and its builder has to stay
        # as it goes
        self.coming: Counter = Counter()                                # room for soldiers that comes marching: {land: how many}
        self.moved = set(taken) | self.on_site                                    # commanders who have their orders
        self.freed: set[int] = set()                                    # captains whose soldiers went to another: see merge_armies.py
        self.splits: list = []                                          # armies that were parted: see split_armies.py
        self.awaited: set[int] = set()                                  # lands whose soldiers the war plan wants to have a new captain for
        self.called: Counter = Counter()                                # room that they bring to a fort instead of a hired captain: {land: how many}
        self.given: list[dict] = []                                     # the orders, as they were given
        self.soldier_worth = self.memory.get("soldier worth", 1.0)       # what a gold piece of soldiers counts for in our war, from campaign.py: 1 in peace
        self.built = 0                                      # gold paid for buildings this month
        self.notes: list[str] = []                                      # the same in words, where it is worth telling
        self.claimed: set[int] = set()                                  # lands that somebody attacks this month or gathers for
        self.reaches: dict = {}                                         # who gets where in a month, for march_range.py: the same all month
        self.fights: dict = {}                                          # how an army would fare against who may stand in a land, for win_chances.py
        self.short: dict[int, Counter] = {}                             # sieges with too few soldiers for the storm: land -> who is there, from sieges.py
        self.closed: set[tuple[int, int]] = set()                       # (from, to): marches that came to nothing last month, from `Bot`
        self.saving = 0                                                 # gold that is kept back for a building
        self.due = 0                                                    # the part of it that is for a building with a date: soldiers wait for that
        self.unspent = ""                                               # why there is gold left, from raise_soldiers.py
        self.builder = False                                            # whether to hire somebody who can build
        self.spies: int | None = None                                   # how many scouts to have, from spying.py, or None: as the temperament has it
        self.casters: dict | None = None                                # the battle mages, by number, from battle_mages.py, or None: whoever stands beside an army
        self.searchers: dict | None = None                              # who looks for magic sites this month, and where, from search_sites.py
        self.temples: list[int] = []                                    # forts that need one to train more kinds of mage, from many_mages.py
        self.local_scouts = False                                       # whether scouts can be hired away from the forts
        # for whoever wants to know why: see soldier_trace.py
        self.why = dict.fromkeys(taken, "asked") | dict.fromkeys(self.on_site, "site")      # commander -> the stage that moved them
        self.parties: list = []                                         # what the war plan had to work with,
        self.tried: list = []                                           # every `choose_attacks.Play` it weighed,
        self.chosen: list = []                                          # and those that it carried out
        self.worth = 0.0                                                # what the orders of all armies bring, in gold, as the war plan reckons
        self.promised: dict[str, float] = {}                            # part -> the gold that its choice should add to doing as usual

    def rehearsal(self) -> Month:
        """The same month to try orders on. Nothing done to it changes this one: not the orders, the gold, the memory or the dice."""
        view = copy(self.view)
        view.orders = pickle.loads(pickle.dumps(self.f))                # many times faster than deepcopy
        new = {c.number: c for c in view.orders.commanders}
        same = {id(c): new[c.number] for c in self.f.commanders}        # whoever is named in our notes stays the one in the file, where only he is moved along
        return deepcopy(self, same | {id(self.view): view, id(self.f): view.orders, id(self.temper): self.temper, id(self.dials): self.dials, id(self.reaches): self.reaches, id(self.fights): self.fights})

    @property
    def guard(self) -> dict[str, float]:
        """The health of whoever has beaten us, by land: see learn_from_battles.py."""
        return self.memory.get("guard", {})

    @property
    def caution(self) -> float:
        """How much better than usual the odds must be for us."""
        return self.nerve / STEWARD.nerve

    def mark(self, stage: str) -> None:
        """Note that everybody who has got orders since the last mark has them from this *stage*."""
        self.why |= dict.fromkeys(self.moved - self.why.keys(), stage)

    def chance(self, p: float) -> bool:
        return self.dice.random() < p

    def do(self, *actions: dict, quiet: bool = False) -> bool:
        """Give orders. True if the first went through."""
        results = plain_orders.apply(self.view, list(actions))
        self.given += [r["do"] for r in results if r["ok"]]
        self.built += sum(r["paid"] for r in results if r["ok"] and r["do"]["do"].startswith("build"))
        sent = self.memory.setdefault("sent", {})           # how strong whoever marches somewhere is, for when they do not come back
        for r in results:
            if r["ok"] and r["do"]["do"] == "move" and r["do"]["to"] not in self.view.mine:
                who = [c for c in self.f.commanders if c.number == r["do"]["who"]]
                sent[str(r["do"]["to"])] = sent.get(str(r["do"]["to"]), 0) + unit_strength.army(self.view, who)
        if not quiet:
            self.notes += [r["said"] for r in results if r["ok"]]
        return bool(results) and results[0]["ok"]

    def all(self, team: list, do: str, **more) -> None:
        """The same order for everyone in a team, who then have theirs."""
        for c in team:
            if self.do({"do": do, "who": c.number, **more}):
                self.moved.add(c.number)
