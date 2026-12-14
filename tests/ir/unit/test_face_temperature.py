"""UF-12-06 aggregate_face_temperature, UF-12-07/08 export guards (IR:REQ-022)."""
from __future__ import annotations

import json

import numpy as np
import pytest

from irsim.errors import ConfigError, ProductError
from irsim.interop.mapping import aggregate_face_temperature
from irsim.types import SceneMesh


def _mesh(obj, src, area):
    f = len(obj)
    z = np.zeros(f)
    return SceneMesh(np.zeros((3, 3)), np.zeros((f, 3), dtype=np.int32), np.tile([0.0, 0.0, 1.0], (f, 1)),
                     np.asarray(area, dtype=np.float64), z.astype(np.int16), np.asarray(obj, dtype=np.int16),
                     z.astype(np.int16), z * np.nan, ("a", "b"), src_face=np.asarray(src, dtype=np.int32),
                     n_src=(3, 2))


def test_area_weighted_mean_of_subfacets():
    # object a: source faces 0 (split in two), 2 (whole), 1 removed as degenerate; object b: faces 0, 1
    mesh = _mesh([0, 0, 0, 1, 1], [0, 0, 2, 0, 1], [1.0, 3.0, 2.0, 1.0, 1.0])
    t = np.array([[300.0, 310.0, 320.0, 330.0, 340.0, 999.0],              # last column: a ground cell
                  [200.0, 200.0, 250.0, 260.0, 270.0, 999.0]], dtype=np.float32)
    out = aggregate_face_temperature(t, mesh, mesh.n_src)
    assert out.shape == (2, 5) and out.dtype == np.float32
    assert out[0, 0] == pytest.approx((300 * 1 + 310 * 3) / 4, rel=1e-6) and np.isnan(out[0, 1])
    assert out[0, 2] == pytest.approx(320.0) and out[0, 3:].tolist() == [330.0, 340.0]
    assert out[1].tolist()[2:] == [250.0, 260.0, 270.0]


def test_export_guards(tmp_path):
    from irsim.interop.export import export_gltf_results, export_usd_results
    run = tmp_path / "run"
    run.mkdir()
    model = tmp_path / "m.usda"
    model.write_text("#usda 1.0\n", encoding="utf-8")
    meta = {"frames": [{"t_utc": "2026-06-21T03:00:00Z"}],
            "scene_models": [{"id": "a", "mesh_path": str(model), "format": "usd", "sha256": "0" * 64, "n_faces": 2}],
            "arrays": []}
    (run / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ProductError) as ei:
        export_usd_results(run, tmp_path / "o.usda")
    assert ei.value.code == "missing_product"
    np.save(run / "face_temperature_k.npy", np.full((1, 2), 300.0, dtype=np.float32))
    with pytest.raises(ProductError) as ei:
        export_usd_results(run, tmp_path / "o.usda")
    assert ei.value.code == "model_changed"
    with pytest.raises(ConfigError) as ei:
        export_gltf_results(run, tmp_path / "o.glb", frame=3)
    assert ei.value.violated_rule == "out_of_range"
    with pytest.raises(ConfigError) as ei:
        export_usd_results(run, tmp_path / "o.usda", object_id="nope")
    assert ei.value.violated_rule == "unknown_object"
