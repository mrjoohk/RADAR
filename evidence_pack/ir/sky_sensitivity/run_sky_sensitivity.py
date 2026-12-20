"""Sensitivity of the LWIR diurnal demo to the image sky's long-wave emission.

Usage: python run_sky_sensitivity.py <work_dir> <out.json>

The homogeneous atmosphere makes the image's sky from the same extinction β as the path:
E_sky = π·(1 − exp(−1.66·β·H_s))·B(T_air). Its LWIR zenith emissivity (1 − exp(−β·H_s), Planck-weighted over
the sensor grid) was about 0.37 (0.36–0.42 since REQ-042 and, from REQ-043, with the LW CO₂ column
β_m·H_m over 8 km added to the columns below), while Idso (1981)'s 8–14 µm clear-sky formula gives 0.39–0.58 for the same
weather (evidence_pack/ir/atmosphere_sources/extinction_20260612.json, sky_check). The thermal model does not use
this sky: it takes the weather's broadband long-wave (dlw_wm2). So only the image changes here.

Cases, on the diurnal demo scene (make_demo.py, LW0, 168 h spin-up, 8 frames on 2026-06-12; since REQ-042 its β follows
each frame's humidity), nothing else changed:
  model  the sky as the code makes it;
  idso   the sky's emission term recomputed with the column scaled by k per frame, k chosen so the zenith
         emissivity equals Idso's value at the frame time (vapour pressure and air temperature interpolated
         linearly from the hourly weather rows at HH:30). The diffuse-sunlight term (REQ-041) and the path
         (τ_v, L_path) are not touched.
This is an experiment, not a model option: the patch lives in this script only.
Recorded per frame: the soil's and the four vehicles' mean truth temperature (must be equal in both cases), the
soil brightness temperature, each vehicle's LWIR contrast to the soil (as contrast.json) and its turret roof
brightness temperature.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

DEMO = Path(__file__).resolve().parents[1] / "p1_chain" / "diurnal_demo"
sys.path.insert(0, str(DEMO))
from check_demo import roof_mask  # noqa: E402
from make_demo import TIMES, VEHICLES, WEATHER_CSV, config, tank  # noqa: E402

import irsim.runner.run as runmod  # noqa: E402
from irsim.atmosphere.models import DIFFUSIVITY  # noqa: E402
from irsim.numerics import interp_knots  # noqa: E402
from irsim.radiometry.planck import planck_radiance  # noqa: E402
from irsim.runner.run import run_ir_scenario  # noqa: E402
from irsim.types import AtmosphereState, ro  # noqa: E402

BAND = "LW0"
ORIG_BUILD = runmod.build_atmosphere_model


def idso_at_frames() -> list[float]:
    """Idso 1981 8–14 µm zenith emissivity, 0.24 + 2.98e-8·e²·exp(3000/T) (e in mb), at each frame time."""
    rows = list(csv.DictReader(WEATHER_CSV.open(encoding="utf-8")))
    ts = np.array([datetime.fromisoformat(r["time_utc"][:-1]).timestamp() for r in rows])
    t = np.array([float(r["t_air_k"]) for r in rows])
    q = np.array([float(r["q_gkg"]) for r in rows])
    p = np.array([float(r["p_kpa"]) for r in rows])
    e_mb = 10.0 * p * q * 1e-3 / (0.622 + 0.378e-3 * q)        # as make_extinction.py
    out = []
    for tm in TIMES:
        x = datetime.fromisoformat(tm[:-1]).timestamp()
        e, tk = np.interp(x, ts, e_mb), np.interp(x, ts, t)
        out.append(float(0.24 + 2.98e-8 * e ** 2 * math.exp(3000.0 / tk)))
    return out


def zenith_emissivity(col: np.ndarray, w: np.ndarray, k: float = 1.0) -> float:
    return float(np.sum(w * -np.expm1(-k * col)) / np.sum(w))


def solve_k(col: np.ndarray, w: np.ndarray, target: float) -> float:
    lo, hi = 1e-3, 1e3
    for _ in range(200):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if zenith_emissivity(col, w, mid) < target else (lo, mid)
    return math.sqrt(lo * hi)


def idso_k(targets: list[float]):
    """k per frame so that the zenith emissivity equals targets[frame] (the idso case)."""
    return lambda frame, col, b_air: solve_k(col, b_air, targets[frame])


def patched_build(record: dict, k_of, tag: str = "idso", label: str = "sky scaled to Idso 1981", add_of=None):
    """The model's build, with the sky's emission term recomputed from the column times k_of(frame, col, B(T_air)).

    record[frame] gets the model's and the scaled sky's zenith and hemispheric emissivity (keys *_model, *_<tag>).
    With add_of, k_of is not used: add_of(frame, col, b_air, lam_m) returns (an irradiance added to E_sky per
    wavelength, the record for the frame).
    """
    def build(values, grid, h_sensor_m, theta_v_range, suns, log=None, t_air_frames=None, dhi_frames=None,
              humidity_frames=None, **kw):
        m = ORIG_BUILD(values, grid, h_sensor_m, theta_v_range, suns, log, t_air_frames=t_air_frames,
                       dhi_frames=dhi_frames, humidity_frames=humidity_frames, **kw)
        src = m.source
        ext = src["extinction_per_m"]
        beta_ref = interp_knots(grid.lam_m, np.asarray(ext["lambda_m"]), np.asarray(ext["value_per_m"]))
        t_air = src["t_air_k"]
        orig_state = m.frame_state

        def frame_beta(frame):                      # as the model does when β follows the humidity (REQ-042)
            if src.get("humidity_source") != "weather":
                return beta_ref
            wx = src["water_extinction_per_m"]
            k_w = interp_knots(grid.lam_m, np.asarray(wx["lambda_m"]), np.asarray(wx["value_per_m_per_gm3"]))
            d = src["humidity_gm3"][frame] - src["reference_humidity_gm3"]
            return beta_ref if d == 0 else np.maximum(0.0, beta_ref + k_w * d)

        def frame_state(sun, h, frame=0):
            st = orig_state(sun, h, frame)
            col = frame_beta(frame) * float(src["scale_height_m"])
            if "mixed_extinction_per_m" in src:     # the well-mixed gas over its own scale height (REQ-043)
                mx = src["mixed_extinction_per_m"]
                bm = (interp_knots(grid.lam_m, np.asarray(mx["lambda_m"]), np.asarray(mx["value_per_m"]))
                      if isinstance(mx, dict) else float(mx))
                col = col + bm * float(src["mixed_scale_height_m"])
            ta = t_air[frame] if isinstance(t_air, list) else t_air
            b_air = planck_radiance(grid.lam_m, np.array([ta]))[0]
            if add_of is not None:
                add, record[frame] = add_of(frame, col, b_air, grid.lam_m)
                return AtmosphereState(st.tau_v, st.l_path, st.tau_s, ro(np.asarray(st.e_sky) + add))
            k = k_of(frame, col, b_air)
            add = math.pi * (np.exp(-DIFFUSIVITY * col) - np.exp(-DIFFUSIVITY * k * col)) * b_air
            record[frame] = {"t_air_k": ta, "k": k, "zenith_model": zenith_emissivity(col, b_air),
                             f"zenith_{tag}": zenith_emissivity(col, b_air, k),
                             "hemispheric_model": zenith_emissivity(DIFFUSIVITY * col, b_air),
                             f"hemispheric_{tag}": zenith_emissivity(DIFFUSIVITY * col, b_air, k)}
            return AtmosphereState(st.tau_v, st.l_path, st.tau_s, ro(np.asarray(st.e_sky) + add))

        return type(m)(m.kind, {**src, "experiment": label}, frame_state, m.table)
    return build


def metrics(work: Path) -> dict:
    d = work / BAND
    bt = np.load(d / "brightness_temp_k.npy").astype(float)
    tt = np.load(d / "truth_temperature_k.npy").astype(float)
    obj, mat = np.load(d / "truth_object_id.npy"), np.load(d / "truth_material_id.npy")
    soil_id = np.bincount(mat[0][obj[0] < 0].ravel()).argmax()
    soil = [(obj[k] < 0) & (mat[k] == soil_id) for k in range(len(TIMES))]
    doc = {"soil_truth_k": [tt[k][soil[k]].mean() for k in range(len(TIMES))],
           "soil_bt_k": [bt[k][soil[k]].mean() for k in range(len(TIMES))], "vehicles": {}}
    for i, vid in enumerate(VEHICLES):
        roof = roof_mask(work, BAND, vid)
        doc["vehicles"][vid] = {
            "truth_mean_k": [tt[k][obj[k] == i].mean() for k in range(len(TIMES))],
            "bt_contrast_k": [bt[k][obj[k] == i].mean() - doc["soil_bt_k"][k] for k in range(len(TIMES))],
            "roof_bt_k": bt[:, roof].mean(1).tolist()}
    return doc


def main():
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    targets = idso_at_frames()
    res, record = {}, {}
    for case in ("model", "idso"):
        w = work / case
        w.mkdir(parents=True, exist_ok=True)
        tank(w / "tank.obj")
        runmod.build_atmosphere_model = patched_build(record, idso_k(targets)) if case == "idso" else ORIG_BUILD
        try:
            r = run_ir_scenario(config(BAND, w), w / BAND)
        finally:
            runmod.build_atmosphere_model = ORIG_BUILD
        res[case] = {"warnings": list(r.warnings), **metrics(w)}
        print(case, r.backend_used, flush=True)
    m, s = res["model"], res["idso"]
    diff = {"soil_truth_k": np.subtract(s["soil_truth_k"], m["soil_truth_k"]).tolist(),
            "soil_bt_k": np.subtract(s["soil_bt_k"], m["soil_bt_k"]).tolist(), "vehicles": {}}
    for vid in VEHICLES:
        diff["vehicles"][vid] = {k: np.subtract(s["vehicles"][vid][k], m["vehicles"][vid][k]).tolist()
                                 for k in ("truth_mean_k", "bt_contrast_k", "roof_bt_k")}
    doc = {"times_utc": TIMES, "hours_kst": [(datetime.fromisoformat(t[:-1]).hour + 9) % 24 for t in TIMES],
           "sky": [record[k] for k in sorted(record)], "cases": res, "idso_minus_model": diff}
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"sky": doc["sky"], "diff": diff}, indent=1))


if __name__ == "__main__":
    main()
