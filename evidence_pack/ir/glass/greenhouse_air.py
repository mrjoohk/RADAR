"""Enclosed air of a glasshouse (REQ-031): slab, glass and air temperatures over a day.

Usage: python greenhouse_air.py <out_dir>

Objects: "glasshouse", a 6 x 6 x 3 m glass shell with no floor (glass_window), and "slabs", two 4 x 4 m concrete
slabs (concrete_pavement) at z 0.05 m, one under the glass and one 12 m to the east in the open. Weather: the
diurnal demo's NASA POWER day (36 N, 127 E, 2026-06-12), spin-up 168 h, GPU when available.
Runs
  opaque    glass with no solar transmittance, no enclosure (irsim before REQ-030)
  clear     solar transmittance 0.775, no enclosure (REQ-030)
  enclosed  as clear, plus thermal.enclosures: the glasshouse air at 1 air change per hour (REQ-031;
            UGA Extension B792 lists 0.75-1 per hour for new glass greenhouses)
Outputs: out_dir/greenhouse_air.json (mean face temperatures, enclosure air and outdoor air per local hour).
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "evidence_pack/ir/p1_chain/diurnal_demo")]
from make_demo import TIMES, WEATHER_CSV  # noqa: E402

from irsim.runner.run import run_ir_scenario  # noqa: E402
from irsim.thermal.model import load_weather  # noqa: E402

HOURS = [0, 3, 6, 9, 12, 15, 18, 21]               # KST of TIMES[k]
OPEN_DX = 12.0
ACH = 1.0


def write_objects(work: Path) -> dict:
    h, z = 3.0, 3.0
    c = [(-h, -h), (h, -h), (h, h), (-h, h)]
    v = [(x, y, 0.0) for x, y in c] + [(x, y, z) for x, y in c]
    quads = [(1, 2, 6, 5), (2, 3, 7, 6), (3, 4, 8, 7), (4, 1, 5, 8), (5, 6, 7, 8)]
    (work / "glasshouse.obj").write_text("\n".join([f"v {x} {y} {zz}" for x, y, zz in v] + ["usemtl glass"]
                                                   + ["f " + " ".join(map(str, q)) for q in quads]) + "\n",
                                         encoding="utf-8")
    s = [(-2.0, -2.0), (2.0, -2.0), (2.0, 2.0), (-2.0, 2.0)]
    v2 = [(x, y, 0.05) for x, y in s] + [(x + OPEN_DX, y, 0.05) for x, y in s]
    (work / "slabs.obj").write_text("\n".join([f"v {x} {y} {zz}" for x, y, zz in v2]
                                              + ["usemtl slab_inside", "f 1 2 3 4", "usemtl slab_open", "f 5 6 7 8"])
                                    + "\n", encoding="utf-8")
    # source triangles in object order: glasshouse 0-9 (south wall 0-1, roof 8-9), slabs 10-13
    return {"glass_roof": [8, 9], "glass_south_wall": [0, 1], "slab_inside": [10, 11], "slab_open": [12, 13]}


def config(work: Path, glass_material: str, db: Path, enclosures: list) -> dict:
    return {
        "run": {"seed": 0, "backend": "auto"},
        "scene": {"origin": {"lat_deg": 36.0, "lon_deg": 127.0, "h_m": 0.0}, "time_utc": TIMES[0],
                  "materials_db": [str(REPO / "data" / "materials"), str(db)],
                  "objects": [{"id": "glasshouse", "mesh_path": str(work / "glasshouse.obj"), "axes": "z_up",
                               "parts": {"glass": {"material": glass_material}}},
                              {"id": "slabs", "mesh_path": str(work / "slabs.obj"), "axes": "z_up",
                               "parts": {"slab_inside": {"material": "concrete_pavement"},
                                         "slab_open": {"material": "concrete_pavement"}}}],
                  "ground": {"regions": [], "background": {"material": "soil_dry"}}},
        "platform": {"start_position_m": [0.0, -700.0, 700.0], "speed_mps": 100.0, "heading_deg": 90.0},
        "sensor": {"preset": "LW0", "aim_point_m": [OPEN_DX / 2, 0.0, 0.0], "fpa": {"nx": 64, "ny": 48},
                   "frame": {"times_utc": TIMES, "geometry": "fixed"}},
        "atmosphere": {"model": "none"},
        "thermal": {"weather_path": str(WEATHER_CSV), "dt_s": 60.0, "spinup_h": 168.0, "ground_cell_m": 0.5,
                    "ground_extent_m": [-10.0, 20.0, -10.0, 10.0], "max_facet_m": 0.5, "enclosures": enclosures},
        "output": {"truth": ["object_id"], "face_temperature": True},
    }


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    env = yaml.safe_load((REPO / "data/materials/irsim_environment.yaml").read_text(encoding="utf-8"))
    glass = next(m for m in env["materials"] if m["id"] == "glass_window")
    opaque = json.loads(json.dumps(glass))
    opaque["id"] = "glass_window_no_sun"
    del opaque["thermal"]["solar_transmittance"]
    times = [datetime.fromisoformat(t.replace("Z", "+00:00")) for t in TIMES]
    w = load_weather(WEATHER_CSV, times[0], times[-1])
    res = {"hours_kst": HOURS, "air_changes_per_hour": ACH,
           "outdoor_air_k": [round(w.at((t - w.t0).total_seconds())["t_air_k"], 2) for t in times]}
    runs = (("opaque", "glass_window_no_sun", []), ("clear", "glass_window", []),
            ("enclosed", "glass_window", [{"object": "glasshouse", "air_changes_per_hour": ACH}]))
    for run, mat, enc in runs:
        work = out / f"work_{run}"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir()
        db = work / "glass_no_sun.yaml"
        db.write_text(json.dumps({"materials": [opaque]}), encoding="utf-8")
        faces = write_objects(work)
        t0 = time.perf_counter()
        run_ir_scenario(config(work, mat, db, enc), work / "run")
        ft = np.load(work / "run" / "face_temperature_k.npy").astype(np.float64)       # [K, n_src]
        meta = json.loads((work / "run" / "metadata.json").read_text(encoding="utf-8"))
        r = {"seconds": round(time.perf_counter() - t0, 1), "backend": meta["backend_used"],
             "warnings": [x["code"] + ": " + x["detail"] for x in meta["warnings"]
                          if x["code"] != "UNVALIDATED_MATERIAL"],
             "face_temperature_k": {k: [round(float(x), 2) for x in ft[:, i].mean(axis=1)] for k, i in faces.items()}}
        e = meta["thermal"].get("enclosures")
        if e:
            g = e["glasshouse"]
            r["enclosure"] = {k: g[k] for k in ("volume_m3", "inside_fronts", "inward_backs")}
            r["enclosure"]["air_k"] = [round(a, 2) for a in g["air_k"]]
        res[run] = r
    (out / "greenhouse_air.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
