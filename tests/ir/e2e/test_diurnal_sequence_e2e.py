"""Diurnal image sequence (IR:REQ-016 acceptance 1 and 3; UF-11-05 chain verification)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config, small_run_config, write_plate_obj  # noqa: E402

from radarsim.runner import probe_gpu

from irsim.config.validate import validate_ir_config
from irsim.errors import IrRunLog
from irsim.runner.run import _prepare, run_ir_scenario

BACKEND = "gpu" if probe_gpu() else "cpu"


@pytest.mark.slow
def test_noon_midnight_truth_and_brightness(tmp_path):
    plate = write_plate_obj(tmp_path / "plate.obj", 6.0, 1.0, material="p")
    obj = {"id": "plate", "mesh_path": str(plate), "axes": "z_up", "parts": {"p": {"material": "paint_black_metal"}}}
    times = ("2026-06-21T03:30:00Z", "2026-06-21T15:30:00Z")              # local noon and midnight at 127°E
    cfg = p1_config(tmp_path, objects=[obj], times=times)
    r = run_ir_scenario(cfg, tmp_path / "out", backend=BACKEND)
    out = r.bundle.output_dir
    obj_id = np.load(out / "truth_object_id.npy")
    truth = np.load(out / "truth_temperature_k.npy")
    bt = np.load(out / "brightness_temp_k.npy")
    ctx = _prepare(validate_ir_config(cfg), None, IrRunLog(), BACKEND)         # same deterministic thermal run
    plate_facets = np.nonzero(ctx.facets.kind == 0)[0]
    for k in range(2):
        # every plate pixel's truth temperature is, bit for bit, one of the plate facets' model temperatures
        assert np.all(np.isin(truth[k][obj_id[k] == 0], ctx.thermal.t_frames_k[k][plate_facets]))
    assert bt[0][obj_id[0] == 0].mean() > bt[1][obj_id[1] == 0].mean() + 10.0


def test_p1_material_settings_keep_p0_bits(tmp_path):
    db = tmp_path / "m.yaml"
    db.write_text(yaml.safe_dump({"materials": [
        {"id": "paint_lambert", "infrared": {"model": "band_gray", "sw": 0.95, "mw": 0.92, "lw": 0.94,
                                             "brdf": {"model": "lambert"}, "source": "s"}},
        {"id": "paint_black_metal", "infrared": {"model": "band_gray", "sw": 0.95, "mw": 0.92, "lw": 0.94,
                                                 "source": "s"}},
        {"id": "soil_dry", "infrared": {"model": "band_gray", "sw": 0.7, "mw": 0.85, "lw": 0.93, "source": "s"}}]}),
        encoding="utf-8")
    a = run_ir_scenario(small_run_config(tmp_path, n_frames=1, materials_db=[str(db)]), tmp_path / "a", backend="cpu")
    b = run_ir_scenario(small_run_config(tmp_path, n_frames=1, materials_db=[str(db)], material="paint_lambert"),
                        tmp_path / "b", backend="cpu")
    for name in ("dn", "radiance_ap", "truth_temperature_k", "truth_object_id"):
        assert np.array_equal(np.load(a.bundle.output_dir / f"{name}.npy"), np.load(b.bundle.output_dir / f"{name}.npy"))
