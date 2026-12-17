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


def _ahead_blocks(mesh: SceneMesh, p: np.ndarray, w, skip: np.ndarray | None = None):
    """Shared search of occluded_along and pane_crossings.

    Returns (sel, gen): sel are the indices of the points that can have a triangle ahead, sorted by
    grid cell; gen() yields blocks (face [m], k [m]) of mesh face indices and positions in sel such that
    the face lies ahead of the point along w. Positions with skip[k] true when a block starts are left out.
    """
    au, av, w = shadow_axes(w)
    f = mesh.faces
    tu, tv, tq = (_dot(mesh.vertices, x)[f].T for x in (au, av, w))      # [3, F] each
    u0, v0 = tu.min(), tv.min()
    eu, ev = tu.max() - u0, tv.max() - v0
    pu, pv, pq = _dot(p, au), _dot(p, av), _dot(p, w)
    sel = np.nonzero((pu >= u0) & (pu <= u0 + eu) & (pv >= v0) & (pv <= v0 + ev) & (pq < tq.max()))[0]
    if sel.size == 0:
        return sel, lambda: iter(())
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

    def gen():
        s0 = 0
        while s0 < tri.size:
            done = total[s0 - 1] if s0 else 0
            s1 = max(s0 + 1, int(np.searchsorted(total, done + _PAIRS, side="right")))
            c = count[s0:s1]
            t = np.repeat(tri[s0:s1], c)
            k = np.arange(t.size) + np.repeat(first[s0:s1] - (total[s0:s1] - c - done), c)
            s0 = s1
            if skip is not None:
                m = np.nonzero(~skip[k])[0]
                t, k = t[m], k[m]
            m = np.nonzero(qmax[t] > pq[k] + AHEAD_TOL_M)[0]
            t, k = t[m], k[m]
            es: list[np.ndarray] = []
            for ax, ay, dx, dy in edges:
                e = dx[t] * (pv[k] - ay[t]) - dy[t] * (pu[k] - ax[t])
                m = np.nonzero(e >= 0.0)[0]
                t, k, es = t[m], k[m], [x[m] for x in es] + [e[m]]
            q = (es[0] * tq[0][t] + es[1] * tq[1][t] + es[2] * tq[2][t]) / area2[t]
            m = q > pq[k] + AHEAD_TOL_M
            yield keep[t[m]], k[m]
    return sel, gen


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
    hit = np.zeros(p.shape[0], dtype=bool)                 # in sel order; sized for the worst case
    sel, gen = _ahead_blocks(mesh, p, w, hit)
    for _, k in gen():
        hit[k] = True
    out[sel] = hit[:sel.size]
    return out


MAX_PANE_GROUPS = 8


def pane_crossings(mesh: SceneMesh, points, w, group: np.ndarray, n_groups: int) -> tuple[np.ndarray, np.ndarray]:
    """Per point: an opaque face ahead along w (bool [N]) and the pane faces ahead per group (int32 [N, G]).

    group (int [F]): −1 for opaque faces, −2 for faces to skip, else the pane group 0 … G−1. Counting is order-free, so the
    host and the device agree exactly (REQ-033). A point on an edge shared by two pane triangles
    counts both (edges are inclusive so opaque meshes have no gaps); jittered sample points miss
    such edges with probability one.
    """
    p = np.asarray(points, dtype=np.float64).reshape(-1, 3)
    dark = np.zeros(p.shape[0], dtype=bool)
    counts = np.zeros((p.shape[0], n_groups), dtype=np.int32)
    if mesh.n_faces == 0 or p.shape[0] == 0:
        return dark, counts
    group = np.asarray(group, dtype=np.int64)
    d = np.zeros(p.shape[0], dtype=bool)
    c = np.zeros((p.shape[0], n_groups), dtype=np.int32)
    sel, gen = _ahead_blocks(mesh, p, w, d)
    for face, k in gen():
        g = group[face]
        d[k[g == -1]] = True
        m = g >= 0
        np.add.at(c, (k[m], g[m]), 1)
    dark[sel] = d[:sel.size]
    counts[sel] = c[:sel.size]
    return dark, counts


def pane_product(mesh: SceneMesh, points, w, group: np.ndarray, tau_w: np.ndarray) -> np.ndarray:
    """Per point: 0 if an opaque face lies ahead along w, else the product of tau_w[face] over the pane faces
    ahead (float64 [N]); group as in pane_crossings (−1 opaque, −2 skipped). The angle-dependent form of
    transmission(pane_crossings(...)) (REQ-035): each pane face has its own τ for this direction, so the
    product order follows the search and the device may differ in the last bits.
    """
    p = np.asarray(points, dtype=np.float64).reshape(-1, 3)
    out = np.ones(p.shape[0])
    if mesh.n_faces == 0 or p.shape[0] == 0:
        return out
    group = np.asarray(group, dtype=np.int64)
    tau_w = np.asarray(tau_w, dtype=np.float64)
    d = np.zeros(p.shape[0], dtype=bool)
    tr = np.ones(p.shape[0])
    sel, gen = _ahead_blocks(mesh, p, w, d)
    for face, k in gen():
        g = group[face]
        d[k[g == -1]] = True
        m = g >= 0
        np.multiply.at(tr, k[m], tau_w[face[m]])
    tr[:sel.size][d[:sel.size]] = 0.0
    out[sel] = tr[:sel.size]
    return out


def transmission(dark: np.ndarray, counts: np.ndarray, taus) -> np.ndarray:
    """Π_g τ_g^(n_g), 0 where dark: the same multiplications in the same order on host and device."""
    xp = np if isinstance(counts, np.ndarray) else __import__("cupy")
    tr = xp.ones(dark.shape[0])
    for g, tau in enumerate(taus):
        n = counts[:, g]
        for i in range(int(n.max()) if n.size else 0):
            tr = xp.where(n > i, tr * tau, tr)
    tr[dark] = 0.0
    return tr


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

// pane_crossings on the device (REQ-033): per sample point, opaque face ahead (dark) and the number of pane
// faces ahead in each group (gid >= 0). Same tests as occlude_facets; a point stops at its first opaque face.
extern "C" __global__
void cross_facets(const double* __restrict__ px, const double* __restrict__ py, const double* __restrict__ pz,
                  const unsigned char* __restrict__ front, int nfac, int ns,
                  double au0, double au1, double au2, double av0, double av1, double av2,
                  double aw0, double aw1, double aw2, double u0, double u1, double v0, double v1, double qall,
                  const double* __restrict__ T, const double* __restrict__ a2o, const double* __restrict__ qmo,
                  const int* __restrict__ cstart, const int* __restrict__ ctri, double cell, int nu, int nv,
                  double tol, const int* __restrict__ gid, int ng,
                  unsigned char* __restrict__ dark, int* __restrict__ counts)
{
    long long p = (long long)blockDim.x * blockIdx.x + threadIdx.x;
    long long np_ = (long long)nfac * ns;
    if (p >= np_) return;
    int f = (int)(p % nfac);
    if (!front[f]) return;
    double X = px[p], Y = py[p], Z = pz[p];
    double x = X * au0 + Y * au1 + Z * au2;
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
        if ((e0 * g[6] + e1 * g[7] + e2 * g[8]) / a2o[t] > z) {
            int k = gid[t];
            if (k == -1) { dark[p] = 1; return; }
            if (k >= 0) counts[(long long)k * np_ + p] += 1;
        }
    }
}

// pane_product on the device (REQ-035): per sample point the product of the per-face transmittance of the pane
// faces ahead, 0 at the first opaque face; points outside the search keep 1.
extern "C" __global__
void prod_facets(const double* __restrict__ px, const double* __restrict__ py, const double* __restrict__ pz,
                 const unsigned char* __restrict__ front, int nfac, int ns,
                 double au0, double au1, double au2, double av0, double av1, double av2,
                 double aw0, double aw1, double aw2, double u0, double u1, double v0, double v1, double qall,
                 const double* __restrict__ T, const double* __restrict__ a2o, const double* __restrict__ qmo,
                 const int* __restrict__ cstart, const int* __restrict__ ctri, double cell, int nu, int nv,
                 double tol, const int* __restrict__ gid, const double* __restrict__ tauw, double* __restrict__ tr)
{
    long long p = (long long)blockDim.x * blockIdx.x + threadIdx.x;
    long long np_ = (long long)nfac * ns;
    if (p >= np_) return;
    tr[p] = 1.0;
    int f = (int)(p % nfac);
    if (!front[f]) return;
    double X = px[p], Y = py[p], Z = pz[p];
    double x = X * au0 + Y * au1 + Z * au2;
    double y = X * av0 + Y * av1 + Z * av2;
    double q = X * aw0 + Y * aw1 + Z * aw2;
    if (!(x >= u0 && x <= u1 && y >= v0 && y <= v1 && q < qall)) return;
    double z = q + tol;
    int j = max(0, min((int)((x - u0) / cell), nu - 1));
    int i = max(0, min((int)((y - v0) / cell), nv - 1));
    long long c = (long long)i * nu + j;
    double acc = 1.0;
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
        if ((e0 * g[6] + e1 * g[7] + e2 * g[8]) / a2o[t] > z) {
            int k = gid[t];
            if (k == -1) { tr[p] = 0.0; return; }
            if (k >= 0) acc *= tauw[t];
        }
    }
    tr[p] = acc;
}
"""
_MODULE = None
_MAX_ENTRIES = 1 << 26        # (triangle, cell) pairs; the grid coarsens until they fit or is one cell


def _kernels(cp):
    global _MODULE
    if _MODULE is None:
        _MODULE = cp.RawModule(code=_KERNEL_SRC, options=("--fmad=false",))
    return _MODULE.get_function("tri_prep"), _MODULE.get_function("occlude_facets")


def _cross_kernel(cp):
    _kernels(cp)
    return _MODULE.get_function("cross_facets")


def _prod_kernel(cp):
    _kernels(cp)
    return _MODULE.get_function("prod_facets")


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
            b = self._bin_gpu(w)
            s = self.points.shape[1]
            nfac = int(front.size)
            occlude = _kernels(cp)[1]
            dark = cp.zeros(nfac, dtype=cp.int32)
            f64 = np.float64
            occlude(((nfac * s + 255) // 256,), (256,),
                    (self._px, self._py, self._pz, cp.asarray(front.astype(np.uint8)), np.int32(nfac), np.int32(s),
                     *(f64(c) for c in b["axes"]), *(f64(c) for c in b["box"]),
                     b["tri"], b["a2"], b["qmax"], b["cstart"], b["ctri"], f64(b["cell"]), np.int32(b["nu"]),
                     np.int32(b["nv"]), f64(AHEAD_TOL_M), dark))
            return dark.get().astype(np.float64)
        except cp.cuda.memory.OutOfMemoryError as exc:             # pragma: no cover - device dependent
            raise RenderError("gpu_oom", str(exc)) from exc
        except Exception as exc:                                   # pragma: no cover - device dependent
            raise BackendError("gpu", "gpu", f"occlusion kernel failed: {exc}") from exc

    def _bin_gpu(self, w: np.ndarray) -> dict:
        """Triangles projected on the plane ⊥ w and binned on a grid (device arrays), shared by both kernels."""
        import cupy as cp
        au, av, w = shadow_axes(w)
        tu, tv, tq = (cp.ascontiguousarray(_dot(self._v, x)[self._f]) for x in (au, av, w))
        u0, u1, v0, v1, qm = (float(x) for x in cp.stack([tu.min(), tu.max(), tv.min(), tv.max(), tq.max()]).get())
        nf = int(self._f.shape[1])
        prep = _kernels(cp)[0]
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
        return {"axes": (*au, *av, *w), "box": (u0, u1, v0, v1, qm), "tri": tri, "a2": a2, "qmax": qmax,
                "cstart": cstart, "ctri": ctri, "cell": cell, "nu": nu, "nv": nv}


def _coincident_duplicates(mesh: SceneMesh, pane: np.ndarray) -> np.ndarray:
    """Pane faces with the same three corners (within 1 µm, any order or winding) as an earlier pane face."""
    idx = np.nonzero(pane)[0]
    out = np.zeros(mesh.n_faces, dtype=bool)
    if idx.size < 2:
        return out
    corners = np.round(np.asarray(mesh.vertices)[np.asarray(mesh.faces)[idx]] * 1e6).astype(np.int64)   # [P,3,3]
    seen: set = set()
    dup = np.zeros(idx.size, dtype=bool)
    for i, c in enumerate(corners.tolist()):
        key = tuple(sorted(map(tuple, c)))
        dup[i] = key in seen
        seen.add(key)
    out[idx[dup]] = True
    return out


class PaneVisibility(FacetVisibility):
    """Visibility through panes (UF-04-14): opaque faces block, each pane passes τ of the light.

    Per sample point the result is 0 if an opaque face lies ahead, else Π_g τ_g^(n_g) over the pane faces
    ahead (n_g of them with transmittance τ_g; REQ-030 and, for panes behind panes, REQ-033). The facet
    value is the mean over its sample points, summed in sample order on both backends.
    """

    def __init__(self, facets: ThermalFacets, points: np.ndarray, mesh: SceneMesh, tau_face: np.ndarray,
                 backend_kind: str = "cpu", full: FacetVisibility | None = None, tau_at=None):
        tau_face = np.asarray(tau_face, dtype=np.float64).reshape(-1)
        if tau_face.size != mesh.n_faces or np.any(tau_face < 0) or np.any(tau_face > 1):
            raise RenderError("bad_tau_face", f"{tau_face.size} values in [0, 1] expected for {mesh.n_faces} faces")
        self.taus = [float(t) for t in np.unique(tau_face[tau_face > 0])]
        self.tau_at = tau_at            # (faces, cos θ) → τ for angle-dependent panes (REQ-035), None = τ_face
        if len(self.taus) > MAX_PANE_GROUPS and tau_at is None:
            raise RenderError("too_many_pane_groups", f"{len(self.taus)} distinct pane transmittances "
                                                      f"(at most {MAX_PANE_GROUPS})")
        self.group = np.full(mesh.n_faces, -1, dtype=np.int32)
        for g, tau in enumerate(self.taus):
            self.group[tau_face == tau] = g
        self.group[_coincident_duplicates(mesh, tau_face > 0)] = -2      # a pane modelled on both sides counts once
        want_gpu = backend_kind == "gpu" and mesh.n_faces > 0
        if full is not None and full.mesh is mesh and full.gpu == want_gpu:     # share the device copies
            self.facets, self.points, self.mesh, self.gpu = full.facets, full.points, full.mesh, full.gpu
            if self.gpu:
                self._px, self._py, self._pz, self._v, self._f = full._px, full._py, full._pz, full._v, full._f
        else:
            super().__init__(facets, points, mesh, backend_kind)
        if self.gpu:
            import cupy as cp
            self._gid = cp.asarray(self.group)

    def fraction(self, w) -> np.ndarray:
        w = np.asarray(w, dtype=np.float64)
        front = self.facets.normal @ w > 0
        s = self.points.shape[1]
        vis = np.zeros(self.facets.n)
        if not front.any():
            return vis
        if self.tau_at is not None:
            pane = np.flatnonzero(self.group >= 0)
            tau_w = np.zeros(self.mesh.n_faces)
            tau_w[pane] = self.tau_at(pane, np.abs(np.asarray(self.mesh.normal)[pane] @ w))
            if self.gpu:
                tr = self._product_gpu(w, front, tau_w)
            else:
                tr = pane_product(self.mesh, self.points[front].reshape(-1, 3), w, self.group, tau_w).reshape(-1, s)
                acc = tr[:, 0].copy()
                for j in range(1, s):
                    acc += tr[:, j]
                vis[front] = acc / s
                return vis
            acc = tr[0].copy()
            for j in range(1, s):
                acc += tr[j]
            vis = (acc / s).get()
            vis[~front] = 0.0
            return vis
        if self.gpu:
            tr = self._transmission_gpu(w, front)                                # [S, N_f] device
            acc = tr[0].copy()
            for j in range(1, s):
                acc += tr[j]
            vis = (acc / s).get()
            vis[~front] = 0.0
            return vis
        dark, counts = pane_crossings(self.mesh, self.points[front].reshape(-1, 3), w, self.group, len(self.taus))
        tr = transmission(dark, counts, self.taus).reshape(-1, s)
        acc = tr[:, 0].copy()
        for j in range(1, s):
            acc += tr[:, j]
        vis[front] = acc / s
        return vis

    def _product_gpu(self, w: np.ndarray, front: np.ndarray, tau_w: np.ndarray):
        import cupy as cp
        try:
            b = self._bin_gpu(w)
            s, nfac = self.points.shape[1], int(front.size)
            n = nfac * s
            tr = cp.empty(n)
            f64 = np.float64
            _prod_kernel(cp)(((n + 255) // 256,), (256,),
                             (self._px, self._py, self._pz, cp.asarray(front.astype(np.uint8)), np.int32(nfac),
                              np.int32(s), *(f64(c) for c in b["axes"]), *(f64(c) for c in b["box"]),
                              b["tri"], b["a2"], b["qmax"], b["cstart"], b["ctri"], f64(b["cell"]), np.int32(b["nu"]),
                              np.int32(b["nv"]), f64(AHEAD_TOL_M), self._gid, cp.asarray(tau_w), tr))
            return tr.reshape(s, nfac)
        except cp.cuda.memory.OutOfMemoryError as exc:             # pragma: no cover - device dependent
            raise RenderError("gpu_oom", str(exc)) from exc
        except Exception as exc:                                   # pragma: no cover - device dependent
            raise BackendError("gpu", "gpu", f"pane kernel failed: {exc}") from exc

    def _transmission_gpu(self, w: np.ndarray, front: np.ndarray):
        import cupy as cp
        try:
            b = self._bin_gpu(w)
            s, nfac, ng = self.points.shape[1], int(front.size), len(self.taus)
            n = nfac * s
            dark = cp.zeros(n, dtype=cp.uint8)
            counts = cp.zeros(max(ng, 1) * n, dtype=cp.int32)
            f64 = np.float64
            _cross_kernel(cp)(((n + 255) // 256,), (256,),
                              (self._px, self._py, self._pz, cp.asarray(front.astype(np.uint8)), np.int32(nfac),
                               np.int32(s), *(f64(c) for c in b["axes"]), *(f64(c) for c in b["box"]),
                               b["tri"], b["a2"], b["qmax"], b["cstart"], b["ctri"], f64(b["cell"]), np.int32(b["nu"]),
                               np.int32(b["nv"]), f64(AHEAD_TOL_M), self._gid, np.int32(ng), dark, counts))
            tr = transmission(dark.astype(bool), counts.reshape(max(ng, 1), n).T[:, :ng], self.taus)
            return tr.reshape(s, nfac)
        except cp.cuda.memory.OutOfMemoryError as exc:             # pragma: no cover - device dependent
            raise RenderError("gpu_oom", str(exc)) from exc
        except Exception as exc:                                   # pragma: no cover - device dependent
            raise BackendError("gpu", "gpu", f"pane kernel failed: {exc}") from exc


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
