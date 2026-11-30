"""IF-04 waveform -> IF-05 matched filter on the chain path (REQ-002, REQ-005)."""
import math

import numpy as np

from radarsim.constants import BANDSET
from radarsim.evaluation import _physics as ph
from radarsim.evaluation.oracles import window_psf_metrics
from radarsim.imaging.compression import compress_range, make_range_window
from radarsim.imaging.interp import upsample_rc
from radarsim.scenarios import geom0_config
from radarsim.signal.fast import mf_fft_length
from radarsim.testing import run_chain
from radarsim import windows as win
from radarsim.types import WindowSpec

WINDOWS = [WindowSpec("uniform"), WindowSpec("hamming"), WindowSpec("taylor", 5, -35.0)]


def _cut(line, step):
    p = np.abs(line) ** 2
    i = int(np.argmax(p))
    q = p / p[i]
    r = i
    while q[r + 1] >= 0.5:
        r += 1
    l = i
    while q[l - 1] >= 0.5:
        l -= 1
    w = (r + (0.5 - q[r]) / (q[r + 1] - q[r])) - (l - (0.5 - q[l]) / (q[l - 1] - q[l]))
    a = i
    while q[a + 1] <= q[a]:
        a += 1
    b = i
    while q[b - 1] <= q[b]:
        b -= 1
    return w * step, 10 * math.log10(np.concatenate([q[:b], q[a + 1:]]).max())


def test_matched_filter_psf_per_window():
    for band, (fc, B) in BANDSET.items():
        cfg = geom0_config(band, pulse_width_s=10e-6, extra={"platform": {"n_pulses": 2, "t0_s": 0.0}})
        ch = run_chain(cfg, "echo")
        e = ch["echo"]
        fs = e.f_s_hz
        n_fft = mf_fft_length(e.data.shape[1], e.waveform.n_rep)
        S = e.waveform.spectrum(n_fft)
        for spec in WINDOWS:
            W, br, loss, _ = make_range_window(spec, B, fs, n_fft)
            rc, ax, g = compress_range(np.asarray(e.data)[:1], S, e.waveform.n_rep, W, e.t0_s, fs, spec, B)
            i = int(np.argmax(np.abs(rc[0])))
            up, _ = upsample_rc(rc[:, i - 40:i + 41], (0.0, fs, 81), 64)
            irw, pslr = _cut(up[0, 64 * 20:64 * 61], 1 / (64 * fs))
            theory = window_psf_metrics(spec.kind, spec.nbar, spec.sll_db,
                                        lambda u: np.abs(ph.lfm_spectrum(u * B, B, 10e-6)) ** 2)
            assert abs(irw * B / theory["irw_units"] - 1) <= 0.02, (band, spec.kind)
            assert abs(pslr - theory["pslr_db"]) <= 0.3, (band, spec.kind, pslr)
            assert g.loss_db == loss and g.broadening == win.broadening(spec)
