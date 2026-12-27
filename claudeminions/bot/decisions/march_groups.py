"""Who should march with whom, so that a slow soldier does not hold up fast ones: fliers with fliers, riders with riders.

An army goes as far as its slowest member, so a lone spearman grounds a flight of eagles. But an army that leaves its slow half behind is
weaker for it. One measure weighs both: what the soldiers of an army are worth, times a power of the number of lands it can be in next
month (`dials.pace`: at 0 only strength counts). Lands are counted from where it stands, by the part `marching`, so ground, armour, mounts
and wings all have their say, and with `marching=step` nobody is faster than anybody.
"""
from __future__ import annotations

from collections import Counter
from functools import lru_cache

from ...dominions import game_tables
from ...dominions.order_file import Commander
from ..questions import situation
from ..questions.leaderless_soldiers import room
from .assign_leaders import LEAD, Fetch, leaders
from .march_range import MARCHING

BETTER = 1.05                   # troops change hands only for this much more
MANY = 4                        # so many captains in one land are looked at; the slower ones take soldiers as usual


@LEAD.version("paced")
class Paced(Fetch):
    """Like "fetch", but where captains stand together the fast soldiers go with one and the slow ones with another."""

    def deal(self, spare: int) -> list[dict]:
        usual, go = super().deal(spare), MARCHING(self.m)
        view, apart, out, sorted_out = self.m.view, {*self.m.apart, *self.m.on_site}, [], set()
        for n in sorted(view.mine):
            heads = leaders(view, n, spare, apart)
            armies = {c.number: Counter(u.kind for u in situation.led(view, c)) for c in heads}
            idle = Counter(u.kind for u in situation.idle_troops(view, n))
            if not heads or any(_bound(k) for men in armies.values() for k in men):
                continue

            @lru_cache(None)
            def lands(leader: int, kinds: frozenset, n=n) -> int:
                return go.span(n, leader, kinds)

            orders = sort_out(heads, armies, idle, lands, self.m.dials.pace)
            if orders is not None:
                out += orders
                sorted_out |= {c.number for c in heads}
        return [*(a for a in usual if a["who"] not in sorted_out), *out]


def sort_out(heads: list[Commander], armies: dict[int, Counter], idle: Counter, lands, power: float) -> list[dict] | None:
    """Orders that deal the soldiers in one land out by pace, or None if that is hardly better than everybody taking who is idle.
    *lands* tells how many lands a type of leader reaches with some types of soldiers."""
    def worth(c: Commander, men: Counter) -> float:
        return sum(game_tables.gold(k) * many for k, many in men.items()) * lands(c.unit.kind, frozenset(men)) ** power if men else 0

    pool = idle + sum(armies.values(), Counter())
    speed = {k: lands(k, frozenset((k,))) for k in pool}
    order = sorted(pool, key=lambda k: (-speed[k], -game_tables.gold(k), k))
    heads = sorted(heads, key=lambda c: (-lands(c.unit.kind, frozenset()), -room(c), c.number))[:MANY]

    def best(at: int, left: Counter) -> tuple[float, dict[int, Counter]]:
        """The best way to share out *left* among the captains from the one at *at* on, the fastest first."""
        if at == len(heads) or not left:
            return 0, {}
        c, found = heads[at], (-1.0, {})
        for slowest in [0, *sorted({speed[k] for k in left})]:       # 0 stands for leading nobody
            men = _fill(left, [k for k in order if slowest and speed[k] >= slowest], room(c))
            value, rest = best(at + 1, left - men)
            found = max(found, (value + worth(c, men), {c.number: men, **rest}), key=lambda x: x[0])
        return found

    usual, waiting = 0.0, Counter(idle)
    for c in sorted(heads, key=lambda c: -armies[c.number].total()):
        men = _fill(waiting, order, room(c) - armies[c.number].total())
        waiting -= men
        usual += worth(c, armies[c.number] + men)
    value, then = best(0, sum((armies[c.number] for c in heads), Counter(idle)))
    if value <= BETTER * usual:
        return None
    changed = {c.number: then.get(c.number, Counter()) for c in heads if then.get(c.number, Counter()) != armies[c.number]}
    lost = [n for n in changed if armies[n] - changed[n]]
    joins = {n: men if n in lost else men - armies[n] for n, men in changed.items()}
    return [*({"do": "dismiss", "who": n} for n in lost),
            *({"do": "gather", "who": n, "troops": {str(k): many for k, many in sorted(men.items())}} for n, men in joins.items() if men)]


def _fill(left: Counter, kinds: list[int], places: int) -> Counter:
    """The first *places* soldiers of these types."""
    out = Counter()
    for k in kinds:
        if (some := min(left[k], places - out.total())) > 0:
            out[k] = some
    return out


def _bound(kind: int) -> bool:
    """Whether soldiers of this type follow only leaders with a gift for them."""
    return game_tables.kind(kind).undead or game_tables.kind(kind).magical
