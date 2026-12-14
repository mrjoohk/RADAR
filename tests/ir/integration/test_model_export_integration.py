"""P1 run with face temperatures → USD (/ glTF) export round trip (IR:REQ-022; UF-12-06 ~ 08 chain)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config, write_cube_usda  # noqa: E402

pytest.importorskip("pxr")

from irsim.errors import ProductError  # noqa: E402
from irsim.runner.run import run_ir_scenario  # noqa: E402

TIMES = ("2026-06-20T18:00:00Z", "2026-06-21T03:30:00Z")


def _run(tmp_path, model, name="run", **obj):
    cfg = p1_config(tmp_path, times=TIMES, objects=[{"id": "cube", "mesh_path": str(model), "position_m": [0, 0, 1.2],
                                                       **obj}], thermal_over={"max_facet_m": 0.8})
    cfg["output"] = {"face_temperature": True}
    return run_ir_scenario(cfg, tmp_path / name, backend="cpu").bundle.output_dir


def test_usd_round_trip(tmp_path):
    from pxr import Usd, UsdGeom

    from irsim.interop.export import export_usd_results
    model = write_cube_usda(tmp_path / "cube.usda", material_tags={"paint": {"irsim:material": "paint_black_metal"},
                                                                   "metal": {"irsim:material": "aluminum_bare",
                                                                             "irsim:temperatureK": 320.0}})
    out = _run(tmp_path, model)
    meta = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    face = np.load(out / "face_temperature_k.npy")
    assert face.shape == (2, 12) and np.all(np.isfinite(face))
    assert np.all(face[:, 8:] == np.float32(320.0)) and np.ptp(face[:, :8]) > 0.0      # caps fixed, sides solved
    assert meta["scene_models"][0]["n_faces"] == 12
    assert any(a["name"] == "face_temperature_k" for a in meta["arrays"])
    layer = export_usd_results(out, tmp_path / "result.usda")
    stage = Usd.Stage.Open(str(layer))
    pv = UsdGeom.PrimvarsAPI(stage.GetPrimAtPath("/World/Cube")).GetPrimvar("irsim:temperatureK")
    assert pv.GetInterpolation() == UsdGeom.Tokens.uniform
    assert pv.GetAttr().GetTimeSamples() == [0.0, 1.0]
    for k in range(2):
        per_poly = np.asarray(pv.Get(Usd.TimeCode(k)))
        assert per_poly.shape == (6,)
        expect = 0.5 * (face[k, 0::2] + face[k, 1::2])                 # two equal-area triangles per quad
        assert np.max(np.abs(per_poly - expect)) <= 1e-3
    assert list(stage.GetRootLayer().customLayerData["irsim"]["frames_utc"]) == list(TIMES)
    model.write_text(model.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    with pytest.raises(ProductError) as ei:
        export_usd_results(out, tmp_path / "again.usda")
    assert ei.value.code == "model_changed"


def test_gltf_round_trip(tmp_path):
    from ir_support import write_cube_gltf

    from irsim.interop.export import export_gltf_results
    from irsim.interop.gltf_io import _accessor, _load_doc, read_gltf_mesh
    model = write_cube_gltf(tmp_path / "cube.glb", material_extras={"paint": {"material": "paint_black_metal"},
                                                                     "metal": {"material": "aluminum_bare",
                                                                               "temperature_k": 320.0}})
    out = _run(tmp_path, model, "grun")
    face = np.load(out / "face_temperature_k.npy")
    assert face.shape == (2, 12) and np.all(face[:, 8:] == np.float32(320.0))
    glb = export_gltf_results(out, tmp_path / "result.glb", frame=1)
    doc, bufs = _load_doc(glb)
    assert doc["asset"]["extras"]["irsim"]["frame_utc"] == TIMES[1]
    lo, hi = doc["asset"]["extras"]["irsim"]["color_scale_k"]
    back = read_gltf_mesh(glb)
    src = read_gltf_mesh(model)
    assert np.max(np.abs(back.raw.vertices[back.raw.faces] - src.raw.vertices[src.raw.faces])) <= 1e-6
    col = np.concatenate([_accessor(doc, bufs, p["attributes"]["COLOR_0"], "t")
                          for p in doc["meshes"][0]["primitives"]])[::3, 0]
    expect = np.clip((face[1].astype(np.float64) - lo) / (hi - lo), 0, 1)
    assert np.max(np.abs(col - expect)) <= 1e-6
    model.write_bytes(model.read_bytes() + b" ")
    with pytest.raises(ProductError) as ei:
        export_gltf_results(out, tmp_path / "again.glb", frame=0)
    assert ei.value.code == "model_changed"
