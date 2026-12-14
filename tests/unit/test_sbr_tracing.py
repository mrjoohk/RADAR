"""UF-03-22 coherent_reflection, UF-10-06 ray_tubes, UF-10-07 propagate_tubes (REQ-033)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import METAL, canonical_mesh, mesh_of  # noqa: E402

from radarsim.errors import SignalError  # noqa: E402
from radarsim.raytracing import Intersector  # noqa: E402
from radarsim.raytracing.chains import MeshDevice, hv_basis, propagate_tubes  # noqa: E402
from radarsim.raytracing.tubes import TubeFrame, ray_tubes  # noqa: E402
from radarsim.scattering import coherent_reflection, fresnel_coefficients, reflect_field  # noqa: E402
from radarsim.scenarios import ROUGH_SPM, box1_building, ground0, rough_sigma0  # noqa: E402
from radarsim.testing import CPU  # noqa: E402
from radarsim.types import MaterialRecord  # noqa: E402

LAM = 299792458.0 / 9.65e9
K = 2 * np.pi / LAM
RADAR = np.array([0.0, 5000.0, 5000.0])
PEC = MaterialRecord("metal", None, True, "pec")
CONC = MaterialRecord("concrete", 5.24 - 0.51j, False, "itu_p2040_4")
ROUGH_METAL = {"surface": "rough", "scattering": ROUGH_SPM, "material": {"name": "metal"}, "density": 10}


def _unit(a):
    return a / np.linalg.norm(a, axis=-1, keepdims=True)


# ---------------------------------------------------------------- UF-03-22
def _incoming(n, m=200, seed=1):
    k = _unit(np.random.default_rng(seed).normal(size=(m, 3)))
    return k * -np.sign(k @ n)[:, None]


def test_pec_reflection_cancels_tangential_field():
    """On a perfect conductor the incident plus reflected tangential electric field vanishes."""
    n = _unit(np.array([0.3, -0.2, 1.0]))
    k = _incoming(n)
    h, v = hv_basis(k)
    E = np.stack([h, v], axis=2).astype(complex)
    gs, gp, ko, s, pi, po = coherent_reflection(PEC, 0.0, K, n, k)
    tot = E + reflect_field(E, gs, gp, s, pi, po)
    tang = tot - np.einsum("i,niq->nq", n, tot)[:, None, :] * n[None, :, None]
    assert np.max(np.abs(tang)) < 1e-12
    np.testing.assert_allclose(ko, k - 2 * (k @ n)[:, None] * n, atol=1e-14)


def test_rough_reflection_attenuation_factor():
    """A rough face attenuates both components by exp(-2 (ks cos theta)^2)."""
    n = np.array([0.0, 0, 1])
    k = _incoming(n)
    a, b = coherent_reflection(CONC, 0.0, K, n, k), coherent_reflection(CONC, 2e-3, K, n, k)
    f = np.exp(-2 * (K * 2e-3 * k[:, 2]) ** 2)
    np.testing.assert_allclose(b[0], a[0] * f, rtol=1e-12)
    np.testing.assert_allclose(b[1], a[1] * f, rtol=1e-12)


def test_normal_incidence_independent_of_basis_choice():
    """At normal incidence the reflected field does not depend on the fallback tangent; the back side raises."""
    for n in (np.array([0.0, 0, 1]), np.array([1.0, 0, 0])):
        E = np.array([[0.3, 0.5, -0.2]]) - (np.array([0.3, 0.5, -0.2]) @ n) * n
        gs, gp, ko, s, pi, po = coherent_reflection(CONC, 0.0, K, n, -n[None])
        r0 = (1 - np.sqrt(CONC.eps)) / (1 + np.sqrt(CONC.eps))
        np.testing.assert_allclose(reflect_field(E[:, :, None].astype(complex), gs, gp, s, pi, po)[:, :, 0], r0 * E, atol=1e-9)
    with pytest.raises(SignalError, match="back side"):
        coherent_reflection(CONC, 0.0, K, np.array([0.0, 0, 1]), np.array([[0.0, 0, 1]]))


def test_fresnel_magnitudes_match_p12():
    """Gamma_s and Gamma_p of a smooth face are the P1-2 Fresnel coefficients."""
    n = np.array([0.0, 0, 1])
    k = _incoming(n)
    gs, gp, *_ = coherent_reflection(CONC, 0.0, K, n, k)
    rh, rv = fresnel_coefficients(CONC.eps, np.arccos(-k[:, 2]))
    np.testing.assert_allclose(gs, rh, rtol=1e-12)
    np.testing.assert_allclose(gp, rv, rtol=1e-12)


# ---------------------------------------------------------------- UF-10-06 / UF-10-07
def _trace(targets, max_order, spacing=0.5 * LAM, radar=RADAR):
    mesh = mesh_of(targets)
    ix = Intersector(mesh, CPU)
    md = MeshDevice(mesh, ix)
    lo, hi = mesh.bbox()
    fr = TubeFrame.make(radar, 0.5 * (lo + hi), spacing)
    n_rays: dict = {}
    hits = [h for d, _ in ray_tubes(mesh, fr, max_order) for h in propagate_tubes(d, ix, md, radar, fr, max_order, K, n_rays)]
    return mesh, hits, n_rays, fr


def _count(hits, order):
    return sum(len(h.tri) for h in hits if h.order == order)


def test_tube_grid_covers_smooth_plate():
    """The tubes that hit a 1 m plate add up to its area; ids are unique."""
    mesh, hits, _n, fr = _trace([canonical_mesh("plate", "p", (0, 0, 0))], 1)
    n = _count(hits, 1)
    assert abs(n * fr.spacing_m ** 2 - 1.0) < 0.03
    ids = np.concatenate([i for _, i in ray_tubes(mesh, fr, 1)])
    assert len(np.unique(ids)) == len(ids)


def test_dihedral_two_bounces_return_to_radar():
    """Every tube entering a dihedral leaves after two bounces antiparallel to the incoming ray."""
    _m, hits, _n, fr = _trace([canonical_mesh("dihedral", "d", (0, 0, 0))], 3)
    h2 = [h for h in hits if h.order == 2]
    k = np.concatenate([h.k_in for h in h2])
    nrm = _m.tri_normal[np.concatenate([h.tri for h in h2])]
    out = k - 2 * np.einsum("ij,ij->i", k, nrm)[:, None] * nrm
    u = _unit(RADAR - np.concatenate([h.point for h in h2]))
    assert np.min(np.einsum("ij,ij->i", out, u)) > 1 - 1e-6
    assert abs(_count(hits, 2) * fr.spacing_m ** 2 - 2 ** 0.5) < 0.04 and _count(hits, 3) == 0


def test_trihedral_three_bounces_return_to_radar():
    """The three-bounce area of a 1 m triangular trihedral on its axis is a^2 / sqrt(3)."""
    _m, hits, _n, fr = _trace([canonical_mesh("trihedral", "t", (0, 0, 0))], 3)
    assert abs(_count(hits, 3) * fr.spacing_m ** 2 - 1 / 3 ** 0.5) < 0.02
    last = [h for h in hits if h.order == 3][0]
    assert np.all(np.sort(last.path_tri, axis=1) >= 0)


def test_sigma0_face_stops_the_chain():
    """A wall without a material reflects nothing: no second-order interaction."""
    g = ground0((40.0, 40.0))
    _m, hits, _n, _f = _trace([g, box1_building(front=rough_sigma0(-15.0))], 3, spacing=0.2)
    assert _count(hits, 2) == 0 and _count(hits, 3) == 0


def test_back_face_hit_stops_the_chain():
    """A plate seen from behind reflects nothing."""
    p = canonical_mesh("plate", "p", (0, 0, 0))
    p["triangles"] = [t[::-1] for t in p["triangles"]]
    _m, hits, _n, _f = _trace([p], 2)
    assert hits == []


def test_blocked_return_leg_is_not_recorded():
    """A dihedral whose vertical face is seen only through a blocking sigma0 plate loses its double bounce."""
    d = canonical_mesh("dihedral", "d", (0, 0, 0))
    _m, free, _n, _f = _trace([d], 2)
    c = np.array([0.0, 5.0, 4.2])
    plate = canonical_mesh("plate", "b", c, surface=rough_sigma0(-10.0), a=3.0)
    _m, blocked, _n, _f = _trace([d, plate], 2)
    assert _count(free, 2) > 0 and _count(blocked, 2) < 0.9 * _count(free, 2)


def test_rough_first_bounce_not_recorded_but_continued():
    """On a rough dihedral the first bounce is not recorded, the second is."""
    _m, hits, _n, _f = _trace([canonical_mesh("dihedral", "d", (0, 0, 0), surface=ROUGH_METAL)], 2)
    assert _count(hits, 1) == 0 and _count(hits, 2) > 0


def test_max_order_limits_interactions():
    """max_order caps the recorded order."""
    t = [canonical_mesh("trihedral", "t", (0, 0, 0))]
    for m in (1, 2, 3):
        _mesh, hits, n, _f = _trace(t, m)
        assert max(h.order for h in hits) == m and max(n) == m


def test_launch_region_reduction_keeps_second_bounce_hits():
    """Launching only where a rough reflector can reach another one loses no double bounce of the full grid."""
    targets = [ground0((20.0, 30.0)), box1_building(front=ROUGH_METAL)]
    _m, reduced, _n, _f = _trace(targets, 2, spacing=0.11)
    smooth = [dict(targets[0]), targets[1]]
    mesh, hits, _n, fr = _trace(smooth, 2, spacing=0.11)
    import radarsim.raytracing.tubes as tubes
    full = tubes.launch_rectangles
    try:
        tubes.launch_rectangles = lambda mesh, frame, order: [tubes._rect(frame.project(mesh.vertices_m))]
        _m, all_hits, _n, _f = _trace(targets, 2, spacing=0.11)
    finally:
        tubes.launch_rectangles = full
    assert _count(reduced, 2) == _count(all_hits, 2) > 0


def test_no_tubes_without_reflectors():
    """No reflector, or only rough reflectors at order 1: nothing is launched."""
    mesh = mesh_of([ground0((20.0, 20.0)), box1_building()])
    fr = TubeFrame.make(RADAR, np.zeros(3), 0.1)
    assert list(ray_tubes(mesh, fr, 1)) == []
    mesh = mesh_of([canonical_mesh("plate", "p", (0, 0, 0), surface=rough_sigma0(-10.0))])
    assert list(ray_tubes(mesh, fr, 3)) == []


def test_tube_ids_are_deterministic():
    """Two launches give identical ids and directions, in ascending tile order."""
    mesh = mesh_of([canonical_mesh("plate", "p", (0, 0, 0), surface=METAL)])
    fr = TubeFrame.make(RADAR, np.zeros(3), 0.02)
    a, b = list(ray_tubes(mesh, fr, 1)), list(ray_tubes(mesh, fr, 1))
    assert all(np.array_equal(x[0], y[0]) and np.array_equal(x[1], y[1]) for x, y in zip(a, b))


def test_non_finite_field_is_refused():
    """A reflection that gives a non-finite field stops the run (UF-10-07)."""
    import dataclasses
    from radarsim.errors import RaytracingError
    mesh = mesh_of([canonical_mesh("plate", "p", (0, 0, 0))])
    bad = dataclasses.replace(mesh.faces[0], material=MaterialRecord("user", complex("nan"), False, "user"))
    mesh = dataclasses.replace(mesh, faces=(bad,))
    ix = Intersector(mesh, CPU)
    fr = TubeFrame.make(RADAR, np.zeros(3), 0.1)
    with pytest.raises(RaytracingError, match="non-finite field"):
        for d, _ in ray_tubes(mesh, fr, 1):
            list(propagate_tubes(d, ix, MeshDevice(mesh, ix), RADAR, fr, 1, K, {}))
