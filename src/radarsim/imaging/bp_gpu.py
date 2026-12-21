"""UF-05-07 on the GPU (CuPy, float64): range compression, upsampling and pixel-parallel backprojection.

Same formulas as the CPU path (UF-05-02 compress_range, UF-05-03 upsample_rc, UF-05-05 azimuth_weights,
UF-04-05 two_way_delay, UF-05-06 tabulated Kaiser-sinc interpolation, UF-05-07 accumulation):

    acc[p] += w_az(k, p) · interp(rc_up_k, τ_q) · exp(+j2π f_c τ0)

Determinism (REQ-023): one CUDA thread owns one pixel and adds the pulses in ascending order into its own
accumulator, starting from the value left by the previous pulse block. There are no atomics and no
cross-thread reductions, so the result does not depend on scheduling, on the pulse block size or on the
number of launches; repeated runs on the same device and driver give the same bytes. cuFFT plans for a
fixed size are deterministic. The CPU path sums with NumPy's pairwise order, so CPU and GPU agree to
rounding (~1e-15 relative), not bit for bit.
"""
from __future__ import annotations

import math

import numpy as np

from ..constants import C0
from ..errors import ImagingError, SignalError
from ..kernels import _table
from .. import windows as win
from .interp import KAISER_BETA, upsample_rc

N_FRAC = 1024          # fractional-offset table rows (same table as kernels.kernel_weights)
THREADS = 256

_SRC = r"""
extern "C" __global__
void bp_block(const double* __restrict__ rc, const long long n_up, const double t0, const double f_up,
              const double* __restrict__ pos, const double* __restrict__ vel, const double* __restrict__ ual,
              const int kb, const double* __restrict__ pix, const long long n_pix,
              const int exact, const int couple, const double f_c, const double kappa, const double two_pi_fc,
              const double psi_ap, const double psi_c, const double* __restrict__ wa, const int n_wa,
              const double* __restrict__ T, const int taps, const int lo, const int n_frac,
              double* __restrict__ acc)
{
    const long long p = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (p >= n_pix) return;
    const double c0 = %(C0)r;
    const double pi = 3.141592653589793;
    const double x0 = pix[3 * p], x1 = pix[3 * p + 1], x2 = pix[3 * p + 2];
    double ar = acc[2 * p], ai = acc[2 * p + 1];
    for (int k = 0; k < kb; ++k) {
        /* UF-05-05 azimuth weight: d = (x - p_k)/|x - p_k|, psi = asin(d . u_along) */
        const double d0 = x0 - pos[3 * k], d1 = x1 - pos[3 * k + 1], d2 = x2 - pos[3 * k + 2];
        const double R = sqrt(d0 * d0 + d1 * d1 + d2 * d2);
        double s = (d0 / R) * ual[3 * k] + (d1 / R) * ual[3 * k + 1] + (d2 / R) * ual[3 * k + 2];
        s = fmin(fmax(s, -1.0), 1.0);
        const double psi = asin(s);
        /* window centre psi_c: 0 for the full aperture, the sub-aperture centre for UF-05-11 */
        if (!(fabs(psi - psi_c) <= psi_ap / 2.0)) continue;
        const double xn = (psi - psi_c) / psi_ap + 0.5;
        if (!(xn >= 0.0 && xn <= 1.0)) continue;
        double w = 0.0;
        for (int m = 0; m < n_wa; ++m) w += wa[m] * cos(2.0 * pi * m * (xn - 0.5));
        /* UF-04-05 delay (d_tx = p_k - x) */
        double tau, tq;
        if (!exact) {
            tau = 2.0 * R / c0;
            tq = tau;
        } else {
            const double v0 = vel[3 * k], v1 = vel[3 * k + 1], v2 = vel[3 * k + 2];
            const double vv = v0 * v0 + v1 * v1 + v2 * v2;
            const double dv = (-d0) * v0 + (-d1) * v1 + (-d2) * v2;
            tau = 2.0 * (R + dv / c0) / (c0 * (1.0 - vv / (c0 * c0)));
            const double r_rx = c0 * tau - R;
            const double rdot_tx = dv / R, rdot_rx = (dv + tau * vv) / r_rx;
            const double rate = (rdot_tx + rdot_rx) / (c0 - rdot_rx);
            tq = couple ? tau + f_c * rate / kappa : tau;
        }
        /* UF-05-06 tabulated Kaiser-sinc, weights normalised to unit sum, taps outside the axis -> 0 */
        const double q = (tq - t0) * f_up;
        const double base = floor(q);
        const double qq = (q - base) * n_frac;
        int ii = (int)qq;
        if (ii > n_frac - 1) ii = n_frac - 1;
        const double t = qq - ii;
        const double* T0 = T + (long long)ii * taps;
        const double* T1 = T0 + taps;
        double sw = 0.0;
        for (int j = 0; j < taps; ++j) sw += T0[j] * (1.0 - t) + T1[j] * t;
        const long long b0 = (long long)base + lo;
        const double* line = rc + 2 * (long long)k * n_up;
        double vr = 0.0, vi = 0.0;
        for (int j = 0; j < taps; ++j) {
            const long long idx = b0 + j;
            if (idx < 0 || idx >= n_up) continue;
            const double wj = (T0[j] * (1.0 - t) + T1[j] * t) / sw;
            vr += wj * line[2 * idx];
            vi += wj * line[2 * idx + 1];
        }
        double sn, cs;
        sincos(two_pi_fc * tau, &sn, &cs);
        const double cr = w * vr, ci = w * vi;
        ar += cr * cs - ci * sn;
        ai += cr * sn + ci * cs;
    }
    acc[2 * p] = ar;
    acc[2 * p + 1] = ai;
}
""" % {"C0": float(C0)}

# P2-1 (2026-12-18, UF-05-07): per-pixel window centre psi_c0 + psi_cp[p] (beam-centre aperture, P21-D4). A
# separate kernel generated from the same source, so the source of bp_block above is unchanged.
_SRC_PC = _SRC.replace("void bp_block(", "void bp_block_pc(").replace(
    "const double psi_ap, const double psi_c,",
    "const double psi_ap, const double psi_c0, const double* __restrict__ psi_cp,").replace(
    "    if (p >= n_pix) return;\n", "    if (p >= n_pix) return;\n    const double psi_c = psi_c0 + psi_cp[p];\n")
assert _SRC_PC.count("psi_cp[p]") == 1

# P2-2 (2026-12-21, UF-05-07): atmosphere compensation variants. The excess path of both legs (UF-04-23 closed
# form, receive leg from the exact delay's receive position) is added to tau and tq before interpolation and phase.
# Generated from the same sources, so bp_block and bp_block_pc are unchanged.
_ATM_DEV = r"""
__device__ double poly_exp_int(const double b, const double s1, const double s2)
{   /* integral of s (1 - s) exp(-b s) over [s1, s2]: series for |b| < 0.5 (UF-04-23 sag term, Q-67) */
    if (fabs(b) < 0.5) {
        double sum = 0.0, term = 1.0, p1 = s1 * s1, p2 = s2 * s2;
        for (int n = 0; n < 14; ++n) {
            sum += term * ((p2 - p1) / (n + 2) - (p2 * s2 - p1 * s1) / (n + 3));
            term *= -b / (n + 1);
            p1 *= s1;
            p2 *= s2;
        }
        return sum;
    }
    const double g2 = s2 * (1 - s2) / b + (1 - 2 * s2) / (b * b) - 2.0 / (b * b * b);
    const double g1 = s1 * (1 - s1) / b + (1 - 2 * s1) / (b * b) - 2.0 / (b * b * b);
    return -exp(-b * s2) * g2 + exp(-b * s1) * g1;
}
__device__ double atm_sag(const double ha, const double hx, const double R, const double ns, const double H,
                          const double Re)
{
    if (Re <= 0.0) return 0.0;
    const double dh = ha - hx;
    const double q = fmax(R * R - dh * dh, 0.0) / (2.0 * Re);
    const double s0 = dh != 0.0 ? -hx / dh : 0.0;
    const double s1 = hx >= 0.0 ? 0.0 : fmin(fmax(s0, 0.0), 1.0);
    const double s2 = fmax(ha >= 0.0 ? 1.0 : fmin(fmax(s0, 0.0), 1.0), s1);
    return 1e-6 * ns * R * (q / H) * exp(-hx / H) * poly_exp_int(dh / H, s1, s2);
}
__device__ double atm_dl(const double ha, const double hx, const double R, const double ns, const double H,
                         const double Re)
{
    const double lo = fmin(ha, hx), hi = fmax(ha, hx);
    const double neg = ns * (fmin(hi, 0.0) - fmin(lo, 0.0));
    const double lop = fmax(lo, 0.0);
    const double pos = ns * H * exp(-lop / H) * (-expm1(-(fmax(hi, 0.0) - lop) / H));
    const double adh = fabs(ha - hx);
    const double mean_n = adh < 1e-3 ? ns * exp(-fmax(0.5 * (ha + hx), 0.0) / H) : (neg + pos) / adh;
    return 1e-6 * mean_n * R + atm_sag(ha, hx, R, ns, H, Re);
}
"""
_ATM_ARGS = ("double* __restrict__ acc)",
             "const double* __restrict__ hpix, const double* __restrict__ hk, const double* __restrict__ upk,\n"
             "              const double atm_ns, const double atm_H, const double atm_Re, double* __restrict__ acc)")
_ATM_CODE = ("        /* UF-05-06 tabulated",
             "        {   /* P2-2 compensation: excess path of the transmit and receive legs (UF-04-25, delay only) */\n"
             "            const double ha = hk[k], hx = hpix[p];\n"
             "            double ha_rx = ha, R_rx = R;\n"
             "            if (exact) {\n"
             "                ha_rx = ha + (vel[3 * k] * upk[3 * k] + vel[3 * k + 1] * upk[3 * k + 1]\n"
             "                              + vel[3 * k + 2] * upk[3 * k + 2]) * tau;\n"
             "                R_rx = c0 * tau - R;\n"
             "            }\n"
             "            const double dtau = (atm_dl(ha, hx, R, atm_ns, atm_H, atm_Re)\n"
             "                                 + atm_dl(ha_rx, hx, R_rx, atm_ns, atm_H, atm_Re)) / c0;\n"
             "            tau += dtau;\n"
             "            tq += dtau;\n"
             "        }\n"
             "        /* UF-05-06 tabulated")


def _with_atm(src: str, name: str) -> str:
    out = _ATM_DEV + src.replace(f"void {name}(", f"void {name}_atm(").replace(*_ATM_ARGS).replace(*_ATM_CODE)
    assert out.count("atm_dl(ha, hx") == 1 and out.count("atm_ns") == 3 and out.count("atm_Re") == 3
    return out


_SRC_ATM = _with_atm(_SRC, "bp_block")
_SRC_PC_ATM = _with_atm(_SRC_PC, "bp_block_pc")

_KERNEL = None
_KERNEL_PC = None
_KERNEL_ATM: dict = {}


def _kernel_atm(cp, pc: bool):
    if pc not in _KERNEL_ATM:
        _KERNEL_ATM[pc] = cp.RawKernel(_SRC_PC_ATM if pc else _SRC_ATM, "bp_block_pc_atm" if pc else "bp_block_atm")
    return _KERNEL_ATM[pc]


def _kernel(cp):
    global _KERNEL
    if _KERNEL is None:
        _KERNEL = cp.RawKernel(_SRC, "bp_block")
    return _KERNEL


def _kernel_pc(cp):
    global _KERNEL_PC
    if _KERNEL_PC is None:
        _KERNEL_PC = cp.RawKernel(_SRC_PC, "bp_block_pc")
    return _KERNEL_PC


def backproject_gpu(cp, data, kind: str, H: np.ndarray | None, n_fft: int, n_rep: int, rc_ax: tuple, up: int,
                    pos_m: np.ndarray, vel_mps: np.ndarray, u_along: np.ndarray, pix_xyz_m: np.ndarray,
                    model: str, f_c_hz: float, chirp_rate: float | None, az_window, processed_aperture_rad: float,
                    h_taps: int, pulse_block: int, rc_store=None, subapertures: tuple = (),
                    psi_c: np.ndarray | None = None, atmosphere: tuple | None = None) -> tuple:
    """(acc complex128 [n_pix], acc_sub complex128 [L, n_pix] | None): Σ_k (ascending)
    w·interp(rc_up_k, τ_q)·exp(+j2π f_c τ0) on the GPU.

    data: [K, n] complex (raw for kind 'raw', rc otherwise); H = conj(S_rx)·W_f for kind 'raw'.
    rc_store (optional, kind 'raw'): receives the truth rc product as complex64 per pulse block.
    subapertures (UF-05-11): one extra launch per sub-aperture and pulse block on the same rc_up, with the
    window centre and width as arguments; each launch owns its accumulator, so determinism is unchanged.
    atmosphere (P2-2, compensation): (refractivity dict, pixel heights [n_pix], pulse heights [K], pulse up [K, 3],
    earth radius m or 0 for flat scenes (Q-67 sag term)).
    """
    if model not in ("stop_and_go", "exact"):
        raise ImagingError(f"invalid delay model {model!r}")
    K = data.shape[0]
    pix = np.ascontiguousarray(pix_xyz_m, dtype=np.float64).reshape(-1, 3)
    n_pix = pix.shape[0]
    vel = np.ascontiguousarray(vel_mps, dtype=np.float64)
    if model == "exact" and np.any(np.einsum("ki,ki->k", vel, vel) >= C0 * C0):
        raise SignalError("platform speed must be below c")
    L = len(subapertures)
    if n_pix == 0 or K == 0:
        return np.zeros(n_pix, np.complex128), (np.zeros((L, n_pix), np.complex128) if L else None)
    taps = 2 * int(h_taps)
    lo = -taps // 2 + 1
    T_d = cp.asarray(np.ascontiguousarray(_table(taps, float(KAISER_BETA), lo, N_FRAC)))
    wa_d = cp.asarray(np.ascontiguousarray(win.cosine_series(az_window), dtype=np.float64))
    pix_d = cp.asarray(pix)
    pos_d = cp.asarray(np.ascontiguousarray(pos_m, dtype=np.float64))
    vel_d = cp.asarray(vel)
    ual_d = cp.asarray(np.ascontiguousarray(u_along, dtype=np.float64))
    acc_d = cp.zeros(n_pix, cp.complex128)
    sub_d = [cp.zeros(n_pix, cp.complex128) for _ in range(L)]
    H_d = cp.asarray(H) if kind == "raw" else None
    n_rc = rc_ax[2]
    couple = int(model == "exact" and bool(chirp_rate))
    kern = _kernel(cp)
    pc_d = None
    if psi_c is not None:                                  # P2-1: per-pixel beam-centre window (u_ref rows in u_along)
        pc = np.ascontiguousarray(psi_c, dtype=np.float64).reshape(-1)
        if pc.shape[0] != n_pix:
            raise ImagingError("psi_c length differs from the pixel count")
        pc_d = cp.asarray(pc)
        kern = _kernel_pc(cp)
    atm_args = None
    if atmosphere is not None:                             # P2-2: compensation kernels (UF-05-07)
        ref, hpix, hk, upk, re_m = atmosphere
        hpix = np.ascontiguousarray(hpix, dtype=np.float64).reshape(-1)
        if hpix.shape[0] != n_pix:
            raise ImagingError("pixel heights length differs from the pixel count")
        hk_d = cp.asarray(np.ascontiguousarray(hk, dtype=np.float64).reshape(-1))
        upk_d = cp.asarray(np.ascontiguousarray(upk, dtype=np.float64).reshape(-1, 3))
        atm_args = (cp.asarray(hpix), hk_d, upk_d, float(ref["surface_n"]), float(ref["scale_height_m"]), float(re_m))
        kern = _kernel_atm(cp, pc_d is not None)
    grid = ((n_pix + THREADS - 1) // THREADS,)
    for k0 in range(0, K, pulse_block):
        k1 = min(K, k0 + pulse_block)
        blk = cp.asarray(np.asarray(data[k0:k1])).astype(cp.complex128)
        if kind == "raw":
            y = cp.fft.ifft(cp.fft.fft(blk, n_fft, axis=1) * H_d[None, :], axis=1)
            rc = cp.roll(y, n_rep - 1, axis=1)[:, :n_rc]
            if rc_store is not None:
                rc_store[k0:k1] = cp.asnumpy(rc.astype(cp.complex64))
        else:
            rc = blk
        rc_up, (t0, f_up, n_up) = upsample_rc(rc, rc_ax, up, xp=cp)
        rc_up = cp.ascontiguousarray(rc_up)
        for (center, width), out in [((0.0, processed_aperture_rad), acc_d)] + \
                [((s.center_rad, s.width_rad), d) for s, d in zip(subapertures, sub_d)]:
            kern(grid, (THREADS,),
                 (rc_up, np.int64(n_up), np.float64(t0), np.float64(f_up),
                  pos_d[k0:k1], vel_d[k0:k1], ual_d[k0:k1], np.int32(k1 - k0), pix_d, np.int64(n_pix),
                  np.int32(model == "exact"), np.int32(couple), np.float64(f_c_hz),
                  np.float64(chirp_rate if couple else 1.0), np.float64(2.0 * math.pi * f_c_hz),
                  np.float64(width), np.float64(center), *(() if pc_d is None else (pc_d,)), wa_d,
                  np.int32(wa_d.size), T_d, np.int32(taps), np.int32(lo), np.int32(N_FRAC),
                  *(() if atm_args is None else (atm_args[0], atm_args[1][k0:k1], atm_args[2][k0:k1],
                                                 np.float64(atm_args[3]), np.float64(atm_args[4]),
                                                 np.float64(atm_args[5]))), out))
        if not bool(cp.isfinite(acc_d).all()) or not all(bool(cp.isfinite(d).all()) for d in sub_d):
            raise ImagingError(f"non-finite accumulation (pulse block from {k0})")
    return cp.asnumpy(acc_d), (cp.stack(sub_d).get() if L else None)
