"""UF-10-05 equivalent_position, UF-10-08 po_amplitude, UF-10-11 CellAccumulator (REQ-033, P11-D12, P11-D13)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import CONCRETE, METAL, canonical_mesh, mesh_of  # noqa: E402

from radarsim.errors import RaytracingError  # noqa: E402
from radarsim.raytracing import Intersector, equivalent_position  # noqa: E402
from radarsim.raytracing.chains import MeshDevice, trace_chains  # noqa: E402
from radarsim.raytracing.equivalent import CellAccumulator  # noqa: E402
from radarsim.testing import CPU  # noqa: E402

LAM = 299792458.0 / 9.65e9
K = 2 * np.pi / LAM
RADAR = np.array([0.0, 5000.0, 5000.0])


def _rcs(target, channel, max_order, spacing=0.5):
    """Complex block-centre return (m) and the merged rows of one mesh target."""
    mesh = mesh_of([target])
    ix = Intersector(mesh, CPU)
    lo, hi = mesh.bbox()
    pos, amp, order, _p = trace_chains(ix, MeshDevice(mesh, ix), RADAR, 0.5 * (lo + hi), spacing * LAM, max_order, K, channel,
                                       0.1, {})
    return (amp * np.exp(-2j * K * (np.linalg.norm(pos - RADAR, axis=1) - np.linalg.norm(RADAR)))).sum() if len(amp) else 0j, pos


def _db(x):
    return 20 * np.log10(abs(x))


# ---------------------------------------------------------------- UF-10-05
def test_equivalent_position_matches_total_path():
    """2 |R - p_eq| equals the traced path length; invalid input raises; empty input is empty."""
    rng = np.random.default_rng(0)
    a, b, d = rng.normal(0, 20, (50, 3)), rng.normal(0, 20, (50, 3)), rng.uniform(0, 40, 50)
    p = equivalent_position(a, b, d, RADAR)
    L = np.linalg.norm(a - RADAR, axis=1) + d + np.linalg.norm(b - RADAR, axis=1)
    np.testing.assert_allclose(2 * np.linalg.norm(p - RADAR, axis=1), L, rtol=1e-15)
    assert equivalent_position(a[:0], b[:0], d[:0], RADAR).shape == (0, 3)
    with pytest.raises(RaytracingError):
        equivalent_position(a, b, -d, RADAR)


def test_single_bounce_position_is_hit_point():
    """With one interaction the equivalent point is the hit point."""
    a = np.random.default_rng(0).normal(0, 20, (50, 3))
    np.testing.assert_allclose(equivalent_position(a, a, np.zeros(50), RADAR), a, atol=1e-9)


def test_phase_error_small_at_block_edge_for_mirror_chains():
    """Ground-wall paths: the phase of the equivalent point stays within 0.1 rad of the exact path 0.4 deg off-centre."""
    rng = np.random.default_rng(2)
    z, x = rng.uniform(0, 15, 200), rng.uniform(-30, 30, 200)
    pm = np.column_stack([x, np.zeros(200), z])
    src = RADAR * [1, 1, -1]
    t = -src[2] / (z - src[2])
    p1 = src + t[:, None] * (pm - src)
    q = equivalent_position(p1, pm, np.linalg.norm(pm - p1, axis=1), RADAR)
    R = RADAR + [np.linalg.norm(RADAR) * np.tan(np.radians(0.4)), 0, 0]
    exact = np.linalg.norm(R * [1, 1, -1] - pm, axis=1) + np.linalg.norm(R - pm, axis=1)
    assert np.max(np.abs(K * (2 * np.linalg.norm(R - q, axis=1) - exact))) < 0.1


# ---------------------------------------------------------------- UF-10-08
def test_plate_tube_sum_matches_analytic_rcs():
    """The tubes of a 1 m plate at normal incidence add up to 4 pi A^2 / lambda^2 within 0.2 dB, HH = VV."""
    ref = 10 * np.log10(4 * np.pi / LAM ** 2)
    hh, vv = (_rcs(canonical_mesh("plate", "p", (0, 0, 0)), c, 1)[0] for c in ("HH", "VV"))
    assert abs(_db(hh) - ref) < 0.2 and abs(_db(vv) - ref) < 0.2
    assert abs(np.angle(hh * np.conj(vv))) < 1e-3
    assert _db(_rcs(canonical_mesh("plate", "p", (0, 0, 0)), "HV", 1)[0]) < ref - 60


def test_dihedral_rcs_and_copol_phase():
    """A 1 m dihedral: 8 pi a^2 b^2 / lambda^2 within 0.2 dB, HH-VV 180 deg, and at least 20 dB less with one bounce."""
    ref = 10 * np.log10(8 * np.pi / LAM ** 2)
    d = canonical_mesh("dihedral", "d", (0, 0, 0))
    hh, vv = (_rcs(d, c, 3)[0] for c in ("HH", "VV"))
    assert abs(_db(hh) - ref) < 0.2 and abs(_db(vv) - ref) < 0.2
    assert abs(abs(np.degrees(np.angle(hh * np.conj(vv)))) - 180) < 0.5
    assert _db(_rcs(d, "HH", 1)[0]) < ref - 20


def test_trihedral_rcs_and_copol_phase():
    """A 1 m triangular trihedral: 4 pi a^4 / (3 lambda^2) within 0.3 dB, HH-VV 0 deg."""
    ref = 10 * np.log10(4 * np.pi / 3 / LAM ** 2)
    t = canonical_mesh("trihedral", "t", (0, 0, 0))
    hh, vv = (_rcs(t, c, 3)[0] for c in ("HH", "VV"))
    assert abs(_db(hh) - ref) < 0.3 and abs(_db(vv) - ref) < 0.3
    assert abs(np.degrees(np.angle(hh * np.conj(vv)))) < 1.0
    assert _db(_rcs(t, "HH", 1)[0]) < ref - 20


def test_dielectric_plate_scales_with_fresnel():
    """A concrete plate returns |R(0)|^2 of the metal plate."""
    a = _rcs(canonical_mesh("plate", "p", (0, 0, 0), surface=METAL), "HH", 1)[0]
    b = _rcs(canonical_mesh("plate", "p", (0, 0, 0), surface=CONCRETE), "HH", 1)[0]
    from radarsim.scattering import material_record
    e = material_record({"name": "concrete"}, 9.65e9, "x").eps
    assert abs(_db(b) - _db(a) - 20 * np.log10(abs((1 - np.sqrt(e)) / (1 + np.sqrt(e))))) < 0.01


def test_off_specular_roof_has_no_grating_lobe():
    """A 4 m horizontal metal plate seen at 45 deg stays 60 dB below its specular return (tube sinc weight)."""
    s = 2.0
    roof = {"id": "r", "kind": "mesh", "vertices_m": [[-s, -s, 0], [s, -s, 0], [s, s, 0], [-s, s, 0]],
            "triangles": [[0, 1, 2], [0, 2, 3]], "groups": {"default": METAL}}
    assert _db(_rcs(roof, "HH", 1)[0]) < 10 * np.log10(4 * np.pi * 16.0 ** 2 / LAM ** 2) - 60


# ---------------------------------------------------------------- UF-10-11
def _cloud(n=3000, seed=1):
    rng = np.random.default_rng(seed)
    pos = rng.uniform(-1, 1, (n, 3)) * [3.0, 0.02, 0.02]
    amp = np.exp(1j * rng.normal(0, 0.3, n)) * rng.uniform(0.5, 1, n)
    return pos, amp, np.tile(np.array([[1, 2, -1]], np.int32), (n, 1))


def _merge(pos, amp, path, splits=1, cell=0.1, center=(0, 0, 0), order=2):
    acc = CellAccumulator(RADAR, K, cell, center)
    for idx in np.array_split(np.arange(len(pos)), splits):
        acc.add(order, pos[idx], amp[idx], path[idx])
    return acc.finish()


def _field(pos, amp, R):
    return (amp * np.exp(-2j * K * (np.linalg.norm(pos - R, axis=1) - np.linalg.norm(R)))).sum()


def test_merge_preserves_coherent_sum_at_block_center():
    """The merged rows give the same coherent sum at the block-centre radar."""
    pos, amp, path = _cloud()
    p, a, o, t = _merge(pos, amp, path)
    assert len(a) < 200 and np.all(o == 2) and np.all(t[:, 0] == 1)
    assert abs(_field(p, a, RADAR) / _field(pos, amp, RADAR) - 1) < 1e-9


def test_merge_error_below_tolerance_at_block_edge():
    """0.4 deg off the block centre the merged field differs by less than -40 dB of the total amplitude."""
    pos, amp, path = _cloud()
    p, a, *_ = _merge(pos, amp, path)
    R = RADAR + [np.linalg.norm(RADAR) * np.tan(np.radians(0.4)), 0, 0]
    assert abs(_field(p, a, R) - _field(pos, amp, R)) < 1e-2 * np.abs(amp).sum()


def test_merge_is_independent_of_input_order():
    """Splitting the input into batches or permuting it changes the result only by rounding."""
    pos, amp, path = _cloud()
    a = _merge(pos, amp, path)
    q = np.random.default_rng(5).permutation(len(pos))
    for b in (_merge(pos, amp, path, 7), _merge(pos[q], amp[q], path[q], 3)):
        np.testing.assert_allclose(a[0], b[0], atol=1e-9)
        np.testing.assert_allclose(a[1], b[1], rtol=1e-9, atol=1e-9)


def test_points_on_cell_boundary_stay_in_one_cell():
    """Points on a line at a round coordinate (a wall base) are not split by rounding noise; overflow raises."""
    n = 500
    pos = np.column_stack([np.full(n, 0.05), np.full(n, 5.0) + np.random.default_rng(1).normal(0, 1e-12, n), np.zeros(n)])
    assert len(_merge(pos, np.ones(n, complex), np.zeros((n, 3), np.int32))[1]) == 1
    with pytest.raises(RaytracingError):
        _merge(pos * np.nan, np.ones(n, complex), np.zeros((n, 3), np.int32))
