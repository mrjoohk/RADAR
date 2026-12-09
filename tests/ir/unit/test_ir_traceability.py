"""UF-09-03 build_metadata traceability (IR:REQ-020)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import small_run_config, write_atm_table  # noqa: E402

from irsim.runner.run import run_ir_scenario

# P0 run with a table atmosphere: the modules the chain must call (fixed expectation, REQ-020)
P0_TABLE_MODULES = {
    "irsim.runner.run_ir_scenario", "irsim.config.validate_ir_config", "irsim.config.load_ir_config_source",
    "irsim.config.normalize_ir_config", "irsim.config.check_ir_key_rules", "irsim.config.build_spectral_grid",
    "irsim.geometry.frame_times", "irsim.geometry.platform_positions", "irsim.config.derive_view_quantities",
    "irsim.geometry.select_up_reference", "irsim.geometry.camera_pose", "irsim.geometry.pixel_rays",
    "irsim.config.compute_ir_config_hash", "irsim.runner.select_ir_backend", "irsim.geometry.build_frame_set",
    "irsim.geometry.solar_position", "irsim.scene.assemble_scene", "irsim.scene.load_material_records",
    "irsim.scene.build_emissivity_model", "irsim.scene.build_brdf_model", "irsim.scene.parse_obj",
    "irsim.scene.transform_vertices", "irsim.scene.face_geometry", "irsim.scene.face_attributes",
    "irsim.scene.build_ground_model", "irsim.geometry.build_solar_spectrum", "irsim.radiometry.planck_radiance",
    "irsim.atmosphere.build_atmosphere_model", "irsim.atmosphere.load_atm_table",
    "irsim.atmosphere.resample_atm_table", "irsim.sensor.build_system_mtf", "irsim.runner.make_rng_streams",
    "irsim.sensor.make_fpn_maps", "irsim.products.init_partial_output", "irsim.runner.run_frame",
    "irsim.render.render_view", "irsim.render.sample_grid_rays", "irsim.render.clip_near_plane",
    "irsim.render.rasterize_cpu", "irsim.render.ground_intersections", "irsim.render.resolve_visibility",
    "irsim.render.build_shadow_map", "irsim.render.lit_by_shadow_map", "irsim.render.truth_layers",
    "irsim.atmosphere.table_state", "irsim.radiometry.compute_radiometry",
    "irsim.radiometry.resolve_material_temperature", "irsim.radiometry.p0_sample_radiance",
    "irsim.radiometry.pixel_average_radiance", "irsim.radiometry.brightness_temperature", "irsim.sensor.run_sensor",
    "irsim.sensor.focal_plane_irradiance", "irsim.sensor.apply_mtf_and_sample", "irsim.sensor.photon_detector",
    "irsim.products.write_frame", "irsim.runner.input_hash_and_version", "irsim.products.build_metadata",
}


def _mats(tmp_path):
    p = tmp_path / "mats.yaml"
    p.write_text(yaml.safe_dump({"materials": [
        {"id": "checked_paint", "status": "validated",
         "infrared": {"model": "band_gray", "sw": 0.9, "mw": 0.9, "lw": 0.9, "source": "lab 7"}},
        {"id": "guess_soil", "infrared": {"model": "band_gray", "sw": 0.7, "mw": 0.8, "lw": 0.9, "source": "guess"}},
        {"id": "unused", "infrared": {"model": "band_gray", "sw": 0.1, "mw": 0.1, "lw": 0.1, "source": "x"}},
    ]}), encoding="utf-8")
    return p


def test_model_assumptions_match_called_modules(tmp_path):
    atm = write_atm_table(tmp_path / "atm.npz", lam_um=(3.0, 5.0), view_deg=(0.0, 30.0, 60.0),
                          sun_deg=(0.0, 30.0, 60.0, 95.0))
    cfg = small_run_config(tmp_path, n_frames=2, material="checked_paint", background_material="guess_soil",
                           materials_db=[str(_mats(tmp_path))],
                           atmosphere={"model": "table", "table": {"path": str(atm)}})
    r = run_ir_scenario(cfg, tmp_path / "out", backend="cpu")
    meta = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    mods = {m["module"] for m in meta["model_assumptions"]}
    assert mods == P0_TABLE_MODULES
    assert not any("thermal" in m for m in mods)
    by_mod = {m["module"]: m for m in meta["model_assumptions"]}
    assert by_mod["irsim.geometry.solar_position"]["assumptions"] == ["A10"]
    assert by_mod["irsim.radiometry.p0_sample_radiance"]["equation"].startswith("IR:REQ-008")
    assert set(meta["material_sources"]) == {"checked_paint", "guess_soil"}
    assert meta["material_sources"]["checked_paint"] == {"source": "lab 7", "status": "validated", "index": 0}
    assert meta["atmosphere_source"]["model"] == "table" and meta["atmosphere_source"]["source"] == "synthetic test table"
    assert meta["solar_spectrum_source"].startswith("blackbody")


def test_unvalidated_material_warning(tmp_path):
    cfg = small_run_config(tmp_path, n_frames=1, material="checked_paint", background_material="guess_soil",
                           materials_db=[str(_mats(tmp_path))])
    r = run_ir_scenario(cfg, tmp_path / "out", backend="cpu")
    meta = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    assert {"code": "UNVALIDATED_MATERIAL", "detail": "guess_soil"} in meta["warnings"]
    assert ("UNVALIDATED_MATERIAL", "guess_soil") in r.warnings
    cfg2 = small_run_config(tmp_path, n_frames=1, material="checked_paint", background_material="checked_paint",
                            materials_db=[str(_mats(tmp_path))])
    r2 = run_ir_scenario(cfg2, tmp_path / "out2", backend="cpu")
    assert all(c != "UNVALIDATED_MATERIAL" for c, _ in r2.warnings)
