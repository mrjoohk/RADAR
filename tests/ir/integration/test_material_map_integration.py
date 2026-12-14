"""Texture material maps through assembly, rendering and the thermal model (IR:REQ-023)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config, write_index_png, write_textured_plate_obj  # noqa: E402

pytest.importorskip("PIL")

from irsim.config.validate import validate_ir_config  # noqa: E402
from irsim.errors import ConfigError, IrRunLog  # noqa: E402
from irsim.runner.run import _prepare, run_ir_scenario  # noqa: E402
from irsim.scenarios import geom_ir0_config  # noqa: E402
from irsim.scene.assembly import assemble_scene  # noqa: E402


def _obj(tmp_path, lut, material="soil_dry", **extra):
    png = write_index_png(tmp_path / "half.png", [[0, 1]])
    part = {"material": material, "material_map": {"image": str(png), "lut": lut}, **extra}
    return {"id": "plate", "mesh_path": str(write_textured_plate_obj(tmp_path / "plate.obj")), "axes": "z_up",
            "parts": {"plate": part}}


def test_half_and_half_plate(tmp_path):
    obj = _obj(tmp_path, {0: "blackbody", 1: "gray_0p7"}, temperature_k=310.0)
    cfg = geom_ir0_config("LW0", objects=[obj])
    cfg["sensor"]["fpa"] = {"nx": 96, "ny": 64}
    out = run_ir_scenario(cfg, tmp_path / "p0", backend="cpu").bundle.output_dir
    import json
    meta = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    idx = {k: v["index"] for k, v in meta["material_sources"].items()}
    mat = np.load(out / "truth_material_id.npy")[0]
    plate = np.load(out / "truth_object_id.npy")[0] == 0
    a, b = plate & (mat == idx["blackbody"]), plate & (mat == idx["gray_0p7"])
    assert a.sum() > 50 and b.sum() > 50 and (a | b).sum() == plate.sum()
    assert abs(a.sum() / plate.sum() - 0.5) <= 0.05
    for r in np.nonzero(a.any(axis=1) & b.any(axis=1))[0]:                # one clean boundary per row
        ca, cb = np.nonzero(a[r])[0], np.nonzero(b[r])[0]
        assert ca.max() < cb.min() or cb.max() < ca.min()
    bt = np.load(out / "brightness_temp_k.npy")[0]
    ia, ib = ndimage.binary_erosion(a, iterations=2), ndimage.binary_erosion(b, iterations=2)
    assert bt[ia].mean() - bt[ib].mean() > 3.0                            # ε 1.0 versus 0.7 at the same 310 K
    assert len(meta["scene_models"][0]["material_maps"][0]["sha256"]) == 64


def test_thermal_facets_follow_the_map(tmp_path):
    obj = _obj(tmp_path, {0: "armor_olive", 1: "armor_carc383"}, material="armor_olive")
    cfg = p1_config(tmp_path, times=("2026-06-21T03:30:00Z",), objects=[obj], thermal_over={"max_facet_m": 5.0})
    ctx = _prepare(validate_ir_config(cfg), None, IrRunLog())
    names = {m.index: m.id for m in ctx.materials}
    fac, t = ctx.facets, ctx.thermal.t_frames_k[0]
    mats = np.array([names[int(i)] for i in fac.material_idx[:fac.n_object]])
    olive, carc = mats == "armor_olive", mats == "armor_carc383"
    area = fac.area_m2[:fac.n_object]
    assert abs(area[olive].sum() - area[carc].sum()) / area.sum() <= 0.05
    assert t[:fac.n_object][olive].mean() - t[:fac.n_object][carc].mean() > 2.0


def test_material_map_errors(tmp_path):
    bad = _obj(tmp_path, {0: "blackbody", 1: "gray_0p7"}, temperature_k=300.0)
    bad["mesh_path"] = str(write_textured_plate_obj(tmp_path / "nouv.obj", with_uv=False))
    for obj, rule in ((bad, "missing_uv"),
                      (_obj(tmp_path, {0: "blackbody", 1: "nope"}, temperature_k=300.0), "unknown_material"),
                      (_obj(tmp_path, {0: "armor_olive"}, material="armor_olive", thickness_m=0.01),
                       "conflicting_fields")):
        with pytest.raises(ConfigError) as ei:
            assemble_scene(validate_ir_config(geom_ir0_config("LW0", objects=[obj])), IrRunLog())
        assert ei.value.violated_rule == rule
