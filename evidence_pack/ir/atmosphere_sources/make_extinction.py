"""Extinction per km for the homogeneous atmosphere, from published absorption tables and the day's humidity.

Usage: python make_extinction.py <weather.csv> <t_start_utc> <t_end_utc> <out.json>

LW  water vapour and CO2: Passman-Larmore table as printed in Minkina & Klecha 2016 (JSSS 5, 17-23, CC BY 3.0).
SW, MW up to 4.0 um: Leckner forms and coefficients of Bird & Riordan 1984, SERI/TR-215-2436, eqs. 2-8, 2-11
    and table 2-1. SW is fitted to the whole vertical column, MW to a 1 km path at the surface.
MW above 4.0 um: no table found. Estimated; only "opaque near 4.3 um (CO2)" is certain.
Aerosol: SW Kruse, 3.91/V (lambda/0.55)^-1.3 with an assumed V = 23 km; MW, LW 0.02 per km, from an optical
    depth of about 0.04 over the column (NASA TM-75852, 1979) and the 2 km scale height.
Check: zenith emissivity 8-14 um of Idso 1981, 0.24 + 2.98e-8 e^2 exp(3000/T) (as quoted in arXiv astro-ph/9810496).
Water part (REQ-042): d(beta)/d(rho_w) per band at the day's mean humidity, per km per g/m3, by a central difference of
    the same formulas (exact for LW, where the Passman-Larmore form is linear in water; a linearization for SW, MW).
    irsim moves beta by it with each frame's humidity: beta + k_w (rho - rho_ref).
Mixed gas (REQ-043): the LW CO2 term of the table is written apart, as mixed_extinction_per_km, for irsim's separate
    8 km scale height (CO2 is well mixed, so its column follows the air's pressure scale height, about 8.4 km at
    288 K; the 1/8 air mass per km of the MW mixed-gas term below rests on the same 8 km). extinction_per_km LW0 then
    holds water and aerosol only. Absorption is taken as proportional to the CO2 amount (no pressure-broadening
    narrowing with height), so the column is an upper estimate. SW (fitted to the whole column) and MW (above 4 um an
    estimate with CO2 inside) keep their gases in extinction_per_km.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import numpy as np

H_S = 2.0                                                        # km, scale height of the model
H_M = 8.0                                                        # km, scale height of the well-mixed gas (REQ-043)
PL_UM = (7.5, 8.0, 8.5, 9.0, 9.5, 10.0, 10.5, 11.0, 11.5, 12.0, 12.5, 13.0)
PL_H2O_10MM = (0.066, 0.603, 0.750, 0.848, 0.873, 0.883, 0.886, 0.883, 0.868, 0.878, 0.871, 0.846)
PL_CO2_1KM = (1.0, 1.0, 1.0, 1.0, 0.967, 0.999, 0.999, 0.999, 0.996, 0.999, 0.936, 0.955)
BIRD_SW = (                                                      # um, a_w, a_u
    (0.880, 0.0026, 0), (0.905, 7.0, 0), (0.915, 5.0, 0), (0.925, 5.0, 0), (0.930, 27.0, 0), (0.937, 55.0, 0),
    (0.948, 45.0, 0), (0.965, 4.0, 0), (0.980, 1.48, 0), (0.9935, 0.1, 0), (1.04, 1e-5, 0), (1.07, 0.001, 0),
    (1.10, 3.2, 0), (1.12, 115.0, 0), (1.13, 70.0, 0), (1.145, 75.0, 0), (1.161, 10.0, 0), (1.17, 5.0, 0),
    (1.20, 2.0, 0), (1.24, 0.002, 0.05), (1.27, 0.002, 0.30), (1.29, 0.1, 0.02), (1.32, 4.0, 2e-4),
    (1.35, 200.0, 1.1e-4), (1.395, 1000.0, 1e-5), (1.4425, 185.0, 0.05), (1.4625, 80.0, 0.011), (1.477, 80.0, 0.005),
    (1.497, 12.0, 6e-4), (1.520, 0.16, 0), (1.539, 0.002, 0.005), (1.558, 5e-4, 0.13), (1.578, 1e-4, 0.04),
    (1.592, 1e-5, 0.06), (1.610, 1e-4, 0.13), (1.630, 0.001, 0.001), (1.646, 0.01, 0.0014), (1.678, 0.036, 1e-4),
    (1.740, 1.1, 1e-5))
BIRD_MW = ((3.6, 3.1, 0.01), (3.7, 2.5, 0.00195), (3.8, 1.4, 0.004), (3.9, 0.17, 0.29), (4.0, 0.0045, 0.025))
MW_ESTIMATE = ((4.15, 0.07), (4.19, 5.0), (4.21, 20.0), (4.42, 20.0), (4.45, 3.0), (4.50, 0.8), (4.60, 0.4),
               (4.70, 0.35), (4.85, 0.5))                        # um, per km, aerosol included
AEROSOL_IR = 0.02
VISIBILITY_KM = 23.0


def leckner(a_w, w_cm):
    return 0.2385 * a_w * w_cm / (1.0 + 20.07 * a_w * w_cm) ** 0.45


def mixed_gas(a_u, mass):
    return 1.41 * a_u * mass / (1.0 + 118.93 * a_u * mass) ** 0.45


def build_tables(w, digits=4):
    """Extinction per km per band for a surface water vapour density w (g/m3); LW without CO2 (see mixed_tables)."""
    rd = (lambda v: round(v, digits)) if digits is not None else (lambda v: v)   # noqa: E731
    lw = [rd(-math.log(a) / 10.0 * w + AEROSOL_IR) for a in PL_H2O_10MM]
    mw_l = [x[0] for x in BIRD_MW] + [x[0] for x in MW_ESTIMATE]
    mw = [rd(leckner(a, 0.1 * w) + mixed_gas(u, 1.0 / 8.0) + AEROSOL_IR) for _, a, u in BIRD_MW]
    mw += [b for _, b in MW_ESTIMATE]
    col_w = 0.1 * w * H_S
    sw = [rd((leckner(a, col_w) + mixed_gas(u, 1.0)) / H_S
             + 3.91 / VISIBILITY_KM * (x / 0.55) ** -1.3) for x, a, u in BIRD_SW]
    return {"SW0": {"lambda_um": [x[0] for x in BIRD_SW], "value": sw},
            "MW0": {"lambda_um": mw_l, "value": mw}, "LW0": {"lambda_um": list(PL_UM), "value": lw}}


def mixed_tables(digits=4):
    """CO2 extinction per km at the surface (REQ-043), for the H_M scale height."""
    return {"LW0": {"lambda_um": list(PL_UM), "value": [round(-math.log(c), digits) + 0.0 for c in PL_CO2_1KM]}}


def main():
    rows = [r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8")) if sys.argv[2] <= r["time_utc"] <= sys.argv[3]]
    t, q, p = (np.array([float(r[k]) for r in rows]) for k in ("t_air_k", "q_gkg", "p_kpa"))
    e_mb = 10.0 * p * q * 1e-3 / (0.622 + 0.378e-3 * q)          # vapour pressure
    rho_w = 216.7 * e_mb / t                                     # absolute humidity, g/m3 (= mm of water per km)
    w = float(rho_w.mean())
    tables = build_tables(w)
    col_w = 0.1 * w * H_S                                        # cm of water above the ground
    dw = 0.01 * w                                                # central difference, +-1 % of the humidity
    lo_t, hi_t = build_tables(w - dw, digits=None), build_tables(w + dw, digits=None)
    water = {b: {"lambda_um": tables[b]["lambda_um"],
                 "value": [round(max(0.0, (h - l) / (2 * dw)), 6) for l, h in zip(lo_t[b]["value"], hi_t[b]["value"])]}
             for b in tables}
    doc = {"window_utc": sys.argv[2:4], "hours": len(rows), "absolute_humidity_gm3": round(w, 3),
           "precipitable_water_cm": round(col_w, 3), "scale_height_km": H_S, "extinction_per_km": tables,
           "water_extinction_per_km_per_gm3": water, "mixed_extinction_per_km": mixed_tables(),
           "mixed_scale_height_km": H_M}
    # 300 K band averages of the 1 km transmittance, and the sky check
    summary = {}
    for band, (lo, hi, temp) in {"SW0": (0.9, 1.7, 5772.0), "MW0": (3.7, 4.8, 300.0), "LW0": (8.0, 12.0, 300.0)}.items():
        x = np.linspace(lo, hi, 2001)
        wt = x ** -5 / np.expm1(14387.77 / (x * temp))
        b = np.interp(x, tables[band]["lambda_um"], tables[band]["value"])
        m = np.interp(x, *doc["mixed_extinction_per_km"][band].values()) if band in doc["mixed_extinction_per_km"] else 0
        av = lambda f: float(np.sum(wt * f) / np.sum(wt))        # noqa: E731
        summary[band] = {"tau_1km": round(av(np.exp(-b - m)), 3),
                         "zenith_emissivity": round(av(1 - np.exp(-b * H_S - m * H_M)), 3)}
    idso = 0.24 + 2.98e-8 * e_mb ** 2 * np.exp(3000.0 / t)
    full = [float(r["dlw_wm2"]) / (5.670374419e-8 * float(r["t_air_k"]) ** 4) for r in rows]
    doc["summary"] = summary
    doc["sky_check"] = {"idso_8_14um_zenith": [round(float(idso.min()), 3), round(float(idso.max()), 3)],
                        "broadband_from_weather": [round(min(full), 3), round(max(full), 3)]}
    Path(sys.argv[4]).write_bytes((json.dumps(doc, indent=1) + "\n").encode("utf-8"))
    print(json.dumps({k: v for k, v in doc.items() if k != "extinction_per_km"}, indent=1))
    for band, tab in tables.items():
        print(band, dict(zip(tab["lambda_um"], tab["value"])))


if __name__ == "__main__":
    main()
