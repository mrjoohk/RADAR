"""Sensitivity of the diurnal demo to the wind convection coefficient h = a + b·V (A14).

Usage: python run_sensitivity.py <work_dir> <out.json>

The model adds long-wave radiation as its own term, so h must be convection only. McAdams' 5.7 + 3.8·V (the
default until 2026-12-19) includes radiation; 2.8 + 3.0·V (the default since) is the same data with radiation
removed (Watmuff et al. 1977, as Palyvos 2008 tabulates it). Both are
run on the diurnal demo scene (evidence_pack/ir/p1_chain/diurnal_demo/make_demo.py, LW0, 168 h spin-up,
8 frames on 2026-06-12) with nothing else changed. Recorded per frame: the soil and the four vehicles'
mean truth temperature, their LWIR brightness contrast to the soil (as contrast.json) and the turret roof
temperature (as check.json).
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

DEMO = Path(__file__).resolve().parents[1] / "p1_chain" / "diurnal_demo"
sys.path.insert(0, str(DEMO))
from check_demo import roof_mask  # noqa: E402
from make_demo import TIMES, VEHICLES, WEATHER_CSV, config, tank  # noqa: E402

from irsim.runner.run import run_ir_scenario  # noqa: E402

CASES = {"mcadams": (5.7, 3.8), "watmuff": (2.8, 3.0)}
BAND = "LW0"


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
            "roof_truth_k": tt[:, roof].mean(1).tolist()}
    return doc


def main():
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    res = {}
    for case, (a, b) in CASES.items():
        w = work / case
        w.mkdir(parents=True, exist_ok=True)
        tank(w / "tank.obj")
        cfg = config(BAND, w)
        cfg["thermal"]["convection"] = {"a": a, "b": b}
        r = run_ir_scenario(cfg, w / BAND)
        res[case] = {"a": a, "b": b, "warnings": list(r.warnings), **metrics(w)}
        print(case, r.backend_used, flush=True)
    m, wt = res["mcadams"], res["watmuff"]
    diff = {"soil_truth_k": np.subtract(wt["soil_truth_k"], m["soil_truth_k"]).tolist(), "vehicles": {}}
    for vid in VEHICLES:
        diff["vehicles"][vid] = {k: np.subtract(wt["vehicles"][vid][k], m["vehicles"][vid][k]).tolist()
                                 for k in ("truth_mean_k", "bt_contrast_k", "roof_truth_k")}
    rows = list(csv.DictReader(WEATHER_CSV.open(encoding="utf-8")))
    day = [r for r in rows if r["time_utc"][:10] in ("2026-06-11", "2026-06-12")]
    wind = [float(r["wind_mps"]) for r in day if TIMES[0] <= r["time_utc"] <= TIMES[-1]]
    doc = {"times_utc": TIMES, "hours_kst": [(datetime.fromisoformat(t[:-1]).hour + 9) % 24 for t in TIMES],
           "wind_mps_range": [min(wind), max(wind)], "cases": res, "watmuff_minus_mcadams": diff}
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(diff, indent=1))


if __name__ == "__main__":
    main()
