"""Is the water vapour continuum already in the Passman-Larmore LWIR table? A check before adding it (REQ-042).

Usage: python continuum_check.py <out.json>

Continuum (NASA TP 1357, 1979, p. 18, eqs. 10-11, quoting McClatchey & D'Agati):
    C_s(nu, T) = (4.18 + 5578 exp(-7.87e-3 nu)) exp[1800 (1/T - 1/296)],  C_N = 0.002 C_s,  (pr-cm)^-1 atm^-1,
    k = (C_s p + C_N P) w   (p water vapour pressure, P total pressure, atm; w precipitable cm of water on the path).
Passman-Larmore water table (make_extinction.py): transmittance per 10 mm (= 1 pr-cm) of water, used linearly.

1. Per pr-cm at the day's mean humidity: the table's -ln(tau) next to the continuum alone.
2. Band zenith emissivity, 8-12 um weighted by B(T_air), at each demo frame (the frame's weather, as the run uses):
   the table as is; the table plus the continuum (both counted); the larger of the two at each wavelength; the table
   with the CO2 column over 8 km instead of the water's 2 km scale height. Idso 1981 (8-14 um) for comparison.
   Over the 2 km column the self continuum uses w*p0/2 (both fall with the same scale height).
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
ATM = HERE.parents[0] / "atmosphere_sources"
sys.path.insert(0, str(ATM))
sys.path.insert(0, str(HERE.parents[0] / "p1_chain" / "diurnal_demo"))
from make_extinction import AEROSOL_IR, H_S, PL_CO2_1KM, PL_H2O_10MM, PL_UM  # noqa: E402
from make_demo import TIMES, WEATHER_CSV  # noqa: E402

UM = np.array(PL_UM)
H2O = np.array(PL_H2O_10MM)
CO2 = np.array(PL_CO2_1KM)


def c_self(um, t):
    nu = 1e4 / um
    return (4.18 + 5578.0 * np.exp(-7.87e-3 * nu)) * np.exp(1800.0 * (1.0 / t - 1.0 / 296.0))


def zenith(col, t):
    x = np.linspace(8.0, 12.0, 2001)
    w = x ** -5 / np.expm1(14387.77 / (x * t))
    return float(np.sum(w * -np.expm1(-np.interp(x, UM, col))) / np.sum(w))


def main():
    rows = list(csv.DictReader(WEATHER_CSV.open(encoding="utf-8")))
    ts = np.array([datetime.fromisoformat(r["time_utc"][:-1]).timestamp() for r in rows])
    col = {k: np.array([float(r[k]) for r in rows]) for k in ("t_air_k", "q_gkg", "p_kpa")}
    e_hpa = 10.0 * col["p_kpa"] * col["q_gkg"] * 1e-3 / (0.622 + 0.378e-3 * col["q_gkg"])
    day = (ts >= datetime.fromisoformat(TIMES[0][:-1]).timestamp()) & \
          (ts <= datetime.fromisoformat(TIMES[0][:-1]).timestamp() + 86400)
    t_m, e_m, p_m = col["t_air_k"][day].mean(), e_hpa[day].mean(), col["p_kpa"][day].mean()
    per_prcm = {"lambda_um": PL_UM, "table": [round(float(v), 4) for v in -np.log(H2O)],
                "continuum": [round(float(v), 4) for v in c_self(UM, t_m) * (e_m / 1013.25 + 0.002 * p_m / 101.325)],
                "at": {"t_air_k": round(float(t_m), 2), "e_hpa": round(float(e_m), 2), "p_kpa": round(float(p_m), 2)}}
    frames = []
    for tm in TIMES:
        x = datetime.fromisoformat(tm[:-1]).timestamp()
        t, e, p = (float(np.interp(x, ts, v)) for v in (col["t_air_k"], e_hpa, col["p_kpa"]))
        rho = 216.7 * e / t
        w = rho / 10.0 * H_S                                  # pr-cm above the ground (2 km scale height)
        table = -np.log(H2O) * w
        cont = c_self(UM, t) * (e / 1013.25) * w / 2.0 + 0.002 * c_self(UM, t) * (p / 101.325) * w
        rest = -np.log(CO2) * H_S + AEROSOL_IR * H_S
        frames.append({"time_utc": tm, "hour_kst": (datetime.fromisoformat(tm[:-1]).hour + 9) % 24,
                       "humidity_gm3": round(rho, 2), "e_hpa": round(e, 2), "t_air_k": round(t, 2),
                       "table": round(zenith(table + rest, t), 3),
                       "table_plus_continuum": round(zenith(table + cont + rest, t), 3),
                       "larger_of_two": round(zenith(np.maximum(table, cont) + rest, t), 3),
                       "co2_over_8km": round(zenith(table - np.log(CO2) * 8.0 + AEROSOL_IR * H_S, t), 3),
                       "idso_8_14um": round(0.24 + 2.98e-8 * e ** 2 * math.exp(3000.0 / t), 3)})
    doc = {"per_pr_cm": per_prcm, "zenith_emissivity_8_12um": frames}
    Path(sys.argv[1]).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main()
