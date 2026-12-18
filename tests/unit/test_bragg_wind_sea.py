"""REQ-046 unit tests: Elfouhaily wind-sea spectrum (UF-03-24), the bragg_wind branch of the surface model
(UF-03-14), the channel wind angle (UF-03-17) and the independent prediction (UF-08-41)."""
import math

import numpy as np
import pytest

from radarsim.evaluation.volume_pred import _elfouhaily_reference, predict_wind_sea_sigma0
from radarsim.scattering.wind_sea import wind_sea_spectrum


def test_elfouhaily_mean_square_slope_near_cox_munk():
    """The clean-surface mean-square slope int k^2 S dk lies within 15 % of Cox-Munk 0.003 + 5.12e-3 U10."""
    k = np.logspace(-3, 4, 40000)
    for u in (5.0, 10.0, 15.0):
        _, s, _ = wind_sea_spectrum(u, k, np.zeros_like(k))
        mss = np.trapezoid(k * k * s, k)
        cm = 0.003 + 5.12e-3 * u
        assert abs(mss / cm - 1.0) < 0.15, (u, mss, cm)


def test_spectrum_spreading_is_pi_periodic_and_upwind_brighter():
    kb = np.array([27.2, 113.2, 286.0])
    for u in (5.0, 10.0):
        up, _, d = wind_sea_spectrum(u, kb, np.zeros(3))
        down, _, _ = wind_sea_spectrum(u, kb, np.full(3, math.pi))
        cross, _, _ = wind_sea_spectrum(u, kb, np.full(3, math.pi / 2))
        np.testing.assert_allclose(up, down, rtol=1e-12)
        assert np.all(up > cross) and np.all((d > 0) & (d < 1))
        np.testing.assert_allclose(up / cross, (1 + d) / (1 - d), rtol=1e-12)


def test_spectrum_constants_match_independent_transcription():
    """The chain spectrum (UF-03-24) and the IF-08 transcription (UF-08-41) agree to 1e-12."""
    k = np.logspace(-2, 3.5, 500)
    phi = np.linspace(0.0, 2 * math.pi, 500)
    for u in (2.0, 5.0, 10.0, 15.0, 20.0):
        a, _, _ = wind_sea_spectrum(u, k, phi)
        b = _elfouhaily_reference(u, k, phi)
        np.testing.assert_allclose(a, b, rtol=1e-12, atol=0.0)


def test_spectrum_rejects_bad_inputs():
    with pytest.raises(ValueError):
        wind_sea_spectrum(1.0, np.array([10.0]), np.array([0.0]))
    with pytest.raises(ValueError):
        wind_sea_spectrum(10.0, np.array([0.0]), np.array([0.0]))
    with pytest.raises(ValueError):
        wind_sea_spectrum(10.0, np.array([10.0, 20.0]), np.array([0.0]))
    with pytest.raises(ValueError):
        wind_sea_spectrum(10.0, np.array([np.nan]), np.array([0.0]))
    out = wind_sea_spectrum(10.0, np.zeros(0), np.zeros(0))
    assert all(o.shape == (0,) for o in out)


def test_bragg_prediction_with_gaussian_spectrum_matches_spm():
    """16 pi k^4 cos^4 |alpha|^2 Psi with a Gaussian Psi = s^2 l^2/(4 pi) exp(-K^2 l^2/4) is the SPM Gaussian law."""
    from radarsim.evaluation.surface_ref import reference_surface_backscatter
    from radarsim.types import ScatteringSpec
    k = 2 * math.pi * 9.65e9 / 299792458.0
    s, l = 1e-3, 10e-3
    th = np.radians([20.0, 40.0, 60.0])
    gauss = lambda kk, ph: s * s * l * l / (4 * math.pi) * np.exp(-kk ** 2 * l ** 2 / 4)  # noqa: E731
    for eps in (complex(52, -38), "pec"):
        ref = reference_surface_backscatter(ScatteringSpec("spm", s, l, "gaussian"), eps, k, th)
        for ch, key in (("HH", "sigma0_hh"), ("VV", "sigma0_vv")):
            got, _, _ = predict_wind_sea_sigma0(10.0, eps, k, th, np.zeros(3), ch, spectrum=gauss)
            np.testing.assert_allclose(got, ref[key], rtol=1e-12)


def test_independent_spectrum_matches_chain_spectrum():
    k = 2 * math.pi * 5.4e9 / 299792458.0
    th = np.radians(np.linspace(20, 70, 11))
    ph = np.linspace(0, math.pi, 11)
    _, kb, psi = predict_wind_sea_sigma0(10.0, complex(64, -36), k, th, ph, "VV")
    chain, _, _ = wind_sea_spectrum(10.0, kb, ph)
    np.testing.assert_allclose(psi, chain, rtol=1e-12)


def test_bragg_prediction_wind_speed_and_direction_trends():
    k = 2 * math.pi * 9.65e9 / 299792458.0
    eps = complex(52, -38)
    th = np.radians([30.0, 45.0])
    for ch in ("HH", "VV"):
        up5, _, _ = predict_wind_sea_sigma0(5.0, eps, k, th, np.zeros(2), ch)
        up10, _, _ = predict_wind_sea_sigma0(10.0, eps, k, th, np.zeros(2), ch)
        cr10, _, _ = predict_wind_sea_sigma0(10.0, eps, k, th, np.full(2, math.pi / 2), ch)
        assert np.all(up10 > up5) and np.all(up10 > cr10)
    hv, _, _ = predict_wind_sea_sigma0(10.0, eps, k, th, np.zeros(2), "HV")
    assert np.all(hv == 0.0)
    out, _, _ = predict_wind_sea_sigma0(10.0, eps, k, np.radians([15.0, 75.0]), np.zeros(2), "VV")
    assert np.all(np.isnan(out))


def test_bragg_branch_with_gaussian_spectrum_matches_spm(monkeypatch):
    """UF-03-14 P1-5: the chain bragg_wind branch with Psi replaced by the Gaussian spectrum gives the SPM Gaussian
    sigma0 and the same unit amplitudes (the 16 pi k^4 convention of the chain)."""
    from radarsim.scattering import wind_sea
    from radarsim.scattering.dielectric import material_record
    from radarsim.scattering.surface import surface_backscatter
    from radarsim.types import ScatteringSpec
    k = 2 * math.pi * 9.65e9 / 299792458.0
    s, l = 1e-3, 10e-3
    th = np.radians([20.0, 40.0, 60.0])
    monkeypatch.setattr(wind_sea, "wind_sea_spectrum", lambda u, kk, ph, xp=np: (
        s * s * l * l / (4 * math.pi) * np.exp(-kk ** 2 * l ** 2 / 4), None, None))
    m = material_record({"name": "water", "water": {"salinity_ppt": 35.0, "temp_c": 20.0}}, 9.65e9, "w")
    spec = ScatteringSpec("bragg_wind", s, None, None, u10_m_s=10.0, wind_dir_rad=0.0)
    got = surface_backscatter(spec, m, k, th, phi_w=np.zeros(3))
    ref = surface_backscatter(ScatteringSpec("spm", s, l, "gaussian"), m, k, th)
    for a in ("sigma0_hh", "sigma0_vv", "sigma0_hv"):
        np.testing.assert_allclose(getattr(got, a), getattr(ref, a), rtol=1e-12, atol=0)
    for a in ("u_hh", "u_vv", "rho"):
        np.testing.assert_allclose(getattr(got, a), getattr(ref, a), rtol=1e-12)
    with pytest.raises(Exception):
        surface_backscatter(spec, m, k, th)                       # no wind angle


def test_water_metric_leaves_out_pixels_outside_the_model_range():
    """UF-08-12 / UF-08-41 (3-Gate 2026-12-18): pixels with theta outside 20-70 deg are left out of the measured mean
    as well as the predicted one, and counted in n_nan_excluded."""
    import types
    from radarsim.evaluation import volume_eval as ve
    from radarsim.evaluation.pol_eval import reference_eps

    class VC(dict):
        def get(self, k, d=None):
            return dict.get(self, k, d)
    pos = np.array([[0.0, 0.0, 1000.0]] * 3)
    x, y = np.arange(-100.0, 100.0, 2.0), np.arange(1100.0, 4100.0, 2.0)
    tgt = {"id": "sea", "polygon_m": [[-80, 1200, 0], [80, 1200, 0], [80, 4000, 0], [-80, 4000, 0]],
           "material": {"name": "water", "water": {"salinity_ppt": 35.0, "temp_c": 20.0}},
           "scattering": {"model": "bragg_wind", "u10_m_s": 7.0, "wind_dir_deg": 0.0}}
    vc = VC({"scene.targets": [tgt], "radar.f_c_hz": 9.6e9, "radar.polarization": "VV"})
    vc.derived = types.SimpleNamespace(ground_res_unit_m=2.0, az_res_unit_m=2.0)
    th, los = ve._pixel_angles(pos[1], x, y, 0.0)
    eps, _ = reference_eps(tgt["material"], 9.6e9)
    lh = los[..., :2].reshape(-1, 2)
    phi = np.arccos(np.clip(lh @ np.array([0.0, 1.0]) / np.linalg.norm(lh, axis=1), -1, 1)).reshape(th.shape)
    pr, _, _ = predict_wind_sea_sigma0(7.0, eps, 2 * math.pi * 9.6e9 / 299792458.0, th.ravel(), phi.ravel(), "VV")
    pr = pr.reshape(th.shape)
    s0 = np.where(np.isfinite(pr), 10 * np.log10(np.where(np.isfinite(pr), pr, 1.0)), -10.0)
    r = ve.water_metric(types.SimpleNamespace(id="sea"), vc, s0, pos, x, y, 0.0, np.array([1.0, 0.0]))
    assert abs(r["sigma0_mean_db"] - r["predicted_sigma0_db"]) < 1e-9 and r["n_nan_excluded"] > 0, r
