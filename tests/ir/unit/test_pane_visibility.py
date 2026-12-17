"""REQ-030 sunlight through panes in the thermal geometry (UF-04-14), panes behind panes (REQ-033) and the solar
transmittance field (UF-02-07)."""
from __future__ import annotations

import numpy as np
import pytest

from irsim.errors import ConfigError, RenderError
from irsim.render.thermal_geometry import (FacetVisibility, PaneVisibility, lit_fraction, pane_crossings, sky_view_factors,
                                          transmission)
from irsim.scene.thermal_scene import build_thermal_material
from irsim.thermal.facets import build_thermal_facets
from irsim.types import GroundModel, SceneMesh, SunState

TAU = np.array([0.8, 0.8, 0.5, 0.5, 0.0, 0.0])          # pane A, pane B, opaque strip (two triangles each)


def _quad(x0, x1, y0, y1, z):
    return [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]


def _mesh() -> SceneMesh:
    """Pane A over x ∈ [−2, 0], pane B over x ∈ [0, 2] (z = 3), an opaque strip over x ∈ [−1, 1] (z = 3.5)."""
    v = np.array(_quad(-2, 0, -2, 2, 3.0) + _quad(0, 2, -2, 2, 3.0) + _quad(-1, 1, -2, 2, 3.5), dtype=float)
    f = np.array([[q, q + 1, q + 2] if k == 0 else [q, q + 2, q + 3] for q in (0, 4, 8) for k in (0, 1)], np.int32)
    n = np.tile([0.0, 0.0, 1.0], (6, 1))
    k = np.zeros(6, np.int16)
    return SceneMesh(v, f, n, np.full(6, 4.0), k, k, k, np.full(6, 300.0), ("m",))


def _setup():
    mesh = _mesh()
    fac, pts = build_thermal_facets(mesh, GroundModel((), 0, 300.0), 0.5, (-3.0, 3.0, -3.0, 3.0), 16,
                                    np.random.default_rng(4))
    return mesh, fac, pts


def _expected(pts):
    """Zenith sun: 0 under the opaque strip, τ_A or τ_B under a pane alone, 1 in the open (per sample point)."""
    x, y = pts[..., 0], pts[..., 1]
    inside = np.abs(y) < 2
    e = np.ones(x.shape)
    e[inside & (x > -2) & (x < 0)] = 0.8
    e[inside & (x > 0) & (x < 2)] = 0.5
    e[inside & (np.abs(x) < 1)] = 0.0
    return e.mean(axis=-1)


def test_lit_fraction_through_panes_matches_geometry():
    """Given two panes (τ 0.8, 0.5) partly under an opaque strip, When the zenith sun's lit fraction of the ground
    cells is taken through panes, Then each cell equals the mean over its sample points of 0 (opaque above), the
    pane's τ, or 1 (1e-12), and with panes opaque it is the plain visible share."""
    mesh, fac, pts = _setup()
    sun = SunState(0.0, 0.0, np.array([0.0, 0.0, 1.0]), 1.0, False)
    ground = fac.kind == 1
    gp = pts[ground]
    lit = lit_fraction(fac, pts, mesh, sun, PaneVisibility(fac, pts, mesh, TAU))
    assert np.allclose(lit[ground], _expected(gp), rtol=0, atol=1e-6)    # float32 output
    plain = lit_fraction(fac, pts, mesh, sun, FacetVisibility(fac, pts, mesh))
    covered = (np.abs(gp[..., 1]) < 2) & (np.abs(gp[..., 0]) < 2)
    assert np.allclose(plain[ground], 1.0 - covered.mean(axis=-1), atol=1e-6)
    assert lit[ground].min() == 0.0 and np.any(np.isclose(lit[ground], 0.8)) and np.any(np.isclose(lit[ground], 0.5))


def test_sky_view_through_panes_lies_between_opaque_and_open():
    mesh, fac, pts = _setup()
    full = FacetVisibility(fac, pts, mesh)
    v_lw = sky_view_factors(fac, pts, mesh, 64, full)
    v_sw = sky_view_factors(fac, pts, mesh, 64, PaneVisibility(fac, pts, mesh, TAU, full=full))
    v_open = sky_view_factors(fac, pts, mesh, 64, FacetVisibility(fac, pts, mesh, faces=TAU == 0))
    assert np.all(v_sw >= v_lw - 1e-12) and np.all(v_sw <= v_open + 1e-12)
    assert np.any(v_sw > v_lw + 0.05)


def test_pane_visibility_rejects_bad_tau():
    mesh, fac, pts = _setup()
    with pytest.raises(RenderError, match="bad_tau_face"):
        PaneVisibility(fac, pts, mesh, TAU[:5])
    with pytest.raises(RenderError, match="bad_tau_face"):
        PaneVisibility(fac, pts, mesh, np.where(TAU > 0, 1.5, 0.0))


@pytest.mark.gpu
def test_pane_visibility_gpu_identical():
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    mesh, fac, pts = _setup()
    cpu, gpu = PaneVisibility(fac, pts, mesh, TAU), PaneVisibility(fac, pts, mesh, TAU, "gpu")
    for w in ([0.0, 0.0, 1.0], [0.3, 0.1, 0.95], [-0.5, 0.2, 0.84]):
        w = np.asarray(w) / np.linalg.norm(w)
        assert np.array_equal(cpu.fraction(w), gpu.fraction(w))


def _thermal(**over):
    t = {"solar_absorptivity": 0.154, "emissivity_lw": 0.84, "layers": [{"thickness_m": 0.006, "k_wmk": 0.9,
         "rho_kgm3": 2528.0, "cp_jkgk": 880.0}], "source": "t"}
    t.update(over)
    return t


def test_solar_transmittance_field():
    assert build_thermal_material("g", _thermal(solar_transmittance=0.775)).tau_s == 0.775
    assert build_thermal_material("g", _thermal()).tau_s == 0.0
    for bad in (0.9, -0.1):                                   # 0.154 + 0.9 > 1; negative
        with pytest.raises(ConfigError) as exc:
            build_thermal_material("g", _thermal(solar_transmittance=bad))
        assert exc.value.violated_rule == "out_of_range"


# Stacked panes (REQ-033): C τ 0.8 over x ∈ [−2, 2] (z 3), D τ 0.8 over x ∈ [−1, 2] (z 4), E τ 0.5 over x ∈ [0, 2]
# (z 5) and an opaque strip over x ∈ [1.5, 2] (z 6), all |y| < 2.
STACK = [(-2.0, 2.0, 3.0, 0.8), (-1.0, 2.0, 4.0, 0.8), (0.0, 2.0, 5.0, 0.5), (1.5, 2.0, 6.0, 0.0)]


def _stack_setup():
    v = np.array([p for x0, x1, z, _ in STACK for p in _quad(x0, x1, -2, 2, z)], dtype=float)
    f = np.array([[q, q + 1, q + 2] if k == 0 else [q, q + 2, q + 3] for q in range(0, 16, 4) for k in (0, 1)],
                 np.int32)
    n = len(f)
    tri = v[f]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) / 2
    k = np.zeros(n, np.int16)
    mesh = SceneMesh(v, f, np.tile([0.0, 0.0, 1.0], (n, 1)), area, k, k, k, np.full(n, 300.0), ("m",))
    fac, pts = build_thermal_facets(mesh, GroundModel((), 0, 300.0), 0.5, (-3.0, 3.0, -3.0, 3.0), 16,
                                    np.random.default_rng(7))
    tau = np.repeat([t for *_, t in STACK], 2)
    return mesh, fac, pts, tau


def _stack_expected(pts):
    x, y = pts[..., 0], pts[..., 1]
    e = np.ones(x.shape)
    for x0, x1, z, t in STACK:
        e = np.where((np.abs(y) < 2) & (x > x0) & (x < x1) & (pts[..., 2] < z), e * t, e)
    return e


def test_stacked_panes_multiply_their_transmittances():
    """REQ-033: Given panes C (0.8), D (0.8), E (0.5) stacked partly over each other and an opaque strip on top,
    When the zenith sun's lit fraction of the ground cells is taken, Then each cell is the mean over its
    sample points of 0 under the strip, else the product of every pane above (0.8, 0.64, 0.32 or 1) to 1e-12,
    and the crossing counts per pane group are 0, 1 or 2 (τ 0.8) and 0 or 1 (τ 0.5)."""
    mesh, fac, pts, tau = _stack_setup()
    pv = PaneVisibility(fac, pts, mesh, tau)
    w = np.array([0.0, 0.0, 1.0])
    ground = fac.kind == 1
    got = pv.fraction(w)[ground]
    assert np.allclose(got, _stack_expected(pts[ground]).mean(axis=-1), rtol=0, atol=1e-12)
    for v in (0.32, 0.64, 0.8, 1.0, 0.0):
        assert np.any(np.isclose(got, v, atol=1e-12)), v
    assert pv.taus == [0.5, 0.8]
    dark, counts = pane_crossings(mesh, pts[ground].reshape(-1, 3), w, pv.group, 2)
    assert counts[:, 1].max() == 2 and counts[:, 0].max() == 1 and dark.any()
    tr = transmission(dark, counts, pv.taus)
    assert np.allclose(tr, _stack_expected(pts[ground]).reshape(-1), rtol=0, atol=1e-15)


def test_too_many_pane_groups():
    """Given twelve distinct pane transmittances, When PaneVisibility is built, Then RenderError(too_many_pane_groups)."""
    mesh, fac, pts = _setup()
    big = SceneMesh(np.tile(mesh.vertices, (2, 1)), np.vstack([mesh.faces, mesh.faces + len(mesh.vertices)]),
                    np.vstack([mesh.normal] * 2), np.concatenate([mesh.area_m2] * 2), *(np.zeros(12, np.int16),) * 3,
                    np.full(12, 300.0), ("m",))
    with pytest.raises(RenderError, match="too_many_pane_groups"):
        PaneVisibility(fac, pts, big, np.linspace(0.1, 0.9, 12))


@pytest.mark.gpu
def test_stacked_panes_gpu_identical():
    """REQ-033: Given the stacked panes, When the lit fraction is taken on the GPU for five sun directions,
    Then it equals the CPU bit for bit, also when the GPU instance shares the device points of a full
    FacetVisibility."""
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    mesh, fac, pts, tau = _stack_setup()
    cpu = PaneVisibility(fac, pts, mesh, tau)
    gpu = PaneVisibility(fac, pts, mesh, tau, "gpu")
    shared = PaneVisibility(fac, pts, mesh, tau, "gpu", full=FacetVisibility(fac, pts, mesh, "gpu"))
    for w in ([0.0, 0.0, 1.0], [0.3, 0.1, 0.95], [-0.5, 0.2, 0.84], [0.1, -0.7, 0.7], [0.9, 0.0, 0.2]):
        w = np.asarray(w) / np.linalg.norm(w)
        a = cpu.fraction(w)
        assert np.array_equal(a, gpu.fraction(w)) and np.array_equal(a, shared.fraction(w))


def test_pane_modelled_on_both_sides_counts_once():
    """Given pane C duplicated with reversed winding at the same place (a two-sided pane), When the zenith lit
    fraction is taken on the CPU and the GPU, Then it equals the single-pane result (the copy is skipped)."""
    mesh, fac, pts, tau = _stack_setup()
    f2 = np.vstack([mesh.faces, mesh.faces[:2, ::-1]])
    n = len(f2)
    k = np.zeros(n, np.int16)
    twin = SceneMesh(mesh.vertices, f2, np.vstack([mesh.normal, -mesh.normal[:2]]),
                     np.concatenate([mesh.area_m2, mesh.area_m2[:2]]), k, k, k, np.full(n, 300.0), ("m",))
    tau2 = np.concatenate([tau, tau[:2]])
    w = np.array([0.0, 0.0, 1.0])
    one = PaneVisibility(fac, pts, mesh, tau).fraction(w)
    two = PaneVisibility(fac, pts, twin, tau2)
    assert np.array_equal(two.group[-2:], [-2, -2]) and np.array_equal(two.fraction(w), one)
    from radarsim.runner import probe_gpu
    if probe_gpu():
        assert np.array_equal(PaneVisibility(fac, pts, twin, tau2, "gpu").fraction(w), one)


# ------------------------------------------------------------------ REQ-035 angle-dependent solar transmittance
def _slab_tau_at(tau):
    from irsim.scene.materials import slab_angular

    def at(faces, cos_i):
        t0 = tau[np.asarray(faces)]
        out = np.empty(t0.size)
        for v in np.unique(t0):
            sel = t0 == v
            out[sel] = slab_angular(1.52, 0.1, float(v), np.asarray(cos_i)[sel])[1]
        return out
    return at


def _stack_expected_oblique(pts, w, tau_of):
    """Product over the stacked panes whose rectangle the ray from each sample point along w crosses."""
    e = np.ones(pts.shape[:-1])
    for x0, x1, z, t in STACK:
        dz = z - pts[..., 2]
        hit_x = pts[..., 0] + dz / w[2] * w[0]
        hit_y = pts[..., 1] + dz / w[2] * w[1]
        cross = (dz > 0) & (np.abs(hit_y) < 2) & (hit_x > x0) & (hit_x < x1)
        e = np.where(cross, e * (tau_of(t) if t > 0 else 0.0), e)
    return e


def test_oblique_sun_through_stacked_angle_dependent_panes():
    """REQ-035: Given the stacked panes with τ_s(θ) from the slab model (n 1.52) and a sun 50° from the zenith,
    When the lit fraction of the ground cells is taken, Then each cell is the mean over its sample points of 0
    (strip ahead) or the product of τ(50°) of every pane the sun ray crosses (1e-12), never above and somewhere
    over 0.02 below the angle-free result, and a τ function that ignores the angle reproduces the counting path to
    1e-15."""
    mesh, fac, pts, tau = _stack_setup()
    w = np.array([np.sin(np.radians(50.0)), 0.0, np.cos(np.radians(50.0))])
    at = _slab_tau_at(tau)
    pv = PaneVisibility(fac, pts, mesh, tau, tau_at=at)
    ground = fac.kind == 1
    from irsim.scene.materials import slab_angular

    def tau_of(t):
        return slab_angular(1.52, 0.1, t, np.array([w[2]]))[1][0]
    want = _stack_expected_oblique(pts[ground], w, tau_of).mean(axis=-1)
    got = pv.fraction(w)[ground]
    assert np.allclose(got, want, rtol=0, atol=1e-12)
    plain = PaneVisibility(fac, pts, mesh, tau).fraction(w)[ground]
    assert tau_of(0.8) < 0.8 - 0.02 and np.max(plain - got) > 0.02 and np.all(got <= plain + 1e-12)
    flat = PaneVisibility(fac, pts, mesh, tau, tau_at=lambda f, c: tau[np.asarray(f)])
    assert np.allclose(flat.fraction(w), PaneVisibility(fac, pts, mesh, tau).fraction(w), rtol=0, atol=1e-15)


@pytest.mark.gpu
def test_angle_dependent_panes_gpu_matches_cpu():
    """REQ-035: Given the stacked angle-dependent panes, When the lit fraction is taken on the GPU for five sun
    directions, Then it matches the CPU to 1e-13 (the product order may differ in the last bits)."""
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    mesh, fac, pts, tau = _stack_setup()
    at = _slab_tau_at(tau)
    cpu = PaneVisibility(fac, pts, mesh, tau, tau_at=at)
    gpu = PaneVisibility(fac, pts, mesh, tau, "gpu", full=FacetVisibility(fac, pts, mesh, "gpu"), tau_at=at)
    for w in ([0.0, 0.0, 1.0], [0.3, 0.1, 0.95], [-0.5, 0.2, 0.84], [0.1, -0.7, 0.7], [0.9, 0.0, 0.2]):
        w = np.asarray(w) / np.linalg.norm(w)
        assert np.allclose(cpu.fraction(w), gpu.fraction(w), rtol=0, atol=1e-13)


def test_thermal_refractive_index_field():
    """REQ-035: Given thermal sections, When refractive_index is given with a solar transmittance, Then n_s is set;
    without a transmittance it is ignored; outside (1, 4] it is out_of_range and a string type_mismatch."""
    assert build_thermal_material("g", _thermal(solar_transmittance=0.775, refractive_index=1.52)).n_s == 1.52
    assert build_thermal_material("g", _thermal(refractive_index=1.52)).n_s is None
    for bad, rule in ((1.0, "out_of_range"), (4.5, "out_of_range"), ("1.5", "type_mismatch")):
        with pytest.raises(ConfigError) as exc:
            build_thermal_material("g", _thermal(solar_transmittance=0.775, refractive_index=bad))
        assert exc.value.violated_rule == rule
