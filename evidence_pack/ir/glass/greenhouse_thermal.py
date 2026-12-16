"""Sunlight through glass heating what is behind it (REQ-030): slab temperatures over a day.

Usage: python greenhouse_thermal.py <out_dir>

A 6 x 6 x 3 m glass house (glass_window: solar transmittance 0.775) stands over a 4 x 4 m concrete slab
(concrete_pavement); the same slab lies in the open 12 m to the east. Weather: the diurnal demo's NASA POWER day
(36 N, 127 E, 2026-06-12), spin-up 168 h. Run "clear" lets sunlight through the glass; run "opaque" uses the same
glass with no solar transmittance, which is how irsim treated glass before REQ-030.
Outputs: out_dir/greenhouse_thermal.json (face temperatures per run and local hour).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "evidence_pack/ir/p1_chain/diurnal_demo")]
from make_demo import TIMES, WEATHER_CSV  # noqa: E402

from irsim.runner.run import run_ir_scenario  # noqa: E402

HOURS = [0, 3, 6, 9, 12, 15, 18, 21]               # KST of TIMES[k]
SLAB = [(-2.0, -2.0), (2.0, -2.0), (2.0, 2.0), (-2.0, 2.0)]
OPEN_DX = 12.0


def obj(path: Path) -> dict:
    h, z = 3.0, 3.0
    c = [(-h, -h), (h, -h), (h, h), (-h, h)]
    v = [(x, y, 0.0) for x, y in c] + [(x, y, z) for x, y in c]
    v += [(x, y, 0.05) for x, y in SLAB] + [(x + OPEN_DX, y, 0.05) for x, y in SLAB]
    glass = [(1, 2, 6, 5), (2, 3, 7, 6), (3, 4, 8, 7), (4, 1, 5, 8), (5, 6, 7, 8)]
    lines = [f"v {x} {y} {zz}" for x, y, zz in v] + ["usemtl glass"]
    lines += ["f " + " ".join(map(str, q)) for q in glass]
    lines += ["usemtl slab", "f 9 10 11 12", "usemtl slab_open", "f 13 14 15 16"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"roof": [8, 9], "south_wall": [0, 1], "slab_inside": [10, 11], "slab_open": [12, 13]}  # triangles


def config(work: Path, glass_material: str, db: Path) -> dict:
    return {
        "run": {"seed": 0, "backend": "auto"},
        "scene": {"origin": {"lat_deg": 36.0, "lon_deg": 127.0, "h_m": 0.0}, "time_utc": TIMES[0],
                  "materials_db": [str(REPO / "data" / "materials"), str(db)],
                  "objects": [{"id": "glasshouse", "mesh_path": str(work / "glasshouse.obj"), "axes": "z_up",
                               "parts": {"glass": {"material": glass_material},
                                         "slab": {"material": "concrete_pavement"},
                                         "slab_open": {"material": "concrete_pavement"}}}],
                  "ground": {"regions": [], "background": {"material": "soil_dry"}}},
        "platform": {"start_position_m": [0.0, -700.0, 700.0], "speed_mps": 100.0, "heading_deg": 90.0},
        "sensor": {"preset": "LW0", "aim_point_m": [OPEN_DX / 2, 0.0, 0.0], "fpa": {"nx": 64, "ny": 48},
                   "frame": {"times_utc": TIMES, "geometry": "fixed"}},
        "atmosphere": {"model": "none"},
        "thermal": {"weather_path": str(WEATHER_CSV), "dt_s": 60.0, "spinup_h": 168.0, "ground_cell_m": 0.5,
                    "ground_extent_m": [-10.0, 20.0, -10.0, 10.0], "max_facet_m": 0.5},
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
    res = {"hours_kst": HOURS}
    for run, mat in (("clear", "glass_window"), ("opaque", "glass_window_no_sun")):
        work = out / f"work_{run}"
        work.mkdir(exist_ok=True)
        db = work / "glass_no_sun.yaml"
        db.write_text(json.dumps({"materials": [opaque]}), encoding="utf-8")
        faces = obj(work / "glasshouse.obj")
        t0 = time.perf_counter()
        run_ir_scenario(config(work, mat, db), work / "run")
        ft = np.load(work / "run" / "face_temperature_k.npy").astype(np.float64)       # [K, n_src]
        meta = json.loads((work / "run" / "metadata.json").read_text(encoding="utf-8"))
        res[run] = {"seconds": round(time.perf_counter() - t0, 1), "backend": meta["backend_used"],
                    "warnings": [w["code"] + ": " + w["detail"] for w in meta["warnings"]
                                 if w["code"] != "UNVALIDATED_MATERIAL"],
                    "face_temperature_k": {k: [round(float(x), 2) for x in ft[:, i].mean(axis=1)]
                                               for k, i in faces.items()}}
    (out / "greenhouse_thermal.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
