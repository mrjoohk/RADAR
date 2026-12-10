"""Shadow and sky-view coupling in the thermal model (IR:REQ-014; UF-05-07 chain verification)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config, write_box_obj  # noqa: E402

from radarsim.runner import probe_gpu

from irsim.config.validate import validate_ir_config
from irsim.errors import IrRunLog
from irsim.runner.run import _prepare

BACKEND = "gpu" if probe_gpu() else "cpu"


def test_shadowed_ground_cools(tmp_path):
    pole = write_box_obj(tmp_path / "pole.obj", 1, 1, 6, material="p")
    objs = [{"id": "pole", "mesh_path": str(pole), "axes": "z_up", "parts": {"p": {"material": "paint_black_metal"}}}]
    cfg = p1_config(tmp_path, objects=objs, times=("2026-06-21T05:00:00Z",))       # afternoon, sun in the west
    ctx = _prepare(validate_ir_config(cfg), None, IrRunLog(), BACKEND)
    fac, th = ctx.facets, ctx.thermal
    cells = np.nonzero(fac.kind == 1)[0]
    t = th.t_frames_k[0][cells].astype(float)
    c = fac.center_m[cells]
    sun = ctx.frames.suns[0].dir_enu
    away = -np.array([sun[0], sun[1]]) / np.hypot(sun[0], sun[1])
    along = c[:, :2] @ away
    across = np.abs(c[:, :2] @ np.array([-away[1], away[0]]))
    shadow = (along > 1.5) & (along < 5.0) & (across < 0.3)                # inside the recent pole shadow
    open_ = (np.hypot(c[:, 0], c[:, 1]) > 8.0)
    assert shadow.sum() >= 2 and t[shadow].mean() < t[open_].mean() - 1.0
    # the pole's walls see less sky than the open ground
    v = th.v_sky
    assert np.all(v[fac.kind == 0][np.abs(fac.normal[fac.kind == 0, 2]) < 0.5] < 0.6)
    assert np.mean(v[cells][open_]) > 0.98
