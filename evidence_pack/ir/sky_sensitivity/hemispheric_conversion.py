"""Zenith to hemispheric sky emissivity: the model's 1.66 diffusivity against the exact layer and Kimball et al. 1982.

Usage: python hemispheric_conversion.py <out.json>

At each diurnal demo frame (the frame's weather), over the LWIR sensor band 8-12 um, Planck-weighted at the air
temperature, with the model's columns (Passman-Larmore water over the 2 km scale height, LW CO2 over 8 km (REQ-043),
aerosol 0.02 per km over 2 km), as make_extinction.py and idso_gap.py:
    zenith_model        1 - exp(-tau), the model's zenith emissivity
    hemi_model          1 - exp(-1.66 tau), per wavelength, as atmosphere/models.py makes E_sky
    hemi_exact_iso      1 - 2 E3(tau), per wavelength: the exact flux emissivity of an isothermal plane layer
                        (the model's own assumption without the diffusivity approximation)
    zenith_lapse, hemi_lapse
                        the same columns, but the air cools at 6.5 K/km up to 11 km (isothermal above); downward
                        radiance at each zenith angle integrated over height, divided by B(T_air) at the ground
    hemi_kimball        Kimball, Idso & Aase 1982 as printed in Flerchinger et al. 2009, Table 2: the hemispheric
                        8-14 um window emissivity is 1 - tau8 = eps8z (1.4 - 0.4 eps8z), from the zenith eps8z.
                        Here applied to zenith_model (band 8-12 um, not 8-14 um)
    d_eff_kimball       the diffusivity D that, used like 1.66, gives hemi_kimball from the model's columns
    idso_zenith, idso_hemi_kimball, idso_hemi_166
                        Idso 1981 8-14 um zenith (0.24 + 2.98e-8 e^2 exp(3000/T), e in mb) and its hemispheric
                        value by Kimball and by scaling the model column to it and using 1.66 (sensitivity.json)
Also checked: the Passman-Larmore table (Minkina & Klecha 2016, tables 1-2) is Beer-law in the absorber amount
(-ln t per mm of water, per km of CO2, the same within rounding from 0.2 to 20 mm and km), so it cannot say
whether real slant paths absorb less than in proportion (line saturation); see beer_check in the output.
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
from make_extinction import AEROSOL_IR, H_M, H_S, PL_CO2_1KM, PL_H2O_10MM, PL_UM  # noqa: E402
from make_demo import TIMES, WEATHER_CSV  # noqa: E402

DIFFUSIVITY = 1.66
LAPSE_K_PER_KM, TROPOPAUSE_KM = 6.5, 11.0
UM = np.array(PL_UM)
K_H2O = -np.log(np.array(PL_H2O_10MM)) / 10.0   # per mm of precipitable water
K_CO2 = -np.log(np.array(PL_CO2_1KM))           # per km at the surface
X = np.linspace(8.0, 12.0, 401)                  # um, the LW0 sensor band
MU, MU_W = np.polynomial.legendre.leggauss(48)
MU, MU_W = 0.5 * (MU + 1.0), 0.5 * MU_W          # Gauss-Legendre on (0, 1)
Z = np.linspace(0.0, 40.0, 8001)                 # km

# Minkina & Klecha 2016, tables 1 and 2 (Passman & Larmore 1956 via Gaussorgues 1994): rows at 7.5, 10, 12.5 um
BEER_AMOUNTS = (0.2, 0.5, 1, 2, 5, 10, 20)
BEER_ROWS = {"h2o_7.5um_per_mm": (0.947, 0.874, 0.762, 0.582, 0.258, 0.066, None),
             "h2o_10.0um_per_mm": (0.998, 0.994, 0.988, 0.975, 0.940, 0.883, 0.780),
             "h2o_12.5um_per_mm": (0.997, 0.993, 0.986, 0.973, 0.933, 0.871, 0.759),
             "co2_9.5um_per_km": (0.993, 0.983, 0.967, 0.935, 0.842, 0.715, 0.512),
             "co2_12.5um_per_km": (0.987, 0.968, 0.936, 0.877, 0.719, 0.517, 0.268)}


def planck(x_um, t):
    return x_um ** -5 / np.expm1(14387.77 / (x_um * np.asarray(t, dtype=float)))


def e3(x):
    """Exponential integral E3 by quadrature over mu: E3(x) = int_0^1 mu exp(-x/mu) dmu."""
    x = np.asarray(x, dtype=float)[..., None]
    return np.sum(MU_W * MU * np.exp(-x / MU), axis=-1)


def columns(w_mm):
    """Zenith optical depth per wavelength of X: water, CO2 and aerosol parts (the model's)."""
    h2o = np.interp(X, UM, K_H2O) * w_mm
    co2 = np.interp(X, UM, K_CO2) * H_M
    aer = np.full_like(X, AEROSOL_IR * H_S)
    return h2o, co2, aer


def band(eps, w):
    return float(np.sum(w * eps) / np.sum(w))


def lapse_emissivity(t0, h2o, co2, aer):
    """(zenith, hemispheric) emissivity relative to B(t0) with the air cooling with height (see docstring)."""
    t = t0 - LAPSE_K_PER_KM * np.minimum(Z, TROPOPAUSE_KM)
    k = (np.outer(np.exp(-Z / H_S), h2o + aer) / H_S + np.outer(np.exp(-Z / H_M), co2) / H_M)   # [Z, L] per km
    dz = Z[1] - Z[0]
    tau = np.vstack([np.zeros(X.size), np.cumsum(0.5 * (k[1:] + k[:-1]) * dz, axis=0)])        # [Z, L]
    b = planck(X[None, :], t[:, None])                                                            # [Z, L]
    b0 = planck(X, t0)
    out = []
    for mu in (1.0, *MU):
        integrand = b * k / mu * np.exp(-tau / mu)
        rad = np.sum(0.5 * (integrand[1:] + integrand[:-1]) * dz, axis=0)                       # [L]
        out.append(np.sum(rad) / np.sum(b0))
    zen = out[0]
    hemi = float(2.0 * np.sum(MU_W * MU * np.array(out[1:])))
    return float(zen), hemi


def kimball(eps_z):
    return eps_z * (1.4 - 0.4 * eps_z)


def solve_d(tau, w, target):
    lo, hi = 0.5, 3.0
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if band(-np.expm1(-mid * tau), w) < target else (lo, mid)
    return 0.5 * (lo + hi)


def solve_k(tau, w, target):
    lo, hi = 1e-3, 1e3
    for _ in range(200):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if band(-np.expm1(-mid * tau), w) < target else (lo, mid)
    return math.sqrt(lo * hi)


def beer_check():
    out = {}
    for name, row in BEER_ROWS.items():
        out[name] = [round(-math.log(t) / a, 4) if t else None for a, t in zip(BEER_AMOUNTS, row)]
    return {"amounts": list(BEER_AMOUNTS), "minus_ln_t_per_unit": out}


def frame_values() -> list[dict]:
    """The columns of the module docstring at each diurnal demo frame (full precision)."""
    rows = list(csv.DictReader(WEATHER_CSV.open(encoding="utf-8")))
    ts = np.array([datetime.fromisoformat(r["time_utc"][:-1]).timestamp() for r in rows])
    col = {k: np.array([float(r[k]) for r in rows]) for k in ("t_air_k", "q_gkg", "p_kpa")}
    e_hpa = 10.0 * col["p_kpa"] * col["q_gkg"] * 1e-3 / (0.622 + 0.378e-3 * col["q_gkg"])
    frames = []
    for tm in TIMES:
        x = datetime.fromisoformat(tm[:-1]).timestamp()
        t, e = float(np.interp(x, ts, col["t_air_k"])), float(np.interp(x, ts, e_hpa))
        w_mm = 216.7 * e / t * H_S                      # mm of precipitable water over the 2 km scale height
        h2o, co2, aer = columns(w_mm)
        tau = h2o + co2 + aer
        wt = planck(X, t)
        z_model = band(-np.expm1(-tau), wt)
        z_lapse, h_lapse = lapse_emissivity(t, h2o, co2, aer)
        idso = 0.24 + 2.98e-8 * e ** 2 * math.exp(3000.0 / t)
        k_idso = solve_k(tau, wt, idso)
        r = {"time_utc": tm, "hour_kst": (datetime.fromisoformat(tm[:-1]).hour + 9) % 24, "t_air_k": round(t, 2),
             "w_mm": round(w_mm, 2),
             "zenith_model": z_model,
             "hemi_model": band(-np.expm1(-DIFFUSIVITY * tau), wt),
             "hemi_exact_iso": band(1.0 - 2.0 * e3(tau), wt),
             "zenith_lapse": z_lapse, "hemi_lapse": h_lapse,
             "hemi_kimball": kimball(z_model),
             "d_eff_kimball": solve_d(tau, wt, kimball(z_model)),
             "idso_zenith": idso, "idso_hemi_kimball": kimball(idso),
             "idso_hemi_166": band(-np.expm1(-DIFFUSIVITY * k_idso * tau), wt)}
        frames.append(r)
    return frames


def main():
    frames = [{k: (round(v, 4) if isinstance(v, float) and k not in ("t_air_k", "w_mm") else v) for k, v in r.items()}
              for r in frame_values()]
    doc = {"note": "8-12 um, Planck-weighted at the air temperature; see the module docstring for each column",
           "lapse_k_per_km": LAPSE_K_PER_KM, "tropopause_km": TROPOPAUSE_KM, "frames": frames,
           "beer_check": beer_check()}
    Path(sys.argv[1]).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    keys = [k for k in frames[0] if k not in ("time_utc", "t_air_k")]
    print(" ".join(f"{k[:13]:>13s}" for k in keys))
    for f in frames:
        print(" ".join(f"{f[k]:>13}" for k in keys))
    print(json.dumps(doc["beer_check"]))


if __name__ == "__main__":
    main()
