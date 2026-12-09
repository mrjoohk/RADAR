"""IF-01 → IF-08 sensor chain against independent IF-10 measurements (IR:REQ-009, REQ-010)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from irsim.config.validate import validate_ir_config
from irsim.evaluation.metrics import measure_edge_mtf, measure_netd, mtf_reference
from irsim.radiometry.band import band_coefficients
from irsim.radiometry.planck import planck_radiance
from irsim.render.view import sample_grid_rays
from irsim.geometry.frames import build_frame_set
from irsim.scenarios import geom_ir0_config
from irsim.sensor.detector import bolometer_reference, make_fpn_maps, run_sensor, sensor_params
from irsim.sensor.optics import build_system_mtf, weight_spectrum
from irsim.types import SampleRadiance


def _setup(preset, n, s, **sensor_over):
    cfg = geom_ir0_config(preset)
    cfg["sensor"]["fpa"] = {"nx": n, "ny": n}
    cfg["sensor"]["supersample"] = s
    cfg["sensor"].update(sensor_over)
    v = validate_ir_config(cfg)
    g = v.derived.spectral
    sp = sensor_params(v.values)
    w = weight_spectrum(g, v.derived.band, sp["kind"], sp["weight_t_ref_k"])
    mtf = build_system_mtf(sp["f_number"], sp["focal_m"], sp["aberration_sigma_m"], sp["jitter_rad"],
                           sp["pitch_m"], sp["fill_factor"], g, w)
    return v, g, sp, mtf, w


def _ldet(g, kind, t):
    return float(planck_radiance(g.lam_m, np.array([t]))[0] @ band_coefficients(g, "det", kind))


@pytest.mark.slow
def test_slanted_edge_mtf_within_0p02():
    n, s = 160, 8
    for preset in ("SW0", "MW0", "LW0"):
        v, g, sp, mtf, w = _setup(preset, n, s, optics={"cos4": False})
        M = v.derived.margin_px
        h = (n + 2 * M) * s
        coord = (np.arange(h) - s // 2) / s - M
        rr, cc = np.meshgrid(coord, coord, indexing="ij")
        ang = math.radians(5.0)
        x0 = (n - 1) / 2
        hot = (cc - x0) - math.tan(ang) * (rr - x0) > 0
        ldet = np.where(hot, _ldet(g, sp["kind"], 310.0), _ldet(g, sp["kind"], 300.0))
        rad = SampleRadiance(ldet, ldet, np.where(hot, 310.0, 300.0))
        fpn, dead = make_fpn_maps(0.0, 0.0, 0.0, n, n, np.random.default_rng(0))
        ref = None
        if sp["kind"] == "bolometer":
            ref = bolometer_reference(sp["f_number"], sp["tau"], sp["optics_emission"], sp["t_optics_k"],
                                      sp["pitch_m"], sp["fill_factor"], g, sp["netd_ref_k"], sp["dn_per_k"])
        focal, _ = run_sensor(rad, np.ones_like(ldet), sp, g, s, M, mtf, fpn, dead, ref, np.random.default_rng(1))
        res = measure_edge_mtf(focal.irr_px[8:-8, 8:-8], 5.0)
        assert "skipped" not in res, res
        nu = res["nu"]
        exp = mtf_reference({**mtf.params, "lam_m": g.lam_m, "weight": w}, nu, ang)
        k = nu <= 0.5
        assert np.max(np.abs(res["mtf"][k] - exp[k])) <= 0.02, preset


def _frames(v, g, sp, mtf, t_k, k_frames, seed, n):
    s, M = v.get("sensor.supersample"), v.derived.margin_px
    fs = build_frame_set(v)
    _, offaxis = sample_grid_rays(fs.poses[0], s, M)
    l = np.full(offaxis.shape, _ldet(g, sp["kind"], t_k))
    rad = SampleRadiance(l, l, np.full(l.shape, t_k))
    fpn, dead = make_fpn_maps(0.0, 0.0, 0.0, n, n, np.random.default_rng(0))
    ref = None
    if sp["kind"] == "bolometer":
        ref = bolometer_reference(sp["f_number"], sp["tau"], sp["optics_emission"], sp["t_optics_k"], sp["pitch_m"],
                                  sp["fill_factor"], g, sp["netd_ref_k"], sp["dn_per_k"])
    dn, ideal = [], []
    for k in range(k_frames):
        _, det = run_sensor(rad, offaxis, sp, g, s, M, mtf, fpn, dead, ref, np.random.default_rng(seed + k))
        dn.append(det.dn)
        ideal.append(det.signal_ideal)
    return np.array(dn), np.array(ideal)


def test_netd_photon_and_bolometer_within_5pct():
    n = 64
    roi = (8, 56, 8, 56)
    v, g, sp, mtf, _ = _setup("MW0", n, 2, detector={"fpn_gain_pct": 0.0, "fpn_offset_e": 0.0, "dead_fraction": 0.0})
    cold, ic = _frames(v, g, sp, mtf, 300.0, 64, 100, n)
    hot, ih = _frames(v, g, sp, mtf, 301.0, 64, 200, n)
    q = sp["well_e"] / (2 ** sp["adc_bits"] - 1)
    sl = (slice(roi[0], roi[1]), slice(roi[2], roi[3]))
    n_sig = ic[0][sl].mean()
    dndt = (ih[0][sl] - ic[0][sl]).mean()
    n_dark = sp["dark_current_eps"] * sp["t_int_s"]
    pred = math.sqrt(n_sig + n_dark + sp["read_noise_e"] ** 2 + q ** 2 / 12) / dndt
    r = measure_netd(hot, cold, roi, 1.0, lambda d: d * q, pred)
    assert abs(r["rel_err"]) <= 0.05, r
    assert 2e5 < n_sig < 5e5                                         # design check value ≈ 3.5e5 e⁻ (5 % of the well)

    v, g, sp, mtf, _ = _setup("LW0", n, 2, detector={"fpn_gain_pct": 0.0, "fpn_offset_dn": 0.0, "dead_fraction": 0.0})
    cold, _ = _frames(v, g, sp, mtf, 300.0, 64, 300, n)
    hot, _ = _frames(v, g, sp, mtf, 301.0, 64, 400, n)
    r = measure_netd(hot, cold, roi, 1.0, lambda d: d, 0.05)
    assert abs(r["rel_err"]) <= 0.05, r
    step = hot[:, roi[0]:roi[1], roi[2]:roi[3]].astype(float).mean() - cold[:, roi[0]:roi[1], roi[2]:roi[3]].astype(float).mean()
    assert abs(step / sp["dn_per_k"] - 1.0) <= 0.02
