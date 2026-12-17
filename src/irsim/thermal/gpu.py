"""GPU Crank–Nicolson stepping of the facet layer stacks (UF-05-05 on the GPU backend, REQ-018).

GpuThermalStepper keeps ThermalStepper's grouping and constant matrix factorization (built on the host) and
advances each group with one CUDA kernel per step: one thread per facet column walks its nodes. The kernels
evaluate the same expressions in the same order as ThermalStepper.advance and are compiled without fused
multiply–add, so they differ from the CPU only where CUDA's pow and the device sums round differently
(~1e-12 relative). State, forcing and outputs stay on the device; only frame temperatures leave it.
"""
from __future__ import annotations

import numpy as np

from ..constants import SIGMA_SB
from ..errors import ThermalError
from .model import ThermalStepper

BACK_CODE = {"adiabatic": 0, "heat_flux": 1, "convective": 2, "fixed_temp": 3}

_SRC = r"""
#define SIG %(sigma).17g
extern "C" __global__ void cn_closed(
    const double* X, double* Y, const int N, const int n,
    const double* cdt, const double* G, const double* m, const double* be, const double* off, const double* C,
    const long long* rows, const long long* pos, const double* eps,
    const double* qsw0, const double* lw0, const double* hc0a, const double* ta0a,
    const double* qsw1, const double* lw1, const double* hc1a, const double* ta1a,
    const double* tb0a, const double* tb1a, const int use_tb,
    const int back, const double bt, const double bh, const double bq,
    double* q_surf, double* q_back, double* stored, int* bad)
{
    const int i = blockDim.x * blockIdx.x + threadIdx.x;
    if (i >= N) return;
    const long long r = rows[i];
    const double e = eps[i];
    const int fixed = back == 3;
    const double hc0 = hc0a[r], ta0 = ta0a[r], hc1 = hc1a[r], ta1 = ta1a[r];
    const double bt_n = use_tb ? tb0a[r] : bt, bt_1 = use_tb ? tb1a[r] : bt;
    for (int j = 0; j < n; ++j) {                      // rhs = cdt x + flux/2 into j - flux/2 out of j
        double v = cdt[j] * X[j * N + i];
        if (j < n - 1) v += 0.5 * (G[j] * (X[(j + 1) * N + i] - X[j * N + i]));
        if (j > 0) v -= 0.5 * (G[j - 1] * (X[j * N + i] - X[(j - 1) * N + i]));
        Y[j * N + i] = v;
    }
    const double x0 = X[i], xl = X[(n - 1) * N + i];
    const double s_n = qsw0[r] + e * lw0[r] - e * SIG * pow(x0, 4.0) + hc0 * (ta0 - x0);
    Y[i] += 0.5 * s_n;
    double qb_n = 0.0;
    if (back == 1) {
        Y[(n - 1) * N + i] += bq;
    } else if (back == 2) {
        qb_n = bh * (bt_n - xl);
        Y[(n - 1) * N + i] += 0.5 * qb_n + 0.5 * bh * bt_1;
    } else if (fixed) {
        qb_n = G[n - 2] * (xl - X[(n - 2) * N + i]);
        Y[(n - 1) * N + i] = bt;
    }
    for (int j = n - 1; j > 0; --j) Y[(j - 1) * N + i] -= m[j] * Y[j * N + i];
    double t = x0, s0 = 0.0, s1 = 0.0;
    for (int k = 0; k < 2; ++k) {                      // linearize, then one Newton re-solve
        s1 = 4.0 * e * SIG * pow(t, 3.0) + hc1;
        s0 = qsw1[r] + e * lw1[r] + 3.0 * e * SIG * pow(t, 4.0) + hc1 * ta1;
        t = (Y[i] + 0.5 * s0) / (be[0] + 0.5 * s1);
    }
    Y[i] = t;
    int ok = isfinite(t) && t > 0.0;
    for (int j = 1; j < n; ++j) {
        const double v = (fixed && j == n - 1) ? bt : (Y[j * N + i] - off[j - 1] * Y[(j - 1) * N + i]) / be[j];
        Y[j * N + i] = v;
        ok = ok && isfinite(v) && v > 0.0;
    }
    if (!ok) bad[i] = 1;
    const double yl = Y[(n - 1) * N + i];
    double qb = 0.0;
    if (back == 1) qb = bq;
    else if (back == 2) qb = 0.5 * (qb_n + bh * (bt_1 - yl));
    else if (fixed) qb = 0.5 * (qb_n + G[n - 2] * (yl - Y[(n - 2) * N + i]));
    const int cnt = fixed ? n - 1 : n;                 // a fixed back node stores nothing
    double heat = 0.0;
    for (int j = 0; j < cnt; ++j) heat += C[j] * (Y[j * N + i] - X[j * N + i]);
    const long long p = pos[i];
    q_surf[p] = 0.5 * (s_n + (s0 - s1 * t));
    q_back[p] = qb;
    stored[p] = heat;
}

extern "C" __global__ void cn_exposed(
    const double* X, double* Y, double* RHS, double* D, const int N, const int n,
    const double* diag0, const double* G, const double* off, const double* C, const double* cdt,
    const long long* rows, const long long* brows, const long long* pos, const double* eps, const double* eps_b,
    const double* qsw0, const double* lw0, const double* hc0a, const double* ta0a,
    const double* qsw1, const double* lw1, const double* hc1a, const double* ta1a,
    double* q_surf, double* q_back, double* stored, int* bad)
{
    const int i = blockDim.x * blockIdx.x + threadIdx.x;
    if (i >= N) return;
    const long long r = rows[i], rb = brows[i];
    const double e = eps[i], eb = eps_b[i];
    const double hc0 = hc0a[r], ta0 = ta0a[r], hc1 = hc1a[r], ta1 = ta1a[r];
    const double hc0b = hc0a[rb], ta0b = ta0a[rb], hc1b = hc1a[rb], ta1b = ta1a[rb];
    for (int j = 0; j < n; ++j) {
        double v = cdt[j] * X[j * N + i];
        if (j < n - 1) v += 0.5 * (G[j] * (X[(j + 1) * N + i] - X[j * N + i]));
        if (j > 0) v -= 0.5 * (G[j - 1] * (X[j * N + i] - X[(j - 1) * N + i]));
        RHS[j * N + i] = v;
    }
    const double x0 = X[i], xl = X[(n - 1) * N + i];
    const double sf_n = qsw0[r] + e * lw0[r] - e * SIG * pow(x0, 4.0) + hc0 * (ta0 - x0);
    const double sb_n = qsw0[rb] + eb * lw0[rb] - eb * SIG * pow(xl, 4.0) + hc0b * (ta0b - xl);
    RHS[i] += 0.5 * sf_n;
    RHS[(n - 1) * N + i] += 0.5 * sb_n;
    double tf = x0, tb = xl, s0f = 0.0, s1f = 0.0, s0b = 0.0, s1b = 0.0;
    for (int k = 0; k < 2; ++k) {                      // linearize, then one Newton re-solve (Thomas)
        s1f = 4.0 * e * SIG * pow(tf, 3.0) + hc1;
        s0f = qsw1[r] + e * lw1[r] + 3.0 * e * SIG * pow(tf, 4.0) + hc1 * ta1;
        s1b = 4.0 * eb * SIG * pow(tb, 3.0) + hc1b;
        s0b = qsw1[rb] + eb * lw1[rb] + 3.0 * eb * SIG * pow(tb, 4.0) + hc1b * ta1b;
        for (int j = 0; j < n; ++j) { D[j * N + i] = diag0[j]; Y[j * N + i] = RHS[j * N + i]; }
        D[i] += 0.5 * s1f;
        D[(n - 1) * N + i] += 0.5 * s1b;
        Y[i] += 0.5 * s0f;
        Y[(n - 1) * N + i] += 0.5 * s0b;
        for (int j = 1; j < n; ++j) {
            const double w = off[j - 1] / D[(j - 1) * N + i];
            D[j * N + i] = D[j * N + i] - w * off[j - 1];
            Y[j * N + i] = Y[j * N + i] - w * Y[(j - 1) * N + i];
        }
        Y[(n - 1) * N + i] = Y[(n - 1) * N + i] / D[(n - 1) * N + i];
        for (int j = n - 2; j >= 0; --j) Y[j * N + i] = (Y[j * N + i] - off[j] * Y[(j + 1) * N + i]) / D[j * N + i];
        tf = Y[i];
        tb = Y[(n - 1) * N + i];
    }
    int ok = 1;
    double heat = 0.0;
    for (int j = 0; j < n; ++j) {
        const double v = Y[j * N + i];
        ok = ok && isfinite(v) && v > 0.0;
        heat += C[j] * (v - X[j * N + i]);
    }
    if (!ok) bad[i] = 1;
    const long long p = pos[i];
    q_surf[p] = 0.5 * (sf_n + (s0f - s1f * Y[i]));
    q_back[p] = 0.5 * (sb_n + (s0b - s1b * Y[(n - 1) * N + i]));
    stored[p] = heat;
}
""" % {"sigma": SIGMA_SB}

_MODULE = None


def _module(cp):
    global _MODULE
    if _MODULE is None:
        _MODULE = cp.RawModule(code=_SRC, options=("--fmad=false",))
    return _MODULE


class GpuThermalStepper(ThermalStepper):
    """ThermalStepper whose group states, forcing and outputs are CuPy arrays (energy-balance front only)."""

    THREADS = 128

    def __init__(self, grid, rows, eps_lw, dt, back_index=None):
        import cupy as cp
        super().__init__(grid, rows, eps_lw, dt, back_index)
        self.cp = cp
        mod = _module(cp)
        self._closed, self._exposed = mod.get_function("cn_closed"), mod.get_function("cn_exposed")
        d = cp.asarray
        self._dev = []
        for g in self.groups:
            rows_g = np.asarray(self.rows[g.pos], dtype=np.int64)
            e = {"pos": d(np.asarray(g.pos, dtype=np.int64)), "rows": d(rows_g), "eps": d(self.eps[g.pos]),
                 "cdt": d(g.cdt), "G": d(g.G if g.G.size else np.zeros(1)), "C": d(g.C),
                 "off": d(g.off if g.off.size else np.zeros(1))}
            if g.back.type == "exposed":
                brows = np.asarray(self.back_index[g.pos], dtype=np.int64)
                eps_b = self.eps_all[brows] if self.eps_all.shape[0] > brows.max() else self.eps[g.pos]
                gl = np.concatenate([[0.0], g.G])
                gr = np.concatenate([g.G, [0.0]])
                e.update(brows=d(brows), eps_b=d(eps_b), diag0=d(g.C / dt + 0.5 * (gl + gr)))
            else:
                e.update(m=d(g.m), be=d(g.be), back=BACK_CODE[g.back.type],
                         bt=float(g.back.t_k or 0.0), bh=float(g.back.h_wm2k or 0.0), bq=float(g.back.q_wm2 or 0.0))
            self._dev.append(e)

    def split(self, T):
        cp = self.cp
        return [cp.asarray(np.ascontiguousarray(np.asarray(T)[g.pos, :g.n].T)) for g in self.groups]

    def surface(self, xs):
        out = self.cp.empty(self.R)
        for e, x in zip(self._dev, xs):
            out[e["pos"]] = x[0]
        return out

    def last_node(self, xs):
        out = self.cp.empty(self.R)
        for e, x in zip(self._dev, xs):
            out[e["pos"]] = x[-1]
        return out

    def back_surface(self, xs):
        cp = self.cp
        idx, val = [], []
        for g, e, x in zip(self.groups, self._dev, xs):
            if g.back.type == "exposed":
                idx.append(e["brows"])
                val.append(x[-1])
        if not idx:
            return cp.empty(0, dtype=cp.int64), cp.empty(0)
        return cp.concatenate(idx), cp.concatenate(val)

    def advance(self, xs, f_n, f_n1, front_bc="energy_balance", t_n1=None):
        if front_bc != "energy_balance":
            raise ThermalError("unsupported_front_bc", "the GPU stepper solves the energy balance only")
        cp = self.cp
        q_surf, q_back, stored = cp.zeros(self.R), cp.zeros(self.R), cp.zeros(self.R)
        f64 = np.float64

        def per_facet(f, arr, val):                    # scalar forcing → one value per facet (REQ-031 overrides)
            return arr if arr is not None else cp.full(f.q_sw.shape, float(val))
        forcing = (f_n.q_sw, f_n.lw_in, per_facet(f_n, f_n.h_c_f, f_n.h_c), per_facet(f_n, f_n.t_air_f, f_n.t_air),
                   f_n1.q_sw, f_n1.lw_in, per_facet(f_n1, f_n1.h_c_f, f_n1.h_c),
                   per_facet(f_n1, f_n1.t_air_f, f_n1.t_air))
        use_tb = f_n.t_back is not None and f_n1.t_back is not None
        tbs = (f_n.t_back, f_n1.t_back) if use_tb else (forcing[3], forcing[7])
        ys, bads = [], []
        for g, e, x in zip(self.groups, self._dev, xs):
            N, n = x.shape[1], g.n
            y = cp.empty_like(x)
            bad = cp.zeros(N, dtype=cp.int32)
            grid = ((N + self.THREADS - 1) // self.THREADS,)
            if g.back.type == "exposed":
                rhs, dd = cp.empty_like(x), cp.empty_like(x)
                self._exposed(grid, (self.THREADS,),
                              (x, y, rhs, dd, np.int32(N), np.int32(n), e["diag0"], e["G"], e["off"], e["C"], e["cdt"],
                               e["rows"], e["brows"], e["pos"], e["eps"], e["eps_b"], *forcing,
                               q_surf, q_back, stored, bad))
            else:
                self._closed(grid, (self.THREADS,),
                             (x, y, np.int32(N), np.int32(n), e["cdt"], e["G"], e["m"], e["be"], e["off"], e["C"],
                              e["rows"], e["pos"], e["eps"], *forcing, *tbs, np.int32(use_tb), np.int32(e["back"]),
                              f64(e["bt"]),
                              f64(e["bh"]), f64(e["bq"]), q_surf, q_back, stored, bad))
            ys.append(y)
            bads.append(bad)
        flags = cp.concatenate(bads)
        if bool(flags.any()):
            k = int(cp.argmax(flags))
            for g, e in zip(self.groups, self._dev):
                if k < g.pos.size:
                    raise ThermalError("non_physical_temperature", "non-finite or ≤ 0 K temperature",
                                       facet_index=int(self.rows[g.pos[k]]))
                k -= g.pos.size
        return ys, q_surf, q_back, stored
