"""UF-04-17 canopy_attenuation: two-way extinction of a canopy layer on one line of sight (REQ-044, P1-A39)."""
from __future__ import annotations

import numpy as np

from ..errors import SignalError


def canopy_attenuation(depth_m, layer_normal, kappa_np_per_m, los_unit, xp=np):
    """Power factor exp(-2 kappa d / (n . los)) of rows under or inside a canopy (UF-04-17).

    Args:
        depth_m: float64 [n] >= 0, perpendicular distance from the row to the layer top (0: no canopy).
        layer_normal: float64 [n, 3] unit normals of the layer top.
        kappa_np_per_m: float64 [n] >= 0, one-way power extinction.
        los_unit: float64 [..., n, 3] unit, scatterer -> radar (one or more pulses).
        xp: array module.
    Returns:
        float64 [..., n] in [0, 1]; exactly 1 where depth is 0, 0 where n . los <= 0.
    Raises:
        SignalError: shape mismatch, negative or non-finite depth or kappa.
    """
    d = xp.asarray(depth_m, dtype=xp.float64)
    nrm = xp.asarray(layer_normal, dtype=xp.float64)
    kap = xp.asarray(kappa_np_per_m, dtype=xp.float64)
    los = xp.asarray(los_unit, dtype=xp.float64)
    n = d.shape[0] if d.ndim == 1 else -1
    if nrm.shape != (n, 3) or kap.shape != (n,) or los.shape[-2:] != (n, 3):
        raise SignalError("canopy attenuation shape mismatch")
    if n and (not bool(xp.all(xp.isfinite(d))) or not bool(xp.all(xp.isfinite(kap)))
              or bool(xp.any(d < 0.0)) or bool(xp.any(kap < 0.0))):
        raise SignalError("canopy depth and extinction must be finite and >= 0")
    c = xp.sum(los * nrm, axis=-1)
    tau = 2.0 * kap * d
    out = xp.where(c > 0.0, xp.exp(-tau / xp.where(c > 0.0, c, 1.0)), 0.0)
    return xp.where(d == 0.0, 1.0, out)
