"""UF-04-09 synthesize_raw_direct: reference RawSynthesizer "direct".

Per pulse, evaluate the analytic echo of every contribution pair on an os_factor·f_s grid over
the synthesis frame, apply H_rx in the frequency domain, decimate by os_factor and write the
receive-window slice. Echo of a pair (receive offset t' = t - t_k - tau0, u = t'/(1+tau_rate)):
    A · s(u) · exp(-j2π f_c (tau0 + tau_rate·u) + j phi0)
"""
from __future__ import annotations

import numpy as np

from ..types import SynthesisReport
from .contributions import for_each_block, split_by_pulse
from .frame import check_out, synthesis_frame, to_complex64
from .registry import ParamSpec, RawSynthesizer, register_raw_synthesizer
from .waveform import receiver_response

_MAX_BATCH_ELEMS = 1 << 22


@register_raw_synthesizer
class DirectSynthesizer(RawSynthesizer):
    name = "direct"
    version = "1.0"
    params_schema = {"os_factor": ParamSpec("int", "1", 16, lo=16, hi=256)}
    declared_assumptions = (
        "raw_synthesis: analytic echo evaluated at os_factor x f_s, receiver filter H_rx, decimated",
        "raw_delay: exact two-way delay (motion during round trip and within the pulse)",
    )
    supported_backends = frozenset({"cpu"})
    capabilities = frozenset({"illumination"})

    def synthesize(self, request, out):
        K = request.platform_state.n_pulses
        ta = request.t_axis
        check_out(out, K, ta.n_fast)
        os_f = int(request.params.get("os_factor", 16))
        wf = request.waveform
        fr = synthesis_frame(ta.t_win_s, ta.f_s_hz, ta.n_fast, wf.n_rep)
        M = os_f * fr.n2
        rate = os_f * ta.f_s_hz
        f = np.fft.fftfreq(M, 1.0 / rate)
        H = receiver_response(f, ta.f_s_hz, request.receiver_filter)
        f_c = request.radar.f_c_hz
        kap = wf.chirp_rate_hz_per_s
        half = wf.pulse_width_s / 2.0
        L = int(np.ceil(wf.pulse_width_s * rate * 1.0001)) + 3
        peak = np.zeros(K, np.float32)

        def block(pc):
            """Rows of the pulses in pc; writes out[k] and peak[k] of those pulses only."""
            for k, sl in split_by_pulse(pc):
                acc_re = np.zeros(M)
                acc_im = np.zeros(M)
                m = sl.stop - sl.start
                if m:
                    a = pc.amp_sqrt_w[sl]
                    t0 = pc.tau0_s[sl]
                    tr = pc.tau_rate[sl]
                    ph0 = pc.phase0_rad[sl]
                    bs = max(1, _MAX_BATCH_ELEMS // L)
                    for b0 in range(0, m, bs):
                        b1 = min(m, b0 + bs)
                        start = np.floor((t0[b0:b1] - half * (1 + np.abs(tr[b0:b1])) - fr.t_g_s) * rate).astype(np.int64) - 1
                        idx = start[:, None] + np.arange(L)[None, :]
                        tn = fr.t_g_s + idx / rate
                        tp_ = tn - t0[b0:b1, None]
                        u = tp_ / (1.0 + tr[b0:b1, None])
                        # area-sampled rect edge: weight = fraction of the sample cell inside the pulse
                        edge_w = np.clip((half - np.abs(u)) * rate + 0.5, 0.0, 1.0)
                        ok = (edge_w > 0.0) & (idx >= 0) & (idx < M)
                        phase = (np.pi * kap * u * u
                                 - 2.0 * np.pi * f_c * (t0[b0:b1, None] + tr[b0:b1, None] * u)
                                 + ph0[b0:b1, None])
                        val = (a[b0:b1, None] * edge_w) * np.exp(1j * phase)
                        val = np.where(ok, val, 0.0)
                        ii = np.where(ok, idx, 0).ravel()
                        acc_re += np.bincount(ii, weights=val.real.ravel(), minlength=M)
                        acc_im += np.bincount(ii, weights=val.imag.ravel(), minlength=M)
                x = np.fft.ifft(np.fft.fft(acc_re + 1j * acc_im) * H)
                row = x[::os_f][fr.pad:fr.pad + ta.n_fast]
                out[k] = to_complex64(row, k)
                peak[k] = float(np.max(np.abs(row))) if row.size else 0.0
        for_each_block(request.contributions, block)
        src = request.contributions
        return SynthesisReport(src.n_outside_window, src.n_gated_pairs, peak,
                               {"method": "direct", "os_factor": os_f, "frame_len": fr.n2})
