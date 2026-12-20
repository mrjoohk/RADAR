"""Clouds in the image sky: how much the weather's cloud cover would add to the LWIR window sky.

Usage: python cloud_sky.py <out.json>

The homogeneous atmosphere makes a clear image sky, while the thermal model's sky long-wave (POWER all-sky) has
the clouds in it (thermal_sky_lw.md). Kimball, Idso & Aase 1982, as simplified in Flerchinger et al. 2009
(Table 2 and sec. 2.4: one cloud layer of fractional cover c, emissivity 1, temperature T_c = T_air - 11 K):
    L_d = L_clr + tau8 c f8 sigma T_c^4,  tau8 = 1 - eps8z (1.4 - 0.4 eps8z),
    eps8z = 0.24 + 2.98e-6 e^2 exp(3000/T) (e in kPa),  f8 = -0.6732 + 0.6240e-2 T_c - 0.9140e-5 T_c^2.
The cloud adds through the 8-14 um window only, seen through the clear air below it. Per wavelength, with the
model's own columns (hemispheric_conversion.py: water over 2 km, CO2 over 8 km, aerosol) and its diffusivity:
    dE_sky(lam) = pi c eps_c exp(-1.66 tau(lam)) B(lam, T_c)
At each diurnal demo frame (weather interpolated to the frame time, as the other scripts):
    cloud_pct, c                     POWER CLOUD_AMT
    power_cloud_lw                   POWER all-sky minus clear-sky long-wave (the clouds' share in the thermal sky)
    kimball_cloud_lw                 Kimball's broadband cloud term with this c (the formula above)
    c_matched                        c scaled so Kimball's term equals power_cloud_lw (the thermal sky's clouds)
    hemi_model                       the model's 8-12 um hemispheric emissivity (1.66)
    d_hemi_kimball, d_hemi_matched   the cloud's addition to it, relative to B(T_air), for c and c_matched
"""
from __future__ import annotations

import csv
import json
import math
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from hemispheric_conversion import DIFFUSIVITY, TIMES, X, band, columns, planck  # noqa: E402
from thermal_sky import POWER_LW, SIGMA, WEATHER  # noqa: E402

CLOUD_DT_K = 11.0
EPS_CLOUD = 1.0


def kimball_cloud(t_air, e_kpa, c, t_c):
    eps8z = 0.24 + 2.98e-6 * e_kpa ** 2 * math.exp(3000.0 / t_air)
    tau8 = 1.0 - eps8z * (1.4 - 0.4 * eps8z)
    f8 = -0.6732 + 0.6240e-2 * t_c - 0.9140e-5 * t_c ** 2
    return tau8 * c * f8 * SIGMA * t_c ** 4


def frame_cloud() -> list[dict]:
    rows = list(csv.DictReader(WEATHER.open(encoding="utf-8")))
    clr = {r["time_utc"]: float(r["clrsky_lw_wm2"]) for r in csv.DictReader(POWER_LW.open(encoding="utf-8"))}
    ts = np.array([datetime.fromisoformat(r["time_utc"][:-1]).timestamp() for r in rows])
    col = {k: np.array([float(r[k]) for r in rows]) for k in ("t_air_k", "q_gkg", "p_kpa", "cloud_pct", "dlw_wm2")}
    col["clr"] = np.array([clr[r["time_utc"]] for r in rows])
    e_kpa = col["p_kpa"] * col["q_gkg"] * 1e-3 / (0.622 + 0.378e-3 * col["q_gkg"])
    out = []
    for tm in TIMES:
        x = datetime.fromisoformat(tm[:-1]).timestamp()
        t, e, cp, allsky, cs = (float(np.interp(x, ts, v)) for v in
                                (col["t_air_k"], e_kpa, col["cloud_pct"], col["dlw_wm2"], col["clr"]))
        c, t_c = cp / 100.0, t - CLOUD_DT_K
        w_mm = 216.7 * 10.0 * e / t * 2.0                     # as hemispheric_conversion.py (H_S = 2 km)
        h2o, co2, aer = columns(w_mm)
        tau = h2o + co2 + aer
        b_air = planck(X, t)
        cloud_rad = EPS_CLOUD * np.exp(-DIFFUSIVITY * tau) * planck(X, t_c)
        k_bb = kimball_cloud(t, e, c, t_c)
        p_bb = allsky - cs
        c_m = c * p_bb / k_bb if k_bb > 0 else 0.0
        out.append({"time_utc": tm, "hour_kst": (datetime.fromisoformat(tm[:-1]).hour + 9) % 24,
                    "t_air_k": t, "t_cloud_k": t_c, "cloud_pct": cp, "c": c,
                    "power_cloud_lw": p_bb, "kimball_cloud_lw": k_bb, "c_matched": c_m,
                    "hemi_model": band(-np.expm1(-DIFFUSIVITY * tau), b_air),
                    "d_hemi_per_c": float(np.sum(cloud_rad) / np.sum(b_air)),
                    "d_hemi_kimball": c * float(np.sum(cloud_rad) / np.sum(b_air)),
                    "d_hemi_matched": c_m * float(np.sum(cloud_rad) / np.sum(b_air))})
    return out


def main():
    frames = [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in f.items()} for f in frame_cloud()]
    doc = {"note": "see the module docstring; W/m2 for the *_lw keys", "cloud_dt_k": CLOUD_DT_K,
           "eps_cloud": EPS_CLOUD, "frames": frames}
    Path(sys.argv[1]).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    keys = ("hour_kst", "cloud_pct", "power_cloud_lw", "kimball_cloud_lw", "c_matched", "hemi_model",
            "d_hemi_per_c", "d_hemi_kimball", "d_hemi_matched")
    print(" ".join(f"{k[:12]:>12s}" for k in keys))
    for f in frames:
        print(" ".join(f"{f[k]:>12}" for k in keys))


if __name__ == "__main__":
    main()
