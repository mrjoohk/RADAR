"""UF-03-01 canonical_rcs, UF-03-03 sample_surface (REQ-009)."""
import math

import numpy as np
import pytest

from radarsim.constants import C0
from radarsim.errors import SceneError
from radarsim.scene import canonical_rcs, sample_surface


def _db(x):
    return 10 * math.log10(x)


def test_canonical_rcs_matches_closed_form_0p01db():
    lam = C0 / 9.65e9
    expect = {("plate", (1.0, 1.0)): 4 * math.pi * 1.0 / lam ** 2,
              ("dihedral", (1.0, 1.0)): 8 * math.pi / lam ** 2,
              ("trihedral", (1.0,)): 4 * math.pi / (3 * lam ** 2),
              ("sphere", (1.0,)): math.pi}
    for (kind, dims), ref in expect.items():
        assert abs(_db(canonical_rcs(kind, dims, 9.65e9)) - _db(ref)) <= 0.01, kind


def test_canonical_rcs_rejects_below_optical_region():
    with pytest.raises(SceneError) as ei:
        canonical_rcs("trihedral", (1.0,), 1.3e9, "tri")  # λ = 0.23 m -> 10λ = 2.3 m > 1 m
    assert "below optical region" in ei.value.detail and ei.value.target_id == "tri"
    for kind, dims, detail in [("cone", (1.0,), "unknown canonical kind"), ("plate", (1.0,), "invalid dims"),
                               ("plate", (1.0, -1.0), "invalid dims")]:
        with pytest.raises(SceneError) as ei:
            canonical_rcs(kind, dims, 9.65e9)
        assert detail in ei.value.detail


def test_surface_sigma_sum_equals_sigma0_area():
    poly = [[0, 0], [40, 0], [40, 10], [20, 25], [0, 10]]  # concave-free pentagon, area 700 m^2
    area = 40 * 10 + 0.5 * 40 * 15
    rng = np.random.default_rng(3)
    s = sample_surface(poly, 0.0, -10.0, 12, 0.08, rng, "srf")
    assert s.n == math.ceil(12 * area / 0.08)
    assert abs(s.sigma_m2.sum() - 0.1 * area) / (0.1 * area) <= 1e-12
    assert np.all((s.phase0_rad >= 0) & (s.phase0_rad < 2 * math.pi))
    cw = sample_surface(poly[::-1], 0.0, -10.0, 12, 0.08, np.random.default_rng(3), "srf")  # clockwise accepted
    assert cw.n == s.n
    for bad, msg in [([[0, 0], [1, 1], [1, 0], [0, 1]], "invalid polygon"), ([[0, 0], [1, 0]], "invalid polygon")]:
        with pytest.raises(SceneError) as ei:
            sample_surface(bad, 0.0, -10.0, 12, 0.08, rng)
        assert msg in ei.value.detail
    with pytest.raises(SceneError) as ei:
        sample_surface(poly, 0.0, -10.0, 9, 0.08, rng)
    assert "density below 10" in ei.value.detail


def test_surface_points_uniform_inside_polygon():
    from scipy import stats
    poly = [[0, 0], [30, 0], [30, 20], [0, 20]]
    s = sample_surface(poly, 2.0, 0.0, 10, 0.05, np.random.default_rng(11))
    x, y, z = s.pos_m.T
    assert np.all((x >= 0) & (x <= 30) & (y >= 0) & (y <= 20)) and np.all(z == 2.0)
    assert stats.kstest(x / 30, "uniform").pvalue > 1e-3
    assert stats.kstest(y / 20, "uniform").pvalue > 1e-3
    tri = sample_surface([[0, 0], [10, 0], [0, 10]], 0.0, 0.0, 10, 0.01, np.random.default_rng(1))
    assert np.all(tri.pos_m[:, 0] + tri.pos_m[:, 1] <= 10 + 1e-9)


def test_surface_deterministic_for_seed():
    poly = [[0, 0], [10, 0], [10, 10], [0, 10]]
    a = sample_surface(poly, 0.0, -5.0, 10, 0.1, np.random.default_rng(7))
    b = sample_surface(poly, 0.0, -5.0, 10, 0.1, np.random.default_rng(7))
    c = sample_surface(poly, 0.0, -5.0, 10, 0.1, np.random.default_rng(8))
    assert np.array_equal(a.pos_m, b.pos_m) and np.array_equal(a.phase0_rad, b.phase0_rad)
    assert not np.array_equal(a.pos_m, c.pos_m)
