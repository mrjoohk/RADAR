"""What the thermal model's sky long-wave does to the diurnal demo: POWER all-sky against clear-sky values.

Usage: python run_thermal_sky.py <work_dir> <out.json>

The thermal model takes the weather's dlw_wm2 (POWER ALLSKY_SFC_LW_DWN) for the sky long-wave on every facet
(A14). Cases, on the diurnal demo scene (make_demo.py, LW0, 168 h spin-up, 8 frames), with only the dlw_wm2
column of the weather CSV replaced for every hour (spin-up included); everything else, the image sky too, as is:
  model      POWER all-sky, as the demo runs;
  power_clr  POWER CLRSKY_SFC_LW_DWN (the clouds' long-wave taken out; the short-wave keeps its clouds);
  dilley     Dilley & O'Brien 1998 clear-sky, the best of Flerchinger et al. 2009 (thermal_sky.py);
  prata      Prata 1996 clear-sky, the upper of the formulas Flerchinger et al. rate best.
Unlike the image-sky experiments, the truth temperatures change here.
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_sky_sensitivity import BAND, TIMES, VEHICLES, config, metrics, run_ir_scenario, tank  # noqa: E402
from thermal_sky import POWER_LW, WEATHER, clear_sky  # noqa: E402

CASES = ("model", "power_clr", "dilley", "prata")


def weather_for(case: str, path: Path) -> Path:
    rows = list(csv.DictReader(WEATHER.open(encoding="utf-8")))
    clr = {r["time_utc"]: float(r["clrsky_lw_wm2"]) for r in csv.DictReader(POWER_LW.open(encoding="utf-8"))}
    for r in rows:
        t, q, p = float(r["t_air_k"]), float(r["q_gkg"]), float(r["p_kpa"])
        e = p * q * 1e-3 / (0.622 + 0.378e-3 * q)
        if case == "power_clr":
            r["dlw_wm2"] = f"{clr[r['time_utc']]:.2f}"
        elif case in ("dilley", "prata"):
            r["dlw_wm2"] = f"{clear_sky(t, e)[case]:.2f}"
    with path.open("w", encoding="utf-8", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return path


def main():
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    res = {}
    for case in CASES:
        w = work / case
        w.mkdir(parents=True, exist_ok=True)
        tank(w / "tank.obj")
        cfg = config(BAND, w)
        if case != "model":
            cfg["thermal"]["weather_path"] = str(weather_for(case, w / "weather.csv"))
        r = run_ir_scenario(cfg, w / BAND)
        res[case] = {"warnings": list(r.warnings), **metrics(w)}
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
           "cases": res, "case_minus_model": diff}
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    for case, d in diff.items():
        print(case, "soil truth", np.round(d["soil_truth_k"], 2).tolist())
        for vid in VEHICLES:
            print("  ", vid, "truth", np.round(d["vehicles"][vid]["truth_mean_k"], 2).tolist(),
                  "contrast", np.round(d["vehicles"][vid]["bt_contrast_k"], 2).tolist())


if __name__ == "__main__":
    main()
