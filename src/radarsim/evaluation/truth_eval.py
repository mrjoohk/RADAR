"""UF-08-38 measure_truth_consistency (P1-4, REQ-041): beta0 of the simulated image in the truth-map shadow and ground
pixels. Reads product arrays only; does not import the truth-map module (IF-12).

Sidelobe guard (2026-12-16, REQ-041 revision): a shadow pixel is only judged when the sidelobe leakage predicted from
the image itself is more than GUARD_DB below the ground mean; otherwise the shadow there cannot be seen in the image
(for example at the range of a much brighter double-bounce line)."""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from scipy.ndimage import binary_erosion, maximum_filter1d
from scipy.signal import fftconvolve

from ..errors import EvaluationError
from . import _physics as ph
from .metrics import Skipped
from .oracles import window_psf

DB_FLOOR = -200.0
GUARD_DB = 10.0           # the REQ-041 depth: leakage must stay this far below the ground mean
ENV_EXTENT = 32.0         # resolution units computed numerically; beyond, the envelope falls as C / u^2


@lru_cache(maxsize=16)
def _envelope(kind: str, nbar, sll_db):
    """(u [K], sidelobe envelope of the intensity IRF on u >= 0 (peak 1), main-lobe half width, tail constant C,
    integral of the intensity IRF over u) of a processing window; u in resolution units (first null of uniform = 1)."""
    d, p = window_psf(kind, nbar, sll_db, extent=ENV_EXTENT)
    c = d.size // 2
    d, p = d[c:], p[c:] / p[c]
    k = int(np.argmax(p <= 0.0))                          # first null: end of the main lobe
    env = maximum_filter1d(p * p, size=65, mode="nearest")   # local maximum over +-0.5 units: nulls do not hide lobes
    env[:k] = (p * p)[:k]
    tail = d[-64:] ** 2 * env[-64:]
    u = (np.arange(8192) + 0.5) / 8192 - 0.5
    w = ph.window_on_band(kind, u, nbar, sll_db)
    return d, env, float(d[k]), float(tail.max()), float(np.mean(w * w) / np.mean(w) ** 2)


def _env_at(spec: dict, u: np.ndarray):
    d, env, main, c, area = _envelope(spec["kind"], spec.get("nbar"), spec.get("sll_db"))
    u = np.abs(u)
    return np.where(u <= d[-1], np.interp(u, d, env), c / np.maximum(u, d[-1]) ** 2), main, area


def _leakage(lin: np.ndarray, dx: float, dy: float, a: np.ndarray, ground_res_m: float, az_res_m: float,
             windows) -> np.ndarray:
    """Sidelobe leakage of the intensity image: the image convolved with the windows' sidelobe envelope outside the
    main lobe, scaled so that a point target's image predicts its own sidelobes."""
    ny, nx = lin.shape
    ox, oy = np.meshgrid(np.arange(-nx + 1, nx) * dx, np.arange(-ny + 1, ny) * dy)
    ua = (ox * a[0] + oy * a[1]) / az_res_m
    ur = (oy * a[0] - ox * a[1]) / ground_res_m
    ea, ma, aa = _env_at(windows[1], ua)
    er, mr, ar = _env_at(windows[0], ur)
    k = ea * er
    k[(np.abs(ua) < ma) & (np.abs(ur) < mr)] = 0.0
    out = fftconvolve(lin, k, mode="same") * dx * dy / (az_res_m * ground_res_m * aa * ar)
    return np.maximum(out, 0.0)


def _erode(mask: np.ndarray, ry: int, rx: int) -> np.ndarray:
    st = np.ones((2 * ry + 1, 2 * rx + 1), bool)
    return binary_erosion(mask, structure=st, border_value=0)


def _lin(beta0_db: np.ndarray) -> np.ndarray:
    v = np.asarray(beta0_db, np.float64)
    return np.where(v <= DB_FLOOR, 1e-20, 10.0 ** (v / 10.0))


def _mean_db(beta0_db: np.ndarray, m: np.ndarray) -> float:
    return 10.0 * math.log10(float(_lin(np.asarray(beta0_db)[m]).mean()))


def measure_truth_consistency(beta0_db, truth_shadow, truth_layover, truth_material, truth_building, x_m, y_m,
                              ground_res_m: float, az_res_m: float, az_dir=(1.0, 0.0), windows=None,
                              leakage_beta0_db=None) -> dict:
    """{shadow_mean_db, ground_mean_db, depth_db, n_shadow_pixels, n_ground_pixels, n_shadow_sidelobe_excluded}.

    Shadow pixels: shadow = 1, layover = 0, building = 0; ground pixels: material = 1, shadow = layover = 0; both eroded by
    two resolution cells in range and azimuth. az_dir is the horizontal track direction in grid (x, y); the erosion box
    covers the projection of the 2 x 2 resolution-cell rectangle on x and y (heading 0: x = azimuth, y = range).
    windows = (range_window, az_window) dicts {kind, nbar, sll_db} of the processing turns on the sidelobe guard: shadow
    pixels whose predicted leakage is not GUARD_DB below the ground mean are left out (counted in
    n_shadow_sidelobe_excluded). leakage_beta0_db (default beta0_db) is the image the leakage and that ground mean come
    from, so a control run can be judged on the pixels of another run."""
    b = np.asarray(beta0_db)
    maps = [np.asarray(a) for a in (truth_shadow, truth_layover, truth_material, truth_building)]
    if any(a.shape != b.shape for a in maps):
        raise EvaluationError("truth_consistency", "shape mismatch")
    sh, lay, mat, bld = maps
    dx = float(abs(x_m[1] - x_m[0])) if len(x_m) > 1 else 1.0
    dy = float(abs(y_m[1] - y_m[0])) if len(y_m) > 1 else 1.0
    a = np.asarray(az_dir, np.float64)[:2]
    if not (np.all(np.isfinite(a)) and np.linalg.norm(a) > 0):
        raise EvaluationError("truth_consistency", "az_dir must be a finite non-zero horizontal vector")
    ax, ay = np.abs(a / np.linalg.norm(a))
    wx = az_res_m * ax + ground_res_m * ay          # range direction is perpendicular to azimuth
    wy = az_res_m * ay + ground_res_m * ax
    rx = max(1, int(math.ceil(2.0 * wx / dx)))
    ry = max(1, int(math.ceil(2.0 * wy / dy)))
    shadow = _erode((sh == 1) & (lay == 0) & (bld == 0), ry, rx)
    ground = _erode((mat == 1) & (sh == 0) & (lay == 0), ry, rx)
    if not shadow.any():
        raise Skipped("no shadow pixels")
    if not ground.any():
        raise Skipped("no ground pixels")
    excluded = 0
    if windows is not None:
        src = b if leakage_beta0_db is None else np.asarray(leakage_beta0_db)
        if src.shape != b.shape:
            raise EvaluationError("truth_consistency", "leakage image shape mismatch")
        lin = _lin(src)
        leak = _leakage(lin, dx, dy, a / np.linalg.norm(a), ground_res_m, az_res_m, windows)
        keep = shadow & (leak < lin[ground].mean() * 10.0 ** (-GUARD_DB / 10.0))
        excluded = int(shadow.sum() - keep.sum())
        shadow = keep
        if not shadow.any():
            raise Skipped("shadow covered by sidelobes of brighter scatterers")
    s, g = _mean_db(b, shadow), _mean_db(b, ground)
    return {"shadow_mean_db": s, "ground_mean_db": g, "depth_db": g - s, "n_shadow_pixels": int(shadow.sum()),
            "n_ground_pixels": int(ground.sum()), "n_shadow_sidelobe_excluded": excluded}
