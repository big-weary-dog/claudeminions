"""Evening out what each nation can actually reach.

``Reach`` answers, quickly enough to ask hundreds of times: if every nation marched
out tomorrow, who gets where first, and what is that land worth? Two stages use it.
``coasts`` moves shorelines and ``fair_shares`` trades terrain between spheres,
keeping only changes that make the real outcome more even.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from ..world import land_value
from ..world.graph import components
from ..world.model import CAVES, LAND, Border, Terrain as T
from ..world.registry import stages
from .climate import orbit, plain_adjacency
from .context import Context
from .terrain import ring_rules

STEP = 6.0                   # two half-steps across plains
SHORE = 2.6                  # what a coast costs an army without boats or gills
TIE = 0.35                   # arriving this close together means sharing
SHALLOWS = (T.SEA, T.KELP, T.GORGE)      # the abyss keeps its place offshore
WAIT = {Border.RIVER: 2.0, Border.PASS: 0.6}
ROAD = 2.0


class Reach:
    def __init__(self, planes, gates=()):
        base = np.concatenate([[0], np.cumsum([len(p.provinces) for p in planes])]).tolist()
        self.prov = [p for plane in planes for p in plane.provinces]
        self.n = len(self.prov)
        a, b, wait, road = [], [], [], []
        for pi, plane in enumerate(planes):
            for (i, j), kind in plane.borders.items():
                # In caves a wall is just solid rock, which ``solid`` already covers.
                if kind is not Border.WALL or plane.is_cave:
                    a.append(base[pi] + i)
                    b.append(base[pi] + j)
                    wait.append(WAIT.get(kind, 0.0))
                    road.append(ROAD if kind is Border.ROAD else 0.0)
        for g in gates:
            a.append(base[g.plane_a] + g.prov_a)
            b.append(base[g.plane_b] + g.prov_b)
            wait.append(0.2)
            road.append(0.0)
        self.src, self.dst = np.array(a + b, int), np.array(b + a, int)
        self.wait, self.road = np.array(wait * 2), np.array(road * 2)
        caps = sorted((p.start, i) for i, p in enumerate(self.prov) if p.start is not None)
        self.caps = np.array([i for _, i in caps], int)
        # Rings are compared like with like: sea homes with sea homes, caves with caves.
        self.ring = np.zeros((len(caps), self.n))
        for k, c in enumerate(self.caps):
            at = next(q for q in range(len(planes)) if base[q] <= c < base[q + 1])
            for i, j in planes[at].borders:
                if c - base[at] in (i, j):
                    self.ring[k, base[at] + (j if i == c - base[at] else i)] = 1
        kind = ["water" if self.prov[c].is_water else "cave" if self.prov[c].terrain.is_cave else "land" for c in self.caps]
        self.kin = [rows for rows in ([k for k, q in enumerate(kind) if q == want] for want in ("land", "water", "cave")) if len(rows) > 1]
        self.refresh()

    def refresh(self, who=None) -> None:
        """Re-read the provinces, or just the ones in *who*."""
        if who is None:
            who = range(self.n)
            self.move, self.worth, self.gold = np.zeros(self.n), np.zeros(self.n), np.zeros(self.n)
            self.wet, self.solid = np.zeros(self.n, bool), np.zeros(self.n, bool)
        for i in who:
            p = self.prov[i]
            self.move[i] = land_value.VALUES[p.terrain][2]
            self.wet[i], self.solid[i] = p.is_water, not p.passable
            self.gold[i] = land_value.gold(p)
            self.worth[i] = land_value.worth(p) if p.passable else 0.0

    def distances(self) -> np.ndarray:
        half = self.move
        step = (np.maximum(half[self.src] - self.road, 2) + np.maximum(half[self.dst] - self.road, 2)) / STEP + self.wait
        step[self.solid[self.src] | self.solid[self.dst]] = 1e6
        out = np.empty((len(self.caps), self.n))
        for home in (False, True):
            rows = np.flatnonzero(self.wet[self.caps] == home)
            if len(rows):
                cost = np.where(self.wet[self.dst] == home, step, step * SHORE)
                m = csr_matrix((cost, (self.src, self.dst)), (self.n, self.n))
                out[rows] = dijkstra(m, indices=self.caps[rows])
        return out

    def unevenness(self) -> float:
        """0 when every nation's natural territory is equally big, rich and quick to take."""
        d = self.distances()
        near = d <= d.min(0) + TIE
        share = near / near.sum(0)
        share[:, self.solid] = 0
        early = (np.clip(1.2 - d / 5.0, 0, 1) * share) @ self.worth
        size, rich = share.sum(1), share @ self.worth
        total = 0.0
        for v, w in ((size, 0.8), (rich, 1.3), (early, 1.0)):
            m = max(float(v.mean()), 1e-9)
            total += w * float(v.std()) / m + 0.35 * w * (1 - float(v.min()) / m)      # and nobody left behind
        purse = self.ring @ self.gold
        for rows in self.kin:                    # early gold decides early wars, so rich hinterland is no excuse
            total += 1.5 * len(rows) / len(purse) * float(purse[rows].std()) / max(float(purse[rows].mean()), 1e-9)
        return total


@stages.register("coasts", order=36, help="Shift shorelines until every nation has a fair share of room.")
def coasts(ctx: Context) -> None:
    plane, prov = ctx.surface, ctx.surface.provinces
    caps = [p for p in prov if p.start is not None]
    strength = min(1.0, ctx.config.fairness)
    if len(caps) < 2 or strength <= 0:
        return
    n, adj = len(prov), plain_adjacency(plane)
    fixed = ctx.data["protected"]
    water = {p.index for p in prov if p.is_water}
    target, homes = len(water), [p.index for p in caps if not p.is_water]
    seas = [p.index for p in caps if p.is_water]
    goal = int(ctx.config.provinces_per_player * 0.75)
    span = float(np.std(ctx.data["province_elevation"])) + 1e-9
    e = ctx.data["province_elevation"] / span
    level = float(np.median(e[sorted(water)])) if water else 0.0
    reach = Reach([plane])
    reach.move[:] = 4.0       # terrain is not decided yet
    base_worth = {False: 0.95, True: 0.80}
    reach.worth[:] = [base_worth[p.is_water] for p in prov]
    slack = max(2, int(0.03 * n))

    def ok() -> bool:
        if abs(len(water) - target) > slack:
            return False
        land = components(adj, set(range(n)) - water)
        if homes and not set(homes) <= next(c for c in land if homes[0] in c):
            return False
        if seas:
            comps = components(adj, water)
            sizes = {c: len(next(k for k in comps if c in k)) for c in seas}
            return all(s >= min(goal, before[c]) for c, s in sizes.items())
        return True

    comps = components(adj, water) if seas else []
    before = {c: len(next(k for k in comps if c in k)) for c in seas}
    rng = ctx.rng("coasts")
    now = reach.unevenness()
    for _ in range(int(strength * np.clip(1.5 * n, 100, 420))):
        shore = [i for i in range(n) if i not in fixed and any((j in water) != (i in water) for j in adj[i])]
        if not shore:
            break
        i = shore[int(rng.integers(len(shore)))]
        both = orbit(ctx, i, n)
        flip = water.difference_update if i in water else water.update
        undo = water.update if i in water else water.difference_update
        flip(both)
        # It has to be worth bending the landform for: hills resist flooding, basins resist draining.
        strain = 0.012 * max(0.0, (e[i] - level) if i in water else (level - e[i]))
        for j in both:
            reach.wet[j] = j in water
            reach.worth[j] = base_worth[j in water]
        new = reach.unevenness() + strain if ok() else np.inf
        if new < now - 1e-4:
            now = new - strain
        else:
            undo(both)
            for j in both:
                reach.wet[j] = j in water
                reach.worth[j] = base_worth[j in water]
    for p in prov:
        p.terrain = T.SEA if p.index in water else T.PLAINS


@stages.register("caverns", order=72, help="Open or seal caverns until cave nations have a fair share of room.")
def caverns(ctx: Context) -> None:
    if ctx.config.fairness <= 0:
        return
    for at, plane in enumerate(ctx.planes):
        if plane.is_cave and any(p.start is not None for p in plane.provinces):
            _open_caverns(ctx, at, plane)


def _open_caverns(ctx: Context, at: int, plane) -> None:
    strength = min(1.0, ctx.config.fairness)
    prov, n = plane.provinces, len(plane.provinces)
    off = sum(len(p.provinces) for p in ctx.planes[:at])
    adj = plain_adjacency(plane)
    caps = [p.index for p in prov if p.start is not None]
    fixed = {j for c in caps for j in [c, *adj[c]]} | {g.prov_a for g in ctx.gates if g.plane_a == at} | {g.prov_b for g in ctx.gates if g.plane_b == at}
    opened = {p.index for p in prov if p.passable}
    lo, hi = int(0.75 * len(opened)), min(n, int(1.35 * len(opened)) + 2)
    reach = Reach(ctx.planes, ctx.gates)
    rng = ctx.rng("caverns-parity", plane.name)
    now = reach.unevenness()

    def toggle(both) -> None:
        for j in both:
            if j in opened:
                opened.discard(j)
                prov[j].terrain, prov[j].many_sites = T.CAVE_WALL, False
            else:
                opened.add(j)
                prov[j].terrain = T.CAVE
        reach.refresh([off + j for j in both])

    for _ in range(int(strength * np.clip(2 * n, 80, 300))):
        edge = [i for i in range(n) if i not in fixed and any(j in opened for j in adj[i])]
        if not edge:
            break
        i = edge[int(rng.integers(len(edge)))]
        both = orbit(ctx, i, n)
        was = [(prov[j].terrain, prov[j].many_sites) for j in both]
        toggle(both)
        good = lo <= len(opened) <= hi and len(components(adj, opened)) == 1
        new = reach.unevenness() if good else np.inf
        if new < now - 1e-4:
            now = new
            continue
        toggle(both)
        for j, (t, m) in zip(both, was):
            prov[j].terrain, prov[j].many_sites = t, m
        reach.refresh([off + j for j in both])
    for k in plane.borders:
        plane.borders[k] = Border.OPEN if k[0] in opened and k[1] in opened else Border.WALL


@stages.register("fair_shares", order=80, help="Trade terrain between spheres until their real worth evens out.")
def fair_shares(ctx: Context) -> None:
    strength = min(1.0, ctx.config.fairness)
    reach = Reach(ctx.planes, ctx.gates)
    if len(reach.caps) < 2 or strength <= 0:
        return
    prov = reach.prov
    offs = np.concatenate([[0], np.cumsum([len(p.provinces) for p in ctx.planes])]).tolist()
    adj: list[list[int]] = []
    for off, plane in zip(offs, ctx.planes):
        adj += [[off + j for j in row] for row in plain_adjacency(plane)]
    held = {j for c in reach.caps.tolist() for j in [c, *adj[c]]}
    # Trades stay within one plane and one element: no sea on land, no caves in the sun.
    pools, twin_of = [], {}
    for a, b in zip(offs, offs[1:]):
        half = (b - a) // 2
        for i in range(a, a + half):
            twin_of[i] = i + half
        for kinds in (LAND, SHALLOWS, CAVES):
            pools.append([i for i in range(a, a + half if ctx.twin else b) if prov[i].terrain in kinds and i not in held])
    # Ring provinces may trade too, as long as no ring ends up further from its recipe.
    recipes, ring_of, partners = [], {}, {}
    for k, c in enumerate(reach.caps.tolist()):
        kind = "water" if prov[c].is_water else "cave" if prov[c].terrain.is_cave else "land"
        recipes.append((adj[c], *ring_rules(ctx, prov[c].start, kind)[1:]))
        for j in adj[c]:
            ring_of.setdefault(j, []).append(k)
    for a, b in zip(offs, offs[1:]):
        for kinds in (LAND, SHALLOWS, CAVES):
            group = [i for i in range(a, a + (b - a) // 2 if ctx.twin else b)
                     if prov[i].terrain in kinds and prov[i].start is None]
            partners.update((i, group) for i in group if i in ring_of)
    ringed = sorted(partners)

    def off_recipe(who) -> float:
        total = 0.0
        for k in sorted({k for i in who for k in ring_of.get(i, ())}):
            ring, want, cap = recipes[k]
            have = [prov[j].terrain for j in ring]
            total += sum(max(0, v - have.count(t)) for t, v in want.items()) + 1.3 * sum(max(0, have.count(t) - v) for t, v in cap.items())
        return total

    pools = [p for p in pools if len(p) > 3]
    if not pools and not ringed:
        return
    size_of = np.array([len(p) for p in pools], float)
    rng = ctx.rng("shares")

    def swap(i: int, j: int) -> None:
        pairs = [(i, j)]
        if ctx.twin:
            pairs.append((twin_of[i], twin_of[j]))
        for a, b in pairs:
            p, q = prov[a], prov[b]
            p.terrain, q.terrain = q.terrain, p.terrain
            if a not in held and b not in held:
                p.many_sites, q.many_sites = q.many_sites, p.many_sites
            reach.refresh((a, b))

    def clumps(i: int, j: int) -> int:
        return sum(prov[k].terrain is prov[x].terrain and prov[x].terrain is not T.PLAINS for x in (i, j) for k in adj[x])

    now = reach.unevenness()
    for _ in range(int(strength * np.clip(2.6 * reach.n, 160, 800))):
        if ringed and (not pools or rng.random() < 0.35):
            i = ringed[int(rng.integers(len(ringed)))]
            j = partners[i][int(rng.integers(len(partners[i])))]
        else:
            pool = pools[int(rng.choice(len(pools), p=size_of / size_of.sum()))]
            i, j = (pool[int(k)] for k in rng.integers(0, len(pool), 2))
        if prov[i].terrain is prov[j].terrain:
            continue
        looks, wrong = clumps(i, j), off_recipe((i, j))
        swap(i, j)
        new = reach.unevenness() if off_recipe((i, j)) <= wrong else np.inf
        if new + 0.012 * (looks - clumps(i, j)) < now - 1e-4:       # do not shred forests for a rounding error
            now = new
        else:
            swap(i, j)
