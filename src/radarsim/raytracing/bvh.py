"""UF-10-02 build_bvh: deterministic bounding-volume hierarchy of the scene mesh (host only, P11-D10)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..errors import RaytracingError
from ..types import SceneMesh

LEAF_SIZE = 4
MAX_DEPTH = 63


@dataclass(frozen=True)
class BVH:
    node_min: np.ndarray        # float64 [n, 3]
    node_max: np.ndarray        # float64 [n, 3]
    node_left: np.ndarray       # int32 [n], left child (right = left + 1), -1 for a leaf
    node_first: np.ndarray      # int32 [n], first entry of a leaf in tri_order
    node_count: np.ndarray      # int32 [n], entries of a leaf, 0 for an inner node
    tri_order: np.ndarray       # int32 [T]
    depth: int

    @property
    def n_nodes(self) -> int:
        return int(self.node_left.shape[0])


def build_bvh(mesh: SceneMesh) -> BVH:
    """Top-down median split on the longest axis of the triangle centres (ties by triangle index), leaves <= 4."""
    v = mesh.vertices_m[mesh.triangles]
    T = v.shape[0]
    if T == 0:
        raise RaytracingError("empty mesh")
    lo, hi = v.min(axis=1), v.max(axis=1)
    cen = v.mean(axis=1)
    nmin, nmax, left, first, count, order = [], [], [], [], [], []
    queue = [(np.arange(T, dtype=np.int64), 0)]        # breadth first; children are appended as a pair
    depth = 0
    head = 0
    n_nodes = 1
    while head < len(queue):
        idx, level = queue[head]
        queue[head] = None
        head += 1
        depth = max(depth, level)
        if depth > MAX_DEPTH:
            raise RaytracingError("bvh too deep")
        nmin.append(np.nextafter(lo[idx].min(axis=0), -np.inf))
        nmax.append(np.nextafter(hi[idx].max(axis=0), np.inf))
        if idx.size <= LEAF_SIZE:
            left.append(-1)
            first.append(len(order))
            count.append(idx.size)
            order.extend(np.sort(idx).tolist())
            continue
        c = cen[idx]
        axis = int(np.argmax(c.max(axis=0) - c.min(axis=0)))
        idx = idx[np.lexsort((idx, c[:, axis]))]
        half = idx.size // 2
        left.append(n_nodes)
        first.append(0)
        count.append(0)
        n_nodes += 2
        queue.append((idx[:half], level + 1))
        queue.append((idx[half:], level + 1))
    return BVH(np.array(nmin), np.array(nmax), np.array(left, np.int32), np.array(first, np.int32),
               np.array(count, np.int32), np.array(order, np.int32), depth)
