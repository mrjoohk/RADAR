"""Spin-up estimate of the convergence warning (REQ-038): run, then rerun with the spin-up the warning gives.

Usage: python spinup_estimate.py <out_dir>

Scene: the P1 test scene (tests/ir/ir_support.p1_config: synthetic weather, 1 m ground cells over 24 x 24 m of
soil_dry) with a 4 x 1 m concrete_pavement plate (part "slab"), dt 300 s, CPU, without the mean reset of REQ-039
(the estimate of a plain spin-up). Spin-ups 24, 72 and 168 h; each run
that does not converge is run again with its spinup_needed_h. Outputs: out_dir/spinup_estimate.json (per run:
spin-up, init_sensitivity_k, unconverged groups, spinup_needed_h, warning text; per rerun: the same).
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests" / "ir")]
from ir_support import p1_config, write_plate_obj  # noqa: E402

from irsim.runner.run import run_ir_scenario  # noqa: E402


def run(spin_h: float) -> dict:
    d = Path(tempfile.mkdtemp(prefix="spinup_"))
    plate = write_plate_obj(d / "plate.obj", 4.0, 1.0, material="slab")
    objs = [{"id": "plate", "mesh_path": str(plate), "axes": "z_up", "parts": {"slab": {"material": "concrete_pavement"}}}]
    t = (datetime(2026, 6, 19) + timedelta(hours=spin_h + 3.5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    cfg = p1_config(d, objects=objs, dlw=None, times=(t,), weather_hours=spin_h + 12.0,
                    thermal_over={"max_facet_m": 10.0, "spinup_h": spin_h, "mean_reset": False})
    r = run_ir_scenario(cfg, d / "out", backend="cpu")
    th = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))["thermal"]
    return {"spinup_h": spin_h, "init_sensitivity_k": round(th["init_sensitivity_k"], 4),
            "unconverged": th.get("unconverged", []), "spinup_needed_h": th.get("spinup_needed_h"),
            "warning": [x for c, x in r.warnings if c == "THERMAL_NOT_CONVERGED"]}


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    res = []
    for spin in (24.0, 72.0, 168.0):
        first = run(spin)
        if first["spinup_needed_h"]:
            first["rerun"] = run(float(first["spinup_needed_h"]))
        res.append(first)
        print(json.dumps(first, ensure_ascii=False))
    (out / "spinup_estimate.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
