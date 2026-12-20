"""Where does the gap between the model sky and Idso 1981 come from? Splits it into the parts the tables can measure.

Usage: python idso_gap.py <out.json>

Zenith emissivity, weighted by B(T_air), at each diurnal demo frame (the frame's weather, as the run uses), from the
same Passman-Larmore table, aerosol and 2 km scale height as make_extinction.py and continuum_check.py:
    table_8_12        the comparison of continuum_check.py
    table_8_13        the band widened to 13 um, the end of the table
    band_8_14_hold    8-14 um, extinction above 13 um held at the 13.0 um value (no data above 13 um)
    band_8_14_opaque  8-14 um, 13-14 um taken as opaque (emissivity 1): an upper bound for the band difference
    co2_8km_8_13      8-13 um (inside the table) with the CO2 column over 8 km instead of the water's 2 km: CO2 is
                      well mixed, so its column follows the pressure scale height, not the water's
    co2_8km_*         the two 8-14 um cases with the CO2 column over 8 km
    idso_8_14um       Idso 1981, 0.24 + 2.98e-8 e^2 exp(3000/T), e in mb, at the zenith (Buckley et al. 1999,
                      arXiv astro-ph/9810496, sec. 4.2, eq. 3)
Buckley et al.'s NE England refit (their eq. 4, 0.22 + 2.98e-8 e^2 exp(3150/T)) is said to lower Idso by about
10 %, but as printed it gives larger values (0.77 against 0.57 at the midnight frame); it is not used.
Ozone (9.6 um band) is in none of the tables and is not estimated here.
The cases keep the model as it was before REQ-043 (all gases over 2 km). Since REQ-043 the demos give the LW CO2 its
own 8 km scale height (atmosphere.homogeneous.mixed_extinction_per_km), so the model sky is now the co2_8km_* row.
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
sys.path.insert(0, str(HERE.parents[0] / "atmosphere_sources"))
sys.path.insert(0, str(HERE.parents[0] / "p1_chain" / "diurnal_demo"))
from make_extinction import AEROSOL_IR, H_S, PL_CO2_1KM, PL_H2O_10MM, PL_UM  # noqa: E402
from make_demo import TIMES, WEATHER_CSV  # noqa: E402

UM = np.array(PL_UM)
K_H2O = -np.log(np.array(PL_H2O_10MM))          # per pr-cm
K_CO2 = -np.log(np.array(PL_CO2_1KM))           # per km at the surface


def zenith(lo, hi, t, w_prcm, co2_km, opaque_above=None):
    """Planck-weighted zenith emissivity over [lo, hi] um; optical depth held flat beyond the table's 13 um."""
    x = np.linspace(lo, hi, 3001)
    b = x ** -5 / np.expm1(14387.77 / (x * t))
    tau = np.interp(x, UM, K_H2O * w_prcm + K_CO2 * co2_km + AEROSOL_IR * H_S)
    eps = -np.expm1(-tau)
    if opaque_above is not None:
        eps = np.where(x > opaque_above, 1.0, eps)
    return float(np.sum(b * eps) / np.sum(b))


def main():
    rows = list(csv.DictReader(WEATHER_CSV.open(encoding="utf-8")))
    ts = np.array([datetime.fromisoformat(r["time_utc"][:-1]).timestamp() for r in rows])
    col = {k: np.array([float(r[k]) for r in rows]) for k in ("t_air_k", "q_gkg", "p_kpa")}
    e_hpa = 10.0 * col["p_kpa"] * col["q_gkg"] * 1e-3 / (0.622 + 0.378e-3 * col["q_gkg"])
    frames = []
    for tm in TIMES:
        x = datetime.fromisoformat(tm[:-1]).timestamp()
        t, e = float(np.interp(x, ts, col["t_air_k"])), float(np.interp(x, ts, e_hpa))
        w = 216.7 * e / t / 10.0 * H_S                 # pr-cm above the ground (2 km scale height)
        r = {"time_utc": tm, "hour_kst": (datetime.fromisoformat(tm[:-1]).hour + 9) % 24, "t_air_k": round(t, 2),
             "e_hpa": round(e, 2),
             "table_8_12": zenith(8.0, 12.0, t, w, H_S),
             "table_8_13": zenith(8.0, 13.0, t, w, H_S),
             "band_8_14_hold": zenith(8.0, 14.0, t, w, H_S),
             "band_8_14_opaque": zenith(8.0, 14.0, t, w, H_S, opaque_above=13.0),
             "co2_8km_8_13": zenith(8.0, 13.0, t, w, 8.0),
             "co2_8km_hold": zenith(8.0, 14.0, t, w, 8.0),
             "co2_8km_opaque": zenith(8.0, 14.0, t, w, 8.0, opaque_above=13.0),
             "idso_8_14um": 0.24 + 2.98e-8 * e ** 2 * math.exp(3000.0 / t)}
        frames.append({k: (round(v, 3) if isinstance(v, float) and k not in ("t_air_k", "e_hpa") else v)
                       for k, v in r.items()})
    doc = {"note": "zenith emissivity; see the module docstring for each case", "frames": frames}
    Path(sys.argv[1]).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    keys = [k for k in frames[0] if k not in ("time_utc", "e_hpa")]
    print(" ".join(f"{k[:14]:>14s}" for k in keys))
    for f in frames:
        print(" ".join(f"{f[k]:>14}" for k in keys))


if __name__ == "__main__":
    main()
