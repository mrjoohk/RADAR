"""UF-04-10 sky_view_factors against analytic geometries (IR:REQ-014), judged with UF-10-08."""
from __future__ import annotations

import numpy as np
import pytest

from radarsim.runner import probe_gpu

from irsim.errors import ConfigError
from irsim.evaluation.references import svf_analytic_reference
from irsim.render.thermal_geometry import fibonacci_hemisphere, sky_view_factors
from irsim.thermal.facets import build_thermal_facets
from irsim.types import GroundModel, SceneMesh

BACKEND = "gpu" if probe_gpu() else "cpu"


def _mesh(quads):
    v, f = [], []
    for q in quads:
        b = len(v)
        v += q
        f += [[b, b + 1, b + 2], [b, b + 2, b + 3]]
    v = np.array(v, float)
    f = np.array(f, np.int32)
    p = v[f]
    c = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    a = 0.5 * np.linalg.norm(c, axis=1)
    n = len(f)
    return SceneMesh(v, f, c / (2 * a[:, None]), a, np.zeros(n, np.int16), np.zeros(n, np.int16), np.zeros(n, np.int16),
                     np.full(n, np.nan), ("m",))


def test_fibonacci_directions():
    d = fibonacci_hemisphere(1024)
    assert np.allclose(np.linalg.norm(d, axis=1), 1.0) and np.all(d[:, 2] > 0)
    assert np.mean(d[:, 2]) == pytest.approx(0.5, abs=1e-3)               # uniform solid angle on z ∈ (0, 1)
    assert np.sum(d[:, 2]) * 2 / 1024 == pytest.approx(1.0, abs=1e-3)      # open horizontal surface


@pytest.mark.slow
def test_open_wall_canyon_analytic():
    L = 100.0
    # open ground and a vertical wall (length 40 × height 2, i.e. ≥ 20 × the height)
    wall = _mesh([[[0.0, -20.0, 0.0], [0.0, 20.0, 0.0], [0.0, 20.0, 2.0], [0.0, -20.0, 2.0]]])
    fac, pts = build_thermal_facets(wall, GroundModel((), 0, 300.0), 1.0, (20.0, 22.0, -1.0, 1.0), 16,
                                    np.random.default_rng(0))
    v = sky_view_factors(fac, pts, wall, 1024, 0.05, BACKEND)
    open_cells = v[fac.kind == 1]
    assert np.all(np.abs(open_cells - svf_analytic_reference("open_horizontal")) <= 0.01)
    assert np.all(np.abs(v[:2] - svf_analytic_reference("vertical_wall")) <= 0.01)
    # canyon W = 10 m, H = 10 m, length 200 m: floor centre cell
    canyon = _mesh([[[-5, -L, 0], [-5, L, 0], [-5, L, 10], [-5, -L, 10]], [[5, -L, 0], [5, -L, 10], [5, L, 10], [5, L, 0]]])
    fac, pts = build_thermal_facets(canyon, GroundModel((), 0, 300.0), 1.0, (-0.5, 0.5, -0.5, 0.5), 16,
                                    np.random.default_rng(0))
    v = sky_view_factors(fac, pts, canyon, 1024, 0.1, BACKEND)
    ref = svf_analytic_reference("canyon_floor_center", {"H_m": 10.0, "W_m": 10.0})
    assert abs(v[fac.kind == 1][0] - ref) <= 0.02
    assert v[fac.kind == 2][0] == 1.0


def test_svf_direction_count_guard():
    wall = _mesh([[[0.0, -1.0, 0.0], [0.0, 1.0, 0.0], [0.0, 1.0, 1.0], [0.0, -1.0, 1.0]]])
    fac, pts = build_thermal_facets(wall, GroundModel((), 0, 300.0), 1.0, (1.0, 2.0, -1.0, 1.0), 4,
                                    np.random.default_rng(0))
    with pytest.raises(ConfigError) as ei:
        sky_view_factors(fac, pts, wall, 32, 0.1)
    assert (ei.value.key, ei.value.violated_rule) == ("thermal.svf_directions", "out_of_range")
