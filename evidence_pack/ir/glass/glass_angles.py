"""Angle dependence of a clear 6 mm soda-lime pane (REQ-034): spectral slab vs irsim's band model.

Usage: python glass_angles.py [out.json]

Exact: the Rubin (1985) n(lambda) formula and k table of glass_bands.py, per wavelength a slab with s- and
p-polarized Fresnel faces and incoherent multiple reflections, internal pass x0^(1/cos theta_t); band value =
plain mean over the band (flat response), as glass_bands.py does at normal incidence.
Band model: irsim.scene.materials.slab_angular with the band-mean n and the normal-incidence band values
(epsilon0, tau0) of data/materials/irsim_environment.yaml glass_window.
Outputs: tau, R and epsilon per angle for both, and the largest differences.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "src")]
import glass_bands as G  # noqa: E402

from irsim.scene.materials import slab_angular  # noqa: E402

ANGLES = [0, 10, 20, 30, 40, 45, 50, 60, 65, 70, 75, 80, 85]
BAND_VALUES = {"sw": (0.239, 0.698), "mw": (0.906, 0.060)}       # (epsilon0, tau0) of glass_window


def fresnel(n, c):
    ct = np.sqrt(np.maximum(0.0, 1.0 - (1.0 - c * c) / (n * n)))
    return ((c - n * ct) / (c + n * ct)) ** 2, ((n * c - ct) / (n * c + ct)) ** 2, ct


def exact(band: str, theta_deg: float, d_m: float = 6e-3):
    lo, hi = G.BANDS[band]
    lam = np.linspace(lo, hi, 801)
    n = 1.5130 - 0.003169 * lam ** 2 + 0.003962 * lam ** -2
    tl, tk = np.array(G.K_TABLE).T
    x0 = np.exp(-4.0 * np.pi * np.interp(lam, tl, tk) * d_m / (lam * 1e-6))
    x0 = np.where(lam > G.LAM_END_UM, 0.0, x0)
    rs, rp, ct = fresnel(n, np.cos(np.radians(theta_deg)))
    x = x0 ** (1.0 / ct)
    tau, refl = 0.0, 0.0
    for r in (rs, rp):
        den = 1.0 - r * r * x * x
        tau = tau + 0.5 * (1.0 - r) ** 2 * x / den
        refl = refl + 0.5 * (r + r * (1.0 - r) ** 2 * x * x / den)
    return float(tau.mean()), float(refl.mean()), float(n.mean())


def main():
    out = {"angles_deg": ANGLES, "bands": {}}
    for band, (eps0, tau0) in BAND_VALUES.items():
        n_band = exact(band, 0.0)[2]
        e_m, t_m = slab_angular(round(n_band, 3), eps0, tau0, np.cos(np.radians(ANGLES)))
        rows = [exact(band, a)[:2] for a in ANGLES]
        b = {"refractive_index": round(n_band, 3),
             "exact": {"tau": [round(r[0], 4) for r in rows], "R": [round(r[1], 4) for r in rows]},
             "model": {"tau": [round(float(x), 4) for x in t_m], "R": [round(float(1 - x - y), 4) for x, y in zip(e_m, t_m)],
                       "eps": [round(float(x), 4) for x in e_m]}}
        b["max_abs_diff"] = {"tau": round(max(abs(a - c) for a, c in zip(b["exact"]["tau"], b["model"]["tau"])), 4),
                             "R": round(max(abs(a - c) for a, c in zip(b["exact"]["R"], b["model"]["R"])), 4)}
        out["bands"][band] = b
    text = json.dumps(out, indent=2)
    print(text)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
