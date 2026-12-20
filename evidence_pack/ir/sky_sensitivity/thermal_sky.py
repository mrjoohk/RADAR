"""The thermal model's sky long-wave (the weather's dlw_wm2) against clear-sky values for the same weather.

Usage: python thermal_sky.py <out.json>

The thermal model takes NASA POWER ALLSKY_SFC_LW_DWN (CERES SYN1deg) as dlw_wm2 (A14). Next to it, per hour:
    power_clr     POWER CLRSKY_SFC_LW_DWN, the same product without clouds (fetch_power_lw.py)
    formulas      clear-sky broadband formulas as printed in Flerchinger et al. 2009, Table 1 (e in kPa, T in K):
                  Dilley & O'Brien 1998  L = 59.38 + 113.7 (T/273.16)^6 + 96.96 sqrt(w/25), w = 4650 e/T (kg/m2)
                  Prata 1996             eps = 1 - (1 + w) exp(-(1.2 + 3 w)^0.5), w = 465 e/T (cm; the table's
                                         footnote prints 4650 e/T for both, which is kg/m2 = mm, 10 times the cm)
                  Angstrom 1918          eps = 0.83 - 0.18 x 10^(-0.067 e); with e in kPa as the table's footnote
                                         says it is 40-55 W/m2 below the others here, so angstrom_hpa reads e
                                         in hPa too (which unit the original uses was not checked)
                  Brutsaert 1975         eps = 1.723 (e/T)^(1/7)
                  Idso 1981 (Idso-2)     eps = 0.7 + 5.95e-4 e exp(1500/T)
                  Swinbank 1963          L = 5.31e-13 T^6 (irsim's fallback without dlw_wm2)
                  Flerchinger et al. found Dilley, Prata and Angstrom best for clear skies (RMSD about
                  23 W/m2 hourly, abstract).
    cloud_pct     POWER CLOUD_AMT (in the weather CSV)
Summaries: the demo day (the 8 frames' 24 hours, 2026-06-11T15Z to 06-12T15Z) and the whole spin-up window
(2026-06-04T15Z to 06-12T15Z, 168 h spin-up + the day).
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ATM = HERE.parents[0] / "atmosphere_sources"
WEATHER = ATM / "weather_20260604_20260614.csv"
POWER_LW = ATM / "power_lw_20260604_20260614.csv"
SIGMA = 5.670374419e-8
DAY = ("2026-06-11T15", "2026-06-12T15")
WINDOW = ("2026-06-04T15", "2026-06-12T15")


def clear_sky(t, e_kpa):
    s = SIGMA * t ** 4
    w_cm = 465.0 * e_kpa / t
    return {"dilley": 59.38 + 113.7 * (t / 273.16) ** 6 + 96.96 * math.sqrt(4650.0 * e_kpa / t / 25.0),
            "prata": s * (1.0 - (1.0 + w_cm) * math.exp(-math.sqrt(1.2 + 3.0 * w_cm))),
            "angstrom": s * (0.83 - 0.18 * 10.0 ** (-0.067 * e_kpa)),
            "angstrom_hpa": s * (0.83 - 0.18 * 10.0 ** (-0.067 * 10.0 * e_kpa)),
            "brutsaert": s * 1.723 * (e_kpa / t) ** (1.0 / 7.0),
            "idso2": s * (0.7 + 5.95e-4 * e_kpa * math.exp(1500.0 / t)),
            "swinbank": 5.31e-13 * t ** 6}


def summary(rows, lo, hi):
    sel = [r for r in rows if lo <= r["time_utc"] < hi]
    keys = [k for k in sel[0] if k not in ("time_utc",)]
    out = {"hours": len(sel), "mean": {k: round(sum(r[k] for r in sel) / len(sel), 2) for k in keys}}
    out["mean_minus_allsky"] = {k: round(out["mean"][k] - out["mean"]["allsky"], 2)
                                for k in keys if k not in ("allsky", "cloud_pct", "t_air_k", "e_kpa", "sigma_t4")}
    out["cloud_pct_range"] = [min(r["cloud_pct"] for r in sel), max(r["cloud_pct"] for r in sel)]
    out["allsky_minus_clr_range"] = [round(min(r["allsky"] - r["power_clr"] for r in sel), 2),
                                     round(max(r["allsky"] - r["power_clr"] for r in sel), 2)]
    return out


def main():
    lw = {r["time_utc"]: r for r in csv.DictReader(POWER_LW.open(encoding="utf-8"))}
    rows = []
    for r in csv.DictReader(WEATHER.open(encoding="utf-8")):
        t, q, p = float(r["t_air_k"]), float(r["q_gkg"]), float(r["p_kpa"])
        e = p * q * 1e-3 / (0.622 + 0.378e-3 * q)                     # kPa
        row = {"time_utc": r["time_utc"], "t_air_k": t, "e_kpa": round(e, 4), "cloud_pct": float(r["cloud_pct"]),
               "sigma_t4": round(SIGMA * t ** 4, 2), "allsky": float(r["dlw_wm2"]),
               "power_clr": float(lw[r["time_utc"]]["clrsky_lw_wm2"])}
        row.update({k: round(v, 2) for k, v in clear_sky(t, e).items()})
        rows.append(row)
    doc = {"note": "W/m2; see the module docstring", "demo_day": summary(rows, *DAY),
           "spinup_window": summary(rows, *WINDOW),
           "hourly_demo_day": [r for r in rows if DAY[0] <= r["time_utc"] < DAY[1]]}
    Path(sys.argv[1]).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    for name in ("demo_day", "spinup_window"):
        print(name, json.dumps(doc[name]))
    for r in doc["hourly_demo_day"]:
        print(r["time_utc"][5:16], r["cloud_pct"], r["allsky"], r["power_clr"], r["dilley"], r["prata"], r["angstrom"],
              r["brutsaert"], r["idso2"], r["swinbank"])


if __name__ == "__main__":
    main()
