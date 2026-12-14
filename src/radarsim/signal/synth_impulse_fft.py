"""UF-04-15 synthesize_raw_impulse_fft: default RawSynthesizer "impulse_fft".

Per pulse:  RAW(f) = H_rx(f) · Σ_bins Σ_m M_m(f - f_b) · Z_{b,m}(f)
  Z_{b,m}(f) = Σ_{i in bin b} w_i (j2π δ_i)^m / m! · exp(-j2π f (tau_i - t_g))   (type-1 NUFFT)
  w_i = A_i exp(-j2π f_c tau0_i + j phi0_i),  f_d,i = -f_c·tau_rate_i,  δ_i = f_d,i - f_b
Z is computed by spreading the weights with a Kaiser-windowed sinc kernel on an
oversample·f_s grid, FFT, and deconvolution by the kernel's continuous transform
(engine "builtin"), or with FINUFFT/cuFINUFFT (engine "finufft"). M_m are the LFM moment spectra
(Fresnel closed form). Doppler bins keep 2π|δ|·tp/2 <= max_intrapulse_phase_rad and a 2nd-order
Taylor term inside each bin removes the residual.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from scipy.special import i0

from ..errors import SignalError
from ..types import SynthesisReport
from .contributions import for_each_block, split_by_pulse
from .frame import check_out, synthesis_frame, to_complex64
from .registry import ParamSpec, RawSynthesizer, register_raw_synthesizer
from .waveform import receiver_response
from ..kernels import kernel_weights

MAX_TAYLOR_ORDER = 2
ENVELOPE_PHASE_THRESHOLD_RAD = 1e-4  # envelope-scaling term kept when its phase can exceed this (~ -80 dB)
MAX_DOPPLER_BINS = 64
SPREAD_BATCH = 8192  # pairs per spreading slice (cache blocking; measured on the medium/wide scenes)


def kaiser_sinc(x: np.ndarray, taps: int, beta: float) -> np.ndarray:
    half = taps / 2.0
    r = np.clip(1.0 - (x / half) ** 2, 0.0, None)
    w = i0(beta * np.sqrt(r)) / i0(beta)
    return np.where(np.abs(x) <= half, np.sinc(x) * w, 0.0)


@lru_cache(maxsize=16)
def _kernel_ft_on_grid(n2: int, os_: int, taps: int, beta: float, f_s: float) -> np.ndarray:
    f = np.fft.fftfreq(n2, 1.0 / f_s)
    nu = f / (os_ * f_s)
    # direct quadrature at the needed frequencies (exact to ~1e-12)
    h = 1.0 / 512.0
    x = np.arange(-taps / 2.0, taps / 2.0 + h / 2, h)
    k = kaiser_sinc(x, taps, beta)
    wts = np.full(x.size, h)
    wts[0] = wts[-1] = h / 2.0
    kw = k * wts
    out = np.empty(n2)
    for s in range(0, n2, 2048):
        e = min(n2, s + 2048)
        out[s:e] = np.cos(2.0 * np.pi * np.outer(nu[s:e], x)) @ kw
    return out


def _spread(pos: np.ndarray, weights: list[np.ndarray], M: int, taps: int, beta: float) -> list[np.ndarray]:
    """Spread complex weights at fractional grid positions; returns grid arrays (one per weight set).

    Pairs are processed in SPREAD_BATCH slices so the [batch, taps] temporaries stay in the core's cache;
    the real and imaginary parts are accumulated with separate real bincounts (no complex temporaries)."""
    out = [np.zeros(M, np.complex128) for _ in weights]
    for s in range(0, pos.size, SPREAD_BATCH):
        e = min(pos.size, s + SPREAD_BATCH)
        idx, kr = kernel_weights(pos[s:e], taps, beta)
        ok = (idx >= 0) & (idx < M)
        ii = np.where(ok, idx, 0).ravel()
        kr = np.where(ok, kr, 0.0)
        for o, w in zip(out, weights):
            ws = w[s:e]
            o.real += np.bincount(ii, weights=(kr * ws.real[:, None]).ravel(), minlength=M)
            o.imag += np.bincount(ii, weights=(kr * ws.imag[:, None]).ravel(), minlength=M)
    return out


def _nufft_finufft(x: np.ndarray, weights: list[np.ndarray], n2: int, tol: float, gpu: bool) -> list[np.ndarray]:
    if gpu:  # pragma: no cover - requires cuFINUFFT
        import cufinufft
        import cupy as cp
        res = []
        for w in weights:
            r = cufinufft.nufft1d1(cp.asarray(x), cp.asarray(w.astype(np.complex128)), n2, isign=-1, eps=tol)
            res.append(np.fft.ifftshift(cp.asnumpy(r)))
        return res
    import finufft  # optional engine (extra "nufft")
    res = []
    for w in weights:
        r = finufft.nufft1d1(x, w.astype(np.complex128), n2, isign=-1, eps=tol, modeord=1)
        res.append(np.asarray(r))
    return res


@register_raw_synthesizer
class ImpulseFftSynthesizer(RawSynthesizer):
    name = "impulse_fft"
    version = "1.0"
    params_schema = {
        "engine": ParamSpec("enum", "1", "builtin", choices=("builtin", "finufft")),
        "taps": ParamSpec("int", "1", 12, lo=8, hi=128),
        "oversample": ParamSpec("int", "1", 2, lo=2, hi=8),
        "kaiser_beta": ParamSpec("float", "1", 10.0, lo=0.0, hi=40.0),
        "nufft_tol": ParamSpec("float", "1", 1e-9, lo=1e-14, hi=1e-6),
        "max_intrapulse_phase_rad": ParamSpec("float", "rad", 0.01, lo=1e-6, hi=1.0),
        "taylor_order": ParamSpec("int", "1", 1, lo=0, hi=MAX_TAYLOR_ORDER),
    }
    declared_assumptions = (
        "raw_synthesis: per-pulse spectrum S(f)·H_rx(f)·NUFFT of delayed impulses (type-1 NUFFT)",
        "raw_delay: exact two-way delay (motion during round trip and within the pulse)",
        "intrapulse_doppler: carrier Doppler -f_c·tau_rate per pair via Doppler bins + Taylor expansion "
        "(params.taylor_order) inside each bin; envelope time scaling 1/(1+tau_rate) to first order in tau_rate "
        "when its phase can exceed 1e-4 rad",
    )
    supported_backends = frozenset({"cpu", "gpu"})
    capabilities = frozenset({"illumination"})

    def synthesize(self, request, out):
        K = request.platform_state.n_pulses
        ta = request.t_axis
        check_out(out, K, ta.n_fast)
        p = request.params
        engine = p.get("engine", "builtin")
        taps = int(p.get("taps", 12))
        os_ = int(p.get("oversample", 2))
        beta = float(p.get("kaiser_beta", 10.0))
        t_order = int(p.get("taylor_order", 1))
        tol = float(p.get("nufft_tol", 1e-9))
        maxph = float(p.get("max_intrapulse_phase_rad", 0.01))
        wf = request.waveform
        fr = synthesis_frame(ta.t_win_s, ta.f_s_hz, ta.n_fast, wf.n_rep)
        n2 = fr.n2
        M = os_ * n2
        F = os_ * ta.f_s_hz
        f = np.fft.fftfreq(n2, 1.0 / ta.f_s_hz)
        H = receiver_response(f, ta.f_s_hz, request.receiver_filter)
        band = H > 0
        kq = np.round(f * n2 / ta.f_s_hz).astype(np.int64) % M     # index of each n2 bin on the M grid
        Kft = _kernel_ft_on_grid(n2, os_, taps, beta, ta.f_s_hz) if engine == "builtin" else None
        f_c = request.radar.f_c_hz
        bin_w = 2.0 * maxph / (math.pi * wf.pulse_width_s)
        mom_cache: dict[tuple, list[np.ndarray]] = {}
        kappa = wf.chirp_rate_hz_per_s
        env_coef = math.pi * kappa * (wf.pulse_width_s ** 2) / 2.0  # max envelope-scaling phase per unit tau_rate
        gpu = request.backend.kind == "gpu"
        diag = {"method": "impulse_fft", "backend": request.backend.kind,
                "kernel": {"engine": engine, "taps": taps, "oversample": os_, "kaiser_beta": beta, "nufft_tol": tol,
                           "max_intrapulse_phase_rad": maxph, "taylor_order": t_order},
                "frame_len": n2}
        if gpu and engine == "builtin":
            from .synth_impulse_fft_gpu import synthesize_gpu
            n_out, n_gated, peak, max_bins = synthesize_gpu(
                request, out, taps=taps, os_=os_, beta=beta, t_order=t_order, maxph=maxph, fr=fr, f=f, H=H,
                band=band, kq=kq, Kft=Kft, max_doppler_bins=MAX_DOPPLER_BINS,
                env_threshold_rad=ENVELOPE_PHASE_THRESHOLD_RAD)
            return SynthesisReport(n_out, n_gated, peak, {**diag, "doppler_bins": int(max_bins)})
        peak = np.zeros(K, np.float32)

        def block(pc):
            """Rows of the pulses in pc (written to out[k], peak[k] only); returns the block's max bin count."""
            max_bins = 0
            for k, sl in split_by_pulse(pc):
                X = np.zeros(n2, np.complex128)
                m = sl.stop - sl.start
                if m:
                    a = pc.amp_sqrt_w[sl]
                    t0 = pc.tau0_s[sl]
                    w = a * np.exp(1j * (pc.phase0_rad[sl] - 2.0 * np.pi * f_c * t0))
                    fd = -f_c * pc.tau_rate[sl]
                    b = np.round(fd / bin_w).astype(np.int64)
                    ub = np.unique(b)
                    max_bins = max(max_bins, ub.size)
                    if ub.size > MAX_DOPPLER_BINS:
                        raise SignalError("too many doppler bins; use direct", k)
                    pos = (t0 - fr.t_g_s) * F
                    for bb in ub:
                        sel = np.nonzero(b == bb)[0]
                        fb = bb * bin_w
                        delta = fd[sel] - fb
                        rate = pc.tau_rate[sl][sel]
                        order = t_order if np.any(delta != 0.0) else 0
                        # (moment order, weights): Taylor terms (j2πδ)^m/m! of the residual Doppler in the bin
                        terms = {mm: w[sel] * (2j * np.pi * delta) ** mm / math.factorial(mm) for mm in range(order + 1)}
                        if rate.size and env_coef * float(np.max(np.abs(rate))) > ENVELOPE_PHASE_THRESHOLD_RAD:
                            # envelope time scaling s(t'/(1+τ̇)) ≈ s(t')·(1 - j2π κ τ̇ t'²): first-order term on M_2
                            env = -2j * np.pi * kappa * rate * w[sel]
                            terms[2] = terms[2] + env if 2 in terms else env
                        orders = sorted(terms)
                        wsets = [terms[mm] for mm in orders]
                        if engine == "builtin":
                            grids = _spread(pos[sel], wsets, M, taps, beta)
                            Z = [np.fft.fft(g)[kq] / Kft for g in grids]
                        else:
                            xx = 2.0 * np.pi * (t0[sel] - fr.t_g_s) * ta.f_s_hz / n2
                            Z = _nufft_finufft(xx, wsets, n2, tol, gpu)
                        n_mom = orders[-1]
                        key = (int(bb), n_mom)
                        if key not in mom_cache:
                            mom_cache[key] = wf.moment_spectra(f[band] - fb, n_mom)
                        mom = mom_cache[key]
                        for mm, z in zip(orders, Z):
                            X[band] += mom[mm] * z[band]
                X *= H
                x = ta.f_s_hz * np.fft.ifft(X)
                row = x[fr.pad:fr.pad + ta.n_fast]
                out[k] = to_complex64(row, k)
                peak[k] = float(np.max(np.abs(row))) if row.size else 0.0
            return max_bins

        max_bins = max(for_each_block(request.contributions, block), default=0)
        src = request.contributions
        return SynthesisReport(src.n_outside_window, src.n_gated_pairs, peak, {**diag, "doppler_bins": int(max_bins)})
