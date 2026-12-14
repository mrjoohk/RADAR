"""UF-10-02 build_bvh and UF-10-03 traversal (REQ-032, REQ-036)."""
import dataclasses
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import gpu_or_skip, raw_mesh  # noqa: E402

from radarsim.raytracing import Intersector, build_bvh  # noqa: E402
from radarsim.raytracing.bvh import BVH  # noqa: E402
from radarsim.testing import CPU, backend_handle  # noqa: E402


def _cloud(n, seed=1):
    rng = np.random.default_rng(seed)
    c = rng.uniform(-50, 50, (n, 1, 3))
    return c + rng.normal(0, 2.0, (n, 3, 3))


def _rays(n, seed=2):
    rng = np.random.default_rng(seed)
    o = rng.uniform(-80, 80, (n, 3))
    d = rng.uniform(-40, 40, (n, 3)) - o
    return o, d / np.linalg.norm(d, axis=1, keepdims=True)


def test_every_triangle_appears_once():
    """tri_order is a permutation and the leaves cover it."""
    b = build_bvh(raw_mesh(_cloud(333)))
    assert sorted(b.tri_order.tolist()) == list(range(333))
    leaf = b.node_left < 0
    assert b.node_count[leaf].sum() == 333 and b.node_count[leaf].max() <= 4 and np.all(b.node_count[~leaf] == 0)


def test_child_boxes_contain_triangles():
    """Every leaf triangle lies inside the boxes of its leaf and of all ancestors."""
    tv = _cloud(200)
    b = build_bvh(raw_mesh(tv))

    def walk(i, lo, hi):
        assert np.all(b.node_min[i] >= lo - 1e-9) and np.all(b.node_max[i] <= hi + 1e-9)
        if b.node_left[i] < 0:
            v = tv[b.tri_order[b.node_first[i]:b.node_first[i] + b.node_count[i]]].reshape(-1, 3)
            assert np.all(v > b.node_min[i]) and np.all(v < b.node_max[i])
            return
        for c in (b.node_left[i], b.node_left[i] + 1):
            walk(c, b.node_min[i], b.node_max[i])

    walk(0, b.node_min[0], b.node_max[0])
    assert b.depth <= 10


def test_build_is_deterministic():
    """Two builds of the same mesh are bit-identical."""
    a, b = build_bvh(raw_mesh(_cloud(500))), build_bvh(raw_mesh(_cloud(500)))
    for f in dataclasses.fields(BVH):
        assert np.array_equal(getattr(a, f.name), getattr(b, f.name)), f.name


def test_coincident_centroids_terminate():
    """Identical triangles are split by index; a single triangle is a leaf."""
    t = np.tile(_cloud(1), (100, 1, 1))
    b = build_bvh(raw_mesh(t))
    assert sorted(b.tri_order.tolist()) == list(range(100)) and b.depth <= 8
    assert build_bvh(raw_mesh(_cloud(1))).n_nodes == 1


def _brute(tv, o, d):
    """Independent closest hit by Moeller-Trumbore over all triangles."""
    best, idx = np.full(len(o), np.inf), np.full(len(o), -1)
    for i, (a, b, c) in enumerate(tv):
        e1, e2 = b - a, c - a
        p = np.cross(d, e2)
        det = p @ e1
        s = o - a
        u = np.einsum("ij,ij->i", s, p) / det
        q = np.cross(s, e1)
        v = np.einsum("ij,ij->i", d, q) / det
        t = q @ e2 / det
        ok = (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-6) & (t < best)
        best[ok], idx[ok] = t[ok], i
    return idx, best


def test_bvh_matches_bruteforce_any_and_closest():
    """Closest hits equal an independent brute-force test; any-hit finds a hit exactly when closest does."""
    tv = _cloud(400)
    o, d = _rays(3000)
    ix = Intersector(raw_mesh(tv), CPU)
    hit, t = ix.query(o, d, np.inf, mode="closest")
    bi, bt = _brute(tv, o, d)
    assert np.array_equal(hit, bi)
    np.testing.assert_allclose(t[hit >= 0], bt[hit >= 0], rtol=1e-9)
    assert 0.1 < np.mean(hit >= 0) < 0.95
    assert np.array_equal(ix.query(o, d, np.inf, mode="any")[0] >= 0, hit >= 0)


def test_gpu_matches_cpu_hits():
    """The GPU kernel gives the same hits and bit-identical distances as the CPU."""
    gpu_or_skip()
    tv = _cloud(400)
    o, d = _rays(50_000, 5)
    cpu, gpu = Intersector(raw_mesh(tv), CPU), Intersector(raw_mesh(tv), backend_handle("gpu"))
    h1, t1 = cpu.query(o, d, np.inf, mode="closest")
    h2, t2 = gpu.query(o, d, np.inf, mode="closest")
    assert np.array_equal(h1, h2.get()) and np.array_equal(t1, t2.get())
    tm = np.random.default_rng(1).uniform(1, 80, len(o))
    assert np.array_equal(cpu.query(o, d, tm, mode="any")[0] >= 0, gpu.query(o, d, tm, mode="any")[0].get() >= 0)


def test_empty_mesh_is_refused():
    """UF-10-02: a mesh without triangles is an internal error."""
    import dataclasses

    import pytest
    from radarsim.errors import RaytracingError
    from radarsim.raytracing.bvh import build_bvh as build
    m = raw_mesh([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]])
    with pytest.raises(RaytracingError, match="empty mesh"):
        build(dataclasses.replace(m, triangles=m.triangles[:0]))
