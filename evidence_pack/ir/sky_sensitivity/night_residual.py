"""Why the model sky stays below Idso 1981 at night: the day-night swing, and the two terms that change with the hour.

Usage: python night_residual.py <out.json>

Idso's zenith emissivity rises from 0.40 (15 h) to 0.57 (00 h) on the demo day; the model's from 0.37 to 0.42. A
term that is the same at every hour (band, CO2 column, ozone, a fixed lapse rate) moves the level, not the swing.
So the swing is the test. Two terms the model leaves out change with the hour:

  continuum   the water self-continuum (NASA TP 1357, 1979, eq. 10-11, as continuum_check.py) grows with e^2 and
              with exp(1800/T) (a dewy night is both wetter and colder), but the Passman-Larmore table is linear
              in the water amount. Here the table is split: its line part is the table minus the self- and
              foreign-continuum at a reference vapour pressure e_ref (293.6 K, the day's mean air), floored at 0;
              the continuum is then added with each height's own e, T and P. e_ref is unknown (the table's
              source data were not read), so it is a parameter: 0 adds the whole continuum on top of the table
              (counted twice, as continuum_check.py's table_plus_continuum), 16.8 hPa is the day's mean, where
              the table and the continuum match near 10 um.
  inversion   at night the air at screen height is colder than the air a few hundred metres up. The model emits
              the whole sky at T_air. Here the air warms linearly by dT over the lowest z_inv km and stays at
              T_air + dT above (the model's isothermal layer above the inversion). Night frames only (00-06 h).

Every case integrates the same profile code over height (water vapour pressure and aerosol over 2 km, CO2 and the
pressure over 8 km, the model's columns; water density from each height's e and T); with no continuum change and no inversion it reproduces the model (checked in "self_check").
Zenith emissivity is relative to B(T_air) at the ground, Planck-weighted at T_air:
    8-12 um, the LW0 sensor band (what the image uses, through the hemispheric value);
    8-14 um with extinction above 13 um held at the 13.0 um value (lower) and 13-14 um opaque (upper), for Idso.
Hemispheric 8-12 um by Gauss-Legendre over the zenith angle (the exact layer, not 1.66).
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

UM = np.array(PL_UM)
A_TAB = -np.log(np.array(PL_H2O_10MM))           # per pr-cm (10 mm)
K_CO2 = -np.log(np.array(PL_CO2_1KM))            # per km at the surface
T_REF = 293.6                                    # K, the day's mean air (continuum_check.json)
E_REFS = (0.0, 8.0, 12.0, 16.8)                  # hPa
INVERSIONS = ((3.0, 0.3), (6.0, 0.3), (6.0, 0.1))  # (dT K, z_inv km)
Z = np.linspace(0.0, 60.0, 12001)                # km (the 8 km CO2 column to 5e-4)
MU, MU_W = np.polynomial.legendre.leggauss(24)
MU, MU_W = 0.5 * (MU + 1.0), 0.5 * MU_W


def c_self(um, t):
    nu = 1e4 / um
    return (4.18 + 5578.0 * np.exp(-7.87e-3 * nu)) * np.exp(1800.0 * (1.0 / t - 1.0 / 296.0))


def planck(x_um, t):
    return x_um ** -5 / np.expm1(14387.77 / (x_um * np.asarray(t, dtype=float)))


def grid(lo, hi):
    return np.linspace(lo, hi, int(round((hi - lo) * 50)) + 1)


def emissivities(x, t0, e0, p0, e_ref=None, inv=None, opaque_above=None, hemi=False):
    """Zenith (and hemispheric) emissivity over x relative to B(t0); see the module docstring."""
    tz = np.full(Z.size, t0)
    if inv is not None:
        dt, zi = inv
        tz = t0 + dt * np.minimum(Z / zi, 1.0)
    ez = e0 * np.exp(-Z / H_S)                                    # hPa
    rho = 216.7 * ez / tz                                         # g/m3
    pz = p0 * np.exp(-Z / H_M)                                    # hPa
    a = np.interp(x, UM, A_TAB)
    if e_ref is None:
        water = np.outer(rho * 0.1, a)                            # per km: pr-cm per km = 0.1 rho
    else:
        cr = c_self(x, T_REF) * (e_ref / 1013.25 + 0.002 * p0 / 1013.25)
        line = np.maximum(a - cr, 0.0)
        cont = c_self(x[None, :], tz[:, None]) * (ez[:, None] + 0.002 * pz[:, None]) / 1013.25
        water = (rho * 0.1)[:, None] * (line[None, :] + cont)
    k = water + np.outer(np.exp(-Z / H_S), np.full(x.size, AEROSOL_IR)) \
        + np.outer(np.exp(-Z / H_M), np.interp(x, UM, K_CO2))
    dz = Z[1] - Z[0]
    tau = np.vstack([np.zeros(x.size), np.cumsum(0.5 * (k[1:] + k[:-1]) * dz, axis=0)])
    b = planck(x[None, :], tz[:, None])
    b0 = planck(x, t0)

    def radiance(mu):
        f = b * k / mu * np.exp(-tau / mu)
        r = np.sum(0.5 * (f[1:] + f[:-1]) * dz, axis=0)
        if opaque_above is not None:
            r = np.where(x > opaque_above, b0, r)
        return r

    zen = float(np.sum(radiance(1.0)) / np.sum(b0))
    if not hemi:
        return zen
    h = 2.0 * sum(w * m * np.sum(radiance(m)) for m, w in zip(MU, MU_W)) / np.sum(b0)
    return zen, float(h)


def bands(t, e, p, **kw):
    z12, h12 = emissivities(grid(8.0, 12.0), t, e, p, hemi=True, **kw)
    x14 = grid(8.0, 14.0)
    return {"zenith_8_12": z12, "hemi_8_12": h12,
            "zenith_8_14_hold": emissivities(x14, t, e, p, **kw),
            "zenith_8_14_opaque": emissivities(x14, t, e, p, opaque_above=13.0, **kw)}


def model_closed(t, e):
    """The model's own zenith emissivity 8-12 um (homogeneous columns, as hemispheric_conversion.py)."""
    x = grid(8.0, 12.0)
    w_prcm = 216.7 * e / t * H_S * 0.1
    tau = np.interp(x, UM, A_TAB) * w_prcm + np.interp(x, UM, K_CO2) * H_M + AEROSOL_IR * H_S
    b = planck(x, t)
    return float(np.sum(b * -np.expm1(-tau)) / np.sum(b))


def main():
    rows = list(csv.DictReader(WEATHER_CSV.open(encoding="utf-8")))
    ts = np.array([datetime.fromisoformat(r["time_utc"][:-1]).timestamp() for r in rows])
    col = {k: np.array([float(r[k]) for r in rows]) for k in ("t_air_k", "q_gkg", "p_kpa")}
    e_hpa = 10.0 * col["p_kpa"] * col["q_gkg"] * 1e-3 / (0.622 + 0.378e-3 * col["q_gkg"])
    frames = []
    for tm in TIMES:
        x = datetime.fromisoformat(tm[:-1]).timestamp()
        t, e, p = (float(np.interp(x, ts, v)) for v in (col["t_air_k"], e_hpa, 10.0 * col["p_kpa"]))
        hour = (datetime.fromisoformat(tm[:-1]).hour + 9) % 24
        r = {"time_utc": tm, "hour_kst": hour, "t_air_k": round(t, 2), "e_hpa": round(e, 2),
             "idso_8_14": 0.24 + 2.98e-8 * e ** 2 * math.exp(3000.0 / t),
             "model_closed_8_12": model_closed(t, e),
             "model": bands(t, e, p)}
        r["continuum"] = {f"e_ref_{er:g}": bands(t, e, p, e_ref=er) for er in E_REFS}
        if hour <= 6:
            r["inversion"] = {f"dT{dt:g}_z{zi:g}": bands(t, e, p, inv=(dt, zi)) for dt, zi in INVERSIONS}
            r["inversion_and_continuum"] = {f"dT{dt:g}_z{zi:g}_e_ref_16.8": bands(t, e, p, inv=(dt, zi), e_ref=16.8)
                                            for dt, zi in INVERSIONS}
        frames.append(r)

    def rnd(v):
        if isinstance(v, dict):
            return {k: rnd(u) for k, u in v.items()}
        return round(v, 4) if isinstance(v, float) else v

    frames = [rnd(f) for f in frames]
    check = max(abs(f["model"]["zenith_8_12"] - f["model_closed_8_12"]) for f in frames)

    def swing(get):
        by = {f["hour_kst"]: f for f in frames}
        return round(get(by[0]) - get(by[15]), 4)

    swings = {"idso_8_14": swing(lambda f: f["idso_8_14"]),
              "model_zenith_8_12": swing(lambda f: f["model"]["zenith_8_12"])}
    swings["model_zenith_8_14_opaque"] = swing(lambda f: f["model"]["zenith_8_14_opaque"])
    for er in E_REFS:
        for b in ("zenith_8_12", "zenith_8_14_opaque"):
            swings[f"continuum_e_ref_{er:g}_{b}"] = swing(lambda f: f["continuum"][f"e_ref_{er:g}"][b])
    by = {f["hour_kst"]: f for f in frames}
    for dt, zi in INVERSIONS:
        key = f"dT{dt:g}_z{zi:g}"
        for b in ("zenith_8_12", "zenith_8_14_opaque"):
            swings[f"inversion_{key}_{b}"] = round(by[0]["inversion"][key][b] - by[15]["model"][b], 4)
            swings[f"inversion_{key}_e_ref_16.8_{b}"] = round(
                by[0]["inversion_and_continuum"][f"{key}_e_ref_16.8"][b] - by[15]["continuum"]["e_ref_16.8"][b], 4)
    doc = {"note": "see the module docstring; swing = 00 h minus 15 h (inversion cases: the night frame with the inversion minus 15 h without)", "t_ref_k": T_REF,
           "self_check_max_abs": round(check, 5), "swing_00_minus_15": swings, "frames": frames}
    Path(sys.argv[1]).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print("self_check", doc["self_check_max_abs"])
    print(json.dumps(swings, indent=1))
    for f in frames:
        line = [f["hour_kst"], f["idso_8_14"], f["model"]["zenith_8_12"], f["model"]["zenith_8_14_hold"],
                f["model"]["zenith_8_14_opaque"]]
        line += [f["continuum"][f"e_ref_{er:g}"]["zenith_8_12"] for er in E_REFS]
        print(" ".join(f"{v:>7}" for v in line))
        for name in ("inversion", "inversion_and_continuum"):
            for k, v in f.get(name, {}).items():
                print("   ", name, k, v)


if __name__ == "__main__":
    main()
