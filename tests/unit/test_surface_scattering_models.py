"""UF-03-14 surface_backscatter, UF-01-08 face_incidence_range, UF-08-26 reference_surface_backscatter (REQ-027)."""
import ast
import math
from pathlib import Path

import numpy as np
import pytest

from radarsim.config.incidence import face_incidence_range
from radarsim.errors import EvaluationError, RadarSimError, SceneError
from radarsim.evaluation.surface_ref import reference_surface_backscatter
from radarsim.scattering.dielectric import material_record
from radarsim.scattering.surface import surface_backscatter
from radarsim.scene_structure import face_frame
from radarsim.types import MaterialRecord, ScatteringSpec

C0 = 299_792_458.0
K_X = 2 * math.pi * 9.65e9 / C0
SOIL0 = {"name": "soil", "soil": {"mv": 0.20, "sand_pct": 40.0, "clay_pct": 20.0}}
METAL = MaterialRecord(name="metal", eps=None, pec=True, model="pec", extrapolated=False)


def user(eps):
    return MaterialRecord(name="user", eps=complex(eps), pec=False, model="user", extrapolated=False)


def spm(s=1e-3, l=10e-3, corr="gaussian"):
    return ScatteringSpec(model="spm", rms_height_m=s, corr_length_m=l, correlation=corr)


def oh(s=5e-3, rho=None, l=None):
    return ScatteringSpec(model="oh", rms_height_m=s, corr_length_m=l, rho_hhvv=rho)


def db(x):
    return 10.0 * np.log10(x)


TH = np.radians([20.0, 40.0, 60.0])


# ---------------------------------------------------------------- UF-03-14 SPM
def test_spm_pec_ratio_matches_closed_form_within_1e9db():
    r = surface_backscatter(spm(), METAL, K_X, TH)
    expect = ((1 + np.sin(TH) ** 2) / np.cos(TH) ** 2) ** 2
    assert np.all(np.abs(db(r.sigma0_vv / r.sigma0_hh) - db(expect)) <= 1e-9)
    assert np.all(r.sigma0_hv == 0.0)


def test_spm_eps_1e10_ratio_within_0p01db():
    r = surface_backscatter(spm(), user(1e10), K_X, TH)
    expect = ((1 + np.sin(TH) ** 2) / np.cos(TH) ** 2) ** 2
    assert np.all(np.abs(db(r.sigma0_vv / r.sigma0_hh) - db(expect)) <= 0.01)


@pytest.mark.parametrize("corr", ["gaussian", "exponential"])
def test_spm_doubling_s_adds_6p02db_both_channels(corr):
    m = material_record(SOIL0, 9.65e9, "s")
    a = surface_backscatter(spm(0.5e-3, 10e-3, corr), m, K_X, TH)
    b = surface_backscatter(spm(1.0e-3, 10e-3, corr), m, K_X, TH)
    for ch in ("sigma0_hh", "sigma0_vv"):
        assert np.all(np.abs(db(getattr(b, ch) / getattr(a, ch)) - 6.02) <= 0.01)


def test_spm_gaussian_and_exponential_spectra():
    m = material_record(SOIL0, 9.65e9, "s")
    eps = m.eps
    s, l, k = 1e-3, 10e-3, K_X
    th = np.radians(np.linspace(0.0, 70.0, 71))
    w = np.sqrt(eps - np.sin(th) ** 2)
    rs = (np.cos(th) - w) / (np.cos(th) + w)
    rp = (eps - 1) * (np.sin(th) ** 2 - eps * (1 + np.sin(th) ** 2)) / (eps * np.cos(th) + w) ** 2
    base = k ** 4 * s ** 2 * l ** 2 * np.cos(th) ** 4
    g = surface_backscatter(spm(s, l, "gaussian"), m, k, th)
    e = surface_backscatter(spm(s, l, "exponential"), m, k, th)
    wg = 4 * base * np.exp(-(k * l * np.sin(th)) ** 2)
    we = 8 * base / (1 + 4 * (k * l * np.sin(th)) ** 2) ** 1.5
    assert np.allclose(g.sigma0_hh, wg * np.abs(rs) ** 2, rtol=1e-12, atol=0)
    assert np.allclose(g.sigma0_vv, wg * np.abs(rp) ** 2, rtol=1e-12, atol=0)
    assert np.allclose(e.sigma0_hh, we * np.abs(rs) ** 2, rtol=1e-12, atol=0)
    assert np.allclose(e.sigma0_vv, we * np.abs(rp) ** 2, rtol=1e-12, atol=0)


def test_spm_copol_phase_equals_arg_rs_rp():
    m = material_record(SOIL0, 9.65e9, "s")
    eps = m.eps
    th = np.radians(np.linspace(5.0, 70.0, 27))
    w = np.sqrt(eps - np.sin(th) ** 2)
    rs = (np.cos(th) - w) / (np.cos(th) + w)
    rp = (eps - 1) * (np.sin(th) ** 2 - eps * (1 + np.sin(th) ** 2)) / (eps * np.cos(th) + w) ** 2
    r = surface_backscatter(spm(), m, K_X, th)
    assert np.allclose(np.abs(r.u_hh), 1.0, atol=1e-15) and np.allclose(np.abs(r.u_vv), 1.0, atol=1e-15)
    assert np.allclose(np.abs(r.rho), 1.0, atol=1e-15)
    assert np.allclose(np.angle(r.rho), np.angle(rs * np.conj(rp)), atol=1e-12)
    assert np.allclose(r.rho, r.u_hh * np.conj(r.u_vv), atol=1e-15)


def test_spm_no_dielectric_contrast_gives_zero_sigma_and_unit_phasors():
    r = surface_backscatter(spm(), user(1.0), K_X, TH)
    assert np.all(r.sigma0_hh == 0.0) and np.all(r.sigma0_vv == 0.0)
    assert np.all(r.u_hh == 1.0) and np.all(r.u_vv == 1.0) and not np.any(np.isnan(r.rho))


def test_surface_models_finite_at_normal_incidence():
    m = material_record(SOIL0, 9.65e9, "s")
    for spec in (spm(), oh()):
        r = surface_backscatter(spec, m, K_X, np.array([0.0]))
        for v in (r.sigma0_hh, r.sigma0_vv, r.sigma0_hv, r.rho):
            assert np.all(np.isfinite(v))


# ---------------------------------------------------------------- UF-03-14 Oh
def _oh_formula(eps, ks, th):
    se = np.sqrt(eps)
    g0 = abs((1 - se) / (1 + se)) ** 2
    w = np.sqrt(eps - np.sin(th) ** 2)
    gh = np.abs((np.cos(th) - w) / (np.cos(th) + w)) ** 2
    gv = np.abs((eps * np.cos(th) - w) / (eps * np.cos(th) + w)) ** 2
    sqrt_p = 1 - (2 * th / np.pi) ** (1 / (3 * g0)) * np.exp(-ks)
    q = 0.23 * np.sqrt(g0) * (1 - np.exp(-ks))
    g = 0.7 * (1 - np.exp(-0.65 * ks ** 1.8))
    vv = g * np.cos(th) ** 3 * (gv + gh) / sqrt_p
    return sqrt_p ** 2 * vv, vv, q * vv


def test_oh_matches_independent_formula():
    m = material_record(SOIL0, 9.65e9, "s")
    th = np.radians(np.linspace(10.0, 70.0, 61))
    for s in (1e-3, 5e-3, 20e-3):
        r = surface_backscatter(oh(s), m, K_X, th)
        hh, vv, hv = _oh_formula(m.eps, K_X * s, th)
        assert np.allclose(r.sigma0_hh, hh, rtol=1e-12, atol=0)
        assert np.allclose(r.sigma0_vv, vv, rtol=1e-12, atol=0)
        assert np.allclose(r.sigma0_hv, hv, rtol=1e-12, atol=0)


def test_oh_rho_phase_carried_by_unit_phasors():
    m = material_record(SOIL0, 9.65e9, "s")
    r = surface_backscatter(oh(rho=0.5j), m, K_X, TH)
    assert np.all(r.u_hh == 1.0)
    assert np.allclose(r.u_vv, -1j, atol=1e-15)
    assert np.allclose(r.rho, 0.5j, atol=1e-15)
    z = surface_backscatter(oh(rho=0.0), m, K_X, TH)
    assert np.all(z.u_vv == 1.0) and np.all(z.rho == 0.0)
    # without rho_hhvv: SPM Bragg phase, |rho| = 1
    n = surface_backscatter(oh(), m, K_X, TH)
    b = surface_backscatter(spm(), m, K_X, TH)
    assert np.allclose(n.rho, b.rho, atol=1e-15) and np.allclose(np.abs(n.rho), 1.0)


def test_oh_requires_dielectric_soil_and_spm_requires_spectrum():
    with pytest.raises(SceneError, match="oh model requires soil"):
        surface_backscatter(oh(), METAL, K_X, TH)
    with pytest.raises(SceneError, match="oh model requires soil"):
        surface_backscatter(oh(), user(5.0), K_X, TH)
    with pytest.raises(SceneError, match="spm requires corr_length_m and correlation"):
        surface_backscatter(ScatteringSpec(model="spm", rms_height_m=1e-3), user(5.0), K_X, TH)
    with pytest.raises(SceneError, match="incidence angle out of range"):
        surface_backscatter(spm(), user(5.0), K_X, np.array([math.pi / 2]))


def test_chain_and_reference_backscatter_agree_on_grid():
    th = np.radians(np.linspace(0.0, 70.0, 141))
    m = material_record(SOIL0, 9.65e9, "s")
    cases = [(spm(), m, m.eps), (spm(1e-3, 10e-3, "exponential"), m, m.eps), (spm(), METAL, "pec"),
             (oh(), m, m.eps), (oh(rho=0.5 - 0.2j), m, m.eps)]
    for spec, mat, eps in cases:
        a = surface_backscatter(spec, mat, K_X, th)
        b = reference_surface_backscatter(spec, eps, K_X, th)
        for ch in ("sigma0_hh", "sigma0_vv", "sigma0_hv"):
            assert np.allclose(getattr(a, ch), b[ch], rtol=1e-12, atol=0), (spec, ch)
        assert np.allclose(a.rho, b["rho"], rtol=0, atol=1e-12), spec


# ---------------------------------------------------------------- UF-08-26
def test_reference_spm_pec_ratio_closed_form():
    r = reference_surface_backscatter(spm(), "pec", K_X, TH)
    expect = ((1 + np.sin(TH) ** 2) / np.cos(TH) ** 2) ** 2
    assert np.allclose(r["sigma0_vv"] / r["sigma0_hh"], expect, rtol=1e-12)
    assert np.allclose(r["rho"], 1.0, atol=1e-12)     # R_s = -1 and R_p < 0, so arg(R_s R_p*) = 0
    assert reference_surface_backscatter(spm(), "pec", K_X, np.array([]))["sigma0_hh"].shape == (0,)


def test_reference_oh_ratios_p_q_formula_values():
    eps = complex(15.0, -3.0)
    s = 5e-3
    ks = K_X * s
    th = np.radians([30.0])
    r = reference_surface_backscatter(oh(s), eps, K_X, th)
    se = np.sqrt(eps)
    g0 = abs((1 - se) / (1 + se)) ** 2
    p = (1 - (2 * th[0] / np.pi) ** (1 / (3 * g0)) * math.exp(-ks)) ** 2
    q = 0.23 * math.sqrt(g0) * (1 - math.exp(-ks))
    assert r["sigma0_hh"][0] / r["sigma0_vv"][0] == pytest.approx(p, rel=1e-12)
    assert r["sigma0_hv"][0] / r["sigma0_vv"][0] == pytest.approx(q, rel=1e-12)
    with pytest.raises(EvaluationError, match="oh requires dielectric soil"):
        reference_surface_backscatter(oh(s), "pec", K_X, th)
    with pytest.raises(EvaluationError, match="incidence out of range"):
        reference_surface_backscatter(oh(s), eps, K_X, np.array([2.0]))


def test_reference_surface_module_imports_no_chain_module():
    path = Path(__file__).resolve().parents[2] / "src" / "radarsim" / "evaluation" / "surface_ref.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add(("." * node.level) + (node.module or ""))
    assert not any("scattering" in n or "scene" in n or "config" in n for n in names), names


# ---------------------------------------------------------------- UF-01-08
def _straight(y=5000.0, z=5000.0, n=101, half=200.0):
    x = np.linspace(-half, half, n)
    return np.column_stack([x, np.full(n, y), np.full(n, z)])


def _square(half=5.0, z=0.0):
    return np.array([[-half, -half, z], [half, -half, z], [half, half, z], [-half, half, z]], float)


def test_face_incidence_range_flat_face_matches_look_angles():
    pos = _straight()
    rng, n = face_incidence_range(face_frame(_square(0.5)), pos)
    assert n == len(pos)
    # a 1 m face seen from 5 km height at 5 km ground range: the angles straddle 45 degrees
    look = np.degrees(np.arccos(5000.0 / np.linalg.norm(pos, axis=1)))
    assert math.degrees(rng[0]) == pytest.approx(look.min(), abs=0.01)
    assert math.degrees(rng[1]) == pytest.approx(look.max(), abs=0.01)
    # one pulse straight above an interior point: theta_min = 0
    above = np.array([[1.0, 2.0, 100.0]])
    rng, n = face_incidence_range(face_frame(_square(5.0)), above)
    assert rng[0] == 0.0 and n == 1


def test_face_incidence_range_matches_dense_grid_bruteforce():
    c, s = math.cos(math.radians(25)), math.sin(math.radians(25))
    poly = np.array([[-20.0, -15 * c, 15 * s], [20.0, -15 * c, 15 * s], [20.0, 15 * c, -15 * s],
                     [-20.0, 15 * c, -15 * s]])
    f = face_frame(poly)
    pos = _straight(y=600.0, z=500.0, n=41, half=300.0)
    rng, n = face_incidence_range(f, pos)
    assert n == len(pos)
    u = np.linspace(f.uv_m[:, 0].min(), f.uv_m[:, 0].max(), 241)
    v = np.linspace(f.uv_m[:, 1].min(), f.uv_m[:, 1].max(), 241)
    uu, vv = np.meshgrid(u, v)
    uv = np.column_stack([uu.ravel(), vv.ravel()])
    q = f.uv_m
    inside = np.ones(len(uv), bool)               # convex polygon: same side of every edge (with tolerance)
    def cross2(a, b):
        return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
    sign = np.sign(cross2(q[1] - q[0], q[2] - q[1]))
    for i in range(len(q)):
        e = q[(i + 1) % len(q)] - q[i]
        inside &= sign * cross2(e, uv - q[i]) >= -1e-9
    pts = f.to_xyz(np.vstack([uv[inside], q]))
    d = pos[:, None, :] - pts[None, :, :]
    cosang = (d @ f.normal) / np.linalg.norm(d, axis=2)
    ang = np.arccos(np.clip(cosang, -1, 1))
    assert rng[0] <= ang.min() + 1e-12 and ang.min() - rng[0] <= math.radians(0.05)
    assert rng[1] >= ang.max() - 1e-12 and rng[1] - ang.max() <= 1e-9


def test_face_incidence_range_backfacing_returns_none():
    f = face_frame(_square()[::-1])          # clockwise from above: normal points down
    rng, n = face_incidence_range(f, _straight())
    assert rng is None and n == 0
    with pytest.raises(RadarSimError, match="invalid incidence-range input"):
        face_incidence_range(face_frame(_square()), np.zeros((0, 3)))
    with pytest.raises(RadarSimError, match="invalid incidence-range input"):
        face_incidence_range(face_frame(_square()), np.array([[0.0, np.nan, 10.0]]))


def test_mesh_group_incidence_range_is_union_of_triangles():
    """P1-1 (UF-01-08): the theta_loc range of a mesh group spans its triangles; a group facing away has none."""
    import numpy as np
    from radarsim.config.mesh import load_mesh_source, mesh_face_incidence
    v = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]]
    sc = {"model": "spm", "rms_height_m": 1e-3, "corr_length_m": 1e-2, "correlation": "gaussian"}
    t = {"id": "m", "kind": "mesh", "vertices_m": v, "triangles": [[0, 1, 2], [0, 1, 3], [0, 2, 1]],
         "triangle_groups": ["up", "up", "down"], "groups": {g: {"surface": "rough", "scattering": sc} for g in ("up", "down")}}
    pos = np.array([[0.0, -5000.0, 5000.0]])
    out = mesh_face_incidence([t], {"m": load_mesh_source(t)[0]}, pos)
    np.testing.assert_allclose(np.degrees(out["m:up"]), [45.0, 45.0], atol=0.02)
    assert out["m:down"] is None


# ---------------------------------------------------------------- P1-5 (2026-12-17)
def test_bragg_face_incidence_range_reported():
    """UF-01-08 P1-5: a bragg_wind face (and the ground of a volume target) reports its theta_loc range."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p15_support import look_config, square, volume_target
    from radarsim.config import validate_config
    sea = {"id": "sea", "kind": "surface", "polygon_m": square(20.0), "density": 10,
           "scattering": {"model": "bragg_wind", "u10_m_s": 10.0, "wind_dir_deg": 0.0},
           "material": {"name": "water", "water": {"salinity_ppt": 35.0, "temp_c": 20.0}}}
    spm_ground = {"surface": "rough", "density": 10,
                  "scattering": {"model": "spm", "rms_height_m": 1e-3, "corr_length_m": 10e-3, "correlation": "gaussian"},
                  "material": {"name": "soil", "soil": {"mv": 0.2, "sand_pct": 40.0, "clay_pct": 20.0}}}
    forest = volume_target("forest", half=10.0, ground=spm_ground,
                           vertices=[[30.0, -10.0], [50.0, -10.0], [50.0, 10.0], [30.0, 10.0]])
    vc = validate_config(look_config(45.0, [sea, forest], 50.0))
    for tid in ("sea", "forest"):
        lo, hi = vc.derived.face_incidence_rad[tid]
        assert 40.0 < math.degrees(lo) < math.degrees(hi) < 50.0, tid
