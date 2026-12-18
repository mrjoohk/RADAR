"""Mean reset of deep layers in the spin-up (REQ-039): short spin-ups with and without it against a long one.

Usage: python mean_reset.py <out_dir>

Weather: the synthetic diurnal table of the tests (tests/ir/ir_support.write_weather_csv: air 293 +- 6 K, wind
2 m/s, clear-sky sun at 36 N 127 E, no dlw column), from 2026-06-01; first frame 2026-08-30 03:30 UTC. GPU.
Scenes
  plate       P1 test scene: 4 x 1 m concrete_pavement plate on soil_dry (1 m cells, 24 x 24 m), dt 300 s
  greenhouse  greenhouse_air.py's glass shell with its air (1 change per hour) and two concrete slabs, dt 300 s
Runs: reference spin-up (plate 1500 h, greenhouse 2000 h) without resets; 48 and 168 h (plate also 96 h) with and
without resets. Outputs: out_dir/mean_reset.json (per run: resets, init_sensitivity_k, start_memory_k (REQ-040),
warning; plate: max and mean |brightness temperature - reference|; greenhouse: face means and enclosure air minus
reference).
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests" / "ir"), str(REPO / "evidence_pack" / "ir" / "glass")]
import greenhouse_air as gh  # noqa: E402
from ir_support import p1_config, write_plate_obj, write_weather_csv  # noqa: E402

from irsim.runner.run import run_ir_scenario  # noqa: E402

FRAME = datetime(2026, 8, 30, 3, 30).strftime("%Y-%m-%dT%H:%M:%SZ")


def plate(weather: Path, spin: float, reset: bool):
    d = Path(tempfile.mkdtemp(prefix="plate_"))
    obj = write_plate_obj(d / "plate.obj", 4.0, 1.0, material="slab")
    objs = [{"id": "plate", "mesh_path": str(obj), "axes": "z_up", "parts": {"slab": {"material": "concrete_pavement"}}}]
    cfg = p1_config(d, objects=objs, dlw=None, times=(FRAME,),
                    thermal_over={"max_facet_m": 10.0, "spinup_h": spin, "mean_reset": reset})
    cfg["thermal"]["weather_path"] = str(weather)
    r = run_ir_scenario(cfg, d / "out", backend="gpu")
    th = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))["thermal"]
    return np.load(d / "out" / "brightness_temp_k.npy")[0], th, r.warnings


def greenhouse(weather: Path, spin: float, reset: bool):
    d = Path(tempfile.mkdtemp(prefix="gh_"))
    faces = gh.write_objects(d)
    db = d / "none.yaml"
    db.write_text(json.dumps({"materials": []}), encoding="utf-8")
    cfg = gh.config(d, "glass_window", db, [{"object": "glasshouse", "air_changes_per_hour": 1.0}])
    cfg["scene"]["time_utc"] = FRAME
    cfg["sensor"]["frame"]["times_utc"] = [FRAME]
    cfg["thermal"].update(weather_path=str(weather), spinup_h=spin, mean_reset=reset, dt_s=300.0)
    r = run_ir_scenario(cfg, d / "run", backend="gpu")
    ft = np.load(d / "run" / "face_temperature_k.npy").astype(np.float64)[0]
    th = json.loads((d / "run" / "metadata.json").read_text(encoding="utf-8"))["thermal"]
    vals = {k: float(ft[i].mean()) for k, i in faces.items()}
    vals["air"] = th["enclosures"]["glasshouse"]["air_k"][0]
    return vals, th, r.warnings


def summary(th, warnings):
    return {"resets": th["mean_resets"], "init_sensitivity_k": round(th["init_sensitivity_k"], 4),
            "start_memory_k": round(th["start_memory_k"], 4),
            "warning": [x for c, x in warnings if c == "THERMAL_NOT_CONVERGED"]}


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    weather = write_weather_csv(Path(tempfile.mkdtemp()) / "weather.csv", "2026-06-01T00:00:00Z", 2400.0, dlw=None)
    res = {"frame_utc": FRAME, "plate": {}, "greenhouse": {}}
    ref, th, w = plate(weather, 1500.0, False)
    res["plate"]["reference_1500h"] = summary(th, w)
    for spin in (48.0, 96.0, 168.0):
        for reset in (False, True):
            bt, th, w = plate(weather, spin, reset)
            dd = np.abs(bt - ref)
            res["plate"][f"{spin:.0f}h_{'reset' if reset else 'plain'}"] = {
                **summary(th, w), "bt_err_max_k": round(float(dd.max()), 3), "bt_err_mean_k": round(float(dd.mean()), 3)}
            print("plate", spin, reset, res["plate"][f"{spin:.0f}h_{'reset' if reset else 'plain'}"], flush=True)
    ref, th, w = greenhouse(weather, 2000.0, False)
    res["greenhouse"]["reference_2000h"] = {**summary(th, w), "k": {k: round(v, 2) for k, v in ref.items()}}
    for spin in (48.0, 168.0):
        for reset in (False, True):
            v, th, w = greenhouse(weather, spin, reset)
            key = f"{spin:.0f}h_{'reset' if reset else 'plain'}"
            res["greenhouse"][key] = {**summary(th, w), "minus_reference_k": {k: round(v[k] - ref[k], 2) for k in v}}
            print("greenhouse", key, res["greenhouse"][key], flush=True)
    (out / "mean_reset.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
