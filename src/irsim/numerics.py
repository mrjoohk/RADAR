"""Small numeric helpers shared by chain modules (not imported by irsim.evaluation)."""
from __future__ import annotations

import numpy as np


def array_module(a):
    """cupy for a CuPy array, else numpy (cupy is imported only when such an array exists)."""
    if type(a).__module__.split(".")[0] == "cupy":
        import cupy
        return cupy
    return np


def interp_knots(x: np.ndarray, xp: np.ndarray, fp: np.ndarray) -> np.ndarray:
    """np.interp, with query points that equal a knot (relative 1e-12) taking the knot value exactly."""
    out = np.interp(x, xp, fp)
    j = np.clip(np.searchsorted(xp, x), 0, xp.size - 1)
    for cand in (j, np.clip(j - 1, 0, xp.size - 1)):
        hit = np.abs(xp[cand] - x) <= 1e-12 * np.abs(x)
        out[hit] = fp[cand[hit]]
    return out


def interp_last_axis(x: np.ndarray, xp: np.ndarray, fp: np.ndarray) -> np.ndarray:
    """interp_knots along the last axis of fp [..., T] → [..., len(x)]."""
    flat = fp.reshape(-1, fp.shape[-1])
    out = np.stack([interp_knots(x, xp, row) for row in flat]) if flat.shape[0] else np.empty((0, x.size))
    return out.reshape(fp.shape[:-1] + (x.size,))


def interp_rows(x: np.ndarray, table: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Linear interpolation of table [T, L] on increasing x [T] at q [N] (clamped) → [N, L]."""
    q = np.clip(np.asarray(q, dtype=np.float64), x[0], x[-1])
    i = np.clip(np.searchsorted(x, q, side="right") - 1, 0, x.size - 2)
    w = ((q - x[i]) / (x[i + 1] - x[i]))[:, None]
    return table[i] * (1.0 - w) + table[i + 1] * w
