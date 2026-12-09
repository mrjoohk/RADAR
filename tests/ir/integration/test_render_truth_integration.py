"""IF-02 → IF-03 → IF-04 render chain (IR:REQ-006; UF-04-06, UF-04-12 chain verification)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import write_box_obj, write_plate_obj  # noqa: E402

from irsim.config.validate import validate_ir_config
from irsim.geometry.camera import project_points
from irsim.geometry.frames import build_frame_set
from irsim.render.view import render_view
from irsim.scene.assembly import assemble_scene
from irsim.scenarios import geom_ir0_config

MAT = {"box": {"material": "paint_black_metal", "temperature_k": 310.0}}


def _scene(tmp_path, obj_path, n=96, s=4, time_utc=None, material="box"):
    cfg = geom_ir0_config("MW0", objects=[{"id": "obj", "mesh_path": str(obj_path), "axes": "z_up",
                                           "parts": {material: MAT["box"]}}])
    cfg["sensor"]["fpa"] = {"nx": n, "ny": n}
    cfg["sensor"]["supersample"] = s
    if time_utc:
        cfg["scene"]["time_utc"] = time_utc
    v = validate_ir_config(cfg)
    fs = build_frame_set(v)
    mesh, ground, mats = assemble_scene(v)
    return v, fs, mesh, ground


def _render(v, fs, mesh, ground, backend="cpu"):
    s, M = v.get("sensor.supersample"), v.derived.margin_px
    texel = min(v.derived.gsd_aim_m) / (2 * s)
    return render_view(mesh, ground, fs.poses[0], fs.suns[0], s, M, texel, "builtin", backend)


def test_plate_projected_area_within_0p5pct(tmp_path):
    plate = write_plate_obj(tmp_path / "plate.obj", 20.0, 2.0, material="box")
    errs = {}
    for s in (2, 4, 8):
        v, fs, mesh, ground = _scene(tmp_path, plate, s=s)
        r = _render(v, fs, mesh, ground)
        measured = np.count_nonzero(r.sample.hit_kind == 0) / s ** 2
        rc, ok = project_points(fs.poses[0], mesh.vertices)
        assert ok.all()
        y, x = rc[:, 0], rc[:, 1]
        analytic = 0.5 * abs(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))
        assert analytic >= 400
        errs[s] = abs(measured / analytic - 1.0)
    assert errs[4] <= 0.005 and errs[8] < errs[2]


def test_hidden_faces_never_visible(tmp_path):
    cube = write_box_obj(tmp_path / "cube.obj", 4, 4, 4)
    v, fs, mesh, ground = _scene(tmp_path, cube)
    r = _render(v, fs, mesh, ground)
    cam = fs.poses[0].origin_m
    centres = mesh.vertices[mesh.faces].mean(axis=1)
    hidden = np.nonzero(np.einsum("ij,ij->i", cam - centres, mesh.normal) < 0)[0]
    assert hidden.size >= 4
    seen = np.unique(r.sample.face_idx[r.sample.hit_kind == 0])
    assert not set(seen.tolist()) & set(hidden.tolist())
    tr = r.truth
    assert set(np.unique(tr.object_id).tolist()) == {-1, 0}
    c = (fs.poses[0].ny - 1) // 2
    assert tr.object_id[c, c] == 0 and tr.object_id[0, 0] == -1 and tr.object_id[-1, -1] == -1
    assert tr.material_id[c, c] == 0 and tr.material_id[0, 0] == 1           # paint, soil (background)
    assert r.diag["exact_hit_failures"] <= 0.001 * np.count_nonzero(r.sample.hit_kind == 0)


def test_pole_shadow_in_rendered_view(tmp_path):
    pole = write_box_obj(tmp_path / "pole.obj", 1, 1, 10)
    v, fs, mesh, ground = _scene(tmp_path, pole, time_utc="2026-06-20T22:58:00Z")
    sun = fs.suns[0]
    elev = 90.0 - math.degrees(sun.zenith_rad)
    assert abs(elev - 30.0) < 0.2
    r = _render(v, fs, mesh, ground)
    sf = r.sample
    shade = (sf.hit_kind != 0) & (sf.sunlit == 0)
    pts = sf.point_m[shade]
    away = -np.array([sun.dir_enu[0], sun.dir_enu[1]])
    away /= np.linalg.norm(away)
    along = pts[:, :2] @ away
    # farthest shadow point from the pole axis vs the analytic tip (H/tan(elev) beyond the footprint corner)
    corner = max(abs(np.array([sx, sy]) @ away) for sx in (-0.5, 0.5) for sy in (-0.5, 0.5))
    expected = corner + 10.0 / math.tan(math.radians(elev))
    spacing = max(v.derived.gsd_aim_m) / v.get("sensor.supersample")
    texel = r.diag["shadow_texel_m"]
    assert abs(along.max() - expected) <= texel + spacing
    ang = math.degrees(math.atan2(pts[:, 0].mean(), pts[:, 1].mean())) % 360
    assert abs((ang - (math.degrees(sun.azimuth_rad) + 180.0) + 180) % 360 - 180) <= 1.0
    assert r.truth.sunlit.dtype == np.uint8 and r.truth.sunlit.max() == 1


@pytest.mark.gpu
def test_cpu_gpu_render_equivalence(tmp_path):
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    cube = write_box_obj(tmp_path / "cube.obj", 4, 4, 4)
    v, fs, mesh, ground = _scene(tmp_path, cube, time_utc="2026-06-20T22:58:00Z")
    a = _render(v, fs, mesh, ground, "cpu")
    b = _render(v, fs, mesh, ground, "gpu")
    for name in ("hit_kind", "face_idx", "sunlit"):
        same = np.mean(getattr(a.sample, name) == getattr(b.sample, name))
        assert same >= 0.9999, name
