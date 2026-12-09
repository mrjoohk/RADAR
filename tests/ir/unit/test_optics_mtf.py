"""UF-08-02 build_system_mtf, UF-08-03 apply_mtf_and_sample (IR:REQ-009)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from irsim.config.validate import build_spectral_grid
from irsim.errors import IrRunLog, SensorError
from irsim.sensor.optics import apply_mtf_and_sample, build_system_mtf, mtf_circ, weight_spectrum

LW, _ = build_spectral_grid({"band_um": (8e-6, 12e-6), "n_lambda": 21}, {"kind": "bolometer", "absorptance": 0.9})


def test_mtf_components_and_dc_gain():
    w = weight_spectrum(LW, "LW", "bolometer", 300.0)
    base = build_system_mtf(1.0, 0.05, 0.0, 0.0, 12e-6, 0.8, LW, w)
    assert base.otf(0.0, 0.0) == 1.0
    nu = np.array([1e3, 2e4, 4e4])
    a = math.sqrt(0.8) * 12e-6
    assert np.allclose(base.otf(nu, 0.0), base.diffraction(nu) * np.sinc(a * nu), rtol=1e-14)
    ab = build_system_mtf(1.0, 0.05, 5e-6, 0.0, 12e-6, 0.8, LW, w)
    assert np.allclose(ab.otf(nu, 0.0) / base.otf(nu, 0.0), np.exp(-2 * math.pi ** 2 * 25e-12 * nu ** 2), rtol=1e-12)
    jt = build_system_mtf(1.0, 0.05, 0.0, 1e-4, 12e-6, 0.8, LW, w)
    assert np.allclose(jt.otf(nu, 0.0) / base.otf(nu, 0.0), np.exp(-2 * math.pi ** 2 * (0.05 * 1e-4) ** 2 * nu ** 2),
                       rtol=1e-12)
    assert np.allclose(base.otf(nu / math.sqrt(2), nu / math.sqrt(2)),
                       base.diffraction(nu) * np.sinc(a * nu / math.sqrt(2)) ** 2, rtol=1e-12)
    assert np.all(base.eval(nu) == np.abs(base.otf(nu, 0.0)))
    beyond = 1.0 / (LW.lam_m[0] * 1.0) * 1.01
    assert base.diffraction(np.array([beyond]))[0] == 0.0
    with pytest.raises(SensorError) as ei:
        build_system_mtf(1.0, 0.05, 0.0, 0.0, 12e-6, 0.8, LW, np.zeros(LW.n))
    assert ei.value.code == "zero_weight_spectrum"


def test_polychromatic_diffraction_weighting():
    assert mtf_circ(np.array([0.0]))[0] == 1.0 and mtf_circ(np.array([1.0, 2.0])).tolist() == [0.0, 0.0]
    assert mtf_circ(np.array([0.5]))[0] == pytest.approx((2 / math.pi) * (math.acos(0.5) - 0.5 * math.sqrt(0.75)))
    w = np.zeros(LW.n)
    w[[0, -1]] = [1.0, 3.0]
    m = build_system_mtf(2.0, 0.05, 0.0, 0.0, 12e-6, 1.0, LW, w)
    nu = np.array([1e4, 3e4])
    exp = (mtf_circ(nu * LW.lam_m[0] * 2.0) + 3 * mtf_circ(nu * LW.lam_m[-1] * 2.0)) / 4
    assert np.allclose(m.diffraction(nu), exp, rtol=1e-14)
    sw = weight_spectrum(LW, "SW", "bolometer", 300.0)
    lw = weight_spectrum(LW, "LW", "bolometer", 300.0)
    assert sw[0] / sw[-1] > lw[0] / lw[-1]                           # sun-weighted favours short λ


def test_uniform_field_preserved():
    w = weight_spectrum(LW, "LW", "bolometer", 300.0)
    m = build_system_mtf(1.0, 0.05, 3e-6, 1e-5, 12e-6, 0.8, LW, w)
    for s in (1, 2, 3):
        ny, nx, M = 10, 13, 4
        e = np.full(((ny + 2 * M) * s, (nx + 2 * M) * s), 7.5)
        px, diag = apply_mtf_and_sample(e, m, s, M, ny, nx)
        assert np.max(np.abs(px / 7.5 - 1.0)) <= 1e-12
    log = IrRunLog()
    apply_mtf_and_sample(np.ones((18, 21)), m, 1, 4, 10, 13, log)
    apply_mtf_and_sample(np.ones((18, 21)), m, 1, 4, 10, 13, log)
    assert log.codes() == ["SUPERSAMPLING_LOW"]                       # p > λ_min·F/2 at s = 1, once


def test_point_source_psf_matches_inverse_otf():
    w = weight_spectrum(LW, "LW", "bolometer", 300.0)
    m = build_system_mtf(1.0, 0.05, 4e-6, 0.0, 12e-6, 0.8, LW, w)
    s, M, n = 4, 4, 24
    h = (n + 2 * M) * s
    e = np.zeros((h, h))
    c = M * s + s // 2 + (n // 2) * s
    e[c, c] = 1.0
    from scipy import fft as sfft
    hp = sfft.next_fast_len(h, real=True)
    delta = 12e-6 / s
    fy = np.fft.fftfreq(hp, d=delta)
    fx = np.fft.rfftfreq(hp, d=delta)
    psf = sfft.irfft2(m.otf(fx[None, :], fy[:, None]), s=(hp, hp))
    imp = np.zeros((hp, hp))
    imp[c, c] = 1.0
    expected = sfft.irfft2(sfft.rfft2(imp) * m.otf(fx[None, :], fy[:, None]), s=(hp, hp))[:h, :h]
    o = M * s + s // 2
    px, diag = apply_mtf_and_sample(np.pad(e, 0), m, s, M, n, n)
    assert np.allclose(px, expected[o::s, o::s][:n, :n], rtol=0, atol=1e-15)
    assert px[n // 2, n // 2] == px.max()
    assert abs(psf.sum() - 1.0) < 1e-12
    big = np.zeros((h, h))
    big[c, c] = -1.0
    big[0, 0] = 1e-3
    with pytest.raises(SensorError) as ei:
        apply_mtf_and_sample(big, m, s, M, n, n)
    assert ei.value.code == "negative_irradiance"
