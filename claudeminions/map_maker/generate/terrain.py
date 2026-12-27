"""Deciding what every province is.

Quotas come from the theme, so the mix is always right. *Where* each terrain
goes is a negotiation, solved by simulated annealing, between nature (swamps
are low and wet), beauty (forests form forests) and fairness (every player's
neighbourhood should be worth about the same, with a workable capital ring).
"""
from __future__ import annotations

import math

import numpy as np

from ..world.graph import INF, bfs, components
from ..world.land_value import SIZE, VALUES, nations
from ..world.model import CAVES, LAND, WATER, Terrain as T
from ..world.registry import stages
from .climate import plain_adjacency
from .context import Context

# Capital rings: minimums to aim for and hard-to-exceed maximums.
RING_DEFAULT = {
    "land": ({T.FOREST: 2, T.PLAINS: 1, T.HIGHLAND: 1}, {T.SWAMP: 0, T.WASTE: 0, T.FARM: 1, T.MOUNTAIN: 1, T.HIGHLAND: 1}),
    "water": ({T.KELP: 1, T.SEA: 2}, {T.DEEP: 1, T.GORGE: 1, T.KELP: 2}),
    "cave": ({T.CAVE_FOREST: 1, T.CAVE: 2}, {T.CAVE_WASTE: 0, T.CAVE_SWAMP: 1}),
}
CAP_DEFAULT = {"land": T.PLAINS, "water": T.SEA, "cave": T.CAVE}


def quotas(mix: dict[str, float], n: int) -> dict[T, int]:
    """Whole-number shares that add up to exactly n (largest remainders)."""
    total = sum(mix.values())
    raw = {T(k): v / total * n for k, v in mix.items()}
    out = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: (out[k] - raw[k], k.value))[: n - sum(out.values())]:
        out[k] += 1
    return out


def ring_rules(ctx: Context, player: int, kind: str) -> tuple[T, dict[T, int], dict[T, int]]:
    """(capital terrain, ring minimums, ring maximums) for a player."""
    want, cap = ({k: v for k, v in part.items()} for part in RING_DEFAULT[kind])
    home = CAP_DEFAULT[kind]
    if kind == "land" and ctx.config.provinces_per_player < 14:
        want[T.FOREST] = 1       # small maps: let forests be forests, not garnish round capitals
    if ctx.config.nations:
        nat = nations().get(int(ctx.config.nations[player]))
        allowed = {"land": set(LAND), "water": set(WATER), "cave": set(CAVES)}[kind]
        if nat:
            if nat.get("cap") and T(nat["cap"]) in allowed:
                home = T(nat["cap"])
            ring = [T(t) for t in nat.get("ring", []) if T(t) in allowed]
            if ring:
                want = {}
                for t in ring:
                    want[t] = want.get(t, 0) + 1
                for t, k in want.items():
                    if t in cap:
                        cap[t] = max(cap[t], k)
    return home, want, cap


def suitability(ctx: Context, plane, terrains: list[T]) -> np.ndarray:
    """How natural each terrain looks in each province, provinces x terrains."""
    n = len(plane.provinces)
    key = "" if not plane.is_cave else "cave_"
    e = ctx.data[key + "province_elevation"]
    hgt = np.argsort(np.argsort(e, kind="stable"), kind="stable") / max(1, n - 1)
    if ctx.twin:
        hgt = np.tile((hgt[:n // 2] + hgt[n // 2:]) / 2, 2)
    t, m = ctx.data[key + "temperature"], ctx.data[key + "moisture"]
    noise = ctx.rng("suit", plane.name).normal(0, 0.12, (n, len(T)))
    if ctx.twin:
        noise[n // 2:] = noise[:n // 2]
    f = {
        T.PLAINS: 0.35 - 0.4 * np.abs(hgt - 0.35) - 0.2 * np.abs(m),
        T.FARM: 0.4 - 0.7 * hgt - 0.5 * np.abs(t) - 0.3 * np.abs(m - 0.15),
        T.FOREST: 0.8 * m - 0.25 * np.abs(hgt - 0.5) - 0.2 * np.clip(t, 0.3, None),
        T.HIGHLAND: 1.3 * hgt - 0.6,
        T.MOUNTAIN: 2.0 * hgt - 1.2,
        T.SWAMP: 0.9 * m - 0.9 * hgt + 0.2 * t,
        T.WASTE: 0.7 * np.abs(t) - 0.9 * m - 0.1,
        T.SEA: 0.3 * np.ones(n),
        T.DEEP: 0.9 - 2.0 * hgt,
        T.KELP: 0.6 * m + 0.5 * hgt,
        T.GORGE: 0.8 * np.abs(m) - 0.1,
        T.CAVE: 0.3 * np.ones(n),
        T.CAVE_FOREST: 0.9 * m,
        T.CAVE_HIGHLAND: 1.1 * hgt - 0.5,
        T.CAVE_SWAMP: 0.8 * m - 0.7 * hgt,
        T.CAVE_WASTE: 0.8 * t - 0.3 * m,
    }
    order = list(T)
    return np.stack([f[k] + noise[:, order.index(k)] for k in terrains], 1)


def assign(ctx: Context, plane, members: list[int], mix: dict[str, float], kind: str) -> None:
    """Anneal terrains onto *members* (indices into the plane)."""
    prov = plane.provinces
    adj = plain_adjacency(plane)
    n = len(prov)
    member = set(members)
    terrains = [T(k) for k, v in mix.items() if v > 0]
    caps = [p for p in prov if p.start is not None and p.index in member]

    rules = {}
    for p in caps:
        p.terrain, want, cap = ring_rules(ctx, p.start, kind)
        rules[p.index] = (want, cap)
        for t in [*want, *[t for t, k in cap.items() if k]]:
            if t not in terrains and t in want:
                terrains.append(t)
    free = [i for i in members if prov[i].start is None]
    if not free:
        return
    twin = ctx.twin
    rng = ctx.rng("terrain", plane.name, kind)

    # Quotas, topped up so every ring can be satisfied.
    base = free if not twin else [i for i in free if i < n // 2]
    count = quotas(mix, len(base))
    ring_cells = {j for p in caps for j in adj[p.index]} & set(base)
    outside = len(base) - len(ring_cells)
    banned = [(t, k) for t, k in count.items() if k and rules and all(cap.get(t, 99) == 0 for _, cap in rules.values())]
    squeeze = min(1.0, 0.6 * outside / max(1, sum(k for _, k in banned)))
    spare = 0
    for t, k in banned:       # terrain banned from rings must fit elsewhere
        count[t] = int(k * squeeze)
        spare += k - count[t]
    if spare:                 # and what does not fit is shared out in the theme's own proportions
        poor = {t for t, _ in banned}
        rest = {k: v for k, v in mix.items() if T(k) not in poor and v > 0} or {CAP_DEFAULT[kind].value: 1.0}
        for t, k in quotas(rest, spare).items():
            count[t] = count.get(t, 0) + k
            if t not in terrains:
                terrains.append(t)
    need: dict[T, int] = {}
    for want, _ in rules.values():
        for t, k in want.items():
            need[t] = need.get(t, 0) + k
    for t, k in need.items():
        k = math.ceil(k / 2) if twin else k
        while count.get(t, 0) < k and sum(count.values()):
            donor = max(count, key=lambda u: count[u] - (need.get(u, 0) / (2 if twin else 1)))
            if donor is t:
                break
            count[donor] -= 1
            count[t] = count.get(t, 0) + 1
    pool = [t for t, k in count.items() for _ in range(k)]
    pool = [pool[i] for i in rng.permutation(len(pool))]
    tid = {t: k for k, t in enumerate(terrains)}
    cur = [-1] * n
    for i, t in zip(base, pool):
        cur[i] = tid[t]
        if twin:
            cur[(i + n // 2) % n] = tid[t]
    for p in caps:
        cur[p.index] = tid.setdefault(p.terrain, len(tid))

    suit = suitability(ctx, plane, terrains)
    suit = suit.tolist()
    w_nat, w_clump = 1.0, 0.36 * ctx.theme.clustering
    w_fair, w_ring = 1.1 * ctx.config.fairness, 3.0
    clump = [0.35 if t in (T.PLAINS, T.FARM, T.SEA, T.CAVE) else 1.0 for t in tid]

    # Influence of each province on each capital's prospects.
    infl: list[list[tuple[int, float]]] = [[] for _ in range(n)]
    ring_of: list[list[int]] = [[] for _ in range(n)]
    for c, p in enumerate(caps):
        dist = bfs(adj, [p.index], allowed=lambda j: j in member)
        for i in free:
            w = {1: 1.0, 2: 0.65, 3: 0.35}.get(dist[i], 0.0) + (0.2 if prov[i].region == p.start else 0.0)
            if w:
                infl[i].append((c, w * SIZE[prov[i].size]))
            if dist[i] == 1:
                ring_of[i].append(c)
    vals = [(VALUES[t][0], VALUES[t][1]) for t in tid]
    rich = [0.55 * g + 0.25 * r for g, r in vals]        # worth of a whole sphere, as in core.economy
    seat = {p.start: c for c, p in enumerate(caps)}
    sphere = [seat.get(p.region, -1) if p.start is None else -1 for p in prov]
    acres = [SIZE[p.size] for p in prov]
    realm = [0.0] * len(caps)
    for i in free:
        if sphere[i] >= 0:
            realm[sphere[i]] += acres[i] * rich[cur[i]]
    tot = [[0.0, 0.0] for _ in caps]
    rings = [[0] * len(tid) for _ in caps]
    for i in free:
        for c, w in infl[i]:
            tot[c][0] += w * vals[cur[i]][0]
            tot[c][1] += w * vals[cur[i]][1]
        for c in ring_of[i]:
            rings[c][cur[i]] += 1
    lims = []
    for p in caps:
        want, cap = rules[p.index]
        lims.append(([want.get(t, 0) for t in tid], [cap.get(t, 99) for t in tid]))
    nc = max(1, len(caps))

    def ring_cost(c: int, t: int) -> float:
        k = rings[c][t]
        return max(0, lims[c][0][t] - k) + 1.3 * max(0, k - lims[c][1][t])

    def spread() -> float:
        if len(caps) < 2:
            return 0.0
        g = sum(v[0] for v in tot) / nc
        r = sum(v[1] for v in tot) / nc
        m = sum(realm) / nc
        return sum((v[0] - g) ** 2 + 0.5 * (v[1] - r) ** 2 for v in tot) + 0.4 * sum((v - m) ** 2 for v in realm)

    def local(i: int) -> float:
        t = cur[i]
        return -w_nat * suit[i][t] - w_clump * clump[t] * sum(1 for j in adj[i] if cur[j] == t)

    def swap(i: int, j: int) -> float:
        """Exchange two provinces' terrain and return the change in energy."""
        a, b = cur[i], cur[j]
        touched = {(c, t) for k in (i, j) for c in ring_of[k] for t in (a, b)}
        before = local(i) + local(j) + w_ring * sum(ring_cost(c, t) for c, t in touched)
        for k, old, new in ((i, a, b), (j, b, a)):
            for c, w in infl[k]:
                tot[c][0] += w * (vals[new][0] - vals[old][0])
                tot[c][1] += w * (vals[new][1] - vals[old][1])
            if sphere[k] >= 0:
                realm[sphere[k]] += acres[k] * (rich[new] - rich[old])
            for c in ring_of[k]:
                rings[c][old] -= 1
                rings[c][new] += 1
            cur[k] = new
        return local(i) + local(j) + w_ring * sum(ring_cost(c, t) for c, t in touched) - before

    steps = min(160 * len(base), 40000)
    picks = rng.integers(0, len(base), (steps, 2)).tolist()
    luck = rng.random(steps).tolist()
    now = spread()
    for s in range(steps):
        i, j = base[picks[s][0]], base[picks[s][1]]
        if cur[i] == cur[j]:
            continue
        d = swap(i, j)
        if twin:
            d += swap(i + n // 2, j + n // 2)
        after = spread()
        d += w_fair * (after - now)
        temp = 0.6 * (0.02 / 0.6) ** (s / steps)
        if d <= 0 or luck[s] < math.exp(-d / temp):
            now = after
        else:
            swap(i, j)
            if twin:
                swap(i + n // 2, j + n // 2)
    names = list(tid)
    for i in free:
        prov[i].terrain = names[cur[i]]


@stages.register("terrain", order=40, help="Negotiate terrain between nature, beauty and fairness.")
def terrain(ctx: Context) -> None:
    plane, theme = ctx.surface, ctx.theme
    land = [p.index for p in plane.provinces if not p.is_water]
    water = [p.index for p in plane.provinces if p.is_water]
    assign(ctx, plane, land, theme.terrain, "land")
    if water:
        assign(ctx, plane, water, theme.water_terrain, "water")
        lift_shallow_deeps(ctx, plane)
    flourish(ctx, plane)


def lift_shallow_deeps(ctx: Context, plane) -> None:
    """Abyssal water belongs offshore. Trade deeps touching land for open sea beyond."""
    adj, prov = plain_adjacency(plane), plane.provinces
    far = bfs(adj, [p.index for p in prov if not p.is_water])
    protected = {j for p in prov if p.start is not None for j in [p.index, *adj[p.index]]}
    n = len(prov)
    for p in prov[: n // 2] if ctx.twin else prov:
        if p.terrain is T.DEEP and far[p.index] <= 1 and p.index not in protected:
            swap = [q for q in prov if q.terrain in (T.SEA, T.KELP) and far[q.index] > 1 and q.index not in protected
                    and far[q.index] < INF and not (ctx.twin and q.index >= n // 2)]
            if swap:
                q = max(swap, key=lambda q: (far[q.index], -q.index))
                p.terrain, q.terrain = q.terrain, T.DEEP
            elif sum(q.terrain is T.DEEP for q in prov) > 1:
                p.terrain = T.SEA
    if ctx.twin:
        for p in prov[: n // 2]:
            prov[p.index + n // 2].terrain = p.terrain


def flourish(ctx: Context, plane) -> None:
    """Climate extremes and rich magic, dealt out evenly between players."""
    prov, adj = plane.provinces, plain_adjacency(plane)
    n = len(prov)
    near_cap = {j for p in prov if p.start is not None for j in [p.index, *adj[p.index]]}
    t = ctx.data["temperature"]
    for i in np.argsort(-t)[: max(1, int(0.12 * n))]:
        prov[i].warmer = t[i] > 0.45 and int(i) not in near_cap
    for i in np.argsort(t)[: max(1, int(0.12 * n))]:
        prov[i].colder = t[i] < -0.45 and int(i) not in near_cap
    rng = ctx.rng("sites-rich")
    spheres: dict[int, list[int]] = {}
    for p in prov:
        if p.index not in near_cap:
            spheres.setdefault(p.region, []).append(p.index)
    each = ctx.theme.many_sites * n / max(1, len(spheres))
    each = int(each) + (rng.random() < each % 1)
    for r in sorted(spheres):
        if ctx.twin and spheres[r][0] >= n // 2:
            continue
        for i in rng.permutation(spheres[r])[:each]:
            prov[i].many_sites = True
            if ctx.twin:
                prov[(i + n // 2) % n].many_sites = True
    if ctx.twin:
        for p in prov[n // 2:]:
            q = prov[p.index - n // 2]
            p.warmer, p.colder, p.many_sites = q.warmer, q.colder, q.many_sites or p.many_sites
            q.many_sites = p.many_sites


__all__ = ["assign", "components"]
