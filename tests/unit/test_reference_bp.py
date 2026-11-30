"""UF-08-02 reference_bp (interpolation-free BP from the produced raw)."""
import dataclasses

import numpy as np
import pytest

from radarsim.errors import EvaluationError
from radarsim.evaluation.oracles import reference_bp
from radarsim.imaging import form_slc
from radarsim.scenarios import geom0_config
from radarsim.signal.fast import compute_range_gain, mf_fft_length
from radarsim import windows as win
from radarsim.testing import CPU, err_db, run_chain, synthesis_setup
from radarsim.types import WindowSpec


def test_reference_bp_point_target_closed_form():
    cfg = geom0_config("C", grid_cells=(4, 4), extra={"platform": {"n_pulses": 120}})
    ch = run_chain(cfg, "echo")
    vc, ps, e = ch["vc"], ch["ps"], ch["echo"]
    ref = reference_bp(np.asarray(e.data), ps.pos_m, ps.vel_mps, vc, np.array([0.0]), np.array([0.0]), 0.0,
                       "exact", e.t0_s)
    # closed form at the target: Σ_k w_k A_k · peak_gain · e^{jφ0}, uniform weights inside the aperture
    *_, src = synthesis_setup(cfg)
    amp = np.zeros(ps.n_pulses)
    for pc in src.iter_blocks():
        amp[pc.pulse_index] = pc.amp_sqrt_w
    from radarsim.imaging.bp import azimuth_weights
    from radarsim.signal.geometry import antenna_frame
    w = azimuth_weights(ps.pos_m, antenna_frame(ps.vel_mps, "right", vc["radar.look_angle_rad"])[0],
                        np.zeros((1, 3)), WindowSpec("uniform"), vc.derived.processed_aperture_rad)[:, 0]
    n_fft = mf_fft_length(vc.derived.n_fast, e.waveform.n_rep)
    g = compute_range_gain(e.waveform.spectrum(n_fft), win.band_window(WindowSpec("uniform"), vc["radar.bandwidth_hz"],
                           vc["radar.f_s_hz"], n_fft), vc["radar.f_s_hz"], WindowSpec("uniform"),
                           "matched_filter_fft_rx", vc["radar.bandwidth_hz"])
    expect = np.sum(w * amp) * g.peak_gain
    assert abs(ref[0, 0]) == pytest.approx(expect, rel=2e-3)
    assert abs(np.angle(ref[0, 0])) <= 0.01  # point target phase φ0 = 0
    with pytest.raises(EvaluationError):
        reference_bp(None, ps.pos_m, ps.vel_mps, vc, np.zeros(1), np.zeros(1), 0.0, "exact", e.t0_s)
    with pytest.raises(EvaluationError):
        reference_bp(np.asarray(e.data), ps.pos_m, ps.vel_mps, vc, np.zeros(300), np.zeros(300), 0.0, "exact", e.t0_s)


def test_reference_bp_equals_infinite_upsample_limit():
    cfg = geom0_config("L", grid_cells=(6, 6), extra={"platform": {"n_pulses": 120}})
    ch = run_chain(cfg, "echo")
    vc, ps, e = ch["vc"], ch["ps"], ch["echo"]
    x = cfg["grid"]["origin_m"][0] + np.arange(cfg["grid"]["size"][0]) * cfg["grid"]["spacing_m"][0]
    y = cfg["grid"]["origin_m"][1] + np.arange(cfg["grid"]["size"][1]) * cfg["grid"]["spacing_m"][1]
    raw = np.asarray(e.data)
    g = reference_bp(raw, ps.pos_m, ps.vel_mps, vc, x, y, 0.0, "stop_and_go", e.t0_s, method="gauss")
    d = reference_bp(raw, ps.pos_m, ps.vel_mps, vc, x, y, 0.0, "stop_and_go", e.t0_s, method="direct")
    assert err_db(g, d) <= -200.0  # gridding NUFFT == explicit inverse-DFT sum
    errs = []
    for up, hw in ((8, 1.0), (16, 2.0), (32, 4.0)):
        c2 = dict(cfg)
        c2 = {**cfg, "processing": {**cfg["processing"], "upsample": up, "interp_half_width_cells": hw,
                                    "delay_model": "stop_and_go"}}
        ch2 = run_chain(c2, "echo")
        slc = form_slc(ch2["echo"], ch2["ps"], ch2["vc"], CPU).slc
        errs.append(err_db(slc, d))
    assert errs[0] <= -40.0 and errs[0] > errs[1] > errs[2], errs
