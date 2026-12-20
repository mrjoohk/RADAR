"""What the zenith-to-hemispheric conversion of the image sky does to the LWIR diurnal demo.

Usage: python run_hemispheric.py <work_dir> <out.json>

The image uses the sky only through its hemispheric irradiance E_sky (the reflected sky, ρ·E_sky/π). The model makes
it with the diffusivity 1.66 per wavelength (hemispheric 0.52-0.58 for a zenith 0.36-0.42). Kimball, Idso & Aase
1982 (as printed in Flerchinger et al. 2009, Table 2) convert a zenith window emissivity ε_z to the hemispheric one
as ε_z·(1.4 − 0.4·ε_z), which gives 0.46-0.52 for the same zenith (hemispheric_conversion.py).
Cases, on the diurnal demo scene as run_sky_sensitivity.py, the sky's emission term recomputed with the column
scaled by k per frame (the diffuse-sunlight term and the path are not touched):
  model         the sky as the code makes it;
  kimball       the model's zenith kept, the hemispheric emissivity set to Kimball's conversion of it;
  idso_kimball  the zenith of Idso 1981 at the frame, converted to hemispheric by Kimball (compare with the idso
                case of sensitivity.json, where 1.66 converts it);
  lapse         the hemispheric emissivity of the same columns with the air cooling 6.5 K/km
                (hemispheric_conversion.py, hemi_lapse), in place of the model's isothermal layer.
In every case the column is scaled so the band's hemispheric value hits the target; the zenith recorded with it is a
by-product of that scaling, not used by the image.
This is an experiment, not a model option: the patch lives in the scripts only.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hemispheric_conversion import frame_values  # noqa: E402
from run_sky_sensitivity import (BAND, DIFFUSIVITY, ORIG_BUILD, TIMES, VEHICLES, config, idso_at_frames,  # noqa: E402
                                 metrics, patched_build, run_ir_scenario, runmod, solve_k, tank, zenith_emissivity)


def kimball(eps_z: float) -> float:
    return eps_z * (1.4 - 0.4 * eps_z)


def main():
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    idso = idso_at_frames()
    lapse = [f["hemi_lapse"] for f in frame_values()]
    cases = {
        "kimball": lambda f, col, b: solve_k(DIFFUSIVITY * col, b, kimball(zenith_emissivity(col, b))),
        "idso_kimball": lambda f, col, b: solve_k(DIFFUSIVITY * col, b, kimball(idso[f])),
        "lapse": lambda f, col, b: solve_k(DIFFUSIVITY * col, b, lapse[f]),
    }
    res, records = {}, {}
    for case in ("model", *cases):
        w = work / case
        w.mkdir(parents=True, exist_ok=True)
        tank(w / "tank.obj")
        if case != "model":
            records[case] = {}
            runmod.build_atmosphere_model = patched_build(records[case], cases[case], tag=case,
                                                          label=f"sky hemispheric emissivity: {case}")
        try:
            r = run_ir_scenario(config(BAND, w), w / BAND)
        finally:
            runmod.build_atmosphere_model = ORIG_BUILD
        res[case] = {"warnings": list(r.warnings), **metrics(w)}
        print(case, r.backend_used, flush=True)
    m = res["model"]
    diff = {}
    for case in cases:
        s = res[case]
        diff[case] = {"soil_truth_k": np.subtract(s["soil_truth_k"], m["soil_truth_k"]).tolist(),
                      "soil_bt_k": np.subtract(s["soil_bt_k"], m["soil_bt_k"]).tolist(),
                      "vehicles": {vid: {k: np.subtract(s["vehicles"][vid][k], m["vehicles"][vid][k]).tolist()
                                         for k in ("truth_mean_k", "bt_contrast_k", "roof_bt_k")}
                                   for vid in VEHICLES}}
    doc = {"times_utc": TIMES, "hours_kst": [(datetime.fromisoformat(t[:-1]).hour + 9) % 24 for t in TIMES],
           "sky": {c: [records[c][k] for k in sorted(records[c])] for c in cases}, "cases": res,
           "case_minus_model": diff}
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"sky": doc["sky"], "diff": diff}, indent=1))


if __name__ == "__main__":
    main()
