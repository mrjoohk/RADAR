"""UF-08-06 bolometer_detector, UF-08-07 bolometer_reference (IR:REQ-010)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from irsim.config.validate import build_spectral_grid
from irsim.errors import ConfigError, IrRunLog, SensorError
from irsim.radiometry.band import band_coefficients
from irsim.radiometry.planck import planck_radiance
from irsim.sensor.detector import bolometer_detector, bolometer_reference, make_fpn_maps

LW, _ = build_spectral_grid({"band_um": (8e-6, 12e-6), "n_lambda": 201}, {"kind": "bolometer", "absorptance": 0.9})
F, TAU, PITCH, FF = 1.0, 0.9, 12e-6, 0.8


def _power(t, optics=True):
    c = band_coefficients(LW, "det", "bolometer")
    g = FF * PITCH ** 2 * math.pi / (1 + 4 * F ** 2)
    scene = float(planck_radiance(LW.lam_m, np.array([t]))[0] @ c)
    opt = float(planck_radiance(LW.lam_m, np.array([293.0]))[0] @ c) if optics else 0.0
    return g * (TAU * scene + (1 - TAU) * opt)


def test_reference_power_and_derivative_vs_finite_difference():
    ref = bolometer_reference(F, TAU, True, 293.0, PITCH, FF, LW, 300.0, 40.0)
    assert ref.p_ref_w == pytest.approx(_power(300.0), rel=1e-12)
    fd = (_power(300.01) - _power(299.99)) / 0.02
    assert ref.dpdt_w_per_k == pytest.approx(fd, rel=1e-6)
    assert ref.r_dn_per_w == pytest.approx(40.0 / ref.dpdt_w_per_k, rel=1e-15)
    no_opt = bolometer_reference(F, 1.0, True, 293.0, PITCH, FF, LW, 300.0, 40.0)
    assert no_opt.p_ref_w == pytest.approx(_power(300.0, optics=False) / TAU, rel=1e-12)
    with pytest.raises(ConfigError) as ei:
        bolometer_reference(F, TAU, True, 293.0, PITCH, FF, LW, 450.0, 40.0)
    assert ei.value.violated_rule == "out_of_range"
    zero, _ = build_spectral_grid({"band_um": (8e-6, 12e-6), "n_lambda": 21}, {"kind": "bolometer",
                                                                              "absorptance_table": {"lambda_m": (7e-6, 13e-6), "value": (0.0, 0.0)}})
    with pytest.raises(SensorError) as ei:
        bolometer_reference(F, TAU, True, 293.0, PITCH, FF, zero, 300.0, 40.0)
    assert ei.value.code == "zero_responsivity"


def _irr(t):
    return _power(t) / (FF * PITCH ** 2)


def test_bolometer_response_and_noise_sigma():
    ny, nx = 300, 300
    ref = bolometer_reference(F, TAU, True, 293.0, PITCH, FF, LW, 300.0, 40.0)
    fpn, dead = make_fpn_maps(0.0, 0.0, 0.0, ny, nx, np.random.default_rng(0))
    a = bolometer_detector(np.full((ny, nx), _irr(300.0)), PITCH, FF, ref, 0.05, 40.0, 14, fpn, dead,
                           np.random.default_rng(1))
    b = bolometer_detector(np.full((ny, nx), _irr(301.0)), PITCH, FF, ref, 0.05, 40.0, 14, fpn, dead,
                           np.random.default_rng(2))
    assert np.allclose(a.signal_ideal, 2 ** 13, atol=1e-9)
    step = b.signal_ideal.mean() - a.signal_ideal.mean()
    assert step == pytest.approx(40.0, rel=0.02)                       # linear response, curvature only
    assert a.dn.astype(float).std() == pytest.approx(math.sqrt(2.0 ** 2 + 1 / 12), rel=0.02)
    quiet = bolometer_detector(np.full((2, 2), _irr(300.0)), PITCH, FF, ref, 0.0, 40.0, 14,
                               make_fpn_maps(0, 0, 0, 2, 2, np.random.default_rng(0))[0], np.zeros((2, 2), np.uint8),
                               np.random.default_rng(9))
    assert np.all(quiet.dn == 2 ** 13)
    with pytest.raises(SensorError) as ei:
        bolometer_detector(np.full((2, 2), np.inf), PITCH, FF, ref, 0.05, 40.0, 14,
                           make_fpn_maps(0, 0, 0, 2, 2, np.random.default_rng(0))[0], np.zeros((2, 2), np.uint8),
                           np.random.default_rng(9))
    assert ei.value.code == "non_finite_irradiance"


def test_bolometer_clipping():
    ref = bolometer_reference(F, TAU, True, 293.0, PITCH, FF, LW, 300.0, 40.0)
    fpn, dead = make_fpn_maps(0.0, 0.0, 0.0, 1, 3, np.random.default_rng(0))
    dead[0, 2] = 1
    fpn.offset[0, 1] = -1e5                                            # drives the middle pixel below 0
    irr = np.array([[_irr(1500.0), _irr(300.0), _irr(300.0)]])
    log = IrRunLog()
    out = bolometer_detector(irr, PITCH, FF, ref, 0.05, 40.0, 14, fpn, dead, np.random.default_rng(3), log)
    assert out.dn[0].tolist() == [2 ** 14 - 1, 0, 0] and out.saturated[0].tolist() == [1, 1, 0]
    assert log.codes() == ["PIXELS_SATURATED"]
