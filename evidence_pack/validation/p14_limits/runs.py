"""Smoke scene GPU runs for the shadow-depth limitation review: o1, o2 uniform, o2 Taylor; saves arrays + resolutions."""
import json, sys, tempfile
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
OUT = Path(sys.argv[1])
src = (ROOT / "evidence_pack/validation/runtime_smoke_p14.py").read_text(encoding="utf-8")
head = src.split("ok, slc, truth, rec = True")[0].replace("Path(__file__).resolve().parents[2]", repr(str(ROOT)).join(["Path(", ")"]))
g = {"__name__": "smoke"}
exec(compile(head, "smoke", "exec"), g)
scene, arr, run_scenario = g["scene"], g["arr"], g["run_scenario"]
from radarsim.config import validate_config
TAY = {"range_window": {"kind": "taylor"}, "az_window": {"kind": "taylor"}}
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    d = Path(tmp)
    for tag, order, proc in (("o1", 1, None), ("o2", 2, None), ("o2t", 2, TAY), ("o1t", 1, TAY)):
        cfg = scene(d, "gpu")
        cfg["raytracing"]["max_order"] = order
        if proc:
            cfg.setdefault("processing", {}).update(proc)
        r = run_scenario(cfg, output_dir=d / tag, options={"gpu_fallback": "forbid", "evaluate": True,
                                                         "eval_spec": {"metrics": ["truth_consistency"]}})
        m = json.loads(next((d / tag).rglob("metrics.json")).read_text(encoding="utf-8"))
        md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
        dv = validate_config(cfg).derived
        print(tag, json.dumps(m.get("truth_consistency")), flush=True)
        np.savez(OUT / f"{tag}.npz", slc=arr(r, "slc"), **{k: arr(r, k) for k in
                 ("beta0_db", "truth_shadow", "truth_building", "truth_layover", "truth_material")},
                 origin=np.array(md["imaging"]["grid"]["origin_m"][:2]), spacing=np.array(md["imaging"]["grid"]["spacing_m"][:2]),
                 res=np.array([dv.ground_res_unit_m, dv.az_res_unit_m]), track_dir=np.array(md["truth_maps"]["track_dir"]))
