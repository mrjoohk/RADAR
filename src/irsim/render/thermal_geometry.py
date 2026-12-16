"""IF-04 P1 thermal-geometry queries.

UF-04-10 sky_view_factors   UF-04-11 lit_fraction   UF-04-14 PaneVisibility

Both ask whether mesh triangles lie ahead of facet sample points along one direction. The
triangles are rasterized at the sample points themselves rather than on a texel grid (an
irregular depth buffer), so the answer does not depend on any map resolution.
"""
from __future__ import annotations

import math

import numpy as np

from radarsim.trace import traced

from ..errors import BackendError, ConfigError, RenderError
from ..types import SceneMesh, SunState, ThermalFacets
from .shadow import shadow_axes

GOLDEN_ANGLE = math.pi * (3.0 - math.sqrt(5.0))
AHEAD_TOL_M = 1e-6            # sample points float 1e-3 m off their facet (UF-05-01)
_PAIRS = 1 << 19              # point–triangle pairs per vectorized block
_MAX_CELLS_SIDE = 2048


def fibonacci_hemisphere(d: int) -> np.ndarray:
    """D directions with z > 0 of equal solid angle 2π/D (z uniform in (0, 1), golden-angle azimuth)."""
    i = np.arange(d)
    z = 1.0 - (i + 0.5) / d
    r = np.sqrt(1.0 - z * z)
    phi = i * GOLDEN_ANGLE
    return np.column_stack([r * np.cos(phi), r * np.sin(phi), z])


def _dot(p, a):
    """p·a written out so the host and the device round identically."""
    return p[..., 0] * a[0] + p[..., 1] * a[1] + p[..., 2] * a[2]


def _cell_size(eu: float, ev: float, n: int) -> float:
    return max(math.sqrt(eu * ev / n), max(eu, ev) / _MAX_CELLS_SIDE, 1e-9)


def occluded_along(mesh: SceneMesh, points, w) -> np.ndarray:
    """True where a triangle lies ahead of the point along the unit direction w → bool [N].

    In the plane (u, v) perpendicular to w, points are bucketed on a grid whose cells only speed
    up the search. Each triangle visits the points in its bounding box, keeps those inside its
    edges (shared edges count for both triangles, so there are no gaps) and compares depth q = w·P.
    """
    p = np.asarray(points, dtype=np.float64).reshape(-1, 3)
    out = np.zeros(p.shape[0], dtype=bool)
    if mesh.n_faces == 0 or p.shape[0] == 0:
        return out
    au, av, w = shadow_axes(w)
    f = mesh.faces
    tu, tv, tq = (_dot(mesh.vertices, x)[f].T for x in (au, av, w))      # [3, F] each
    u0, v0 = tu.min(), tv.min()
    eu, ev = tu.max() - u0, tv.max() - v0
    pu, pv, pq = _dot(p, au), _dot(p, av), _dot(p, w)
    sel = np.nonzero((pu >= u0) & (pu <= u0 + eu) & (pv >= v0) & (pv <= v0 + ev) & (pq < tq.max()))[0]
    if sel.size == 0:
        return out
    cell = _cell_size(eu, ev, sel.size)
    nu, nv = int(eu / cell) + 1, int(ev / cell) + 1

    def col(x):
        return np.clip(((x - u0) / cell).astype(np.int64), 0, nu - 1)

    def row(y):
        return np.clip(((y - v0) / cell).astype(np.int64), 0, nv - 1)

    code = row(pv[sel]) * nu + col(pu[sel])
    start = np.concatenate([[0], np.cumsum(np.bincount(code, minlength=nu * nv))])
    sel = sel[np.argsort(code, kind="stable")]
    pu, pv, pq = pu[sel], pv[sel], pq[sel]
    hit = np.zeros(sel.size, dtype=bool)
    area2 = (tu[1] - tu[0]) * (tv[2] - tv[0]) - (tv[1] - tv[0]) * (tu[2] - tu[0])
    qmax = tq.max(axis=0)
    # nearest to the light first, so later blocks skip points already known to be dark;
    # edge-on triangles cover no point; vertices reordered so every triangle is counter-clockwise
    keep = np.argsort(-qmax, kind="stable")
    keep = keep[area2[keep] != 0.0]
    tu, tv, tq, area2, qmax = tu[:, keep], tv[:, keep], tq[:, keep], area2[keep], qmax[keep]
    cw = area2 < 0
    for x in (tu, tv, tq):
        x[1, cw], x[2, cw] = x[2, cw], x[1, cw]
    area2 = np.abs(area2)
    j0, j1, i0, i1 = col(tu.min(0)), col(tu.max(0)), row(tv.min(0)), row(tv.max(0))
    edges = [(tu[a], tv[a], tu[b] - tu[a], tv[b] - tv[a]) for a, b in ((1, 2), (2, 0), (0, 1))]
    # one run of consecutive sorted points per (triangle, grid row)
    n_rows = i1 - i0 + 1
    tri = np.repeat(np.arange(n_rows.size), n_rows)
    r = np.arange(tri.size) - np.repeat(np.cumsum(n_rows) - n_rows, n_rows) + i0[tri]
    first = start[r * nu + j0[tri]]
    count = start[r * nu + j1[tri] + 1] - first
    used = count > 0
    tri, first, count = tri[used], first[used], count[used]
    total = np.cumsum(count)
    s0 = 0
    while s0 < tri.size:
        done = total[s0 - 1] if s0 else 0
        s1 = max(s0 + 1, int(np.searchsorted(total, done + _PAIRS, side="right")))
        c = count[s0:s1]
        t = np.repeat(tri[s0:s1], c)
        k = np.arange(t.size) + np.repeat(first[s0:s1] - (total[s0:s1] - c - done), c)
        s0 = s1
        m = np.nonzero(~hit[k])[0]
        t, k = t[m], k[m]
        m = np.nonzero(qmax[t] > pq[k] + AHEAD_TOL_M)[0]
        t, k = t[m], k[m]
        es: list[np.ndarray] = []
        for ax, ay, dx, dy in edges:
            e = dx[t] * (pv[k] - ay[t]) - dy[t] * (pu[k] - ax[t])
            m = np.nonzero(e >= 0.0)[0]
            t, k, es = t[m], k[m], [x[m] for x in es] + [e[m]]
        q = (es[0] * tq[0][t] + es[1] * tq[1][t] + es[2] * tq[2][t]) / area2[t]
        hit[k[q > pq[k] + AHEAD_TOL_M]] = True
    out[sel] = hit
    return out


_KERNEL_SRC = r"""
// GPU form of occluded_along: the same point-in-triangle and depth tests, point-major. The triangles are
// binned on a grid in the plane perpendicular to w; each sample point tests the triangles of its cell and
// stops at the first one ahead of it. A point is dark if any triangle is ahead, so the order of the tests
// cannot change the answer.
extern "C" __global__
void tri_prep(const double* __restrict__ tu, const double* __restrict__ tv, const double* __restrict__ tq,
              int nf, double u0, double v0, double cell, int nu, int nv,
              double* __restrict__ T, double* __restrict__ a2o, double* __restrict__ qmo, int* __restrict__ box)
{
    int f = blockDim.x * blockIdx.x + threadIdx.x;
    if (f >= nf) return;
    double x0 = tu[f], x1 = tu[f + nf], x2 = tu[f + 2 * nf];
    double y0 = tv[f], y1 = tv[f + nf], y2 = tv[f + 2 * nf];
    double q0 = tq[f], q1 = tq[f + nf], q2 = tq[f + 2 * nf];
    double a2 = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0);
    if (a2 == 0.0) { box[4 * f] = 1; box[4 * f + 1] = 0; box[4 * f + 2] = 1; box[4 * f + 3] = 0; return; }
    if (a2 < 0.0) {
        double s;
        s = x1; x1 = x2; x2 = s;  s = y1; y1 = y2; y2 = s;  s = q1; q1 = q2; q2 = s;
        a2 = -a2;
    }
    T[9 * f] = x0; T[9 * f + 1] = x1; T[9 * f + 2] = x2;
    T[9 * f + 3] = y0; T[9 * f + 4] = y1; T[9 * f + 5] = y2;
    T[9 * f + 6] = q0; T[9 * f + 7] = q1; T[9 * f + 8] = q2;
    a2o[f] = a2;
    qmo[f] = fmax(q0, fmax(q1, q2));
    int j0 = (int)((fmin(x0, fmin(x1, x2)) - u0) / cell), j1 = (int)((fmax(x0, fmax(x1, x2)) - u0) / cell);
    int i0 = (int)((fmin(y0, fmin(y1, y2)) - v0) / cell), i1 = (int)((fmax(y0, fmax(y1, y2)) - v0) / cell);
    box[4 * f] = max(0, min(j0, nu - 1)); box[4 * f + 1] = max(0, min(j1, nu - 1));
    box[4 * f + 2] = max(0, min(i0, nv - 1)); box[4 * f + 3] = max(0, min(i1, nv - 1));
}

extern "C" __global__
void occlude_facets(const double* __restrict__ px, const double* __restrict__ py, const double* __restrict__ pz,
                    const unsigned char* __restrict__ front, int nfac, int ns,
                    double au0, double au1, double au2, double av0, double av1, double av2,
                    double aw0, double aw1, double aw2, double u0, double u1, double v0, double v1, double qall,
                    const double* __restrict__ T, const double* __restrict__ a2o, const double* __restrict__ qmo,
                    const int* __restrict__ cstart, const int* __restrict__ ctri, double cell, int nu, int nv,
                    double tol, int* __restrict__ dark)
{
    // one thread per sample point; points are stored sample-major ([S][N_f]) so neighbouring threads read
    // neighbours; a dark point adds one to its facet
    long long p = (long long)blockDim.x * blockIdx.x + threadIdx.x;
    if (p >= (long long)nfac * ns) return;
    int f = (int)(p % nfac);
    if (!front[f]) return;
    {
        {
            double X = px[p], Y = py[p], Z = pz[p];
            double x = X * au0 + Y * au1 + Z * au2;      // the same sums as _dot on the host
            double y = X * av0 + Y * av1 + Z * av2;
            double q = X * aw0 + Y * aw1 + Z * aw2;
            if (!(x >= u0 && x <= u1 && y >= v0 && y <= v1 && q < qall)) return;
            double z = q + tol;
            int j = max(0, min((int)((x - u0) / cell), nu - 1));
            int i = max(0, min((int)((y - v0) / cell), nv - 1));
            long long c = (long long)i * nu + j;
            for (int e = cstart[c]; e < cstart[c + 1]; ++e) {
                int t = ctri[e];
                if (!(qmo[t] > z)) continue;
                const double* g = T + 9 * (long long)t;
                double x0 = g[0], x1 = g[1], x2 = g[2], y0 = g[3], y1 = g[4], y2 = g[5];
                double e0 = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1);
                if (!(e0 >= 0.0)) continue;
                double e1 = (x0 - x2) * (y - y2) - (y0 - y2) * (x - x2);
                if (!(e1 >= 0.0)) continue;
                double e2 = (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0);
                if (!(e2 >= 0.0)) continue;
                if ((e0 * g[6] + e1 * g[7] + e2 * g[8]) / a2o[t] > z) { atomicAdd(dark + f, 1); return; }
            }
        }
    }
}
"""
_MODULE = None
_MAX_ENTRIES = 1 << 26        # (triangle, cell) pairs; the grid coarsens until they fit or is one cell


def _kernels(cp):
    global _MODULE
    if _MODULE is None:
        _MODULE = cp.RawModule(code=_KERNEL_SRC, options=("--fmad=false",))
    return _MODULE.get_function("tri_prep"), _MODULE.get_function("occlude_facets")


class _FaceSet:
    """The occluding part of a mesh: its vertices and a subset of its faces."""

    def __init__(self, mesh: SceneMesh, faces: np.ndarray):
        self.vertices = mesh.vertices
        self.faces = mesh.faces[np.asarray(faces, dtype=bool)]
        self.n_faces = int(self.faces.shape[0])


class FacetVisibility:
    """Share of each facet's sample points with a free view along a direction.

    Build once per run: the GPU backend keeps the points and the mesh on the device. Both
    backends evaluate the same expressions in the same order and return identical fractions.
    faces (bool [F]) limits the occluders to those mesh faces.
    """

    def __init__(self, facets: ThermalFacets, points: np.ndarray, mesh: SceneMesh, backend_kind: str = "cpu",
                 faces: np.ndarray | None = None):
        if faces is not None:
            mesh = _FaceSet(mesh, faces)
        self.facets, self.points, self.mesh = facets, np.asarray(points, dtype=np.float64), mesh
        self.gpu = backend_kind == "gpu" and mesh.n_faces > 0
        if self.gpu:
            import cupy as cp
            pts = self.points.reshape(facets.n, -1, 3)                       # [N_f, S, 3] -> 3 x [S, N_f]
            self._px, self._py, self._pz = (cp.asarray(np.ascontiguousarray(pts[:, :, k].T)) for k in range(3))
            self._v = cp.asarray(mesh.vertices)
            self._f = cp.asarray(np.asarray(mesh.faces, dtype=np.int64).T)

    def fraction(self, w) -> np.ndarray:
        """float64 [N_f]; 0 for facets turned away from w."""
        w = np.asarray(w, dtype=np.float64)
        front = self.facets.normal @ w > 0
        s = self.points.shape[1]
        vis = np.zeros(self.facets.n)
        if not front.any():
            return vis
        if self.gpu:
            vis = 1.0 - self._occluded_count_gpu(w, front) / s
            vis[~front] = 0.0
        else:
            vis[front] = 1.0 - occluded_along(self.mesh, self.points[front].reshape(-1, 3), w).reshape(-1, s).sum(axis=1) / s
        return vis

    def _occluded_count_gpu(self, w: np.ndarray, front: np.ndarray) -> np.ndarray:
        import cupy as cp
        try:
            au, av, w = shadow_axes(w)
            tu, tv, tq = (cp.ascontiguousarray(_dot(self._v, x)[self._f]) for x in (au, av, w))
            u0, u1, v0, v1, qm = (float(x) for x in cp.stack([tu.min(), tu.max(), tv.min(), tv.max(), tq.max()]).get())
            s = self.points.shape[1]
            nfac = int(front.size)
            nf = int(self._f.shape[1])
            prep, occlude = _kernels(cp)
            tri = cp.empty(9 * nf)
            a2, qmax = cp.empty(nf), cp.empty(nf)
            box = cp.empty(4 * nf, dtype=cp.int32)
            cell = _cell_size(u1 - u0, v1 - v0, nf)
            while True:                                   # bin the triangles; coarsen if the bins overflow
                nu, nv = int((u1 - u0) / cell) + 1, int((v1 - v0) / cell) + 1
                prep(((nf + 127) // 128,), (128,), (tu, tv, tq, np.int32(nf), np.float64(u0), np.float64(v0),
                                                    np.float64(cell), np.int32(nu), np.int32(nv), tri, a2, qmax, box))
                b = box.reshape(nf, 4).astype(cp.int64)
                wide, high = cp.maximum(b[:, 1] - b[:, 0] + 1, 0), cp.maximum(b[:, 3] - b[:, 2] + 1, 0)
                count = wide * high
                total = int(count.sum())
                if total <= _MAX_ENTRIES or (nu == 1 and nv == 1):  # one cell: every triangle once
                    break
                cell *= 2.0
            ids = cp.repeat(cp.arange(nf, dtype=cp.int64), count)
            local = cp.arange(total, dtype=cp.int64) - cp.repeat(cp.cumsum(count) - count, count)
            wd = cp.maximum(wide[ids], 1)
            code = (b[ids, 2] + local // wd) * nu + b[ids, 0] + local % wd
            order = cp.argsort(code)
            ctri = ids[order].astype(cp.int32)
            cstart = cp.searchsorted(code[order], cp.arange(nu * nv + 1, dtype=cp.int64)).astype(cp.int32)
            dark = cp.zeros(nfac, dtype=cp.int32)
            f64 = np.float64
            occlude(((nfac * s + 255) // 256,), (256,),
                    (self._px, self._py, self._pz, cp.asarray(front.astype(np.uint8)), np.int32(nfac), np.int32(s),
                     *(f64(c) for c in (*au, *av, *w)), f64(u0), f64(u1), f64(v0), f64(v1), f64(qm),
                     tri, a2, qmax, cstart, ctri, f64(cell), np.int32(nu), np.int32(nv), f64(AHEAD_TOL_M), dark))
            return dark.get().astype(np.float64)
        except cp.cuda.memory.OutOfMemoryError as exc:             # pragma: no cover - device dependent
            raise RenderError("gpu_oom", str(exc)) from exc
        except Exception as exc:                                   # pragma: no cover - device dependent
            raise BackendError("gpu", "gpu", f"occlusion kernel failed: {exc}") from exc


class PaneVisibility:
    """Visibility through panes (UF-04-14): opaque faces block, a pane passes τ of the light (REQ-030).

    With the pane groups g_1 … g_K (one per distinct τ) and V_k the free share when the opaque faces and
    g_1 … g_k block (V_0: opaque only, V_K: all faces), the result is V_K + Σ_k τ_k·(V_{k−1} − V_k). A
    point behind a pane counts once, with the τ of the first group in that order that covers it (A19).
    """

    def __init__(self, facets: ThermalFacets, points: np.ndarray, mesh: SceneMesh, tau_face: np.ndarray,
                 backend_kind: str = "cpu", full: FacetVisibility | None = None):
        tau_face = np.asarray(tau_face, dtype=np.float64).reshape(-1)
        if tau_face.size != mesh.n_faces or np.any(tau_face < 0) or np.any(tau_face > 1):
            raise RenderError("bad_tau_face", f"{tau_face.size} values in [0, 1] expected for {mesh.n_faces} faces")
        self.taus = [float(t) for t in np.unique(tau_face[tau_face > 0])]
        blocking = tau_face == 0
        self.levels = [FacetVisibility(facets, points, mesh, backend_kind, faces=blocking.copy())]
        for k, tau in enumerate(self.taus):
            blocking = blocking | (tau_face == tau)
            last = k == len(self.taus) - 1
            self.levels.append(full if (last and full is not None)
                               else FacetVisibility(facets, points, mesh, backend_kind, faces=blocking.copy()))

    def fraction(self, w) -> np.ndarray:
        v = [lv.fraction(w) for lv in self.levels]
        out = v[-1].copy()
        for k, tau in enumerate(self.taus):
            out += tau * (v[k] - v[k + 1])
        return out


@traced("irsim.render.sky_view_factors", assumptions=("A12",))
def sky_view_factors(facets: ThermalFacets, points: np.ndarray, mesh: SceneMesh, n_dirs: int,
                     visibility: FacetVisibility | PaneVisibility | None = None) -> np.ndarray:
    """V = (1/π)·Σ_d vis̄_d·max(0, n·ω_d)·2π/D per facet; far-ground facets are 1 (UF-04-10)."""
    if n_dirs < 64:
        raise ConfigError("thermal.svf_directions", "out_of_range", f"{n_dirs} < 64", n_dirs)
    vis = visibility or FacetVisibility(facets, points, mesh)
    acc = np.zeros(facets.n)
    for w in fibonacci_hemisphere(n_dirs):
        acc += vis.fraction(w) * np.maximum(0.0, facets.normal @ w)
    v = np.clip(acc * (2.0 / n_dirs), 0.0, 1.0)
    v[facets.kind == 2] = 1.0
    return v


@traced("irsim.render.lit_fraction")
def lit_fraction(facets: ThermalFacets, points: np.ndarray, mesh: SceneMesh, sun: SunState,
                 visibility: FacetVisibility | PaneVisibility | None = None) -> np.ndarray:
    """Fraction of a facet's sample points that see the sun (0 below the horizon; far ground 1) (UF-04-11)."""
    if sun.below_horizon:
        return np.zeros(facets.n, dtype=np.float32)
    lit = (visibility or FacetVisibility(facets, points, mesh)).fraction(sun.dir_enu)
    lit[facets.kind == 2] = 1.0
    return lit.astype(np.float32)
