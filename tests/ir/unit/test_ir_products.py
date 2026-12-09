"""IF-09 products (IR:REQ-011; UF-09-01, 02, 04, 05)."""
from __future__ import annotations

import json

import numpy as np
import pytest

from irsim.errors import ProductError
from irsim.products import writer as W
from irsim.products.writer import (UNITS, array_specs, finalize_products, init_partial_output, validate_ir_metadata,
                                   write_dead, write_frame)
from irsim.types import FrameProducts

K, NY, NX = 2, 3, 4


def _frame(v=1.0):
    t = {"material_id": np.zeros((NY, NX), np.int16), "object_id": np.full((NY, NX), -1, np.int16),
         "temperature_k": np.full((NY, NX), 300.0), "range_m": np.full((NY, NX), 4000.0),
         "sunlit": np.ones((NY, NX), np.uint8), "view_zenith_deg": np.full((NY, NX), 45.0)}
    return FrameProducts(np.full((NY, NX), 7, np.uint16), np.full((NY, NX), v), np.zeros((NY, NX), np.uint8),
                         np.full((NY, NX), 2.5), np.full((NY, NX), 300.0), t)


def _minimal_meta():
    return {"schema_version": "1.0", "code_version": "irsim 0.1.0", "config_hash": "a" * 64, "input_hash": "b" * 64,
            "backend_used": "cpu", "seed": 0, "phase": "P0", "radiometry_mode": "p0", "timing_s": {"total": 1.0},
            "frames": [{"k": 0, "t_s": 0.0, "t_utc": "2026-06-21T03:00:00+00:00", "pos_m": [0.0, 0.0, 3000.0],
                        "R_cam2enu": [[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]],
                        "sun": {"zenith_rad": 0.25, "azimuth_rad": 2.5, "earth_sun_au": 1.016, "below_horizon": False}}],
            "projection": {"aim_point_m": [0.0, 0.0, 0.0], "focal_m": 0.2, "pitch_m": 1.5e-5, "nx": NX, "ny": NY,
                           "supersample": 4, "margin_px": 4, "up_ref": [0.0, 0.0, 1.0]},
            "solar_enabled": True, "sensor": {}, "model_assumptions": [], "material_sources": {},
            "atmosphere_source": {"model": "none"}, "solar_spectrum_source": "blackbody", "thermal": None,
            "warnings": [], "arrays": [], "diagnostics": {}}


def test_init_partial_output_rules(tmp_path):
    specs = array_specs(K, NY, NX, ("material_id", "v_sky"), "P0")
    names = [s[0] for s in specs]
    assert names == ["dn", "signal_ideal", "saturated", "radiance_ap", "brightness_temp_k", "dead",
                     "truth_material_id"]                              # v_sky only in P1
    assert "truth_v_sky" in [s[0] for s in array_specs(K, NY, NX, ("v_sky",), "P1")]
    out = tmp_path / "out"
    stale = tmp_path / "out.partial"
    stale.mkdir()
    (stale / "junk.txt").write_text("old", encoding="utf-8")
    p = init_partial_output(out, specs)
    assert p.work_dir == stale and not (stale / "junk.txt").exists() and p.store.get("dn").shape == (K, NY, NX)
    p.discard()
    assert not stale.exists()
    full = tmp_path / "full"
    full.mkdir()
    (full / "x").write_text("x", encoding="utf-8")
    with pytest.raises(ProductError) as ei:
        init_partial_output(full, specs)
    assert ei.value.code == "output_exists"
    empty = tmp_path / "empty"
    empty.mkdir()
    init_partial_output(empty, specs).discard()                        # an empty existing directory is fine


def test_write_frame_rows_and_guards(tmp_path):
    p = init_partial_output(tmp_path / "o", array_specs(K, NY, NX, ("material_id", "temperature_k"), "P0"))
    try:
        write_frame(p, 1, _frame(3.25), ("material_id", "temperature_k"))
        assert p.store.get("signal_ideal")[1, 0, 0] == np.float32(3.25)
        assert p.store.get("truth_temperature_k").dtype == np.float32
        with pytest.raises(ProductError) as ei:
            write_frame(p, 1, _frame(), ("material_id",))
        assert ei.value.code == "frame_rewritten"
        with pytest.raises(ProductError) as ei:
            write_frame(p, 2, _frame(), ())
        assert ei.value.code == "bad_frame_index"
        f = _frame()
        wrong = FrameProducts(np.zeros((NY, NX + 1), np.uint16), f.signal_ideal, f.saturated, f.radiance_ap,
                              f.brightness_temp_k, f.truth)
        with pytest.raises(ProductError) as ei:
            write_frame(p, 0, wrong, ())
        assert ei.value.code == "shape_mismatch"
        wrong_dt = FrameProducts(np.zeros((NY, NX), np.int32), f.signal_ideal, f.saturated, f.radiance_ap,
                                 f.brightness_temp_k, f.truth)
        with pytest.raises(ProductError) as ei:
            write_frame(p, 0, wrong_dt, ())
        assert ei.value.code == "dtype_mismatch"
    finally:
        p.discard()


def test_metadata_schema_accept_and_reject():
    m = _minimal_meta()
    assert validate_ir_metadata(m)
    for mutate in (lambda d: d.pop("frames"), lambda d: d.__setitem__("extra", 1),
                   lambda d: d.__setitem__("config_hash", "xyz"),
                   lambda d: d["model_assumptions"].append({"module": "radarsim.x", "assumptions": [], "equation": ""}),
                   lambda d: d["arrays"].append({"name": "sigma0", "file": "a.npy", "shape": [1], "dtype": "uint16",
                                                 "unit": "", "sha256": "c" * 64})):
        d = json.loads(json.dumps(m))
        mutate(d)
        with pytest.raises(ProductError) as ei:
            validate_ir_metadata(d)
        assert ei.value.code == "metadata_schema"
    with pytest.raises(ProductError) as ei:
        validate_ir_metadata(m, schema_path=W.SCHEMA_PATH.with_name("nope.json"))
    assert ei.value.code == "schema_missing"


def _filled(tmp_path, name="o"):
    p = init_partial_output(tmp_path / name, array_specs(K, NY, NX, ("material_id",), "P0"))
    for k in range(K):
        write_frame(p, k, _frame(k + 0.5), ("material_id",))
    write_dead(p, np.zeros((NY, NX), np.uint8))
    return p


def test_finalize_cleans_partial_on_failure(tmp_path, monkeypatch):
    units = {**UNITS, "signal_ideal": "e-"}
    b = finalize_products(_filled(tmp_path), _minimal_meta(), "npy", units)
    assert b.metadata_path.is_file() and not (tmp_path / "o.partial").exists()
    meta = json.loads(b.metadata_path.read_text(encoding="utf-8"))
    assert {a["name"] for a in meta["arrays"]} == {"dn", "signal_ideal", "saturated", "radiance_ap",
                                                    "brightness_temp_k", "dead", "truth_material_id"}
    sig = next(a for a in meta["arrays"] if a["name"] == "signal_ideal")
    assert sig["unit"] == "e-" and np.load(b.output_dir / "signal_ideal.npy")[1, 0, 0] == np.float32(1.5)

    def boom(path, chunk=1 << 20):
        raise OSError("simulated disk failure")
    monkeypatch.setattr(W, "sha256_file", boom)
    with pytest.raises(ProductError) as ei:
        finalize_products(_filled(tmp_path, "f"), _minimal_meta(), "npy", units)
    assert ei.value.code == "write_failed"
    assert not (tmp_path / "f" / "metadata.json").exists() and not (tmp_path / "f.partial").exists()
    monkeypatch.undo()
    bad = _minimal_meta()
    bad["frames"] = "nope"
    with pytest.raises(ProductError) as ei:
        finalize_products(_filled(tmp_path, "g"), bad, "npy", units)
    assert ei.value.code == "metadata_schema" and not (tmp_path / "g").exists()
    with pytest.raises(ProductError) as ei:
        finalize_products(_filled(tmp_path, "h"), _minimal_meta(), "tiff", units)
    assert ei.value.code == "unknown_format" and not (tmp_path / "h.partial").exists()
