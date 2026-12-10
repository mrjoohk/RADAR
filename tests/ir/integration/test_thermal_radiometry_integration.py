"""Thermal → radiometry coupling (IR:REQ-016 acceptance 2; UF-07-07 chain verification)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config, write_plate_obj  # noqa: E402

from radarsim.runner import probe_gpu

from irsim.runner.run import run_ir_scenario

BACKEND = "gpu" if probe_gpu() else "cpu"


def test_thermal_map_equals_p0_temperature_map(tmp_path):
    from irsim.config.validate import validate_ir_config
    from irsim.errors import IrRunLog
    from irsim.runner.run import _prepare

    plate = tmp_path / "plate.obj"                      # two triangles → two source polygons, one per facet
    lines = ["v -3 -3 1", "v 3 -3 1", "v 3 3 1", "v -3 3 1", "usemtl p", "f 1 2 3", "f 1 3 4"]
    plate.write_text(chr(10).join(lines) + chr(10), encoding="utf-8")
    obj = {"id": "plate", "mesh_path": str(plate), "axes": "z_up", "parts": {"p": {"material": "paint_black_metal"}}}
    bg = {"material": "soil_dry", "temperature_k": 300.0}                     # same fixed ground in both runs
    # plate edges ≤ max_facet_m: no subdivision (REQ-016 acceptance 2)
    cfg1 = p1_config(tmp_path, preset="MW0", objects=[obj], background=bg, thermal_over={"max_facet_m": 10.0})
    p1 = run_ir_scenario(cfg1, tmp_path / "p1", backend=BACKEND)
    ctx = _prepare(validate_ir_config(cfg1), None, IrRunLog(), BACKEND)
    assert ctx.facets.n_object == 2 and np.all(ctx.thermal.v_sky[:2] > 1 - 1e-12)
    np.save(tmp_path / "tmap.npy", ctx.thermal.t_frames_k[0][:2].astype(np.float64))
    cfg0 = p1_config(tmp_path, preset="MW0", objects=[{**obj, "temperature_map_path": str(tmp_path / "tmap.npy")}],
                     background=bg)
    cfg0.pop("thermal")
    p0 = run_ir_scenario(cfg0, tmp_path / "p0", backend=BACKEND)
    out1 = p1.bundle.output_dir
    obj_id = np.load(out1 / "truth_object_id.npy")[0]
    inner = ndimage.binary_erosion(obj_id == 0)
    assert np.array_equal(np.load(out1 / "truth_temperature_k.npy")[0][obj_id == 0],
                          np.load(p0.bundle.output_dir / "truth_temperature_k.npy")[0][obj_id == 0])
    a = np.load(out1 / "radiance_ap.npy")[0][inner].astype(float)
    b = np.load(p0.bundle.output_dir / "radiance_ap.npy")[0][inner].astype(float)
    assert inner.sum() > 20 and np.max(np.abs(a / b - 1.0)) <= 1e-9
