"""Small graph helpers over plain adjacency lists. Shared by generation and evaluation."""
from __future__ import annotations

import heapq
from collections import deque
from typing import Callable, Iterable, Sequence

INF = float("inf")


def bfs(adj: Sequence[Iterable[int]], sources: Iterable[int], allowed: Callable[[int], bool] | None = None) -> list[float]:
    dist = [INF] * len(adj)
    q = deque()
    for s in sources:
        dist[s] = 0
        q.append(s)
    while q:
        i = q.popleft()
        for j in adj[i]:
            if dist[j] == INF and (allowed is None or allowed(j)):
                dist[j] = dist[i] + 1
                q.append(j)
    return dist


def dijkstra(adj: Sequence[Iterable[int]], sources: Iterable[int], cost: Callable[[int, int], float]
             ) -> tuple[list[float], list[int]]:
    """Distances and predecessor of every node. A cost of INF forbids the step."""
    dist, prev = [INF] * len(adj), [-1] * len(adj)
    heap = []
    for s in sources:
        dist[s] = 0.0
        heap.append((0.0, s))
    heapq.heapify(heap)
    while heap:
        d, i = heapq.heappop(heap)
        if d > dist[i]:
            continue
        for j in adj[i]:
            c = cost(i, j)
            if c < INF and d + c < dist[j] - 1e-12:
                dist[j], prev[j] = d + c, i
                heapq.heappush(heap, (d + c, j))
    return dist, prev


def walk_back(prev: Sequence[int], node: int) -> list[int]:
    path = [node]
    while prev[path[-1]] >= 0:
        path.append(prev[path[-1]])
    return path


def components(adj: Sequence[Iterable[int]], members: Iterable[int]) -> list[set[int]]:
    """Connected components of the subgraph on *members*, largest first."""
    left, out = set(members), []
    while left:
        seed = min(left)
        left.discard(seed)
        comp, stack = {seed}, [seed]
        while stack:
            for j in adj[stack.pop()]:
                if j in left:
                    left.discard(j)
                    comp.add(j)
                    stack.append(j)
        out.append(comp)
    return sorted(out, key=lambda c: (-len(c), min(c)))
