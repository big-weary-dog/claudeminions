"""Result types for map evaluation, and the scoring curves metrics share."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

BALANCE_SHARE = 0.65      # weight of balance in Report.total


@dataclass
class Metric:
    key: str
    label: str
    group: str
    value: float
    score: float              # 0 (bad) .. 1 (good)
    weight: float = 1.0
    status: str = ""          # good / ok / poor / fail, filled in from score
    detail: str = ""
    axis: str = "balance"     # or "interest"

    def __post_init__(self) -> None:
        self.value = _finite(self.value)
        self.score = min(1.0, max(0.0, _finite(self.score)))
        if not self.status:
            self.status = "good" if self.score >= 0.7 else "ok" if self.score >= 0.4 else "poor"


@dataclass
class Report:
    balance: float
    interest: float
    hard_failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metrics: list[Metric] = field(default_factory=list)
    players: list[dict[str, Any]] = field(default_factory=list)
    worst_player: dict[str, Any] | None = None

    @property
    def total(self) -> float:
        """One number for picking between candidates. Judge maps by the two scores, not this."""
        return round(BALANCE_SHARE * self.balance + (1 - BALANCE_SHARE) * self.interest, 2)

    @property
    def ok(self) -> bool:
        return not self.hard_failures

    def metric(self, key: str) -> Metric:
        return next(m for m in self.metrics if m.key == key)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.update(total=self.total, ok=self.ok)
        return _plain(d)


def _finite(v: Any) -> float:
    v = float(v)
    return v if math.isfinite(v) else 0.0


def _plain(o: Any) -> Any:
    if isinstance(o, dict):
        return {str(k): _plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [_plain(v) for v in o]
    if isinstance(o, np.generic):
        o = o.item()
    if isinstance(o, float):
        return round(o, 4) if math.isfinite(o) else None
    return o


def ramp(v: float, bad: float, good: float) -> float:
    """0 at *bad*, 1 at *good*, straight line between. Works in either direction."""
    if bad == good:
        return float(v >= good)
    return min(1.0, max(0.0, (v - bad) / (good - bad)))


def tent(v: float, lo: float, a: float, b: float, hi: float) -> float:
    """1 between a and b, falling to 0 at lo and hi: for things that can be overdone."""
    return min(ramp(v, lo, a) if v < a else 1.0, ramp(v, hi, b) if v > b else 1.0)


def cv(values) -> float:
    v = np.asarray(list(values), float)
    m = v.mean() if len(v) else 0.0
    return float(v.std() / m) if len(v) > 1 and m > 0 else 0.0
