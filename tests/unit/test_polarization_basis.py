"""UF-03-15 polarization_frame, UF-03-17 span, UF-08-27 reference_orientation, UF-08-28 orientation_estimator (REQ-030).

Geometry used throughout: scatterer at the origin, radar at (0, -H tan phi, H), so the radar looks along +y
(k = radar -> scatterer has a +y horizontal part), a = k x z / |k x z| = +x (azimuth) and r = +y (away from
the radar). A face with azimuth slope omega (uphill along a) and range slope eta (uphill along r) has the
normal n ~ (-tan omega, -tan eta, 1).
"""
import math

import numpy as np
import pytest

from radarsim.errors import EvaluationError, SignalError
from radarsim.evaluation.polarimetry import orientation_estimator
from radarsim.evaluation.surface_ref import reference_basis_rotation, reference_orientation
from radarsim.scattering.basis import polarization_frame
from radarsim.scattering.channel import channel_response
from radarsim.scattering.dielectric import material_record
from radarsim.scattering.surface import surface_backscatter
from radarsim.types import ScatteringSpec

H = 5000.0
C0 = 299_792_458.0
K_X = 2 * math.pi * 9.65e9 / C0
SOIL0 = {"name": "soil", "soil": {"mv": 0.20, "sand_pct": 40.0, "clay_pct": 20.0}}
SPM = ScatteringSpec(model="spm", rms_height_m=1e-3, corr_length_m=10e-3, correlation="gaussian")


def radar(phi_deg):
    return np.array([0.0, -H * math.tan(math.radians(phi_deg)), H])


def los_from(p, x=np.zeros(3)):
    d = p - x
    return d / np.linalg.norm(d)


def slope_normal(omega_deg, eta_deg):
    n = np.array([-math.tan(math.radians(omega_deg)), -math.tan(math.radians(eta_deg)), 1.0])
    return n / np.linalg.norm(n)


def lee(omega_deg, eta_deg, phi_deg):
    o, e, p = (math.radians(v) for v in (omega_deg, eta_deg, phi_deg))
    return math.atan2(math.tan(o), -math.tan(e) * math.cos(p) + math.sin(p))


# ---------------------------------------------------------------- UF-03-15
def test_flat_face_beta_zero_and_theta_equals_incidence():
    los = np.array([los_from(radar(a)) for a in (20.0, 45.0, 60.0)])
    th, beta, front = polarization_frame(np.array([0.0, 0.0, 1.0]), los)
    assert np.allclose(np.degrees(th), [20.0, 45.0, 60.0], atol=1e-12)
    assert np.all(np.abs(beta) <= 1e-15) and np.all(front)


def test_beta_equals_signed_lee_slope_angle_on_grid():
    for phi in (30.0, 45.0, 60.0):
        los = los_from(radar(phi))[None, :]
        for om in (-20.0, -10.0, 0.0, 5.0, 10.0, 20.0):
            for eta in (-15.0, 0.0, 15.0):
                _, beta, front = polarization_frame(slope_normal(om, eta), los)
                assert front[0]
                assert beta[0] == pytest.approx(lee(om, eta, phi), abs=1e-12), (phi, om, eta)
    los = los_from(radar(45.0))[None, :]
    assert math.degrees(polarization_frame(slope_normal(10, 0), los)[1][0]) == pytest.approx(14.0019, abs=1e-4)
    assert math.degrees(polarization_frame(slope_normal(20, 0), los)[1][0]) == pytest.approx(27.2363, abs=1e-4)
    assert math.degrees(polarization_frame(slope_normal(10, 15), los)[1][0]) == pytest.approx(18.81, abs=5e-3)
    assert math.degrees(polarization_frame(slope_normal(10, -15), los)[1][0]) == pytest.approx(11.13, abs=5e-3)


def test_basis_matrix_orthonormal_and_equals_dot_products():
    rng = np.random.default_rng(3)
    for _ in range(50):
        n = rng.normal(size=3)
        n[2] = abs(n[2]) + 0.3
        n /= np.linalg.norm(n)
        los = rng.normal(size=3)
        los[2] = abs(los[2]) + 0.2
        los /= np.linalg.norm(los)
        if n @ los <= 0:
            continue
        _, beta, _ = polarization_frame(n, los[None, :])
        k = -los
        h = np.cross([0.0, 0.0, 1.0], k)
        h /= np.linalg.norm(h)
        v = np.cross(h, k)
        hl = np.cross(n, k)
        hl /= np.linalg.norm(hl)
        vl = np.cross(hl, k)
        q = np.array([[h @ hl, h @ vl], [v @ hl, v @ vl]])
        c, s = math.cos(beta[0]), math.sin(beta[0])
        assert np.allclose(q, [[c, -s], [s, c]], atol=1e-12)
        assert np.allclose(q @ q.T, np.eye(2), atol=1e-12)


def test_normal_incidence_and_backfacing_conventions():
    n = slope_normal(10.0, 5.0)
    th, beta, front = polarization_frame(n, np.array([n, -n]))
    assert th[0] == pytest.approx(0.0, abs=1e-7) and beta[0] == 0.0 and front[0]
    assert th[1] == pytest.approx(math.pi / 2) and beta[1] == 0.0 and not front[1]
    th, beta, front = polarization_frame(np.array([0.0, 0.0, 1.0]), np.array([[1.0, 0.0, 0.0]]))
    assert th[0] == pytest.approx(math.pi / 2) and beta[0] == 0.0 and not front[0]   # n . los = 0: back-facing
    # nadir line of sight: h = East is the radar reference
    th, beta, front = polarization_frame(slope_normal(0.0, 10.0), np.array([[0.0, 0.0, 1.0]]))
    assert front[0] and np.isfinite(beta[0])
    with pytest.raises(SignalError, match="polarization frame input shape mismatch"):
        polarization_frame(np.array([0.0, 0.0, 1.0]), np.zeros((3, 2)))
    with pytest.raises(SignalError, match="polarization frame input shape mismatch"):
        polarization_frame(np.array([0.0, 0.0, 1.0]), np.array([[np.nan, 0.0, 1.0]]))


# ---------------------------------------------------------------- UF-03-17 span
def test_rotation_preserves_span_per_point():
    m = material_record(SOIL0, 9.65e9, "s")
    oh = ScatteringSpec(model="oh", rms_height_m=5e-3, rho_hhvv=0.4 + 0.3j)
    n = slope_normal(20.0, -5.0)
    rng = np.random.default_rng(5)
    los = np.repeat(los_from(radar(45.0))[None, :], 64, axis=0)
    sigma = np.ones(64)
    phase0 = rng.uniform(0, 2 * np.pi, 64)
    pol = rng.uniform(0, 2 * np.pi, (64, 2))
    out = {ch: channel_response(ch, oh, m, K_X, n, los, sigma, phase0, pol)[0] for ch in ("HH", "HV", "VV")}
    th, _, _ = polarization_frame(n, los)
    r = surface_backscatter(oh, m, K_X, th)
    a = np.abs(r.rho)
    local = (r.sigma0_hh + r.sigma0_vv * np.abs(a + np.sqrt(1 - a ** 2) * np.exp(1j * (pol[:, 0] - phase0))) ** 2
             + 2 * r.sigma0_hv)
    assert np.allclose(out["HH"] + out["VV"] + 2 * out["HV"], local, rtol=1e-12)


# ---------------------------------------------------------------- UF-08-27
def _cells(n=5):
    return np.column_stack([np.linspace(-2, 2, n), np.zeros(n), np.zeros(n)])


def test_reference_lee_formula_14p0_and_27p2_at_look_45():
    eps = material_record(SOIL0, 9.65e9, "s").eps
    p = radar(45.0)
    for om, eta, expect in ((0, 0, 0.0), (10, 0, 14.0019), (20, 0, 27.2363), (10, 15, 18.81), (10, -15, 11.13),
                            (-10, 0, -14.0019)):
        _, th_or, slopes = reference_orientation(slope_normal(om, eta), np.zeros((1, 3)), p, SPM, eps, K_X)
        assert math.degrees(th_or[0]) == pytest.approx(expect, abs=5e-3), (om, eta)
        assert math.degrees(slopes["omega"][0]) == pytest.approx(om, abs=1e-9)
        assert math.degrees(slopes["eta"][0]) == pytest.approx(eta, abs=1e-9)
        assert math.degrees(slopes["phi"][0]) == pytest.approx(45.0, abs=1e-9)
    # vertical face: slopes undefined
    _, th_or, _ = reference_orientation(np.array([0.0, -1.0, 0.0]), np.zeros((1, 3)), p, SPM, eps, K_X)
    assert np.isnan(th_or[0])
    # back-facing face: NaN; empty input: empty arrays
    sig, th_or, _ = reference_orientation(np.array([0.0, 0.6, -0.8]), np.zeros((1, 3)), p, SPM, eps, K_X)
    assert np.isnan(th_or[0]) and np.isnan(sig["vv"][0])
    sig, th_or, _ = reference_orientation(slope_normal(10, 0), np.zeros((0, 3)), p, SPM, eps, K_X)
    assert th_or.shape == (0,) and sig["hh"].shape == (0,)


def test_reference_estimator_on_rotated_matrix_equals_lee_signed():
    eps = material_record(SOIL0, 9.65e9, "s").eps
    p = radar(45.0)
    for om, eta in ((10, 0), (20, 0), (-20, 0), (10, 15), (-10, -15)):
        n = slope_normal(om, eta)
        _, th_or, _ = reference_orientation(n, np.zeros((1, 3)), p, SPM, eps, K_X)
        q = reference_basis_rotation(n, los_from(p)[None, :])[0]          # path 1 basis, from dot products
        s = q @ np.diag([1.0, -0.4 + 0.2j]) @ q.T
        est, used = orientation_estimator(np.array([s[0, 0]]), np.array([s[0, 1]]), np.array([s[1, 1]]))
        assert used == 1
        assert est == pytest.approx(th_or[0], abs=1e-12), (om, eta)


def test_reference_rotated_expected_power_conserves_span():
    m = material_record(SOIL0, 9.65e9, "s")
    oh = ScatteringSpec(model="oh", rms_height_m=5e-3, rho_hhvv=0.5 + 0.0j)
    p = radar(45.0)
    cells = _cells()
    for om in (0.0, 10.0, 20.0):
        n = slope_normal(om, 0.0)
        sig, _, _ = reference_orientation(n, cells, p, oh, m.eps, K_X)
        los = (p - cells) / np.linalg.norm(p - cells, axis=1)[:, None]
        th = np.arccos(los @ n)
        loc = surface_backscatter(oh, m, K_X, th)
        assert np.allclose(sig["hh"] + sig["vv"] + 2 * sig["hv"], loc.sigma0_hh + loc.sigma0_vv + 2 * loc.sigma0_hv,
                           rtol=1e-12)
        if om == 0.0:
            assert np.allclose(sig["hh"], loc.sigma0_hh, rtol=1e-12)
            assert np.allclose(sig["hv"], loc.sigma0_hv, rtol=1e-12)
    # omega = 20 degrees: VV drops about 1 dB below the local VV after rotation (REQ-030)
    sig, _, _ = reference_orientation(slope_normal(20.0, 0.0), cells[:1], p, SPM, m.eps, K_X)
    los = los_from(p)
    loc = surface_backscatter(SPM, m, K_X, np.array([np.arccos(los @ slope_normal(20.0, 0.0))]))
    drop = 10 * math.log10(loc.sigma0_vv[0] / sig["vv"][0])
    assert 0.5 <= drop <= 1.5


# ---------------------------------------------------------------- UF-08-28
def _rotated(theta, a=1.0, b=-0.3 + 0.1j):
    c, s = math.cos(theta), math.sin(theta)
    q = np.array([[c, -s], [s, c]])
    return q @ np.diag([a, b]) @ q.T


def test_estimator_recovers_signed_rotation_angle():
    rng = np.random.default_rng(11)
    for th in np.radians([-44.0, -27.2, -14.0, -1.0, 0.0, 1.0, 14.0, 27.2, 44.0]):
        n = 500
        a = rng.normal(size=n) + 1j * rng.normal(size=n)
        b = 0.3 * (rng.normal(size=n) + 1j * rng.normal(size=n))
        c, s = math.cos(th), math.sin(th)
        hh = c * c * a + s * s * b
        vv = s * s * a + c * c * b
        hv = c * s * (a - b)
        est, used = orientation_estimator(hh.astype(np.complex64), hv.astype(np.complex64), vv.astype(np.complex64))
        assert used == n
        assert est == pytest.approx(th, abs=1e-5)


def test_estimator_fold_boundary_at_pi_over_4():
    # s_hh = s_vv and real s_hv: <s_RR s_LL*> is positive real, theta = pi/4 exactly and not folded
    est, _ = orientation_estimator(np.array([0.5 + 0j]), np.array([0.5 + 0j]), np.array([0.5 + 0j]))
    assert est == math.pi / 4
    s = _rotated(math.radians(30.0))
    est, _ = orientation_estimator(np.array([s[0, 0]]), np.array([s[0, 1]]), np.array([s[1, 1]]))
    assert est == pytest.approx(math.radians(30.0), abs=1e-12)
    s = _rotated(math.radians(50.0))          # 50 degrees folds to -40 degrees
    est, _ = orientation_estimator(np.array([s[0, 0]]), np.array([s[0, 1]]), np.array([s[1, 1]]))
    assert est == pytest.approx(math.radians(-40.0), abs=1e-12)


def test_estimator_degenerate_and_empty_inputs():
    est, used = orientation_estimator(np.array([1.0 + 0j]), np.array([0j]), np.array([1.0 + 0j]))
    assert math.isnan(est) and used == 1
    with pytest.raises(EvaluationError, match="no cells"):
        orientation_estimator(np.array([], complex), np.array([], complex), np.array([], complex))
    with pytest.raises(EvaluationError, match="input mismatch"):
        orientation_estimator(np.array([1j]), np.array([1j, 1j]), np.array([1j]))
    with pytest.raises(EvaluationError, match="input mismatch"):
        orientation_estimator(np.array([np.nan + 0j]), np.array([1j]), np.array([1j]))
