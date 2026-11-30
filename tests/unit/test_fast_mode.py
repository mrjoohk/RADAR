"""UF-04-10 synthesize_ideal_rc and the fast-mode raw ban (UF-01-04, REQ-010)."""
import numpy as np
import pytest

from radarsim.config import validate_config
from radarsim.errors import ConfigError
from radarsim.imaging.compression import compress_range, make_range_window
from radarsim.scenarios import geom0_config
from radarsim.signal.fast import mf_fft_length, rc_axis, synthesize_ideal_rc
from radarsim import windows as win
from radarsim.testing import synthesis_setup, synthesize_with
from radarsim.types import WindowSpec


def test_fast_mode_raw_request_rejected():
    with pytest.raises(ConfigError) as ei:
        validate_config(geom0_config("X", mode="fast", products=("raw", "slc")))
    assert (ei.value.key, ei.value.violated_rule) == ("output.products", "raw unavailable in fast mode")
    assert validate_config(geom0_config("X", mode="fast", products=("rc", "slc")))["run.mode"] == "fast"


def _fast_and_truth(window):
    cfg = geom0_config("X", pulse_width_s=10e-6, range_window=window, extra={"platform": {"n_pulses": 2}})
    vc, ps, sc, wf, ta, src = synthesis_setup(cfg)
    B, fs = vc["radar.bandwidth_hz"], vc["radar.f_s_hz"]
    n_fft = mf_fft_length(ta.n_fast, wf.n_rep)
    S = wf.spectrum(n_fft)
    spec = WindowSpec(window)
    W, *_ = make_range_window(spec, B, fs, n_fft)
    rax = rc_axis(ta.t_win_s, fs, ta.n_fast, wf.n_rep)
    blocks, gain = synthesize_ideal_rc(src, B, fs, vc["radar.f_c_hz"], spec, rax, S, W)
    fast = np.concatenate([b for _, b in blocks])
    raw = synthesize_with("impulse_fft", {}, vc, ps, sc, wf, ta, src)
    truth, ax, tgain = compress_range(raw, S, wf.n_rep, W, ta.t_win_s, fs, spec, B)
    return fast, truth, gain, tgain, rax, ax, vc


def test_ideal_rc_matches_numeric_compressed_response():
    for window in ("uniform", "hamming"):
        fast, truth, *_ = _fast_and_truth(window)
        for k in range(2):
            i = int(np.argmax(np.abs(truth[k])))
            assert int(np.argmax(np.abs(fast[k]))) == i
            assert abs(20 * np.log10(abs(fast[k, i]) / abs(truth[k, i]))) <= 0.05
            assert abs(np.angle(fast[k, i] / truth[k, i])) <= 0.01
            lobe = slice(i - 6, i + 7)  # main lobe (±5 samples ~ 4 cells at f_s = 1.2 B)
            c = np.vdot(fast[k, lobe], truth[k, lobe]) / (np.linalg.norm(fast[k, lobe]) * np.linalg.norm(truth[k, lobe]))
            assert abs(c) >= 0.999
    # closed-form cosine-series response equals the numeric inverse transform of W(f)
    for spec in (WindowSpec("hamming"), WindowSpec("taylor", 5, -35.0)):
        n = 4096
        Wf = win.band_window(spec, 1.0, 8.0, n)
        num = np.real(np.fft.ifft(Wf)) * 8.0  # density W(f) on B = 1, sample rate 8
        d = np.fft.fftfreq(n, 1.0 / n) / 8.0
        closed = win.psf_cut(spec, d) * win.cosine_series(spec)[0]
        sel = np.abs(d) <= 16
        assert np.max(np.abs(num[sel] - closed[sel])) <= 2e-3 * closed.max()


def test_ideal_rc_gain_matches_truth_convention():
    fast, truth, gain, tgain, rax, ax, vc = _fast_and_truth("hamming")
    assert gain.peak_gain == pytest.approx(tgain.peak_gain, rel=1e-12)
    assert gain.noise_gain == pytest.approx(tgain.noise_gain, rel=1e-12)
    assert gain.convention == "fast_ideal" and tgain.convention == "matched_filter_fft_rx"
    assert rax == ax and gain.loss_db == pytest.approx(tgain.loss_db)


def test_ideal_rc_support_16_cells():
    fast, truth, gain, tgain, rax, ax, vc = _fast_and_truth("uniform")
    B, fs = vc["radar.bandwidth_hz"], vc["radar.f_s_hz"]
    row = fast[0]
    i = int(np.argmax(np.abs(row)))
    nz = np.nonzero(np.abs(row) > 0)[0]
    span = (nz.max() - nz.min()) / fs
    assert 32 / B - 2 / fs <= span <= 32 / B + 2 / fs
    assert abs((nz.max() - i) / fs - 16 / B) <= 1.5 / fs and abs((i - nz.min()) / fs - 16 / B) <= 1.5 / fs
