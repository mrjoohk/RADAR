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


def test_not_converged_warning_names_the_parts_and_a_spinup_that_converges(tmp_path):
    """REQ-038: a 24 h spin-up leaves the concrete slab and the soil unsettled; the report names them by
    object/part and estimates a spin-up, and a run with that spin-up converges."""
    from datetime import datetime, timedelta

    def run(spin_h, d):
        d.mkdir()
        plate = write_plate_obj(d / "plate.obj", 4.0, 1.0, material="slab")
        objs = [{"id": "plate", "mesh_path": str(plate), "axes": "z_up",
                 "parts": {"slab": {"material": "concrete_pavement"}}}]
        t = (datetime(2026, 6, 19) + timedelta(hours=spin_h + 3.5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        cfg = p1_config(d, objects=objs, dlw=None, times=(t,), weather_hours=spin_h + 12.0,
                        thermal_over={"max_facet_m": 10.0, "spinup_h": spin_h})
        r = run_ir_scenario(cfg, d / "out", backend=BACKEND)
        th = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))["thermal"]
        return th, [x for c, x in r.warnings if c == "THERMAL_NOT_CONVERGED"]

    th, warn = run(24.0, tmp_path / "short")
    assert not th["converged"] and len(warn) == 1
    groups = {g["group"]: g for g in th["unconverged"]}
    assert {"plate/slab", "ground"} <= set(groups)
    assert groups["plate/slab"]["facets"] == 2 and groups["ground"]["facets"] > 100
    need = th["spinup_needed_h"]
    assert need == max(g["spinup_needed_h"] for g in th["unconverged"]) and need > 24
    assert "plate/slab 2 (" in warn[0] and f"a spin-up of about {need} h" in warn[0]

    th2, warn2 = run(float(need), tmp_path / "long")
    assert th2["converged"] and not warn2 and th2["init_sensitivity_k"] <= 0.1
    assert "unconverged" not in th2
