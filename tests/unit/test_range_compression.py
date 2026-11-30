"""UF-05-01 make_range_window, UF-05-02 compress_range (REQ-005)."""
import math

import numpy as np
import pytest

from radarsim.constants import BANDSET
from radarsim.errors import ImagingError
from radarsim.imaging.compression import compress_range, make_range_window
from radarsim.imaging.interp import upsample_rc
from radarsim.signal.fast import mf_fft_length
from radarsim.signal.frame import synthesis_frame
from radarsim.signal.waveform import make_lfm_waveform
from radarsim import windows as win
from radarsim.types import WindowSpec

WINDOWS = [(WindowSpec("uniform"), -13.26), (WindowSpec("hamming"), -42.7), (WindowSpec("taylor", 5, -35.0), -35.0)]


def point_raw(wf, n_fast, t_win, tau, amp=1.0, phase=0.0):
    """Closed-form band-limited echo A·s(t - tau)·e^{jφ} on the receive window."""
    fs = wf.f_s_hz
    fr = synthesis_frame(t_win, fs, n_fast, wf.n_rep)
    f = np.fft.fftfreq(fr.n2, 1 / fs)
    X = amp * np.exp(1j * phase) * wf.continuous_spectrum(f) * wf.receiver_response(f) * np.exp(-2j * np.pi * f * (tau - fr.t_g_s))
    return (fs * np.fft.ifft(X))[fr.pad:fr.pad + n_fast][None, :]


def cut_metrics(line, step):
    p = np.abs(line) ** 2
    i = int(np.argmax(p))
    q = p / p[i]
    r = i
    while q[r + 1] >= 0.5:
        r += 1
    l = i
    while q[l - 1] >= 0.5:
        l -= 1
    xr = r + (0.5 - q[r]) / (q[r + 1] - q[r])
    xl = l - (0.5 - q[l]) / (q[l - 1] - q[l])
    a = i
    while q[a + 1] <= q[a]:
        a += 1
    b = i
    while q[b - 1] <= q[b]:
        b -= 1
    side = np.concatenate([q[:b], q[a + 1:]])
    return (xr - xl) * step, 10 * math.log10(side.max())


def test_window_zero_out_of_band():
    n = 4096
    for spec, _ in WINDOWS:
        W, br, loss, cg = make_range_window(spec, 80e6, 96e6, n)
        f = np.fft.fftfreq(n, 1 / 96e6)
        assert np.all(W[np.abs(f) > 40e6] == 0) and np.all(W[np.abs(f) <= 40e6 * 0.999] > 0)
        assert br >= 1.0 and loss <= 0.0
    W, *_ = make_range_window(WindowSpec("hamming"), 80e6, 96e6, n)
    assert W[0] == pytest.approx(1.0) and W[np.argmin(np.abs(f - 39.99e6))] == pytest.approx(0.08, abs=0.01)
    with pytest.raises(ImagingError):
        make_range_window(WindowSpec("uniform"), 100e6, 96e6, n)
    with pytest.raises(ImagingError):
        make_range_window(WindowSpec("uniform"), 1e6, 96e6, 64)


def test_window_broadening_numeric_vs_literature():
    _, br_h, loss_h, _ = make_range_window(WindowSpec("hamming"), 80e6, 96e6, 8192)
    assert br_h == pytest.approx(1.4685, rel=0.01)          # Hamming 3 dB width 1.30 / 0.886
    assert loss_h == pytest.approx(-1.34, abs=0.05)          # Hamming SNR loss
    _, br_t, _, _ = make_range_window(WindowSpec("taylor", 5, -35.0), 80e6, 96e6, 8192)
    assert br_t == pytest.approx(win.broadening(WindowSpec("taylor", 5, -35.0)), rel=0.01)
    assert 1.30 <= br_t <= 1.38  # Taylor(5, -35 dB): IRW 1.19 resolution units = 1.34 x uniform


def test_compression_pslr_irw_per_window():
    """PSLR/IRW vs the LFM theory (window x |S(f)|^2, independent IF-08 oracle) within ±0.3 dB / ±2%.

    The literature values (-13.26 / -42.7 / -35 dB) assume a flat spectrum. The Fresnel ripple of
    |S(f)|^2 raises the Hamming sidelobe to -42.0 dB at TB = 800 (L band); that gap to REQ-005 is
    recorded in reports/range_compression/req005_literature_gap.json for decision."""
    import json
    from pathlib import Path
    from radarsim.evaluation import _physics as ph
    from radarsim.evaluation.oracles import window_psf_metrics
    gaps = []
    for band, (fc, B) in BANDSET.items():
        fs = 1.2 * B
        wf = make_lfm_waveform(B, 10e-6, fs)
        n_fast = wf.n_rep + 400
        raw = point_raw(wf, n_fast, 0.0, 10e-6 / 2 + 100 / fs)
        n_fft = mf_fft_length(n_fast, wf.n_rep)
        S = wf.spectrum(n_fft)
        for spec, pslr_ref in WINDOWS:
            W, br, _, _ = make_range_window(spec, B, fs, n_fft)
            rc, ax, _ = compress_range(raw, S, wf.n_rep, W, 0.0, fs)
            i = int(np.argmax(np.abs(rc[0])))
            seg = rc[:, i - 40:i + 41]
            up, _ = upsample_rc(seg, (0.0, fs, seg.shape[1]), 64)
            irw, pslr = cut_metrics(up[0, 64 * 20:64 * 61], 1 / (64 * fs))
            irw_theory = win.irw_units(spec) / B
            assert abs(irw - irw_theory) / irw_theory <= 0.02, (band, spec.kind, irw * B)
            phys = window_psf_metrics(spec.kind, spec.nbar, spec.sll_db,
                                      lambda u: np.abs(ph.lfm_spectrum(u * B, B, 10e-6)) ** 2)
            assert abs(pslr - phys["pslr_db"]) <= 0.3, (band, spec.kind, pslr, phys["pslr_db"])
            if abs(pslr - pslr_ref) > 0.3:
                gaps.append({"band": band, "window": spec.kind, "tbp": B * 10e-6, "pslr_db": pslr,
                             "literature_db": pslr_ref, "lfm_theory_db": phys["pslr_db"]})
    out = Path(__file__).resolve().parents[2] / "reports" / "range_compression"
    out.mkdir(parents=True, exist_ok=True)
    (out / "req005_literature_gap.json").write_text(json.dumps(gaps, indent=1), encoding="utf-8")


def test_no_circular_wrap_minus80db():
    B, fs = 80e6, 96e6
    wf = make_lfm_waveform(B, 10e-6, fs)
    n_fast = wf.n_rep + 600
    t_end = n_fast / fs
    raw = point_raw(wf, n_fast, 0.0, t_end - 10e-6 / 2 - 2 / fs)  # echo ends at the last window sample
    n_fft = mf_fft_length(n_fast, wf.n_rep)
    # Hamming: uniform-window sinc sidelobes alone are ~-77 dB at this distance and would mask a wrap
    W, *_ = make_range_window(WindowSpec("hamming"), B, fs, n_fft)
    rc, ax, _ = compress_range(raw, wf.spectrum(n_fft), wf.n_rep, W, 0.0, fs)
    p = np.abs(rc[0]) ** 2
    far = p[: int(0.1 * p.size)]
    assert 10 * np.log10(far.max() / p.max()) <= -80.0
    with pytest.raises(ImagingError):
        compress_range(raw, wf.spectrum(n_fast), wf.n_rep, W[:n_fast], 0.0, fs)


def test_rc_axis_peak_at_echo_delay():
    B, fs = 300e6, 360e6
    wf = make_lfm_waveform(B, 2e-6, fs)
    n_fast, t_win = wf.n_rep + 300, 4.7e-5
    tau = t_win + 1e-6 + 123.37 / fs
    raw = point_raw(wf, n_fast, t_win, tau, amp=2.0, phase=0.7)
    n_fft = mf_fft_length(n_fast, wf.n_rep)
    S = wf.spectrum(n_fft)
    W, *_ = make_range_window(WindowSpec("uniform"), B, fs, n_fft)
    rc, (t0, f_ax, n_rc), gain = compress_range(raw, S, wf.n_rep, W, t_win, fs, WindowSpec("uniform"), B)
    assert t0 == pytest.approx(t_win - (wf.n_rep - 1) / (2 * fs)) and n_rc == n_fast + wf.n_rep - 1
    up, (t0u, fu, _) = upsample_rc(rc, (t0, fs, n_rc), 16)
    a = np.abs(up[0])
    i = int(np.argmax(a))
    frac = 0.5 * (a[i - 1] - a[i + 1]) / (a[i - 1] - 2 * a[i] + a[i + 1])
    t_peak = t0u + (i + frac) / fu
    assert abs(t_peak - tau) * fs <= 0.01
    # band-limited value at the exact delay: amplitude = A·peak_gain, phase = φ
    from radarsim.imaging.interp import interpolate_range
    v = interpolate_range(up[0], (t0u, fu, up.shape[1]), np.array([tau]), 4.0, B)[0]
    assert abs(v) == pytest.approx(2.0 * gain.peak_gain, rel=1e-3)
    assert abs(np.angle(v * np.exp(-0.7j))) <= 1e-3
