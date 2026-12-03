"""UF-06-01 / UF-06-02 on the GPU (CuPy, float64): incidence map and K_g, one CUDA thread per pixel.

Same formulas as the CPU path (calibrate.compute_incidence_map, calibrate.kg_at_points):
  incidence: closest-range pulse (first minimum in ascending pulse order), θ_i = acos(u_z/|u|), u = p_k - x
  K_g(x) = I_r · Σ_k w_k² A_k² c² / (4 sin²θ_k Δψ_k)   (σ = 1 m²; terms with w_k = 0 are 0)
with A_k from the radar equation and the sinc² antenna pattern (UF-04-05/07), w_k the azimuth weight
(UF-05-05, cosine series), sinθ_k = |los_h|, ψ_k = unwrap(atan2(los_y, los_x)) over pulses and
Δψ_k = |np.gradient(ψ)_k| (one-sided at the ends).

Determinism (REQ-023): each thread walks the pulses in ascending order with its own accumulator; there are no
atomics or cross-thread reductions, so repeated runs on the same device and driver give the same bytes. CPU and
GPU agree to rounding (~1e-12 relative), not bit for bit.
"""
from __future__ import annotations

import math

import numpy as np

from ..constants import C0
from ..errors import CalibrationError
from .. import windows as win

THREADS = 256

_SRC = r"""
#define PI 3.141592653589793

__device__ inline double sinc_d(double x) {
    if (x == 0.0) return 1.0;
    const double y = PI * x;
    return sin(y) / y;
}

extern "C" __global__
void incidence(const double* __restrict__ pos, const int K, const double* __restrict__ pix, const long long n,
               float* __restrict__ th_out, int* __restrict__ trunc, int* __restrict__ bad)
{
    const long long p = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (p >= n) return;
    const double x0 = pix[3 * p], x1 = pix[3 * p + 1], x2 = pix[3 * p + 2];
    double best = 1.0 / 0.0;
    int b = 0;
    for (int k = 0; k < K; ++k) {
        const double d0 = pos[3 * k] - x0, d1 = pos[3 * k + 1] - x1, d2 = pos[3 * k + 2] - x2;
        const double R = sqrt(d0 * d0 + d1 * d1 + d2 * d2);
        if (R < best) { best = R; b = k; }
    }
    const double u0 = pos[3 * b] - x0, u1 = pos[3 * b + 1] - x1, u2 = pos[3 * b + 2] - x2;
    double c = u2 / sqrt(u0 * u0 + u1 * u1 + u2 * u2);
    c = fmin(fmax(c, -1.0), 1.0);
    const double th = acos(c);
    th_out[p] = (float)th;
    trunc[p] = (b == 0 || b == K - 1) ? 1 : 0;
    bad[p] = (th > 0.0 && th < PI / 2.0) ? 0 : 1;
}

struct PulseTerm { double wa; double sin_t; double psi; };

__device__ inline PulseTerm pulse_term(const int k, const double x0, const double x1, const double x2,
        const double* __restrict__ pos, const double* __restrict__ ua, const double* __restrict__ ue,
        const double* __restrict__ ub, const double La_l, const double Ha_l, const double g0, const double lam_4pi,
        const double amp_c, const double psi_ap, const double* __restrict__ wa, const int n_wa)
{
    PulseTerm t;
    /* UF-04-04 geometry: delta = p_k - x, los = delta / R, d = -los */
    const double e0 = pos[3 * k] - x0, e1 = pos[3 * k + 1] - x1, e2 = pos[3 * k + 2] - x2;
    const double R = sqrt(e0 * e0 + e1 * e1 + e2 * e2);
    const double l0 = e0 / R, l1 = e1 / R, l2 = e2 / R;
    const double u = (-l0) * ua[3 * k] + (-l1) * ua[3 * k + 1] + (-l2) * ua[3 * k + 2];
    const double v = (-l0) * ue[3 * k] + (-l1) * ue[3 * k + 1] + (-l2) * ue[3 * k + 2];
    const bool fwd = ((-l0) * ub[3 * k] + (-l1) * ub[3 * k + 1] + (-l2) * ub[3 * k + 2]) > 0.0;
    /* UF-04-05 one-way gain, UF-04-07 amplitude for sigma = 1 */
    double G = 0.0;
    if (fwd) {
        const double su = sinc_d(La_l * u), sv = sinc_d(Ha_l * v);
        G = g0 * (su * su) * (sv * sv);
    }
    const double A = G * (lam_4pi / R) * amp_c / R;
    /* UF-05-05 azimuth weight: dw = (x - p)/|x - p| */
    double w = 0.0;
    double s = (-l0) * ua[3 * k] + (-l1) * ua[3 * k + 1] + (-l2) * ua[3 * k + 2];
    s = fmin(fmax(s, -1.0), 1.0);
    const double psi = asin(s);
    if (fabs(psi) <= psi_ap / 2.0) {
        const double xn = psi / psi_ap + 0.5;
        if (xn >= 0.0 && xn <= 1.0)
            for (int m = 0; m < n_wa; ++m) w += wa[m] * cos(2.0 * PI * m * (xn - 0.5));
    }
    t.wa = w > 0.0 ? w * A : 0.0;
    t.sin_t = sqrt(l0 * l0 + l1 * l1);
    t.psi = atan2(l1, l0);
    return t;
}

__device__ inline double unwrap_step(const double prev_raw, const double raw, double corr) {
    /* numpy.unwrap (discont = pi, period = 2 pi) correction update */
    const double dd = raw - prev_raw;
    if (fabs(dd) >= PI) {
        double ddmod = fmod(dd + PI, 2.0 * PI);
        if (ddmod < 0.0) ddmod += 2.0 * PI;
        ddmod -= PI;
        if (ddmod == -PI && dd > 0.0) ddmod = PI;
        corr += ddmod - dd;
    }
    return corr;
}

extern "C" __global__
void kg(const double* __restrict__ pos, const double* __restrict__ ua, const double* __restrict__ ue,
        const double* __restrict__ ub, const int K, const double* __restrict__ pts, const long long n,
        const double La_l, const double Ha_l, const double g0, const double lam_4pi, const double amp_c,
        const double psi_ap, const double* __restrict__ wa, const int n_wa, const double c2, const double I_r,
        double* __restrict__ out)
{
    const long long p = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (p >= n) return;
    const double x0 = pts[3 * p], x1 = pts[3 * p + 1], x2 = pts[3 * p + 2];
    PulseTerm cur = pulse_term(0, x0, x1, x2, pos, ua, ue, ub, La_l, Ha_l, g0, lam_4pi, amp_c, psi_ap, wa, n_wa);
    double corr = 0.0;
    double unw_prev = 0.0, unw_cur = cur.psi;
    double acc = 0.0;
    for (int k = 0; k < K; ++k) {
        double unw_next = 0.0;
        PulseTerm nxt;
        if (k + 1 < K) {
            nxt = pulse_term(k + 1, x0, x1, x2, pos, ua, ue, ub, La_l, Ha_l, g0, lam_4pi, amp_c, psi_ap, wa, n_wa);
            corr = unwrap_step(cur.psi, nxt.psi, corr);
            unw_next = nxt.psi + corr;
        }
        double dpsi;
        if (k == 0) dpsi = unw_next - unw_cur;
        else if (k == K - 1) dpsi = unw_cur - unw_prev;
        else dpsi = (unw_next - unw_prev) / 2.0;
        dpsi = fabs(dpsi);
        if (cur.wa > 0.0) acc += (cur.wa * cur.wa) * c2 / ((4.0 * (cur.sin_t * cur.sin_t)) * dpsi);
        unw_prev = unw_cur;
        unw_cur = unw_next;
        if (k + 1 < K) cur = nxt;
    }
    out[p] = acc * I_r;
}
"""

_MOD = None


def _module(cp):
    global _MOD
    if _MOD is None:
        _MOD = cp.RawModule(code=_SRC)
    return _MOD


def incidence_map_gpu(cp, pos_m: np.ndarray, pix_xyz_m: np.ndarray):
    """(θ_i float32 [n], n_truncated, first bad index or -1) for pixels [n, 3]."""
    pix = np.ascontiguousarray(pix_xyz_m, dtype=np.float64).reshape(-1, 3)
    n = pix.shape[0]
    K = int(pos_m.shape[0])
    th = cp.zeros(n, cp.float32)
    tr = cp.zeros(n, cp.int32)
    bad = cp.zeros(n, cp.int32)
    if n:
        _module(cp).get_function("incidence")(
            ((n + THREADS - 1) // THREADS,), (THREADS,),
            (cp.asarray(np.ascontiguousarray(pos_m, dtype=np.float64)), np.int32(K), cp.asarray(pix), np.int64(n),
             th, tr, bad))
    first_bad = int(cp.argmax(bad)) if n and bool(bad.any()) else -1
    return cp.asnumpy(th), int(tr.sum()), first_bad


def kg_at_points_gpu(cp, pts: np.ndarray, pos_m: np.ndarray, frame, L_a_m: float, H_a_m: float, f_c_hz: float,
                     pt_w: float, loss_db: float, az_window, processed_aperture_rad: float, I_r: float) -> np.ndarray:
    """K_g [n] at ENU points [n, 3] (same terms as calibrate._kg_chunk)."""
    pts = np.ascontiguousarray(pts, dtype=np.float64).reshape(-1, 3)
    n = pts.shape[0]
    if n == 0:
        return np.zeros(0)
    K = int(pos_m.shape[0])
    if K < 2:
        raise CalibrationError("K_g needs at least 2 pulses")
    lam = C0 / f_c_hz
    L = 10.0 ** (loss_db / 10.0)
    ua, ue, ub = (cp.asarray(np.ascontiguousarray(f, dtype=np.float64)) for f in frame)
    wa = cp.asarray(np.ascontiguousarray(win.cosine_series(az_window), dtype=np.float64))
    out = cp.zeros(n, cp.float64)
    _module(cp).get_function("kg")(
        ((n + THREADS - 1) // THREADS,), (THREADS,),
        (cp.asarray(np.ascontiguousarray(pos_m, dtype=np.float64)), ua, ue, ub, np.int32(K), cp.asarray(pts),
         np.int64(n), np.float64(L_a_m / lam), np.float64(H_a_m / lam),
         np.float64(4.0 * math.pi * L_a_m * H_a_m / lam ** 2), np.float64(lam / (4.0 * math.pi)),
         np.float64(math.sqrt(pt_w * 1.0 / (4.0 * math.pi * L))), np.float64(processed_aperture_rad), wa,
         np.int32(wa.size), np.float64(C0 ** 2), np.float64(I_r), out))
    return cp.asnumpy(out)
