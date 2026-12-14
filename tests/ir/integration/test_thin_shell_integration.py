"""Thin plates exposed on both sides (back = exposed): back facets, solver and rendering (IR:REQ-015)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config  # noqa: E402

from irsim.config.validate import validate_ir_config  # noqa: E402
from irsim.errors import IrRunLog  # noqa: E402
from irsim.runner.run import _prepare, run_ir_scenario  # noqa: E402

TIMES = ("2026-06-20T23:30:00Z",)                       # 08:30 local: sun in the east


def _plate(tmp_path):
    """Vertical 16 m × 12 m plate in the plane x = 0, front normal +x (east). GEOM-IR0 looks from −x: back side."""
    p = tmp_path / "plate.obj"
    p.write_text("v 0 -8 0.5\nv 0 8 0.5\nv 0 8 12.5\nv 0 -8 12.5\nusemtl p\nf 1 2 3 4\n", encoding="utf-8")
    return p


def _cfg(tmp_path, back):
    part = {"material": "armor_cover", **({"back": back} if back else {})}          # insulated: sides differ
    obj = {"id": "plate", "mesh_path": str(_plate(tmp_path)), "axes": "z_up", "parts": {"p": part}}
    return p1_config(tmp_path, times=TIMES, objects=[obj], thermal_over={"max_facet_m": 4.0})


def test_back_side_seen_by_sensor(tmp_path):
    cfg = _cfg(tmp_path, {"type": "exposed"})
    res = run_ir_scenario(cfg, tmp_path / "exposed", backend="cpu")
    assert "FACES_SEEN_FROM_BEHIND" not in [c for c, _ in res.warnings]
    ctx = _prepare(validate_ir_config(cfg), None, IrRunLog())
    fac, th = ctx.facets, ctx.thermal
    front = np.arange(fac.n_object)
    back = fac.back_of[front]
    assert np.all(back >= 0) and np.all(fac.kind[back] == 3) and np.allclose(fac.normal[back], -fac.normal[front])
    t_front, t_back = th.t_frames_k[0][front], th.t_frames_k[0][back]
    assert np.mean(t_front - t_back) > 2.0                                  # the sunlit east face is warmer
    out = res.bundle.output_dir
    obj = np.load(out / "truth_object_id.npy")[0]
    inner = ndimage.binary_erosion(obj == 0, iterations=2)
    truth = np.load(out / "truth_temperature_k.npy")[0][inner]
    assert inner.sum() > 20
    assert np.min(np.abs(truth[:, None] - t_back[None, :]), axis=1).max() <= 1e-3     # every pixel is a back facet
    assert np.min(np.abs(truth[:, None] - t_front[None, :]), axis=1).min() > 0.5
    adia = run_ir_scenario(_cfg(tmp_path, None), tmp_path / "adiabatic", backend="cpu")
    assert "FACES_SEEN_FROM_BEHIND" in [c for c, _ in adia.warnings]


def test_subdivided_plate_has_no_cracks(tmp_path):
    """Sensor samples never see the ground through a subdivided plate (no T-junction cracks)."""
    from irsim.geometry.frames import build_frame_set
    from irsim.render.view import render_view
    from irsim.scene.assembly import assemble_scene

    p = tmp_path / "flat.obj"
    p.write_text("v -6 -6 0.3\nv 6 -6 0.3\nv 6 6 0.3\nv -6 6 0.3\nusemtl p\nf 1 2 3 4\n", encoding="utf-8")
    obj = {"id": "flat", "mesh_path": str(p), "axes": "z_up", "parts": {"p": {"material": "armor_olive"}}}
    cfg = p1_config(tmp_path, objects=[obj], n=160, thermal_over={"max_facet_m": 0.1})
    v = validate_ir_config(cfg)
    fs = build_frame_set(v)
    mesh, ground, _ = assemble_scene(v, IrRunLog())
    rr = render_view(mesh, ground, fs.poses[0], fs.suns[0], v.get("sensor.supersample"), v.derived.margin_px, 0.05,
                     "builtin", "cpu")
    pts, hk = rr.sample.point_m, rr.sample.hit_kind
    under = (np.abs(pts[..., 0]) < 5.5) & (np.abs(pts[..., 1]) < 5.5) & (hk != 0)
    assert mesh.n_faces > 10000 and (hk == 0).sum() > 1000 and int(under.sum()) == 0
