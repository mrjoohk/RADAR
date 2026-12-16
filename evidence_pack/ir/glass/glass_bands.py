"""Band-averaged transmittance, absorptance and reflectance of a clear soda-lime glass pane.

Source: M. Rubin, "Optical properties of soda lime silica glasses", Sol. Energy Mater. 12,
275-288 (1985), clear window glass, as tabulated on refractiveindex.info
(database/data/glass/misc/soda-lime/nk/Rubin-clear.yml): n from the fitted formula
n = 1.5130 - 0.003169 lambda^2 + 0.003962 lambda^-2, k tabulated, 0.31-4.6 um.

Slab at normal incidence with incoherent multiple reflections (thickness d, single-surface
Fresnel reflectance R = ((n-1)/(n+1))^2, internal transmission x = exp(-4 pi k d / lambda)):
    T = (1-R)^2 x / (1 - R^2 x^2)
    Rs = R + R (1-R)^2 x^2 / (1 - R^2 x^2)
    A = 1 - T - Rs
Band value = plain mean over a uniform wavelength grid inside the band (flat response).
Beyond 4.6 um (the end of the k table) the pane is taken as opaque: T = 0, A = 1 - R.

Usage: python glass_bands.py [thickness_mm] [out.json]
"""
from __future__ import annotations

import json
import sys

import numpy as np

K_TABLE = [  # (lambda um, k), verbatim from the source rows used here
    (0.85, 3.150e-6), (0.86, 3.274e-6), (0.87, 3.394e-6), (0.88, 3.510e-6), (0.89, 3.621e-6),
    (0.90, 3.727e-6), (0.91, 3.817e-6), (0.92, 3.906e-6), (0.93, 3.995e-6), (0.94, 4.083e-6),
    (0.95, 4.170e-6), (0.96, 4.261e-6), (0.97, 4.349e-6), (0.98, 4.433e-6), (0.99, 4.514e-6),
    (1.00, 4.591e-6), (1.10, 5.111e-6), (1.20, 5.374e-6), (1.30, 5.353e-6), (1.40, 4.939e-6),
    (1.50, 4.234e-6), (1.60, 3.675e-6), (1.70, 3.656e-6), (1.80, 3.920e-6), (1.90, 4.190e-6),
    (2.00, 4.423e-6), (2.10, 4.476e-6), (2.20, 5.373e-6), (2.30, 5.082e-6), (2.40, 5.372e-6),
    (2.50, 6.324e-6), (2.60, 6.883e-6), (2.70, 1.020e-5), (2.80, 6.495e-5), (2.90, 7.931e-5),
    (3.00, 7.432e-5), (3.10, 7.424e-5), (3.20, 8.187e-5), (3.30, 9.341e-5), (3.40, 9.958e-5),
    (3.50, 1.065e-4), (3.60, 1.073e-4), (3.70, 1.049e-4), (3.80, 1.029e-4), (3.90, 1.033e-4),
    (4.00, 1.060e-4), (4.10, 1.222e-4), (4.20, 1.435e-4), (4.30, 1.781e-4), (4.40, 2.247e-4),
    (4.50, 2.978e-4), (4.60, 7.437e-4),
]
BANDS = {"sw": (0.9, 1.7), "mw": (3.7, 4.8)}      # irsim preset bands (src/irsim/config/presets.py)
LAM_END_UM = 4.6


def pane(lam_um: np.ndarray, d_m: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    tl, tk = np.array(K_TABLE).T
    n = 1.5130 - 0.003169 * lam_um ** 2 + 0.003962 * lam_um ** -2
    r = ((n - 1.0) / (n + 1.0)) ** 2
    k = np.interp(lam_um, tl, tk)
    x = np.exp(-4.0 * np.pi * k * d_m / (lam_um * 1e-6))
    x = np.where(lam_um > LAM_END_UM, 0.0, x)
    den = 1.0 - r * r * x * x
    t = (1.0 - r) ** 2 * x / den
    rs = r + r * (1.0 - r) ** 2 * x * x / den
    return t, rs, 1.0 - t - rs


def bands(d_mm: float, n: int = 801) -> dict:
    out = {}
    for b, (lo, hi) in BANDS.items():
        lam = np.linspace(lo, hi, n)
        t, rs, a = pane(lam, d_mm * 1e-3)
        out[b] = {"transmittance": round(float(t.mean()), 3), "reflectance": round(float(rs.mean()), 3),
                  "absorptance": round(float(a.mean()), 3),
                  "transmittance_min_max": [round(float(t.min()), 3), round(float(t.max()), 3)]}
    return out


if __name__ == "__main__":
    d = float(sys.argv[1]) if len(sys.argv) > 1 else 6.0
    res = {"thickness_mm": d, "bands": bands(d), "thickness_sensitivity": {str(x): bands(x) for x in (3.0, 4.0, 10.0)}}
    text = json.dumps(res, indent=2)
    print(text)
    if len(sys.argv) > 2:
        open(sys.argv[2], "w", encoding="utf-8", newline="\n").write(text + "\n")
