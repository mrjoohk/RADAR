"""UF-10-03 Intersector.query: ray-triangle test (REQ-032)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import raw_mesh  # noqa: E402

from radarsim.errors import RaytracingError  # noqa: E402
from radarsim.raytracing import Intersector  # noqa: E402
from radarsim.testing import CPU  # noqa: E402

TRI = np.array([[[0.0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0.0, 0, 1], [0, 1, 1], [1, 0, 1]]])


def test_hit_distance_and_index_on_known_triangles():
    """Closest hit, distance, both sides, and t_max."""
    ix = Intersector(raw_mesh(TRI), CPU)
    o = np.array([[0.2, 0.2, -2.0], [0.2, 0.2, 5.0], [0.9, 0.9, -2.0]])
    d = np.array([[0, 0, 1.0], [0, 0, -1.0], [0, 0, 1.0]])
    hit, t = ix.query(o, d, np.inf, mode="closest")
    assert hit.tolist() == [0, 1, -1]
    np.testing.assert_allclose(t[:2], [2.0, 4.0], rtol=1e-14)
    assert np.isinf(t[2])
    assert ix.query(o, d, 1.9, mode="any")[0].tolist() == [-1, -1, -1]


def test_no_gap_on_shared_edges_random_rays():
    """A closed fan of triangles around a vertex: rays through shared edges and the vertex always hit."""
    rng = np.random.default_rng(3)
    ang = np.sort(rng.uniform(0, 2 * np.pi, 12))
    rim = np.column_stack([np.cos(ang), np.sin(ang), rng.normal(0, 0.1, 12)]) * 50.0 + [0.0, 0.0, 3.0]
    c = np.array([0.123, -0.456, 2.0])
    tris = np.array([[c, rim[i], rim[(i + 1) % 12]] for i in range(12)])
    ix = Intersector(raw_mesh(tris), CPU)
    w = rng.random((4000, 1))
    target = np.concatenate([(c + w * (rim[rng.integers(0, 12, 4000)] - c) * 0.99), np.tile(c, (100, 1))])
    o = np.array([100.0, 4000.0, 5000.0]) + rng.normal(0, 30, target.shape)
    d = target - o
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    assert np.all(ix.query(o, d, np.inf, mode="any")[0] >= 0)


def test_exclude_triangle_and_face():
    """An excluded triangle or face is ignored."""
    ix = Intersector(raw_mesh(TRI, faces=[0, 1]), CPU)
    o, d = np.array([[0.2, 0.2, -2.0]]), np.array([[0, 0, 1.0]])
    assert ix.query(o, d, np.inf, [0], None, "closest")[0][0] == 1
    assert ix.query(o, d, np.inf, None, [0], "closest")[0][0] == 1
    assert ix.query(o, d, np.inf, [1], [0], "closest")[0][0] == -1


def test_parallel_and_degenerate_rays_miss():
    """Rays in the triangle plane miss, axis-aligned rays work, non-finite rays raise."""
    ix = Intersector(raw_mesh(TRI), CPU)
    assert ix.query([[-1.0, 0.2, 0.0]], [[1.0, 0, 0]], np.inf, mode="any")[0][0] == -1
    assert ix.query([[0.2, 0.2, -1.0]], [[0.0, 0.0, 1.0]], 0.5, mode="any")[0][0] == -1
    with pytest.raises(RaytracingError):
        ix.query([[np.nan, 0, 0]], [[0, 0, 1.0]], np.inf)
