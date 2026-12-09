"""IF-02 → IF-04 (IR:REQ-002; UF-02-11 chain verification)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import write_cube_obj  # noqa: E402

from irsim.config.validate import validate_ir_config
from irsim.geometry.frames import build_frame_set
from irsim.render.view import render_view
from irsim.scene.assembly import assemble_scene
from irsim.scenarios import geom_ir0_config


def test_cube_scene_attributes_reach_truth_layers(tmp_path):
    cube = write_cube_obj(tmp_path / "cube.obj", half=3.0)            # sides 'paint', caps 'metal'
    obj = {"id": "box", "mesh_path": str(cube), "axes": "z_up", "position_m": [0.0, 0.0, 3.0],
           "parts": {"paint": {"material": "paint_black_metal", "temperature_k": 310.0},
                     "metal": {"material": "aluminum_bare", "temperature_k": 320.0}}}
    region = {"polygon_m": [[-40, -40], [40, -40], [40, -8], [-40, -8]], "material": "asphalt",
              "temperature_k": 305.0}
    cfg = geom_ir0_config("MW0", objects=[obj])
    cfg["scene"]["ground"]["regions"] = [region]
    cfg["sensor"]["fpa"] = {"nx": 96, "ny": 96}
    v = validate_ir_config(cfg)
    fs = build_frame_set(v)
    mesh, ground, mats = assemble_scene(v)
    ids = {m.id: m.index for m in mats}
    s, M = v.get("sensor.supersample"), v.derived.margin_px
    r = render_view(mesh, ground, fs.poses[0], fs.suns[0], s, M, min(v.derived.gsd_aim_m) / (2 * s))
    tr = r.truth
    on_obj = tr.object_id == 0
    assert on_obj.sum() > 50
    assert set(np.unique(tr.material_id[on_obj]).tolist()) == {ids["paint_black_metal"], ids["aluminum_bare"]}
    ground_mats = set(np.unique(tr.material_id[~on_obj]).tolist())
    assert ground_mats == {ids["asphalt"], ids["soil_dry"]}
    # every object sample maps back to a face of the cube with the right material
    hk = r.sample.hit_kind
    f = r.sample.face_idx[hk == 0]
    assert np.all(mesh.object_idx[f] == 0)
    assert np.all(r.sample.region_idx[hk == 1] == 0) and np.all(r.sample.region_idx[hk == 2] == -1)
