"""UF-08-13 coherence, UF-08-14 multilook_enl, UF-08-15 intensity_autocovariance, UF-08-21 k_distribution_fit,
UF-08-22 phase_height_slope, UF-08-23 target_values (REQ-015 .. REQ-019)."""
import math

import numpy as np
import pytest

from radarsim.errors import EvaluationError
from radarsim.evaluation.speckle import (coherence, intensity_autocovariance, k_distribution_fit, multilook_enl,
                                         phase_height_slope, target_values)


def _cg(rng, shape):
    return (rng.standard_normal(shape) + 1j * rng.standard_normal(shape)) / math.sqrt(2)


# ---------------------------------------------------------------- UF-08-13
def test_coherence_of_identical_images_is_one():
    rng = np.random.default_rng(0)
    s = _cg(rng, (64, 80)).astype(np.complex64)
    est = coherence(s, s, np.ones(s.shape, bool), (2, 3))
    assert est.abs_gamma == pytest.approx(1.0, abs=1e-12) and est.mean_phase_rad == pytest.approx(0.0, abs=1e-12)
    assert est.n_cells == 32 * 27 and est.step_px == (2, 3)
    # a constant phase offset is the mean phase and keeps |γ| = 1
    e2 = coherence(s, s * np.exp(-0.7j), np.ones(s.shape, bool), (1, 1))
    assert e2.abs_gamma == pytest.approx(1.0, abs=1e-6) and e2.mean_phase_rad == pytest.approx(0.7, abs=1e-6)
    # the cell grid starts at the mask bounding box and keeps only masked cells
    m = np.zeros(s.shape, bool)
    m[10:20, 5:9] = True
    assert coherence(s, s, m, (3, 2)).n_cells == 4 * 2


def test_coherence_of_mixed_gaussian_fields_matches_rho():
    rng = np.random.default_rng(1)
    a, b = _cg(rng, (300, 400)), _cg(rng, (300, 400))
    for rho in (0.0, 0.3, 0.75, 0.95):
        s2 = rho * a + math.sqrt(1 - rho * rho) * b
        est = coherence(a, s2, np.ones(a.shape, bool), (1, 1))
        assert abs(est.abs_gamma - rho) <= 0.01 + (0.01 if rho == 0 else 0), (rho, est)
    one_d = coherence(a.ravel()[:5000], a.ravel()[:5000] * 2, np.ones(5000, bool), (1,))
    assert one_d.abs_gamma == pytest.approx(1.0) and one_d.n_cells == 5000


def test_coherence_rejects_shape_mismatch():
    a = np.ones((4, 4), complex)
    with pytest.raises(EvaluationError) as ei:
        coherence(a, np.ones((4, 5), complex), np.ones((4, 4), bool), (1, 1))
    assert (ei.value.metric, ei.value.detail) == ("coherence", "shape mismatch")
    with pytest.raises(EvaluationError) as ei:
        coherence(a, a, np.zeros((4, 4), bool), (1, 1))
    assert ei.value.detail == "no valid cells"
    with pytest.raises(EvaluationError) as ei:
        coherence(np.zeros((4, 4), complex), a, np.ones((4, 4), bool), (1, 1))
    assert ei.value.detail == "no valid cells"
    with pytest.raises(EvaluationError):
        coherence(a, a, np.ones((4, 4), bool), (0, 1))


# ---------------------------------------------------------------- UF-08-14
def test_enl_of_n_independent_exponential_looks():
    rng = np.random.default_rng(2)
    for L in (1, 2, 4):
        looks = _cg(rng, (L, 200, 200))
        enl, n = multilook_enl(looks, np.ones((200, 200), bool), (1, 1))
        assert n == 40_000 and enl == pytest.approx(L, rel=0.05)
    enl, _ = multilook_enl(np.ones((2, 10, 10), complex), np.ones((10, 10), bool), (1, 1))
    assert enl == math.inf


def test_enl_normalizes_unequal_look_power():
    rng = np.random.default_rng(3)
    looks = _cg(rng, (4, 150, 150))
    a, _ = multilook_enl(looks, np.ones((150, 150), bool), (1, 1))
    b, _ = multilook_enl(looks * np.array([1.0, 3.0, 0.2, 10.0])[:, None, None], np.ones((150, 150), bool), (1, 1))
    assert a == pytest.approx(b, rel=1e-12) and a == pytest.approx(4.0, rel=0.06)
    with pytest.raises(EvaluationError) as ei:
        multilook_enl(np.stack([looks[0], 0 * looks[1]]), np.ones((150, 150), bool), (1, 1))
    assert (ei.value.metric, ei.value.detail) == ("enl", "zero-power look")


# ---------------------------------------------------------------- UF-08-15
def test_autocovariance_lag0_is_one():
    rng = np.random.default_rng(4)
    s = _cg(rng, (100, 120))
    c = intensity_autocovariance(s, np.ones(s.shape, bool), [(0, 0), (0, 1), (1, 0)])
    assert c[0] == pytest.approx(1.0, abs=1e-12) and np.all(np.abs(c[1:]) < 0.05)
    with pytest.raises(EvaluationError):
        intensity_autocovariance(s, np.ones(s.shape, bool), [(-1, 0)])
    with pytest.raises(EvaluationError) as ei:
        intensity_autocovariance(s, np.ones(s.shape, bool), [(100, 0)])
    assert ei.value.detail == "no pairs for lag"
    with pytest.raises(EvaluationError) as ei:
        intensity_autocovariance(np.ones((5, 5), complex), np.ones((5, 5), bool), [(0, 1)])
    assert ei.value.detail == "zero variance"


def test_autocovariance_of_filtered_gaussian_field_matches_theory():
    """Band-limited circular Gaussian field (box spectrum, oversample q per axis): C_I(Δ) = |sinc(Δ/q)|²."""
    rng = np.random.default_rng(5)
    n, q = 512, 2.0
    w = _cg(rng, (n, n))
    f = np.fft.fftfreq(n)
    box = (np.abs(f) < 0.5 / q).astype(float)
    s = np.fft.ifft2(np.fft.fft2(w) * box[:, None] * box[None, :])
    lags = [(0, k) for k in range(0, 7)] + [(k, 0) for k in range(1, 7)] + [(1, 1), (3, 2)]
    c = intensity_autocovariance(s, np.ones(s.shape, bool), lags)
    theory = np.array([(np.sinc(r / q) * np.sinc(cc / q)) ** 2 for r, cc in lags])
    assert np.max(np.abs(c - theory)) <= 0.02


# ---------------------------------------------------------------- UF-08-21
def _k_samples(rng, nu, n, mu=1.0):
    return mu * rng.gamma(nu, 1 / nu, n) * rng.exponential(1.0, n)


def test_k_distribution_fit_accepts_simulated_k_samples():
    rng = np.random.default_rng(6)
    for nu, mu in ((1.0, 0.1), (4.0, 2.0), (100.0, 1.0)):
        fit = k_distribution_fit(_k_samples(rng, nu, 5000, mu), mu, nu)
        assert fit["ks_p"] >= 0.05 and fit["n"] == 5000, (nu, fit)
    assert k_distribution_fit(np.array([0.0, 1.0, 2.0]), 1.0, 2.0)["n"] == 3   # I = 0 is valid (F = 0)
    with pytest.raises(EvaluationError):
        k_distribution_fit(np.array([1.0]), 1.0, 1.0)


def test_k_distribution_fit_rejects_exponential_when_nu_small():
    rng = np.random.default_rng(7)
    expo = rng.exponential(1.0, 5000)
    assert k_distribution_fit(expo, 1.0, 1.0)["ks_p"] < 0.05
    assert k_distribution_fit(expo, 1.0, 100.0)["ks_p"] >= 0.05
    assert k_distribution_fit(np.full(100, 1.0), 1.0, 1.0)["nu_hat"] == math.inf   # ⟨I²⟩/(2⟨I⟩²) − 1 < 0


def test_nu_moment_estimate_within_25pct():
    rng = np.random.default_rng(8)
    for nu in (1.0, 4.0):
        fit = k_distribution_fit(_k_samples(rng, nu, 100_000), 1.0, nu)
        assert fit["nu_hat"] == pytest.approx(nu, rel=0.25)
        assert fit["nu_hat"] == pytest.approx(nu, rel=0.1)          # with 1e5 samples it is much closer


def test_k_fit_moments_pool_to_the_whole_sample_nu_hat():
    """m1, m2 pooled as Σn·m / Σn over split samples give the same ν̂ as the fit of the whole sample."""
    rng = np.random.default_rng(10)
    v = _k_samples(rng, 4.0, 40_000)
    whole = k_distribution_fit(v, 1.0, 4.0)
    parts = [k_distribution_fit(p, 1.0, 4.0) for p in np.array_split(v, 4)]
    n = sum(f["n"] for f in parts)
    m1 = sum(f["n"] * f["m1"] for f in parts) / n
    m2 = sum(f["n"] * f["m2"] for f in parts) / n
    assert n == whole["n"]
    assert 1.0 / (m2 / (2 * m1 * m1) - 1.0) == pytest.approx(whole["nu_hat"], rel=1e-9)
    assert whole["m1"] == pytest.approx(float(np.mean(v)), rel=1e-12)


# ---------------------------------------------------------------- UF-08-22
def test_phase_slope_recovers_kz_with_wrapping():
    rng = np.random.default_rng(9)
    kz = 8.9
    h = rng.uniform(-5.0, 5.0, 20_000)
    ifg = np.exp(1j * (kz * h + 0.3)) * (1 + 0.3 * _cg(rng, h.size))
    fit = phase_height_slope(ifg, h, kz * 1.1)          # hint 10 % off: still unfolded
    assert fit["slope_rad_per_m"] == pytest.approx(kz, rel=0.01) and fit["n_bins"] >= 3
    neg = phase_height_slope(np.conj(ifg), h, -kz)
    assert neg["slope_rad_per_m"] == pytest.approx(-kz, rel=0.01)
    # heights quantised by image rows (lattice step not commensurate with the bin width): adjacent bin means are
    # not one bin width apart, the slope must still be unbiased
    hq = np.round(h / 0.1) * 0.1
    ifq = np.exp(1j * kz * hq) * (1 + 0.3 * _cg(rng, h.size))
    assert phase_height_slope(ifq, hq, kz)["slope_rad_per_m"] == pytest.approx(kz, rel=0.01)


def test_phase_slope_rejects_flat_height():
    h = np.zeros(1000)
    with pytest.raises(EvaluationError) as ei:
        phase_height_slope(np.ones(1000, complex), h, 8.9)
    assert (ei.value.metric, ei.value.detail) == ("phase_height", "height range too small")
    with pytest.raises(EvaluationError):
        phase_height_slope(np.ones(10, complex), np.linspace(0, 5, 10), 0.0)


# ---------------------------------------------------------------- UF-08-23
def test_target_values_read_on_node_pixels():
    x = 10.0 + 0.5 * np.arange(40)
    y = -3.0 + 0.25 * np.arange(30)
    slc = (np.arange(30 * 40).reshape(30, 40) * (1 + 0.5j)).astype(np.complex64)
    pos = np.array([[x[3], y[7], 0.0], [x[39], y[0], 1.0], [x[20] + 1e-4, y[29] - 1e-5, 0.0]])
    v = target_values(slc, x, y, pos)
    assert v.dtype == np.complex128 and np.array_equal(v, slc[[7, 0, 29], [3, 39, 20]].astype(np.complex128))
    stack = np.stack([slc, 2 * slc])
    vs = target_values(stack, x, y, pos)
    assert vs.shape == (2, 3) and np.array_equal(vs[1], 2 * v)
    assert target_values(slc, x, y, np.zeros((0, 3))).shape == (0,)


def test_target_values_reject_off_node():
    x = np.arange(10.0)
    y = np.arange(8.0)
    slc = np.zeros((8, 10), complex)
    with pytest.raises(EvaluationError) as ei:
        target_values(slc, x, y, np.array([[3.3, 2.0, 0.0]]))
    assert (ei.value.metric, ei.value.detail) == ("target_values", "off grid node")
    with pytest.raises(EvaluationError) as ei:
        target_values(slc, x, y, np.array([[1.0, 1.0, 0.0], [12.0, 2.0, 0.0]]))
    assert ei.value.metric == "target_values" and "1" in ei.value.detail
