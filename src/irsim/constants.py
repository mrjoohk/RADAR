"""Physical constants and reference sets (rd/ir/assumptions_and_constraints.md 공통 정의)."""
from __future__ import annotations

H_PLANCK = 6.62607015e-34       # J·s
C_LIGHT = 299_792_458.0         # m/s
K_BOLTZMANN = 1.380649e-23      # J/K
SIGMA_SB = 5.670374419e-8       # W/(m²·K⁴)
T_SUN_K = 5772.0                # K, solar effective temperature
R_SUN_M = 6.957e8               # m
AU_M = 1.495978707e11           # m

# BANDS: band label → allowed response range [m]
BANDS = {
    "SW": (0.9e-6, 2.5e-6),
    "MW": (3.0e-6, 5.5e-6),
    "LW": (7.0e-6, 14.0e-6),
}

# Memory pre-checks (REQ-001/REQ-006, assumptions §Boundary Conditions)
MAX_SAMPLE_GRID = 6.0e7
MAX_SAMPLE_SIDE = 16384

# View check: rays steeper than this zenith are rejected as near-horizon (UF-01-05)
MAX_VIEW_ZENITH_DEG = 89.9

# Up-reference selection threshold |f·u| (UF-03-04)
UP_REF_MAX_DOT = 0.99
