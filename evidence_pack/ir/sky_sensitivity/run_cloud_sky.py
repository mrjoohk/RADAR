"""What the weather's clouds would do to the LWIR diurnal demo if the image sky had them.

Usage: python run_cloud_sky.py <work_dir> <out.json>

Cases, on the diurnal demo scene as run_sky_sensitivity.py (LW0, 168 h spin-up, 8 frames), the image sky's
E_sky given the cloud term of cloud_sky.py, dE_sky = pi c exp(-1.66 tau) B(T_air - 11 K) per wavelength on the
model's own columns (tau as the model makes it at the frame):
  model    the clear sky as the code makes it;
  kimball  c = POWER CLOUD_AMT at the frame (Kimball et al. 1982 as Flerchinger et al. 2009 simplify it);
  matched  c scaled so Kimball's broadband cloud term equals POWER all-sky minus clear-sky, the clouds already in
           the thermal model's sky (cloud_sky.py c_matched).
The thermal model is not touched, so the truth temperatures must not change.
This is an experiment, not a model option: the patch lives in the scripts only.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud_sky import EPS_CLOUD, frame_cloud  # noqa: E402
from run_sky_sensitivity import (BAND, DIFFUSIVITY, ORIG_BUILD, TIMES, VEHICLES, config, metrics,  # noqa: E402
                                 patched_build, run_ir_scenario, runmod, tank, zenith_emissivity)

from irsim.radiometry.planck import planck_radiance  # noqa: E402

CASES = ("model", "kimball", "matched")


def add_cloud(clouds, key):
    def add_of(frame, col, b_air, lam_m):
        f = clouds[frame]
        b_c = planck_radiance(lam_m, np.array([f["t_cloud_k"]]))[0]
        add = math.pi * f[key] * EPS_CLOUD * np.exp(-DIFFUSIVITY * col) * b_c
        return add, {"t_air_k": f["t_air_k"], "c": f[key], "t_cloud_k": f["t_cloud_k"],
                     "hemispheric_model": zenith_emissivity(DIFFUSIVITY * col, b_air),
                     "d_hemispheric": float(np.sum(add) / (math.pi * np.sum(b_air)))}
    return add_of


def main():
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    clouds = frame_cloud()
    res, sky = {}, {}
    for case in CASES:
        w = work / case
        w.mkdir(parents=True, exist_ok=True)
        tank(w / "tank.obj")
        record = {}
        if case != "model":
            key = "c" if case == "kimball" else "c_matched"
            runmod.build_atmosphere_model = patched_build(record, None, label=f"cloud term, {case}",
                                                          add_of=add_cloud(clouds, key))
        try:
            r = run_ir_scenario(config(BAND, w), w / BAND)
        finally:
            runmod.build_atmosphere_model = ORIG_BUILD
        res[case] = {"warnings": list(r.warnings), **metrics(w)}
        if record:
            sky[case] = [record[k] for k in sorted(record)]
        print(case, r.backend_used, flush=True)
    m = res["model"]
    diff = {}
    for case in CASES[1:]:
        s = res[case]
        d = {"soil_truth_k": np.subtract(s["soil_truth_k"], m["soil_truth_k"]).tolist(),
             "soil_bt_k": np.subtract(s["soil_bt_k"], m["soil_bt_k"]).tolist(), "vehicles": {}}
        for vid in VEHICLES:
            d["vehicles"][vid] = {k: np.subtract(s["vehicles"][vid][k], m["vehicles"][vid][k]).tolist()
                                  for k in ("truth_mean_k", "bt_contrast_k", "roof_bt_k")}
        diff[case] = d
    doc = {"times_utc": TIMES, "hours_kst": [(datetime.fromisoformat(t[:-1]).hour + 9) % 24 for t in TIMES],
           "sky": sky, "cases": res, "case_minus_model": diff}
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    for case, d in diff.items():
        print(case, "d_hemi", [round(r["d_hemispheric"], 4) for r in sky[case]])
        print("  soil truth", np.round(d["soil_truth_k"], 3).tolist(), "soil bt", np.round(d["soil_bt_k"], 2).tolist())
        for vid in VEHICLES:
            print("  ", vid, "truth", np.round(d["vehicles"][vid]["truth_mean_k"], 3).tolist(),
                  "contrast", np.round(d["vehicles"][vid]["bt_contrast_k"], 2).tolist())


if __name__ == "__main__":
    main()
