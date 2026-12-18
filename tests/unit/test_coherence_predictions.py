"""UF-08-16 .. UF-08-19 independent coherence and autocovariance predictions (REQ-015, 017, 018, 019)."""
import math

import numpy as np
import pytest

from radarsim.errors import EvaluationError
from radarsim.evaluation.coherence_pred import (predict_intensity_autocovariance, predict_microcluster_coherence,
                                                predict_pair_coherence, predict_subaperture_coherence)
from radarsim.types import SubapertureSpec

LAM = 299_792_458.0 / 9.65e9
UNIFORM = {"kind": "uniform"}


# ---------------------------------------------------------------- UF-08-16
def test_subaperture_prediction_identical_is_one_disjoint_is_zero():
    s1, s2 = SubapertureSpec(-0.004, 0.006), SubapertureSpec(0.004, 0.006)
    assert predict_subaperture_coherence(1.0, LAM, UNIFORM, s1, s1) == pytest.approx(1.0, abs=1e-12)
    assert predict_subaperture_coherence(1.0, LAM, {"kind": "hamming"}, s2, s2) == pytest.approx(1.0, abs=1e-12)
    assert predict_subaperture_coherence(1.0, LAM, UNIFORM, s1, SubapertureSpec(0.0071, 0.006)) <= 1e-12
    with pytest.raises(EvaluationError) as ei:
        predict_subaperture_coherence(1.0, LAM, UNIFORM, s1, SubapertureSpec(0.0, 0.0))
    assert ei.value.metric == "subaperture_prediction"
    with pytest.raises(EvaluationError):
        predict_subaperture_coherence(float("nan"), LAM, UNIFORM, s1, s1)


def test_subaperture_prediction_uniform_overlap_fraction():
    """Flat pattern (short antenna) and uniform window: γ equals the overlap fraction of equal widths."""
    w = 0.004
    for frac in (0.0, 0.25, 0.5, 0.75):
        s1 = SubapertureSpec(0.0, w)
        s2 = SubapertureSpec((1 - frac) * w, w)
        g = predict_subaperture_coherence(1e-4, LAM, UNIFORM, s1, s2)
        assert g == pytest.approx(frac, abs=2e-3)
    # the two-way pattern sinc²(L_a sinψ/λ) weights the overlap: a long antenna lowers γ for off-centre looks
    from scipy.integrate import quad
    g_long = predict_subaperture_coherence(1.0, LAM, UNIFORM, SubapertureSpec(0.0, 0.02), SubapertureSpec(0.01, 0.02))
    G2 = lambda p: np.sinc(np.sin(p) / LAM) ** 4                         # (two-way amplitude)²
    ref = quad(G2, 0.0, 0.01)[0] / math.sqrt(quad(G2, -0.01, 0.01)[0] * quad(G2, 0.0, 0.02)[0])
    assert g_long == pytest.approx(ref, abs=1e-3) and g_long > 0.5     # boresight power sits in the overlap


# ---------------------------------------------------------------- UF-08-17
def test_autocovariance_prediction_uniform_band_is_sinc_squared():
    B, fc, th = 600e6, 9.65e9, math.radians(45)
    rg = 299_792_458.0 / (2 * B * math.sin(th))
    lags = [(k, 0) for k in range(0, 8)]
    sp = (rg / 2, 1.0)
    r = predict_intensity_autocovariance(B, fc, th, 1e-4, 0.01, UNIFORM, UNIFORM, sp, lags)
    expected = np.sinc(np.array([k / 2 for k, _ in lags])) ** 2
    assert np.max(np.abs(r - expected)) <= 1e-6
    # azimuth axis with a flat pattern: sinc² of Δ/ρ_az, ρ_az = λ/(2Ψ)
    psi = 0.01
    raz = LAM / (2 * psi)
    a = predict_intensity_autocovariance(B, fc, th, 1e-4, psi, UNIFORM, UNIFORM, (1.0, raz / 2),
                                         [(0, k) for k in range(5)])
    assert np.max(np.abs(a - np.sinc(np.arange(5) / 2) ** 2)) <= 1e-4


def test_autocovariance_prediction_lag0_is_one():
    r = predict_intensity_autocovariance(600e6, 9.65e9, 0.7, 1.0, 0.0275, {"kind": "hamming"},
                                         {"kind": "taylor", "nbar": 5, "sll_db": -35.0}, (0.17, 0.28),
                                         [(0, 0), (1, 1), (2, 0)])
    assert r[0] == pytest.approx(1.0, abs=1e-12) and np.all((r >= 0) & (r <= 1))
    with pytest.raises(EvaluationError):
        predict_intensity_autocovariance(600e6, 9.65e9, 0.7, 1.0, 0.0275, UNIFORM, UNIFORM, (0.0, 0.3), [(0, 1)])


# ---------------------------------------------------------------- UF-08-18
GEOM0 = dict(bandwidth_hz=600e6, f_c_hz=9.65e9, slant_range_m=5000 * math.sqrt(2), look_rad=math.radians(45),
             local_incidence_rad=math.radians(45), d_n_m=0.0, snr_a=math.inf, snr_b=math.inf, sigma_los_m=0.0)


def test_pair_prediction_geo_values_geom0():
    for bp, g in ((0.0, 1.0), (110.0, 0.75), (220.0, 0.50)):
        p = predict_pair_coherence(b_perp_m=bp, **GEOM0)
        assert p["geo"] == pytest.approx(g, abs=0.002) and p["total"] == pytest.approx(p["geo"], abs=1e-15)
    p = predict_pair_coherence(b_perp_m=110.0, **GEOM0)
    assert p["critical_b_perp_m"] == pytest.approx(600e6 * 5000 * math.sqrt(2) / 9.65e9, rel=1e-12)
    assert p["k_z_rad_per_m"] == pytest.approx(4 * math.pi * 110 / (LAM * 5000 * math.sqrt(2) * math.sin(math.pi / 4)))
    assert p["above_critical"] is False


def test_pair_prediction_volume_and_temporal_values():
    p = predict_pair_coherence(b_perp_m=110.0, **{**GEOM0, "d_n_m": 0.3})
    x = p["k_z_rad_per_m"] * 0.3 / 2
    assert p["volume"] == pytest.approx(abs(math.sin(x) / x), rel=1e-12) and p["volume"] == pytest.approx(0.73, abs=0.01)
    assert p["total"] == pytest.approx(0.75 * 0.73, abs=0.01)
    for s, g in ((1.65e-3, 0.80), (2.91e-3, 0.50)):
        t = predict_pair_coherence(b_perp_m=0.0, **{**GEOM0, "sigma_los_m": s})
        assert t["temporal"] == pytest.approx(g, abs=0.005) and t["volume"] == 1.0 and t["k_z_rad_per_m"] == 0.0
    snr = predict_pair_coherence(b_perp_m=0.0, **{**GEOM0, "snr_a": 1.0, "snr_b": 1.0})
    assert snr["snr"] == pytest.approx(0.5, abs=1e-12)
    with pytest.raises(EvaluationError) as ei:
        predict_pair_coherence(b_perp_m=-1.0, **GEOM0)
    assert ei.value.metric == "pair_prediction"


def test_pair_prediction_above_critical_flag():
    bc = predict_pair_coherence(b_perp_m=0.0, **GEOM0)["critical_b_perp_m"]
    p = predict_pair_coherence(b_perp_m=bc * 1.01, **GEOM0)
    assert p["geo"] == 0.0 and p["above_critical"] is True and p["total"] == 0.0


# ---------------------------------------------------------------- UF-08-19
AX = (np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0]))
LOS = np.array([0.0, math.sqrt(0.5), math.sqrt(0.5)])
UAL = np.array([1.0, 0.0, 0.0])


def test_microcluster_prediction_point_is_one():
    s1, s2 = SubapertureSpec(-0.0017, 0.0034), SubapertureSpec(0.0017, 0.0034)
    assert predict_microcluster_coherence([0, 0, 0], AX, LAM, LOS, UAL, s1, s2, 1.0, UNIFORM) == pytest.approx(1.0)
    assert predict_microcluster_coherence([1.0, 0, 0], AX, LAM, LOS, UAL, s1, s1, 1.0, UNIFORM) == pytest.approx(1.0)
    with pytest.raises(EvaluationError) as ei:
        predict_microcluster_coherence([np.nan, 0, 0], AX, LAM, LOS, UAL, s1, s2, 1.0, UNIFORM)
    assert ei.value.metric == "microcluster_prediction"


def test_microcluster_prediction_matches_monte_carlo():
    """10⁴ simulated clusters (m = 16, D = 1 m along track): sample correlation of the two sub-aperture peaks."""
    rng = np.random.default_rng(10)
    s1, s2 = SubapertureSpec(-0.0017, 0.0034), SubapertureSpec(0.0017, 0.0034)
    D = np.array([1.0, 0.0, 0.0])
    pred = predict_microcluster_coherence(D, AX, LAM, LOS, UAL, s1, s2, 1.0, UNIFORM)
    k = 2 * math.pi / LAM
    n_c, m, n_psi = 10_000, 16, 96

    def H(sub):
        psi = sub.center_rad + (np.arange(n_psi) + 0.5) / n_psi * sub.width_rad - sub.width_rad / 2
        g = np.sinc(1.0 * np.sin(psi) / LAM) ** 2
        ell = np.cos(psi)[:, None] * LOS[None, :] - np.sin(psi)[:, None] * UAL[None, :]
        return psi, g, ell

    off = (rng.random((n_c, m, 3)) - 0.5) * D
    ph = np.exp(2j * np.pi * rng.random((n_c, m)))
    peaks = []
    for sub in (s1, s2):
        _psi, g, ell = H(sub)
        e = np.exp(2j * k * np.einsum("cmi,pi->cmp", off, ell))          # [c, m, psi]
        peaks.append(np.einsum("cm,cmp,p->c", ph, e, g))
    p1, p2 = peaks
    mc = abs(np.sum(p1 * np.conj(p2))) / math.sqrt(np.sum(abs(p1) ** 2) * np.sum(abs(p2) ** 2))
    assert 0.3 < pred < 0.95
    assert abs(mc - pred) <= 0.01, (mc, pred)


# ---------------------------------------------------------------- P1-5 (2026-12-17)
def test_pair_prediction_uses_rvog_for_volume_regions():
    from radarsim.evaluation.volume_pred import predict_rvog_coherence
    th = math.radians(45.0)
    base = predict_pair_coherence(80e6, 1.3e9, 7071.0, th, th, 20.0, 0.0, math.inf, math.inf, 0.0)
    can = {"h_v": 15.0, "kappa_np_per_m": 0.15 / 4.343, "mu": 0.5}
    pv = predict_pair_coherence(80e6, 1.3e9, 7071.0, th, th, 20.0, 0.0, math.inf, math.inf, 0.0, can)
    g, hc = predict_rvog_coherence(15.0, 0.15 / 4.343, th, 0.0, base["k_z_rad_per_m"], 0.5)
    assert pv["volume"] == pytest.approx(abs(g), rel=1e-12) and pv["phase_center_height_m"] == pytest.approx(hc)
    assert pv["total"] == pytest.approx(base["geo"] * abs(g), rel=1e-12)
    assert base["volume"] == 1.0 and "phase_center_height_m" not in base
