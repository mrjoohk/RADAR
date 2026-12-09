"""UF-07-01 planck_radiance (chain side).

The evaluation package has its own independent Planck integral (UF-10-01); it must not
import this module.
"""
from __future__ import annotations

import numpy as np

from radarsim.trace import traced

from ..constants import C_LIGHT, H_PLANCK, K_BOLTZMANN
from ..errors import RadiometryError

C1 = 2.0 * H_PLANCK * C_LIGHT ** 2          # W·m²/sr
C2 = H_PLANCK * C_LIGHT / K_BOLTZMANN       # m·K
_X_MAX = 700.0


@traced("irsim.radiometry.planck_radiance")
def planck_radiance(lam_m, t_k, xp=np):
    """Spectral radiance B_λ(λ, T) in W/(m²·sr·m) (UF-07-01).

    Args:
        lam_m: wavelengths, float64 [L] > 0, m.
        t_k: temperatures, float64 [N] > 0, K.
        xp: array module (numpy or cupy).
    Returns:
        float64 [N, L] ≥ 0. Terms with x = c₂/(λT) > 700 are 0 (value < 1e-300).
    Raises:
        RadiometryError("bad_temperature"): T ≤ 0 or non-finite.
        RadiometryError("bad_wavelength"): λ ≤ 0 or non-finite.
    """
    lam = xp.asarray(lam_m, dtype=xp.float64)
    t = xp.asarray(t_k, dtype=xp.float64).reshape(-1)
    if lam.ndim != 1 or lam.size == 0 or bool(xp.any(~xp.isfinite(lam))) or bool(xp.any(lam <= 0)):
        raise RadiometryError("bad_wavelength", "wavelengths must be finite and > 0")
    if t.size and (bool(xp.any(~xp.isfinite(t))) or bool(xp.any(t <= 0))):
        raise RadiometryError("bad_temperature", "temperatures must be finite and > 0")
    x = C2 / (lam[None, :] * t[:, None])
    big = x > _X_MAX
    xs = xp.where(big, 1.0, x)
    b = C1 / lam[None, :] ** 5 / xp.expm1(xs)
    return xp.where(big, 0.0, b)
