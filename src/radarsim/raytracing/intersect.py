"""UF-10-03 Intersector.query: rays against the scene mesh (any hit or closest hit), CPU and GPU.

Triangle test: ray-aligned shear, edge functions with both signs accepted (two-sided), after Woop, Benthin and Wald
2013. Neighbouring triangles evaluate a shared edge from the same two sheared vertices, so a ray through the edge is
never lost; it may be reported by both triangles (any-hit results do not change, closest takes the lower index). The GPU
kernel is compiled with -fmad=false: a fused multiply-add would break the antisymmetry of the edge functions and the
CPU/GPU agreement.
"""
from __future__ import annotations

import numpy as np

from ..errors import BackendError, RaytracingError
from ..types import SceneMesh
from .bvh import BVH, build_bvh

T_MIN = 1e-6
SLAB_PAD = 1.0 + 4.0 * 2.0 ** -52
CPU_BATCH = 1 << 18
GPU_BATCH = 1 << 22

_SRC = r"""
extern "C" __global__
void rt_query(const double* __restrict__ org, const double* __restrict__ dir, const double tmin,
              const double* __restrict__ tmax, const int* __restrict__ ex_tri, const int* __restrict__ ex_face,
              const int closest, const long long n,
              const double* __restrict__ nmin, const double* __restrict__ nmax, const int* __restrict__ nleft,
              const int* __restrict__ nfirst, const int* __restrict__ ncount, const int* __restrict__ order,
              const double* __restrict__ tv, const int* __restrict__ tface,
              int* __restrict__ out_tri, double* __restrict__ out_t)
{
    const long long r = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (r >= n) return;
    const double o[3] = {org[3 * r], org[3 * r + 1], org[3 * r + 2]};
    const double d[3] = {dir[3 * r], dir[3 * r + 1], dir[3 * r + 2]};
    const double inv[3] = {1.0 / d[0], 1.0 / d[1], 1.0 / d[2]};
    int kz = 0;
    if (fabs(d[1]) > fabs(d[kz])) kz = 1;
    if (fabs(d[2]) > fabs(d[kz])) kz = 2;
    int kx = (kz + 1) %% 3, ky = (kz + 2) %% 3;
    if (d[kz] < 0.0) { const int q = kx; kx = ky; ky = q; }
    const double Sx = d[kx] / d[kz], Sy = d[ky] / d[kz], Sz = 1.0 / d[kz];
    double best = tmax[r];
    int bi = -1;
    const int xt = ex_tri[r], xf = ex_face[r];
    int stack[%(STACK)d];
    int sp = 0;
    stack[sp++] = 0;
    while (sp > 0) {
        const int nd = stack[--sp];
        double tn = tmin, tf = best;
        for (int a = 0; a < 3; ++a) {
            const double t1 = (nmin[3 * nd + a] - o[a]) * inv[a];
            const double t2 = (nmax[3 * nd + a] - o[a]) * inv[a];
            tn = fmax(tn, fmin(t1, t2));
            tf = fmin(tf, fmax(t1, t2) * %(PAD)r);
        }
        if (!(tn <= tf)) continue;
        const int l = nleft[nd];
        if (l >= 0) { stack[sp++] = l + 1; stack[sp++] = l; continue; }
        for (int q = 0; q < ncount[nd]; ++q) {
            const int ti = order[nfirst[nd] + q];
            if (ti == xt || tface[ti] == xf) continue;
            const double* v = tv + 9 * (long long)ti;
            const double az = v[kz] - o[kz], bz = v[3 + kz] - o[kz], cz = v[6 + kz] - o[kz];
            const double ax = (v[kx] - o[kx]) - Sx * az, ay = (v[ky] - o[ky]) - Sy * az;
            const double bx = (v[3 + kx] - o[kx]) - Sx * bz, by = (v[3 + ky] - o[ky]) - Sy * bz;
            const double cx = (v[6 + kx] - o[kx]) - Sx * cz, cy = (v[6 + ky] - o[ky]) - Sy * cz;
            const double U = cx * by - cy * bx, V = ax * cy - ay * cx, W = bx * ay - by * ax;
            if (!((U >= 0.0 && V >= 0.0 && W >= 0.0) || (U <= 0.0 && V <= 0.0 && W <= 0.0))) continue;
            const double det = U + V + W;
            if (det == 0.0) continue;
            const double t = (U * (Sz * az) + V * (Sz * bz) + W * (Sz * cz)) / det;
            if (!(t > tmin)) continue;
            if (t < best || (t == best && bi >= 0 && ti < bi)) { best = t; bi = ti; if (!closest) { sp = 0; break; } }
        }
    }
    out_tri[r] = bi;
    out_t[r] = bi >= 0 ? best : %(INF)s;
}
""" % {"STACK": 66, "PAD": SLAB_PAD, "INF": "(1.0 / 0.0)"}

_KERNEL = None


def _kernel(cp):
    global _KERNEL
    if _KERNEL is None:
        _KERNEL = cp.RawKernel(_SRC, "rt_query", options=("-fmad=false",))
    return _KERNEL


class Intersector:
    """Scene mesh, BVH and backend bound together (host arrays always, device copies on the GPU)."""

    def __init__(self, mesh: SceneMesh, backend, bvh: BVH | None = None):
        self.mesh = mesh
        self.bvh = bvh if bvh is not None else build_bvh(mesh)
        self.backend = backend
        self.xp = backend.xp if backend.kind == "gpu" else np
        self._tv = np.ascontiguousarray(mesh.vertices_m[mesh.triangles])
        self.planar = np.array([f.normal is not None for f in mesh.faces], bool)
        if backend.kind == "gpu":
            cp = self.xp
            b = self.bvh
            try:
                self._dev = [cp.asarray(a) for a in (b.node_min, b.node_max, b.node_left, b.node_first, b.node_count,
                                                     b.tri_order, self._tv.reshape(-1), mesh.tri_face.astype(np.int32))]
                _kernel(cp)
            except Exception as exc:
                raise BackendError("gpu", f"ray tracing setup failed: {exc.__class__.__name__}: {exc}") from exc

    def query(self, origins, dirs, t_max, exclude_tri=None, exclude_face=None, mode: str = "any"):
        """(hit_tri int32 [n], t float64 [n]) on the backend's array module; -1 and inf where nothing is hit.

        Args:
            origins, dirs: float64 [n, 3] (dirs unit).
            t_max: float64 scalar or [n], m; hits need T_MIN < t < t_max.
            exclude_tri, exclude_face: int32 [n], -1 = none.
            mode: "any" | "closest".
        Raises:
            RaytracingError: non-finite rays. BackendError: GPU failure.
        """
        xp = self.xp
        if mode not in ("any", "closest"):
            raise RaytracingError(f"unknown query mode {mode!r}")
        o = xp.ascontiguousarray(xp.asarray(origins, dtype=xp.float64))
        d = xp.ascontiguousarray(xp.asarray(dirs, dtype=xp.float64))
        n = o.shape[0]
        if o.shape != (n, 3) or d.shape != (n, 3):
            raise RaytracingError("ray array shape mismatch")
        if n and not (bool(xp.all(xp.isfinite(o))) and bool(xp.all(xp.isfinite(d)))):
            raise RaytracingError("non-finite ray")
        tm = xp.ascontiguousarray(xp.broadcast_to(xp.asarray(t_max, dtype=xp.float64), (n,)))
        none = None
        if exclude_tri is None or exclude_face is None:
            none = xp.full(n, -1, xp.int32)
        et = none if exclude_tri is None else xp.ascontiguousarray(xp.asarray(exclude_tri, dtype=xp.int32))
        ef = none if exclude_face is None else xp.ascontiguousarray(xp.asarray(exclude_face, dtype=xp.int32))
        if self.backend.kind == "gpu":
            return self._query_gpu(o, d, tm, et, ef, mode == "closest", n)
        hit = np.full(n, -1, np.int32)
        t = np.full(n, np.inf)
        for a in range(0, n, CPU_BATCH):
            s = slice(a, min(n, a + CPU_BATCH))
            hit[s], t[s] = self._query_cpu(o[s], d[s], tm[s], et[s], ef[s], mode == "closest")
        return hit, t

    def _query_gpu(self, o, d, tm, et, ef, closest, n):
        cp = self.xp
        hit = cp.full(n, -1, cp.int32)
        t = cp.full(n, cp.inf)
        ker = _kernel(cp)
        try:
            for a in range(0, n, GPU_BATCH):
                b = min(n, a + GPU_BATCH)
                m = b - a
                ker(((m + 255) // 256,), (256,), (o[a:b], d[a:b], np.float64(T_MIN), tm[a:b], et[a:b], ef[a:b],
                                                  np.int32(closest), np.int64(m), *self._dev, hit[a:b], t[a:b]))
        except Exception as exc:
            raise BackendError("gpu", f"ray query failed: {exc.__class__.__name__}: {exc}") from exc
        return hit, t

    def _query_cpu(self, o, d, tm, et, ef, closest):
        """Breadth-first traversal of (ray, node) pairs; same tests and same selection rule as the kernel."""
        b = self.bvh
        n = o.shape[0]
        rows = np.arange(n)
        kz = np.argmax(np.abs(d), axis=1)
        kx, ky = (kz + 1) % 3, (kz + 2) % 3
        neg = d[rows, kz] < 0.0
        kx, ky = np.where(neg, ky, kx), np.where(neg, kx, ky)
        dz = d[rows, kz]
        Sx, Sy, Sz = d[rows, kx] / dz, d[rows, ky] / dz, 1.0 / dz
        with np.errstate(divide="ignore"):
            inv = 1.0 / d
        best = tm.copy()
        bi = np.full(n, -1, np.int32)
        ray, node = rows, np.zeros(n, np.int64)
        while ray.size:
            with np.errstate(invalid="ignore", over="ignore"):
                t1 = (b.node_min[node] - o[ray]) * inv[ray]
                t2 = (b.node_max[node] - o[ray]) * inv[ray]
                tn = np.fmax(T_MIN, np.fmax.reduce(np.fmin(t1, t2), axis=1))
                tf = np.fmin(best[ray], np.fmin.reduce(np.fmax(t1, t2) * SLAB_PAD, axis=1))
                ok = tn <= tf
            if not closest:
                ok &= bi[ray] < 0
            ray, node = ray[ok], node[ok]
            left = b.node_left[node]
            leaf = left < 0
            if np.any(leaf):
                lr, ln = ray[leaf], node[leaf]
                cnt = b.node_count[ln]
                rep = np.repeat(np.arange(lr.size), cnt)
                start = np.repeat(np.cumsum(cnt) - cnt, cnt)
                tri = b.tri_order[b.node_first[ln][rep] + (np.arange(rep.size) - start)]
                self._leaf(lr[rep], tri, o, kx, ky, kz, Sx, Sy, Sz, et, ef, best, bi)
            ray = np.concatenate([ray[~leaf], ray[~leaf]])
            node = np.concatenate([left[~leaf], left[~leaf] + 1]).astype(np.int64)
        return bi, np.where(bi >= 0, best, np.inf)

    def _leaf(self, ray, tri, o, kx, ky, kz, Sx, Sy, Sz, et, ef, best, bi):
        keep = (tri != et[ray]) & (self.mesh.tri_face[tri] != ef[ray])
        ray, tri = ray[keep], tri[keep]
        if not ray.size:
            return
        v = self._tv[tri] - o[ray][:, None, :]
        q = np.arange(ray.size)
        x, y, z = v[q, :, kx[ray]], v[q, :, ky[ray]], v[q, :, kz[ray]]
        x = x - Sx[ray][:, None] * z
        y = y - Sy[ray][:, None] * z
        U = x[:, 2] * y[:, 1] - y[:, 2] * x[:, 1]
        V = x[:, 0] * y[:, 2] - y[:, 0] * x[:, 2]
        W = x[:, 1] * y[:, 0] - y[:, 1] * x[:, 0]
        det = U + V + W
        z = Sz[ray][:, None] * z
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (U * z[:, 0] + V * z[:, 1] + W * z[:, 2]) / det
        ok = (((U >= 0) & (V >= 0) & (W >= 0)) | ((U <= 0) & (V <= 0) & (W <= 0))) & (det != 0.0) & (t > T_MIN) \
            & (t <= best[ray])
        ray, tri, t = ray[ok], tri[ok], t[ok]
        if not ray.size:
            return
        order = np.lexsort((tri, t, ray))
        ray, tri, t = ray[order], tri[order], t[order]
        first = np.concatenate([[True], ray[1:] != ray[:-1]])
        ray, tri, t = ray[first], tri[first], t[first]
        better = (t < best[ray]) | ((t == best[ray]) & (bi[ray] >= 0) & (tri < bi[ray]))
        ray, tri, t = ray[better], tri[better], t[better]
        best[ray] = t
        bi[ray] = tri
