"""REQ-044, REQ-045, REQ-047 unit tests: volume sigma0 prediction (UF-08-39), RVoG (UF-08-40) and the volume
shadow zones (UF-08-43)."""
import math

import numpy as np
import pytest

from radarsim.errors import EvaluationError
from radarsim.evaluation.volume_pred import measure_volume_shadow_zones, predict_rvog_coherence, predict_volume_sigma0


def test_flat_volume_prediction_matches_water_cloud_form():
    th = np.radians([30.0, 45.0, 60.0])
    kap, hv, g0, sg = 0.5 / 4.343, 5.0, 0.1, 1e-4
    got, tau2 = predict_volume_sigma0(np.full(3, hv), kap, g0, "VV", th, np.zeros(3), np.zeros(3), th, np.full(3, sg))
    t2 = np.exp(-2 * kap * hv / np.cos(th))
    np.testing.assert_allclose(tau2, t2, rtol=1e-12)
    np.testing.assert_allclose(got, g0 * np.cos(th) * (1 - t2) + t2 * sg, rtol=1e-12)
    hv_ch, _ = predict_volume_sigma0(np.full(3, hv), kap, g0, "HV", th, np.zeros(3), np.zeros(3), th, np.zeros(3))
    np.testing.assert_allclose(hv_ch, g0 / 3 * np.cos(th) * (1 - t2), rtol=1e-12)


def test_sloped_volume_prediction_reduces_to_flat():
    th = np.radians(45.0)
    for a in (0.05, 0.1):
        got, tau2 = predict_volume_sigma0(np.array([10.0]), 0.05, 0.2, "HH", np.array([th - a]), np.array([a]),
                                          np.array([a]), np.array([th]), np.array([0.0]))
        t2 = math.exp(-2 * 0.05 * 10 * math.cos(a) / math.cos(th - a))
        sh = 0.2 * math.cos(th - a) / math.cos(a) * (1 - t2)
        f = math.sin(th) * math.cos(a) / math.sin(th - a)
        assert got[0] == pytest.approx(sh * f, rel=1e-12) and tau2[0] == pytest.approx(t2, rel=1e-12)
    bad, _ = predict_volume_sigma0(np.array([5.0]), 0.1, 0.1, "VV", np.array([1.6]), np.array([0.0]),
                                   np.array([0.0]), np.array([0.8]), np.array([0.0]))
    assert np.isnan(bad[0])
    with pytest.raises(EvaluationError):
        predict_volume_sigma0(np.array([5.0]), 0.1, 0.1, "VV", np.zeros(2), np.zeros(1), np.zeros(1), np.zeros(1), np.zeros(1))


def test_volume_prediction_matches_monte_carlo_layer():
    """Random dipoles at uniform heights with per-row attenuation give the predicted mean (0.05 dB)."""
    rng = np.random.default_rng(5)
    n, hv, kap, g0, th = 1_000_000, 15.0, 0.15 / 4.343, 0.1, math.radians(45.0)
    z = hv * rng.random(n)
    cz = rng.uniform(-1, 1, n)
    m = (1 - cz * cz) * np.cos(rng.uniform(0, 2 * math.pi, n)) ** 2        # HH amplitude (h.u)^2 with h = x
    m2 = m * m
    att = np.exp(-2 * kap * (hv - z) / math.cos(th))
    s0 = np.sum(10 * kap * hv * g0 / n * m2 * att)
    pred, _ = predict_volume_sigma0(np.array([hv]), kap, g0, "HH", np.array([th]), np.zeros(1), np.zeros(1),
                                    np.array([th]), np.zeros(1))
    assert abs(10 * math.log10(s0 / pred[0])) < 0.05


def test_rvog_closed_form_matches_quadrature():
    th = math.radians(45.0)
    for hv, ke, kz, mu in ((15.0, 0.15, 0.109, 0.0), (15.0, 0.15, 0.218, 0.0), (15.0, 0.15, 0.218, 0.5), (5.0, 0.8, 0.3, 0.2)):
        kap = ke / 4.343
        z = np.linspace(0, hv, 400001)
        w = np.exp(2 * kap * z / math.cos(th))
        q = np.trapezoid(np.exp(1j * kz * z) * w, z) / np.trapezoid(w, z)
        q = (q + mu) / (1 + mu)
        g, hc = predict_rvog_coherence(hv, kap, th, 0.0, kz, mu)
        assert abs(g - q) < 1e-9
        assert hc == pytest.approx(np.angle(q) / kz, rel=1e-9)
    g, hc = predict_rvog_coherence(15.0, 0.15 / 4.343, th, 0.0, 0.109, 0.0)
    assert abs(g) == pytest.approx(0.903198, abs=1e-6) and hc == pytest.approx(9.34, abs=0.01)


def test_rvog_limits_zero_kz_zero_extinction_and_overflow():
    g, hc = predict_rvog_coherence(10.0, 0.1, 0.7, 0.0, 0.0, 0.3)
    assert g == 1.0 and math.isnan(hc)
    g0, _ = predict_rvog_coherence(10.0, 0.0, 0.7, 0.0, 0.2, 0.0)
    assert abs(g0 - (np.exp(2j) - 1) / 2j) < 1e-14
    big, _ = predict_rvog_coherence(60.0, 10.0, 0.7, 0.0, 0.5, 0.0)       # a h = 1564: no overflow
    assert np.isfinite(big.real) and abs(big) <= 1.0 + 1e-12
    with pytest.raises(EvaluationError):
        predict_rvog_coherence(-1.0, 0.1, 0.7, 0.0, 0.1, 0.0)


def test_volume_shadow_zone_bounds_at_45_degrees():
    x = np.arange(-40.0, 40.0, 0.5)
    y = np.arange(-70.0, 10.0, 0.25)
    b = np.full((y.size, x.size), -10.0)
    d = -5.0 - y
    b[(d >= 0) & (d <= 5.0)] = -40.0
    out = measure_volume_shadow_zones(b, x, y, -5.0, (-30.0, 30.0), 15.0, -65.0, 5.0, math.radians(45.0), 0.354, 1.13)
    assert out["dark_mean_db"] == pytest.approx(-40.0, abs=1e-9)
    assert out["open_mean_db"] == pytest.approx(-10.0, abs=1e-9)
    assert out["n_dark"] >= 100 and out["n_open"] >= 100


def test_volume_shadow_zones_skip_when_canopy_too_tall():
    x = np.arange(-40.0, 40.0, 0.5)
    y = np.arange(-70.0, 10.0, 0.25)
    b = np.zeros((y.size, x.size))
    out = measure_volume_shadow_zones(b, x, y, -5.0, (-30.0, 30.0), 15.0, -65.0, 8.0, math.radians(45.0), 0.354, 1.13)
    assert out == {"skipped": "no fully shadowed zone"}
    with pytest.raises(EvaluationError):
        measure_volume_shadow_zones(b[:5], x, y, -5.0, (-30.0, 30.0), 15.0, -65.0, 5.0, math.radians(45.0), 0.354, 1.13)


def test_rvog_small_extinction_keeps_precision():
    """UF-08-40 (3-Gate 2026-12-18): for tiny kappa the closed form (expm1) still matches the quadrature to 1e-9."""
    import math
    import numpy as np
    from radarsim.evaluation.volume_pred import predict_rvog_coherence
    h, kz = 15.0, 0.2
    for kappa in (1e-6, 1e-12, 1e-14):
        g, _ = predict_rvog_coherence(h, kappa, math.radians(40.0), 0.0, kz, 0.0)
        a = 2 * kappa / math.cos(math.radians(40.0))
        z = np.linspace(0.0, h, 200001)
        w = np.exp(a * z)
        ref = np.trapezoid(w * np.exp(1j * kz * z), z) / np.trapezoid(w, z)
        assert abs(g - ref) < 1e-9, (kappa, abs(g - ref))
