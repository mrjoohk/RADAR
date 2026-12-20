"""Check the demo images against calculations that share no code with the irsim chain.

1. Turret-roof temperature (image truth) vs a lumped-capacity heat balance of the 20 mm steel plate.
2. Turret-roof brightness temperature (LWIR, MWIR) vs a hand-written Planck/atmosphere calculation.

Usage: python check_demo.py <work_dir> <out.json>
"""
from __future__ import annotations

import csv
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "src"))
from make_demo import EXTINCTION, MATERIALS_DB, MIXED, MIXED_H_M, REF_HUMIDITY, TIMES, VEHICLES, WATER, WEATHER_CSV  # noqa: E402

H, C, KB, SIGMA = 6.62607015e-34, 299792458.0, 1.380649e-23, 5.670374419e-8
T_SUN, R_SUN, AU = 5772.0, 6.957e8, 1.495978707e11
DB = {m["id"]: m for m in yaml.safe_load(MATERIALS_DB.read_text(encoding="utf-8"))["materials"]}
PROPS, CAP = {}, {}                                 # single-layer plates only; CAP in J/(m²·K)
for _mid in ("armor_olive", "armor_lowe"):
    _th, _ir = DB[_mid]["thermal"], DB[_mid]["infrared"]
    (_lay,) = _th["layers"]
    PROPS[_mid] = (_th["solar_absorptivity"], _th["emissivity_lw"], {"LW0": _ir["lw"], "MW0": _ir["mw"]})
    CAP[_mid] = _lay["thickness_m"] * _lay["rho_kgm3"] * _lay["cp_jkgk"]
BAND = {"LW0": (8e-6, 12e-6), "MW0": (3.7e-6, 4.8e-6)}


def utc(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def sun_zenith(t):
    """Low-precision solar position (Astronomical Almanac form), refraction ignored."""
    n = (t - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400.0
    g = math.radians(357.528 + 0.9856003 * n)
    q = 280.460 + 0.9856474 * n
    lam = math.radians(q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    eps = math.radians(23.439 - 4e-7 * n)
    dec = math.asin(math.sin(eps) * math.sin(lam))
    ra = math.degrees(math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam)))
    gmst = 280.46061837 + 360.98564736629 * n
    ha = math.radians((gmst + 127.0 - ra + 180.0) % 360.0 - 180.0)
    lat = math.radians(36.0)
    cz = math.sin(lat) * math.sin(dec) + math.cos(lat) * math.cos(dec) * math.cos(ha)
    return math.acos(cz), 1.00014 - 0.01671 * math.cos(g)


def lumped_roof(rows, alpha, eps, cap):
    """Explicit 5 s heat balance of a horizontal open plate from 48 h before the first frame."""
    t0, tw = utc(TIMES[0]) - timedelta(hours=48), np.array([(utc(r["time_utc"])).timestamp() for r in rows])
    col = {k: np.array([float(r[k]) for r in rows]) for k in rows[0] if k != "time_utc"}
    dt, out, temp = 5.0, {}, None
    wanted = {utc(s).timestamp(): s for s in TIMES}
    for i in range(int((utc(TIMES[-1]) - t0).total_seconds() / dt) + 1):
        ts = t0.timestamp() + i * dt
        w = {k: float(np.interp(ts, tw, v)) for k, v in col.items()}
        if temp is None:
            temp = w["t_air_k"]
        if ts in wanted:
            out[wanted[ts]] = temp
        cz = math.cos(sun_zenith(datetime.fromtimestamp(ts, timezone.utc))[0])
        q = alpha * (w["dni_wm2"] * max(0.0, cz) + w["dhi_wm2"]) + eps * (w["dlw_wm2"] - SIGMA * temp ** 4)
        q += (2.8 + 3.0 * w["wind_mps"]) * (w["t_air_k"] - temp)     # convection only (A14)
        temp += dt * q / cap
    return [out[s] for s in TIMES]


def planck(lam, t):
    return 2 * H * C ** 2 / lam ** 5 / np.expm1(H * C / (lam * KB * t))


def brightness(band, eps, t, when, t_air, dhi=0.0, rho=REF_HUMIDITY):
    lam = np.linspace(*BAND[band], 801)
    f = lambda y: float(np.sum((y[1:] + y[:-1]) / 2 * np.diff(lam)))   # noqa: E731
    beta = np.interp(lam * 1e6, EXTINCTION[band]["lambda_um"], EXTINCTION[band]["value"]) * 1e-3
    k_w = np.interp(lam * 1e6, WATER[band]["lambda_um"], WATER[band]["value"]) * 1e-3
    beta = np.maximum(0.0, beta + k_w * (rho - REF_HUMIDITY))      # each frame's humidity (REQ-042)
    hs, air = 2000.0, planck(lam, t_air)
    bm = np.interp(lam * 1e6, MIXED[band]["lambda_um"], MIXED[band]["value"]) * 1e-3 if band in MIXED else 0.0
    col_v = beta * hs * (1 - math.exp(-568.0 / hs)) + bm * MIXED_H_M * (1 - math.exp(-568.0 / MIXED_H_M))
    col = beta * hs + bm * MIXED_H_M                        # CO2 over its own scale height (REQ-043)
    tau = np.exp(-col_v / math.cos(math.radians(45.0)))
    zen, au = sun_zenith(utc(when))
    sun = 0.0
    if zen < math.pi / 2:
        sun = planck(lam, T_SUN) * math.pi * (R_SUN / (au * AU)) ** 2 * np.exp(-col / math.cos(zen)) * math.cos(zen)
    sky = math.pi * (1 - np.exp(-1.66 * col)) * air
    if zen < math.pi / 2:                                   # diffuse sunlight: DHI with the sun's spectral shape
        sky = sky + dhi * math.pi * planck(lam, T_SUN) / (SIGMA * T_SUN ** 4)
    target = f(tau * (eps * planck(lam, t) + (1 - eps) / math.pi * (sun + sky)) + (1 - tau) * air)
    lo, hi = 200.0, 500.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(planck(lam, mid)) < target else (lo, mid)
    return lo


def roof_mask(work, band, vid):
    """Pixels whose surface point is on the turret roof (z ≈ 2.3 m), one pixel inside its edge."""
    from irsim.geometry.camera import pixel_rays
    from irsim.geometry.frames import build_frame_set
    from irsim.config.validate import validate_ir_config
    from make_demo import config
    pose = build_frame_set(validate_ir_config(config(band, work)), None).poses[0]
    rng = np.load(work / band / "truth_range_m.npy")[0].astype(float)
    rc = np.stack(np.meshgrid(np.arange(rng.shape[0]), np.arange(rng.shape[1]), indexing="ij"), axis=-1).astype(float)
    p = pose.origin_m + rng[..., None] * pixel_rays(pose, rc)
    _, _, x, y = VEHICLES[vid]
    return (np.abs(p[..., 2] - 2.3) < 0.005) & (np.abs(p[..., 0] - x - 0.15) < 0.8) & (np.abs(p[..., 1] - y) < 0.6)


def main():
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    rows = list(csv.DictReader(WEATHER_CSV.open(encoding="utf-8")))
    t_air = np.interp([utc(s).timestamp() for s in TIMES], [utc(r["time_utc"]).timestamp() for r in rows],
                      [float(r["t_air_k"]) for r in rows])
    dhi = np.interp([utc(s).timestamp() for s in TIMES], [utc(r["time_utc"]).timestamp() for r in rows],
                    [float(r["dhi_wm2"]) for r in rows])
    at = lambda k: np.interp([utc(s).timestamp() for s in TIMES],   # noqa: E731
                             [utc(r["time_utc"]).timestamp() for r in rows], [float(r[k]) for r in rows])
    q, p = at("q_gkg") * 1e-3, at("p_kpa")
    rho = 216.7 * (10.0 * p * q / (0.622 + 0.378 * q)) / t_air     # water vapour density, g/m3
    doc, worst = {"times_utc": TIMES, "roof": {}}, {"temperature_k": 0.0, "brightness_k": 0.0}
    for vid, (mat, *_rest) in VEHICLES.items():
        rec = doc["roof"][vid] = {}
        for band in BAND:
            m = roof_mask(work, band, vid)
            truth = np.load(work / band / "truth_temperature_k.npy")[:, m].astype(float)
            bt = np.load(work / band / "brightness_temp_k.npy")[:, m].astype(float)
            rec[band] = {"n_pixels": int(m.sum()), "truth_mean_k": truth.mean(1).tolist(),
                         "truth_spread_k": np.ptp(truth, axis=1).tolist(), "brightness_mean_k": bt.mean(1).tolist()}
            if mat in PROPS:
                pred = [brightness(band, PROPS[mat][2][band], t, w, ta, dh, rh)
                        for t, w, ta, dh, rh in zip(truth.mean(1), TIMES, t_air, dhi, rho)]
                rec[band]["brightness_predicted_k"] = pred
                worst["brightness_k"] = max(worst["brightness_k"], float(np.max(np.abs(np.array(pred) - bt.mean(1)))))
        if mat in PROPS:
            pred = lumped_roof(rows, *PROPS[mat][:2], CAP[mat])
            rec["lumped_prediction_k"] = pred
            worst["temperature_k"] = max(worst["temperature_k"],
                                         float(np.max(np.abs(np.array(pred) - rec["LW0"]["truth_mean_k"]))))
    doc["max_abs_difference"] = worst
    out.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    for vid, r in doc["roof"].items():
        print(vid, "truth", np.round(r["LW0"]["truth_mean_k"], 2), "lumped", np.round(r.get("lumped_prediction_k", []), 2))
        for band in BAND:
            print("   ", band, r[band]["n_pixels"], "BT", np.round(r[band]["brightness_mean_k"], 2), "pred",
                  np.round(r[band].get("brightness_predicted_k", []), 2))
    print(worst)


if __name__ == "__main__":
    main()
