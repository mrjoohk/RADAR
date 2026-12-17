"""IF-04 rasterization core.

UF-04-01 rasterize_cpu   UF-04-02 rasterize_gpu   UF-04-03 clip_near_plane

Common rule (rd/ir/uf.md IF-04): screen coordinates equal the sample-grid indices (sample
(i, j) centre = (x = j, y = i)). Vertices carry (x, y, q); q is interpolated linearly in screen
space and the triangle with the largest q wins. The comparison key is q rounded to float32 on
both backends; ties go to the smaller tri_id. Coverage uses edge functions with a top-left
rule so a shared edge belongs to exactly one triangle.

The GPU kernel evaluates the same float64 expressions in the same order and is compiled with
FMA contraction disabled, so CPU and GPU agree bit for bit.
"""
from __future__ import annotations

import math

import numpy as np

from radarsim.trace import traced

from ..constants import MAX_SAMPLE_SIDE
from ..errors import BackendError, RenderError

TILE = 32
_PAIR_CHUNK = 1 << 22          # tri × sample evaluations per vectorized block


def _prepare(tris: np.ndarray, W: int, H: int):
    t = np.asarray(tris, dtype=np.float64).reshape(-1, 3, 3)
    if W > MAX_SAMPLE_SIDE or H > MAX_SAMPLE_SIDE:
        raise RenderError("raster_too_large", f"{W}×{H} exceeds {MAX_SAMPLE_SIDE}")
    if t.size and not np.all(np.isfinite(t)):
        raise RenderError("non_finite_projection", "non-finite projected vertex")
    x, y = t[:, :, 0], t[:, :, 1]
    area2 = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (y[:, 1] - y[:, 0]) * (x[:, 2] - x[:, 0])
    flip = area2 < 0
    t = t.copy()
    t[flip, 1], t[flip, 2] = t[flip, 2].copy(), t[flip, 1].copy()
    area2 = np.abs(area2)
    x0 = np.ceil(t[:, :, 0].min(axis=1))
    x1 = np.floor(t[:, :, 0].max(axis=1))
    y0 = np.ceil(t[:, :, 1].min(axis=1))
    y1 = np.floor(t[:, :, 1].max(axis=1))
    bx0 = np.clip(x0, 0, W - 1).astype(np.int64)
    bx1 = np.clip(x1, 0, W - 1).astype(np.int64)
    by0 = np.clip(y0, 0, H - 1).astype(np.int64)
    by1 = np.clip(y1, 0, H - 1).astype(np.int64)
    ok = (area2 > 0) & (x1 >= 0) & (y1 >= 0) & (x0 <= W - 1) & (y0 <= H - 1) & (x0 <= x1) & (y0 <= y1)
    return t, area2, ok, bx0, bx1, by0, by1


def _edge(ax, ay, bx, by, px, py):
    """Edge function of (a → b) at p, always evaluated from the lexicographically smaller endpoint.

    A shared edge seen from its two triangles then gives exactly opposite values, so the top-left
    rule hands every sample on it to exactly one of them (no cracks from rounding).
    """
    sw = (ax > bx) | ((ax == bx) & (ay > by))
    sx, sy = np.where(sw, bx, ax), np.where(sw, by, ay)
    tx, ty = np.where(sw, ax, bx), np.where(sw, ay, by)
    e = (tx - sx) * (py - sy) - (ty - sy) * (px - sx)
    return np.where(sw, -e, e)


def _inside(e, dx, dy):
    """E > 0, or E == 0 on a top-left edge ((dy > 0) or (dy == 0 and dx < 0))."""
    tl = (dy > 0) | ((dy == 0) & (dx < 0))
    return (e > 0) | ((e == 0) & tl)


def _eval(t, area2, ids, px, py):
    """Coverage and float32 key for triangles ids [n] at points px, py [n, m]."""
    v = t[ids]
    xs, ys, qs = v[:, :, 0], v[:, :, 1], v[:, :, 2]
    cov = np.ones((ids.size, px.shape[1]), dtype=bool)
    lam = []
    for a, b in ((1, 2), (2, 0), (0, 1)):                 # weight of the opposite vertex 0, 1, 2
        ax, ay, bx, by = xs[:, a, None], ys[:, a, None], xs[:, b, None], ys[:, b, None]
        e = _edge(ax, ay, bx, by, px, py)
        cov &= _inside(e, bx - ax, by - ay)
        lam.append(e)
    q = (lam[0] * qs[:, 0, None] + lam[1] * qs[:, 1, None] + lam[2] * qs[:, 2, None]) / area2[ids, None]
    return cov, q.astype(np.float32)


@traced("irsim.render.rasterize_cpu")
def rasterize_cpu(tris, W: int, H: int, below: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Nearest triangle per sample (largest q) with 32 × 32 tile binning (UF-04-01).

    below (float32 [H, W], optional): only fragments with q < below count (depth peeling, REQ-032);
    −inf there leaves the sample empty.
    """
    t, area2, ok, bx0, bx1, by0, by1 = _prepare(tris, W, H)
    key = np.full((H, W), -np.inf, dtype=np.float32)
    tid = np.full((H, W), -1, dtype=np.int32)
    ids = np.nonzero(ok)[0]
    if ids.size == 0:
        return key, tid
    ntx = (W + TILE - 1) // TILE
    tx0, tx1, ty0, ty1 = bx0[ids] // TILE, bx1[ids] // TILE, by0[ids] // TILE, by1[ids] // TILE
    nt = (tx1 - tx0 + 1) * (ty1 - ty0 + 1)
    rep = np.repeat(np.arange(ids.size), nt)
    off = np.arange(rep.size) - np.repeat(np.cumsum(nt) - nt, nt)
    wdt = (tx1 - tx0 + 1)[rep]
    tile = (ty0[rep] + off // wdt) * ntx + (tx0[rep] + off % wdt)
    order = np.lexsort((ids[rep], tile))
    tile, tri = tile[order], ids[rep][order]
    starts = np.flatnonzero(np.r_[True, tile[1:] != tile[:-1]])
    ends = np.r_[starts[1:], tile.size]
    for s, e in zip(starts, ends):
        ty, tx = divmod(int(tile[s]), ntx)
        r0, c0 = ty * TILE, tx * TILE
        r1, c1 = min(r0 + TILE, H), min(c0 + TILE, W)
        yy, xx = np.meshgrid(np.arange(r0, r1, dtype=np.float64), np.arange(c0, c1, dtype=np.float64),
                             indexing="ij")
        px, py = xx.ravel()[None, :], yy.ravel()[None, :]
        best_k = key[r0:r1, c0:c1].ravel().copy()
        best_t = tid[r0:r1, c0:c1].ravel().copy()
        lim = None if below is None else below[r0:r1, c0:c1].ravel()[None, :]
        group = tri[s:e]
        step = max(1, _PAIR_CHUNK // px.size)
        for g0 in range(0, group.size, step):
            gi = group[g0:g0 + step]
            cov, q = _eval(t, area2, gi, px, py)
            if lim is not None:
                cov = cov & (q < lim)
            kk = np.where(cov, q, np.float32(-np.inf))
            kmax = kk.max(axis=0)
            hit = cov & (kk == kmax[None, :])
            cand = np.where(hit, gi[:, None], np.iinfo(np.int32).max).min(axis=0).astype(np.int32)
            covered = cov.any(axis=0)
            better = covered & ((kmax > best_k) | ((kmax == best_k) & (cand < best_t) & (best_t >= 0))
                                | (best_t < 0))
            best_k = np.where(better, kmax, best_k)
            best_t = np.where(better, cand, best_t)
        key[r0:r1, c0:c1] = best_k.reshape(r1 - r0, c1 - c0)
        tid[r0:r1, c0:c1] = best_t.reshape(r1 - r0, c1 - c0)
    return key, tid


_KERNEL_SRC = r"""
__device__ double edge_fn(double ax, double ay, double bx, double by, double px, double py)
{
    bool sw = (ax > bx) || (ax == bx && ay > by);
    double sx = sw ? bx : ax, sy = sw ? by : ay, tx = sw ? ax : bx, ty = sw ? ay : by;
    double e = (tx - sx) * (py - sy) - (ty - sy) * (px - sx);
    return sw ? -e : e;
}

extern "C" __global__
void raster(const double* __restrict__ t, const double* __restrict__ area2, const long long* __restrict__ ids,
            const long long* __restrict__ bb, int n, int W, unsigned long long* __restrict__ out,
            const float* __restrict__ below, int has_below)
{
    int k = blockIdx.x;
    if (k >= n) return;
    long long tri = ids[k];
    const double* v = t + tri * 9;
    double x0 = v[0], y0 = v[1], q0 = v[2];
    double x1 = v[3], y1 = v[4], q1 = v[5];
    double x2 = v[6], y2 = v[7], q2 = v[8];
    double a2 = area2[tri];
    long long bx0 = bb[k * 4 + 0], bx1 = bb[k * 4 + 1], by0 = bb[k * 4 + 2], by1 = bb[k * 4 + 3];
    long long bw = bx1 - bx0 + 1;
    long long total = bw * (by1 - by0 + 1);
    // edge (a -> b) direction for the top-left rule
    double d12x = x2 - x1, d12y = y2 - y1, d20x = x0 - x2, d20y = y0 - y2, d01x = x1 - x0, d01y = y1 - y0;
    bool tl12 = (d12y > 0) || (d12y == 0 && d12x < 0);
    bool tl20 = (d20y > 0) || (d20y == 0 && d20x < 0);
    bool tl01 = (d01y > 0) || (d01y == 0 && d01x < 0);
    for (long long p = threadIdx.x; p < total; p += blockDim.x) {
        long long px_i = bx0 + p % bw, py_i = by0 + p / bw;
        double px = (double)px_i, py = (double)py_i;
        double e0 = edge_fn(x1, y1, x2, y2, px, py);
        double e1 = edge_fn(x2, y2, x0, y0, px, py);
        double e2 = edge_fn(x0, y0, x1, y1, px, py);
        bool in = (e0 > 0 || (e0 == 0 && tl12)) && (e1 > 0 || (e1 == 0 && tl20)) && (e2 > 0 || (e2 == 0 && tl01));
        if (!in) continue;
        double q = (e0 * q0 + e1 * q1 + e2 * q2) / a2;
        float f = (float)q;
        if (has_below && !(f < below[py_i * (long long)W + px_i])) continue;   // depth peeling (REQ-032)
        unsigned int u = __float_as_uint(f);
        unsigned int ord = (u & 0x80000000u) ? ~u : (u | 0x80000000u);
        unsigned long long packed = ((unsigned long long)ord << 32) | (unsigned long long)(0xFFFFFFFFu - (unsigned int)tri);
        atomicMax(out + py_i * (long long)W + px_i, packed);
    }
}
"""
_KERNEL = None


def _kernel(cp):
    global _KERNEL
    if _KERNEL is None:
        _KERNEL = cp.RawKernel(_KERNEL_SRC, "raster", options=("--fmad=false",))
    return _KERNEL


@traced("irsim.render.rasterize_gpu")
def rasterize_gpu(tris, W: int, H: int, below: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """GPU raster with the CPU contract (below included); returns host arrays (UF-04-02)."""
    try:
        import cupy as cp
    except Exception as exc:                                   # pragma: no cover - depends on install
        raise BackendError("gpu", "gpu", f"CuPy unavailable: {exc}") from exc
    host = tris.get() if hasattr(tris, "get") else np.asarray(tris)
    t, area2, ok, bx0, bx1, by0, by1 = _prepare(host, W, H)
    key = np.full((H, W), -np.inf, dtype=np.float32)
    tid = np.full((H, W), -1, dtype=np.int32)
    ids = np.nonzero(ok)[0].astype(np.int64)
    if ids.size == 0:
        return key, tid
    bb = np.stack([bx0[ids], bx1[ids], by0[ids], by1[ids]], axis=1).astype(np.int64)
    try:
        d_out = cp.zeros(H * W, dtype=cp.uint64)
        d_below = cp.zeros(1, dtype=cp.float32) if below is None else cp.asarray(
            np.ascontiguousarray(below, dtype=np.float32).reshape(-1))
        _kernel(cp)((int(ids.size),), (256,),
                    (cp.asarray(np.ascontiguousarray(t)), cp.asarray(area2), cp.asarray(ids), cp.asarray(bb),
                     np.int32(ids.size), np.int32(W), d_out, d_below, np.int32(below is not None)))
        packed = d_out.get().reshape(H, W)
    except cp.cuda.memory.OutOfMemoryError as exc:             # pragma: no cover - device dependent
        raise RenderError("gpu_oom", str(exc)) from exc
    except Exception as exc:                                   # pragma: no cover - device dependent
        raise BackendError("gpu", "gpu", f"raster kernel failed: {exc}") from exc
    hit = packed != 0
    ordb = (packed >> np.uint64(32)).astype(np.uint32)
    ubits = np.where(ordb & np.uint32(0x80000000), ordb & np.uint32(0x7FFFFFFF), ~ordb)
    key[hit] = ubits[hit].view(np.float32)
    tid[hit] = (np.uint32(0xFFFFFFFF) - (packed[hit] & np.uint64(0xFFFFFFFF)).astype(np.uint32)).astype(np.int32)
    return key, tid


def rasterize(tris, W: int, H: int, backend_kind: str = "cpu", below: np.ndarray | None = None
              ) -> tuple[np.ndarray, np.ndarray]:
    if below is not None:
        below = np.asarray(below, dtype=np.float32)
        if below.shape != (H, W):
            raise RenderError("bad_below", f"below {below.shape} for a {H} x {W} grid")
    return rasterize_gpu(tris, W, H, below) if backend_kind == "gpu" else rasterize_cpu(tris, W, H, below)


# ------------------------------------------------------------------ UF-04-03
@traced("irsim.render.clip_near_plane")
def clip_near_plane(tris_cam, z_near: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """Keep the part of each camera-frame triangle with z ≥ z_near (Sutherland–Hodgman, one plane)."""
    t = np.asarray(tris_cam, dtype=np.float64).reshape(-1, 3, 3)
    inside = t[:, :, 2] >= z_near
    n_in = inside.sum(axis=1)
    keep = n_in == 3
    out = [t[keep]]
    src = [np.nonzero(keep)[0]]
    for f in np.nonzero((n_in > 0) & (n_in < 3))[0]:
        poly = []
        v = t[f]
        for a in range(3):
            b = (a + 1) % 3
            pa, pb = v[a], v[b]
            ia, ib = inside[f, a], inside[f, b]
            if ia:
                poly.append(pa)
            if ia != ib:
                s = (z_near - pa[2]) / (pb[2] - pa[2])
                p = pa + s * (pb - pa)
                p[2] = z_near
                poly.append(p)
        for k in range(1, len(poly) - 1):
            out.append(np.stack([poly[0], poly[k], poly[k + 1]])[None])
            src.append(np.array([f]))
    tris = np.concatenate(out) if out else np.empty((0, 3, 3))
    return tris.reshape(-1, 3, 3), np.concatenate(src).astype(np.int32)
