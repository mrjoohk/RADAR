"""UF-08-01 focal_plane_irradiance, UF-08-08 run_sensor guards (IR:REQ-009)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from irsim.config.validate import build_spectral_grid
from irsim.errors import IrRunLog, SensorError
from irsim.radiometry.band import band_coefficients
from irsim.radiometry.planck import planck_radiance
from irsim.sensor.detector import make_fpn_maps, run_sensor
from irsim.sensor.optics import apply_mtf_and_sample, build_system_mtf, focal_plane_irradiance, weight_spectrum
from irsim.types import SampleRadiance

MW, _ = build_spectral_grid({"band_um": (3.7e-6, 4.8e-6), "n_lambda": 41}, {"kind": "photon", "qe": 0.8})
F = 4.0
S, M, NY, NX = 2, 4, 12, 16
HS, WS = (NY + 2 * M) * S, (NX + 2 * M) * S


def _mtf(jitter=0.0):
    return build_system_mtf(F, 0.2, 0.0, jitter, 15e-6, 0.9, MW, weight_spectrum(MW, "MW", "photon", 300.0))


def _offaxis(focal=0.2, pitch=15e-6):
    rows = (np.arange(HS) - S // 2) / S - M - (NY - 1) / 2
    cols = (np.arange(WS) - S // 2) / S - M - (NX - 1) / 2
    rr, cc = np.meshgrid(rows, cols, indexing="ij")
    return focal / np.sqrt(focal ** 2 + (pitch * rr) ** 2 + (pitch * cc) ** 2)


def test_uniform_scene_camera_equation():
    l = float(planck_radiance(MW.lam_m, np.array([300.0]))[0] @ band_coefficients(MW, "det", "photon"))
    ldet = np.full((HS, WS), l)
    e = focal_plane_irradiance(ldet, _offaxis(), F, 1.0, False, False, 293.0, MW, "photon")
    px, diag = apply_mtf_and_sample(e, _mtf(jitter=1e-5), S, M, NY, NX)
    assert px.shape == (NY, NX) and diag == {}
    assert np.max(np.abs(px / (math.pi * l / (1 + 4 * F ** 2)) - 1.0)) <= 1e-9
    with pytest.raises(SensorError) as ei:
        focal_plane_irradiance(np.full((2, 2), np.nan), np.ones((2, 2)), F, 1.0, False, False, 293.0, MW, "photon")
    assert ei.value.code == "non_finite_irradiance"
    with pytest.raises(SensorError) as ei:
        focal_plane_irradiance(np.ones((2, 2)), np.zeros((2, 2)), F, 1.0, False, False, 293.0, MW, "photon")
    assert ei.value.code == "bad_offaxis"


def test_cos4_corner_ratio_and_optics_emission():
    l = 1e20
    off = _offaxis()
    e = focal_plane_irradiance(np.full((HS, WS), l), off, F, 0.8, True, False, 293.0, MW, "photon")
    i0, j0 = M * S + S // 2, M * S + S // 2
    ic, jc = i0 + (NY - 1) * S, j0 + (NX - 1) * S
    ratio = e[ic, jc] / e[i0 + (NY // 2) * S, j0 + (NX // 2) * S]
    cos_c = off[ic, jc] / off[i0 + (NY // 2) * S, j0 + (NX // 2) * S]
    assert abs(ratio / cos_c ** 4 - 1.0) <= 1e-6
    with_em = focal_plane_irradiance(np.full((HS, WS), l), off, F, 0.8, True, True, 293.0, MW, "photon")
    lb = float(planck_radiance(MW.lam_m, np.array([293.0]))[0] @ band_coefficients(MW, "det", "photon"))
    extra = math.pi * 0.2 * lb / (1 + 4 * F ** 2)
    assert np.allclose(with_em - e, extra, rtol=1e-12, atol=0)             # no cos⁴ on the emission term
    unity = focal_plane_irradiance(np.full((2, 2), l), np.ones((2, 2)), F, 1.0, True, True, 293.0, MW, "photon")
    assert np.allclose(unity, math.pi * l / (1 + 4 * F ** 2), rtol=1e-15)   # τ_o = 1: no emission term


def test_run_sensor_guards():
    rad = SampleRadiance(np.ones((HS, WS)), np.full((HS, WS), 1e20), np.full((HS, WS), 300.0))
    fpn, dead = make_fpn_maps(0.0, 0.0, 0.0, NY, NX, np.random.default_rng(0))
    sensor = {"kind": "bolometer", "f_number": F, "tau": 0.9, "cos4": True, "optics_emission": True,
              "t_optics_k": 293.0, "pitch_m": 15e-6, "fill_factor": 0.9, "nx": NX, "ny": NY}
    with pytest.raises(SensorError) as ei:
        run_sensor(rad, _offaxis(), sensor, MW, S, M, _mtf(), fpn, dead, None, np.random.default_rng(1))
    assert ei.value.code == "missing_reference"
    photon = {**sensor, "kind": "photon", "t_int_s": 1e-3, "well_e": 1e7, "read_noise_e": 10.0,
              "dark_current_eps": 1e3, "adc_bits": 14}
    log = IrRunLog()
    focal, det = run_sensor(rad, _offaxis(), photon, MW, S, M, _mtf(), fpn, dead, None, np.random.default_rng(1), log)
    assert focal.irr_px.shape == (NY, NX) and det.dn.dtype == np.uint16 and det.dn.shape == (NY, NX)
    with pytest.raises(SensorError) as ei:
        run_sensor(rad, _offaxis(), {**sensor, "kind": "ccd"}, MW, S, M, _mtf(), fpn, dead, None,
                   np.random.default_rng(1))
    assert ei.value.code == "unknown_detector"
