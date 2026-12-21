"""Attenuation sag check for curved scenes (Q-68, 2026-12-21).

The chain computes leg attenuation on curved scenes with heights linear between the endpoint ellipsoid heights
(REQ-058 acceptance 3). The true straight leg sags below that line by q*s*(1-s), q = D^2/(2 R_e). This script
measures what that choice leaves out, with the IF-08 integral only (no chain code): the same leg integrated with
height_def "geodetic_linear" (the chain's definition) and "geodetic" (the ellipsoid height of each point of the
straight line). Run it first when attenuation on a curved scene looks wrong.

    PYTHONPATH="src;tests" python evidence_pack/p2_atmosphere/attenuation/attenuation_sag_check.py [--n 10000]

Writes attenuation_sag_check.json beside this file.
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from radarsim.curvature import move_points
from radarsim.evaluation import atmosphere_ref as R
from radarsim.types import EnuFrame

FRAME = EnuFrame(lat0_deg=37.5, lon0_deg=127.0, h0_m=0.0)
FRAME_D = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
RAIN = {"rate_mm_h": 10.0, "height_m": 3000.0}        # the ATM1 rain of REQ-058
RHO0, F_GHZ = 7.5, 9.65


def pairs(n, seed, z_lo, z_hi):
    """Legs as in the REQ-058 acceptance 3 test: horizontal <= 50 km, antenna z 500..15000 m."""
    rng = np.random.default_rng(seed)
    r = rng.uniform(0.0, 50_000.0, n)
    az = rng.uniform(0.0, 2 * math.pi, n)
    sc = np.column_stack([rng.uniform(-500, 500, n), rng.uniform(-500, 500, n), rng.uniform(z_lo, z_hi, n)])
    an = np.column_stack([sc[:, 0] + r * np.cos(az), sc[:, 1] + r * np.sin(az), rng.uniform(500.0, 15_000.0, n)])
    return an, move_points(sc, FRAME)


def near_rain_top(n, seed):
    """Extreme legs: scatterer 2500..3000 m (just below h_R), antenna 500..4000 m, horizontal 20..50 km, so the leg
    runs near h_R at low elevation and the sag moves a long stretch of it from above h_R to below."""
    rng = np.random.default_rng(seed)
    r = rng.uniform(20_000.0, 50_000.0, n)
    az = rng.uniform(0.0, 2 * math.pi, n)
    sc = np.column_stack([np.zeros(n), np.zeros(n), rng.uniform(2500.0, 3000.0, n)])
    an = np.column_stack([r * np.cos(az), r * np.sin(az), rng.uniform(500.0, 4000.0, n)])
    return an, move_points(sc, FRAME)


def compare(an, sc):
    lin = R.leg_integral(an, sc, FRAME_D, "geodetic_linear", None, RHO0, RAIN, F_GHZ, "H")
    tru = R.leg_integral(an, sc, FRAME_D, "geodetic", None, RHO0, RAIN, F_GHZ, "H")
    out = {}
    for key in ("A_gas_db", "A_rain_db"):
        d = np.abs(lin[key] - tru[key])
        i = int(np.argmax(d))
        out[key] = {"max_abs_diff_db": float(d[i]), "p99_abs_diff_db": float(np.percentile(d, 99)),
                    "worst_leg": {"antenna_m": an[i].tolist(), "scatterer_m": sc[i].tolist(),
                                  "horizontal_m": float(np.hypot(*(an[i, :2] - sc[i, :2]))),
                                  "sin_elev": float(lin["sin_elev"][i]),
                                  "linear_db": float(lin[key][i]), "true_line_db": float(tru[key][i])}}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10_000)
    a = ap.parse_args()
    res = {"what": "per-leg attenuation, heights linear between endpoints (chain) minus the true ellipsoid line",
           "atmosphere": {"rho0_gm3": RHO0, "f_ghz": F_GHZ, "rain": RAIN, "pol": "H"}, "n_pairs": a.n,
           "ground_scatterers_z_-100_100": compare(*pairs(a.n, 11, -100.0, 100.0)),
           "req058_grid_z_-100_3000": compare(*pairs(a.n, 12, -100.0, 3000.0)),
           "near_rain_top_low_elevation": compare(*near_rain_top(a.n, 13))}
    p = Path(__file__).with_suffix(".json")
    p.write_text(json.dumps(res, indent=1), encoding="utf-8")
    for k in ("ground_scatterers_z_-100_100", "req058_grid_z_-100_3000", "near_rain_top_low_elevation"):
        print(k, {q: round(v["max_abs_diff_db"], 4) for q, v in res[k].items()})


if __name__ == "__main__":
    main()
