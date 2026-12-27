"""The parts of the bot that can be swapped, by name.

    PLAN = Part("plan", "which party goes where, and when", scores="Choosing moves")

    @PLAN.version("together")                   # the first version is the usual one, unless Part(usual=...) says otherwise
    def together(m, parties, claimed): ...

    PLAN(m, parties, claimed)                   # asks the version that the temper of this month names

A version is a function that gets the `Month` and what its part is given. To add one, write it beside the others, or in a module that
__init__.py here imports, and try it with `--set plan=name` in scripts/measure_expansion.py.
"""
from __future__ import annotations

from typing import Callable

PARTS: dict[str, "Part"] = {}


class Part:
    def __init__(self, name: str, about: str, scores: str = "", keeps: tuple[str, ...] = (), usual: str = ""):
        """*scores* is the heading of docs/bot/measures.md that measures it, *keeps* what it writes into the memory between months,
        *usual* the version for everybody who names none: the first one, if this is left out."""
        self.name, self.about, self.scores, self.keeps = name, about, scores, keeps
        self.versions: dict[str, Callable] = {}
        self._usual = usual
        PARTS[name] = self

    def version(self, name: str) -> Callable:
        def add(made: Callable) -> Callable:
            if name in self.versions:
                raise ValueError(f"{self.name} has a version {name} already.")
            self.versions[name] = made
            return made
        return add

    @property
    def usual(self) -> str:
        return self._usual or next(iter(self.versions))

    def __call__(self, m, *given, **more):
        return self.versions[m.temper.parts.get(self.name) or self.usual](m, *given, **more)


def checked(choice: dict[str, str]) -> dict[str, str]:
    """The same choice of versions, if all of them exist."""
    for part, version in choice.items():
        if version not in PARTS[part].versions:
            raise ValueError(f"{part} has no version {version}. There is: {', '.join(PARTS[part].versions)}.")
    return choice
