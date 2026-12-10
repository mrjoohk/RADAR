"""P1 thermal solver through the run API (IR:REQ-015; UF-05-07 chain verification)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config, write_plate_obj  # noqa: E402

from radarsim.runner import probe_gpu

from irsim.runner.run import run_ir_scenario

BACKEND = "gpu" if probe_gpu() else "cpu"


def test_energy_residual_and_convergence_warning(tmp_path):
    plate = write_plate_obj(tmp_path / "plate.obj", 4.0, 1.0, material="p")
    objs = [{"id": "plate", "mesh_path": str(plate), "axes": "z_up", "parts": {"p": {"material": "paint_black_metal"}}}]
    r = run_ir_scenario(p1_config(tmp_path, objects=objs, dlw=None, thermal_over={"max_facet_m": 10.0}),
                        tmp_path / "out", backend=BACKEND)
    meta = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    th = meta["thermal"]
    assert th["energy_residual_rel"] <= 1e-6 and th["n_steps"] > 0 and th["n_object_facets"] == 2
    codes = [c for c, _ in r.warnings]
    assert "SKY_LW_ESTIMATED" in codes                                   # no dlw column
    assert ("THERMAL_NOT_CONVERGED" in codes) == (not th["converged"])  # 24 h spin-up on 1 m soil
    assert th["init_sensitivity_k"] > 0
    assert "truth_v_sky" in {a["name"] for a in meta["arrays"]}
    mods = {m["module"] for m in meta["model_assumptions"]}
    assert {"irsim.thermal.run_thermal", "irsim.thermal.thermal_step", "irsim.render.sky_view_factors",
            "irsim.radiometry.p1_sample_radiance"} <= mods
