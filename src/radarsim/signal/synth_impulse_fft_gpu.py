"""GPU (CuPy) path of the impulse_fft synthesizer (UF-04-15, backend "gpu").

Same model as the CPU path, in float64 throughout: per pulse block x scatterer chunk the pair geometry,
closed-form exact delay, antenna gain, gate, aspect sigma, radar-equation amplitude and receive-window test
(UF-04-03..08, 13, 14) are evaluated as [P, C] arrays on the device; selected pairs are spread with the
tabulated Kaiser-sinc kernel by a CUDA atomic-add kernel into one oversampled grid per (Doppler bin, moment
order); grids are FFT'd per pulse, deconvolved and combined with the LFM moment spectra exactly as the CPU path.

Precision: float64 keeps the carrier phase 2π f_c τ0 exact to ~1e-12 rad (the REQ-023 bound ‖Δslc‖/‖slc‖ ≤ 1e-4
leaves no room for float32 phases). Atomic accumulation makes the grid summation order run-dependent, so GPU raw
is reproducible to rounding (~1e-15 relative), not bit-identical; CPU bit-reproducibility (REQ-023) is unaffected.
"""
from __future__ import annotations

import math

import numpy as np

from ..constants import C0
from ..errors import SignalError
from ..kernels import _table
from ..scene import HalfspacePattern, IsotropicPattern
from .geometry import antenna_frame

N_FRAC = 1024
PAIRS_PER_CHUNK = 1 << 21   # device pairs per (pulse block x scatterer chunk)
GPU_PULSE_BLOCK = 32

_SPREAD_SRC = r"""
extern "C" __global__
void spread(const double* pos, const int* kloc, const double* w, const int n_sets, const long long n,
            const double* T, const int taps, const int n_frac, const int lo, const int M, const int P,
            double* grid) {
    long long i = (long long)blockDim.x * blockIdx.x + threadIdx.x;
    if (i >= n) return;
    double p = pos[i];
    double base = floor(p);
    double q = (p - base) * n_frac;
    int ii = (int)q;
    if (ii > n_frac - 1) ii = n_frac - 1;
    double t = q - ii;
    long long b = (long long)base + lo;
    int k = kloc[i];
    for (int j = 0; j < taps; ++j) {
        long long idx = b + j;
        if (idx < 0 || idx >= M) continue;
        double kr = T[ii * taps + j] * (1.0 - t) + T[(ii + 1) * taps + j] * t;
        for (int s = 0; s < n_sets; ++s) {
            double wr = w[(2 * (long long)s) * n + i];
            double wi = w[(2 * (long long)s + 1) * n + i];
            double* g = grid + (((long long)s * P + k) * M + idx) * 2;
            atomicAdd(g, kr * wr);
            atomicAdd(g + 1, kr * wi);
        }
    }
}
"""
_kernel_cache: dict = {}


def _spread_kernel(cp):
    if "spread" not in _kernel_cache:
        _kernel_cache["spread"] = cp.RawKernel(_SPREAD_SRC, "spread")
    return _kernel_cache["spread"]


def _aspect_sigma(cp, sigma, pid, patterns, lx, ly, lz):
    """sigma_eff [P, C] on the device; isotropic/halfspace natively, other patterns via their evaluate()."""
    P = lx.shape[0]
    out = cp.broadcast_to(sigma[None, :], (P, sigma.shape[0])).copy()
    pid_h = cp.asnumpy(pid)
    if np.any(pid_h < -1):
        raise SignalError("unknown pattern_id")
    for p in np.unique(pid_h[pid_h >= 0]):
        if p >= len(patterns):
            raise SignalError(f"unknown pattern_id {int(p)}")
        sel = cp.asarray(np.nonzero(pid_h == p)[0])
        pat = patterns[int(p)]
        s = cp.broadcast_to(sigma[sel][None, :], (P, sel.size))
        if isinstance(pat, IsotropicPattern):
            val = s
        elif isinstance(pat, HalfspacePattern):
            n = [float(v) for v in pat.normal]
            dot = lx[:, sel] * n[0] + ly[:, sel] * n[1] + lz[:, sel] * n[2]
            val = cp.where(dot > 0.0, s, 0.0)
        else:  # generic pattern: evaluate on the host
            los = np.stack([cp.asnumpy(a[:, sel]) for a in (lx, ly, lz)], axis=-1).reshape(-1, 3)
            v = np.asarray(pat.evaluate(los, cp.asnumpy(s).reshape(-1)), dtype=np.float64)
            if v.shape != (los.shape[0],) or not np.all(np.isfinite(v)) or np.any(v < 0):
                raise SignalError(f"aspect pattern returned invalid sigma (pattern_id={int(p)})")
            val = cp.asarray(v.reshape(P, sel.size))
        out[:, sel] = val
    return out


def synthesize_gpu(request, out, *, taps: int, os_: int, beta: float, t_order: int, maxph: float,
                   fr, f: np.ndarray, H: np.ndarray, band: np.ndarray, kq: np.ndarray, Kft: np.ndarray,
                   max_doppler_bins: int, env_threshold_rad: float):
    """Fill out [K, n_fast] on the GPU; returns (n_outside_window, n_gated_pairs, peak [K], max_bins)."""
    cp = request.backend.xp
    ps = request.platform_state
    sc = request.scatterers
    rp = request.radar
    ta = request.t_axis
    wf = request.waveform
    K = ps.n_pulses
    N = sc.n
    n2 = fr.n2
    M = os_ * n2
    F = os_ * ta.f_s_hz
    f_c = rp.f_c_hz
    lam = C0 / f_c
    bin_w = 2.0 * maxph / (math.pi * wf.pulse_width_s)
    kappa = wf.chirp_rate_hz_per_s
    env_coef = math.pi * kappa * (wf.pulse_width_s ** 2) / 2.0
    half = wf.pulse_width_s / 2.0
    t_end = ta.t_win_s + ta.n_fast / ta.f_s_hz
    g0 = 4.0 * math.pi * rp.L_a_m * rp.H_a_m / lam ** 2
    Lnum = 10.0 ** (rp.loss_db / 10.0)
    gate_db = request.gate_db
    gate_lin = None if gate_db is None or gate_db == -math.inf else 10.0 ** (gate_db / 10.0)
    lo = -taps // 2 + 1
    T = cp.asarray(_table(int(taps), float(beta), lo, N_FRAC))
    spread = _spread_kernel(cp)
    band_d = cp.asarray(band)
    H_d = cp.asarray(H)
    kq_d = cp.asarray(kq)
    Kft_d = cp.asarray(Kft)
    mom_cache: dict[int, list] = {}

    def moments(bb: int):
        if bb not in mom_cache:  # M_0..M_2 at f - f_b on the band bins (values do not depend on the max order)
            mom_cache[bb] = [cp.asarray(m) for m in wf.moment_spectra(f[band] - bb * bin_w, 2)]
        return mom_cache[bb]

    pos_x = cp.asarray(sc.pos_m[:, 0].astype(np.float64))
    pos_y = cp.asarray(sc.pos_m[:, 1].astype(np.float64))
    pos_z = cp.asarray(sc.pos_m[:, 2].astype(np.float64))
    sig_all = cp.asarray(np.asarray(sc.sigma_m2, dtype=np.float64))
    ph_all = cp.asarray(np.asarray(sc.phase0_rad, dtype=np.float64))
    pid_all = cp.asarray(np.asarray(sc.pattern_id))
    n_out_total = 0
    n_gated_total = 0
    peak = np.zeros(K, np.float32)
    max_bins = 0
    pb = GPU_PULSE_BLOCK
    for k0 in range(0, K, pb):
        k1 = min(K, k0 + pb)
        P = k1 - k0
        pos_h = np.asarray(ps.pos_m[k0:k1], dtype=np.float64)
        vel_h = np.asarray(ps.vel_mps[k0:k1], dtype=np.float64)
        ua, ue, ub = (cp.asarray(a) for a in antenna_frame(vel_h, rp.look_side, rp.look_angle_rad))
        p = cp.asarray(pos_h)
        v = cp.asarray(vel_h)
        vv = cp.sum(v * v, axis=1)
        if bool(cp.any(vv >= C0 * C0)):
            raise SignalError("platform speed must be below c")
        tau_den = (C0 * (1.0 - vv / (C0 * C0)))[:, None]
        grids: dict[int, object] = {}            # bin -> device grid [4, P, M, 2] (orders 0,1,2 + envelope)
        present = {}                             # bin -> [P] bool, pulse has selected pairs in the bin
        envmax = {}                              # bin -> [P] max |tau_rate| over the bin's pairs
        C = max(1, PAIRS_PER_CHUNK // P)
        for lo_n in range(0, N, C):
            hi_n = min(N, lo_n + C)
            dx = p[:, 0:1] - pos_x[None, lo_n:hi_n]
            dy = p[:, 1:2] - pos_y[None, lo_n:hi_n]
            dz = p[:, 2:3] - pos_z[None, lo_n:hi_n]
            R = cp.sqrt(dx * dx + dy * dy + dz * dz)
            if R.size and float(cp.min(R)) < 1.0:
                raise SignalError("scatterer at radar position")
            lx, ly, lz = dx / R, dy / R, dz / R
            u = -(lx * ua[:, 0:1] + ly * ua[:, 1:2] + lz * ua[:, 2:3])
            vdc = -(lx * ue[:, 0:1] + ly * ue[:, 1:2] + lz * ue[:, 2:3])
            fwd = -(lx * ub[:, 0:1] + ly * ub[:, 1:2] + lz * ub[:, 2:3]) > 0.0
            dv = dx * v[:, 0:1] + dy * v[:, 1:2] + dz * v[:, 2:3]
            tau = 2.0 * (R + dv / C0) / tau_den
            r_rx = C0 * tau - R
            rdot_tx = dv / R
            rdot_rx = (dv + tau * vv[:, None]) / r_rx
            rate = (rdot_tx + rdot_rx) / (C0 - rdot_rx)
            G = g0 * cp.sinc(rp.L_a_m * u / lam) ** 2 * cp.sinc(rp.H_a_m * vdc / lam) ** 2
            G = cp.where(fwd, G, 0.0)
            if gate_lin is None:
                keep = cp.ones(G.shape, bool)
            else:
                keep = ((G / g0) ** 2 >= gate_lin) & (G > 0)
                n_gated_total += int(cp.count_nonzero(~keep))
            sig = _aspect_sigma(cp, sig_all[lo_n:hi_n], pid_all[lo_n:hi_n], sc.patterns, lx, ly, lz)
            amp = G * (lam / (4.0 * math.pi * R)) * cp.sqrt(rp.Pt_w * sig / (4.0 * math.pi * Lnum)) / R
            if not bool(cp.all(cp.isfinite(amp))):
                raise SignalError("non-finite amplitude")
            inside = (tau + half >= ta.t_win_s) & (tau - half <= t_end)
            n_out_total += int(cp.count_nonzero(~inside))
            sel = keep & inside & (amp > 0.0)
            kk, nn = cp.nonzero(sel)
            if kk.size == 0:
                continue
            t0 = tau[kk, nn]
            rt = rate[kk, nn]
            w = amp[kk, nn] * cp.exp(1j * (ph_all[lo_n:hi_n][nn] - 2.0 * math.pi * f_c * t0))
            fd = -f_c * rt
            b = cp.rint(fd / bin_w).astype(cp.int64)
            pos = (t0 - fr.t_g_s) * F
            kloc = kk.astype(cp.int32)
            for bb in cp.asnumpy(cp.unique(b)).tolist():
                m = cp.nonzero(b == bb)[0]
                delta = fd[m] - bb * bin_w
                wm = w[m]
                rm = rt[m]
                sets = [wm, wm * (2j * math.pi * delta), wm * (2j * math.pi * delta) ** 2 / 2.0,
                        -2j * math.pi * kappa * rm * wm]
                if t_order < 2:
                    sets[2] = cp.zeros_like(wm)
                if t_order < 1:
                    sets[1] = cp.zeros_like(wm)
                wbuf = cp.empty((len(sets) * 2, m.size), cp.float64)
                for s_i, s in enumerate(sets):
                    wbuf[2 * s_i] = s.real
                    wbuf[2 * s_i + 1] = s.imag
                if bb not in grids:
                    grids[bb] = cp.zeros((len(sets), P, M, 2), cp.float64)
                    present[bb] = cp.zeros(P, bool)
                    envmax[bb] = cp.zeros(P, cp.float64)
                km = kloc[m]
                present[bb][km] = True
                cp.maximum.at(envmax[bb], km, cp.abs(rm))
                n = int(m.size)
                threads = 256
                spread(((n + threads - 1) // threads,), (threads,),
                       (cp.ascontiguousarray(pos[m]), cp.ascontiguousarray(km), wbuf, np.int32(len(sets)),
                        np.int64(n), T, np.int32(taps), np.int32(N_FRAC), np.int32(lo), np.int32(M), np.int32(P),
                        grids[bb]))
        X = cp.zeros((P, n2), cp.complex128)
        if grids:
            npres = cp.zeros(P, cp.int64)
            for bb in sorted(grids):
                npres += present[bb]
            nb = cp.asnumpy(npres)
            max_bins = max(max_bins, int(nb.max()))
            if nb.max() > max_doppler_bins:
                raise SignalError("too many doppler bins; use direct", k0 + int(np.argmax(nb > max_doppler_bins)))
            Xb = X[:, band_d]
            for bb in sorted(grids):
                g = grids[bb]
                Z = cp.fft.fft(g[..., 0] + 1j * g[..., 1], axis=-1)[..., kq_d][..., band_d] / Kft_d[band_d]
                mom = moments(bb)
                env_on = (env_coef * envmax[bb] > env_threshold_rad)[:, None]
                Xb += mom[0] * Z[0]
                if t_order >= 1:
                    Xb += mom[1] * Z[1]
                Xb += mom[2] * (Z[2] + cp.where(env_on, Z[3], 0.0))
            X[:, band_d] = Xb
        X *= H_d
        x = ta.f_s_hz * cp.fft.ifft(X, axis=-1)
        rows = x[:, fr.pad:fr.pad + ta.n_fast]
        lim = float(np.finfo(np.float32).max)
        if rows.size and (float(cp.max(cp.abs(rows.real))) >= lim or float(cp.max(cp.abs(rows.imag))) >= lim):
            raise SignalError("raw overflow complex64", k0)
        out[k0:k1] = cp.asnumpy(rows.astype(cp.complex64))
        peak[k0:k1] = cp.asnumpy(cp.max(cp.abs(rows), axis=1)) if rows.shape[1] else 0.0
    return n_out_total, n_gated_total, peak, max_bins
