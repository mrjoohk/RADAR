import json, sys, time
from pathlib import Path
import numpy as np
from radarsim.evaluation.truth_eval import measure_truth_consistency, _envelope
from radarsim.evaluation.metrics import Skipped
from radarsim.config import validate_config
D = Path(sys.argv[1]); W = Path(sys.argv[2])
U = {"kind": "uniform", "nbar": 5, "sll_db": -35.0}; T = {"kind": "taylor", "nbar": 5, "sll_db": -35.0}
for k in (U, T, {"kind": "hamming"}):
    d, env, main, c, area = _envelope(k["kind"], k.get("nbar"), k.get("sll_db"))
    print(k["kind"], "main lobe", round(main, 3), "area", round(area, 4), "env@6.6", round(10*np.log10(np.interp(6.6, d, env)), 1))
for tag, win in (("o1", U), ("o2", U), ("o1t", T), ("o2t", T)):
    z = np.load(D / f"{tag}.npz"); x0, y0 = z["origin"]; dx, dy = z["spacing"]; rg, ra = z["res"]
    x = x0 + np.arange(z["slc"].shape[1]) * dx; y = y0 + np.arange(z["slc"].shape[0]) * dy
    args = (z["beta0_db"], z["truth_shadow"], z["truth_layover"], z["truth_material"], z["truth_building"], x, y, rg, ra)
    try:
        print(tag, measure_truth_consistency(*args, windows=(win, win)))
    except Skipped as s:
        print(tag, "skipped:", s.reason)
job = json.loads((W / "cpu_job.json").read_text(encoding="utf-8")); dv = validate_config(job["config"]).derived
md = json.loads((W / "cpu/metadata.json").read_text(encoding="utf-8")); g = md["imaging"]["grid"]
x = g["origin_m"][0] + np.arange(g["size"][0]) * g["spacing_m"][0]; y = g["origin_m"][1] + np.arange(g["size"][1]) * g["spacing_m"][1]
for b in ("cpu", "gpu"):
    a = {k: np.load(W / b / f"{k}.npy") for k in ("beta0_db", "truth_shadow", "truth_layover", "truth_material", "truth_building")}
    t0 = time.perf_counter()
    r = measure_truth_consistency(a["beta0_db"], a["truth_shadow"], a["truth_layover"], a["truth_material"], a["truth_building"],
                                  x, y, dv.ground_res_unit_m, dv.az_res_unit_m, windows=(U, U))
    print("GEOREG0", b, r, f"{time.perf_counter()-t0:.1f}s")
