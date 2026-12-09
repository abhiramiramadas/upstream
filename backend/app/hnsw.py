"""HNSW approximate nearest-neighbour search, written from scratch (numpy only).

Hierarchical Navigable Small World graphs (Malkov & Yashunin, 2018,
https://arxiv.org/abs/1603.09320). Every vector is a node in a stack of graphs: the
bottom layer holds every node, each layer above holds an exponentially thinning random
subset. A query starts at the top, walks greedily towards the target on each sparse
layer, and finishes with a wider beam search (`ef`) on the dense bottom layer. That
visits a few hundred nodes instead of all N.

Used for cosine similarity: vectors are normalised on insert, so similarity is a dot
product and "distance" is 1 - similarity.

    index = HNSW(dim=384, M=16, ef_construction=200, seed=42)
    index.add(vectors)                 # (n, dim)
    ids, sims = index.search(q, k=10, ef=64)
"""
from __future__ import annotations

import heapq
import math
import random

import numpy as np


class HNSW:
    def __init__(self, dim: int, M: int = 16, ef_construction: int = 200, seed: int = 0):
        self.dim = dim
        self.M = M                       # links per node on upper layers
        self.M0 = 2 * M                  # links per node on the bottom layer (paper's recommendation)
        self.ef_construction = ef_construction
        self.mL = 1.0 / math.log(M)      # level multiplier: P(level >= l) = M^-l
        self.rng = random.Random(seed)
        self.vectors = np.zeros((0, dim), dtype=np.float32)
        self.links: list[list[list[int]]] = []   # links[node][layer] -> neighbour ids
        self.entry: int | None = None
        self.max_level = -1

    def __len__(self) -> int:
        return len(self.links)

    # ---- distances -------------------------------------------------------------------
    def _dist(self, q: np.ndarray, ids) -> np.ndarray:
        return 1.0 - self.vectors[ids] @ q

    # ---- core search on one layer (Algorithm 2 in the paper) -------------------------
    def _search_layer(self, q: np.ndarray, entry_points: list[int], ef: int, layer: int) -> list[tuple[float, int]]:
        """Beam search on one layer. Returns up to `ef` (distance, id) pairs, nearest first."""
        d0 = self._dist(q, entry_points)
        visited = set(entry_points)
        candidates = [(float(d), e) for d, e in zip(d0, entry_points)]   # min-heap by distance
        heapq.heapify(candidates)
        best = [(-d, e) for d, e in candidates]                            # max-heap of the ef best
        heapq.heapify(best)
        while len(best) > ef:
            heapq.heappop(best)
        while candidates:
            d, c = heapq.heappop(candidates)
            if d > -best[0][0] and len(best) >= ef:
                break                                    # nearest candidate is worse than our worst result
            fresh = [n for n in self.links[c][layer] if n not in visited]
            if not fresh:
                continue
            visited.update(fresh)
            for dn, n in zip(self._dist(q, fresh), fresh):
                dn = float(dn)
                if len(best) < ef or dn < -best[0][0]:
                    heapq.heappush(candidates, (dn, n))
                    heapq.heappush(best, (-dn, n))
                    if len(best) > ef:
                        heapq.heappop(best)
        return sorted((-d, n) for d, n in best)

    def _select_neighbours(self, q_id: int, candidates: list[tuple[float, int]], m: int) -> list[int]:
        """Diversity heuristic (Algorithm 4): keep a candidate only if it is closer to the
        new node than to every neighbour already kept. Stops the graph from wiring a node
        to one tight cluster and losing the long links that make search fast."""
        kept: list[int] = []
        for d, c in candidates:              # nearest first
            if len(kept) >= m:
                break
            if not kept or d < float(np.min(self._dist(self.vectors[c], kept))):
                kept.append(c)
        if len(kept) < m:                    # top up with the nearest skipped ones
            for _, c in candidates:
                if len(kept) >= m:
                    break
                if c not in kept:
                    kept.append(c)
        return kept

    # ---- insert (Algorithm 1) --------------------------------------------------------
    def _random_level(self) -> int:
        return int(-math.log(1.0 - self.rng.random()) * self.mL)

    def add(self, vectors: np.ndarray) -> None:
        v = np.asarray(vectors, dtype=np.float32).reshape(-1, self.dim)
        v = v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
        start = len(self.links)
        self.vectors = np.concatenate([self.vectors, v]) if start else v.copy()
        for i in range(start, start + len(v)):
            self._insert(i)

    def _insert(self, i: int) -> None:
        level = self._random_level()
        self.links.append([[] for _ in range(level + 1)])
        if self.entry is None:
            self.entry, self.max_level = i, level
            return
        q = self.vectors[i]
        ep = [self.entry]
        for layer in range(self.max_level, level, -1):          # greedy descent above the new node's level
            ep = [self._search_layer(q, ep, 1, layer)[0][1]]
        for layer in range(min(level, self.max_level), -1, -1):
            found = self._search_layer(q, ep, self.ef_construction, layer)
            m_max = self.M0 if layer == 0 else self.M
            neighbours = self._select_neighbours(i, found, self.M)
            self.links[i][layer] = neighbours
            for n in neighbours:                                 # link back, pruning if over capacity
                nl = self.links[n][layer]
                nl.append(i)
                if len(nl) > m_max:
                    d = self._dist(self.vectors[n], nl)
                    order = sorted(zip(d.tolist(), nl))
                    self.links[n][layer] = self._select_neighbours(n, order, m_max)
            ep = [n for _, n in found]
        if level > self.max_level:
            self.entry, self.max_level = i, level

    # ---- query (Algorithm 5) ---------------------------------------------------------
    def search(self, q: np.ndarray, k: int = 10, ef: int = 64) -> tuple[np.ndarray, np.ndarray]:
        """k nearest by cosine. Returns (ids, similarities), most similar first."""
        if self.entry is None:
            return np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.float32)
        q = np.asarray(q, dtype=np.float32).reshape(self.dim)
        q = q / max(float(np.linalg.norm(q)), 1e-9)
        ep = [self.entry]
        for layer in range(self.max_level, 0, -1):
            ep = [self._search_layer(q, ep, 1, layer)[0][1]]
        found = self._search_layer(q, ep, max(ef, k), 0)[:k]
        ids = np.array([n for _, n in found], dtype=np.int64)
        return ids, np.array([1.0 - d for d, _ in found], dtype=np.float32)

    def search_many(self, Q: np.ndarray, k: int = 10, ef: int = 64) -> tuple[np.ndarray, np.ndarray]:
        """Batch of queries -> (n, k) ids and similarities (padded with -1 / -inf if the index has < k nodes)."""
        Q = np.asarray(Q, dtype=np.float32).reshape(-1, self.dim)
        ids = np.full((len(Q), k), -1, dtype=np.int64)
        sims = np.full((len(Q), k), -np.inf, dtype=np.float32)
        for r, q in enumerate(Q):
            i, s = self.search(q, k, ef)
            ids[r, :len(i)], sims[r, :len(s)] = i, s
        return ids, sims


def exact_search_many(index_vectors: np.ndarray, Q: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Brute-force reference: every query against every vector (what Upstream used before)."""
    V = index_vectors / np.maximum(np.linalg.norm(index_vectors, axis=1, keepdims=True), 1e-9)
    Q = Q / np.maximum(np.linalg.norm(Q, axis=1, keepdims=True), 1e-9)
    sims = Q @ V.T
    k = min(k, V.shape[0])
    top = np.argpartition(-sims, k - 1, axis=1)[:, :k]
    order = np.take_along_axis(sims, top, 1).argsort(axis=1)[:, ::-1]
    top = np.take_along_axis(top, order, 1)
    return top, np.take_along_axis(sims, top, 1)
