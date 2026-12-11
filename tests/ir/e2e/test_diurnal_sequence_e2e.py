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


def _check_pixel_temperatures(ctx, k, obj_id, truth, rng_m):
    """Every pixel's truth temperature equals, bit for bit, the model temperature of the facet it sees.

    The pixel → facet mapping is rebuilt here from the recorded range and the pixel ray (triangle
    containment, ground-cell index), not from the chain's face_idx or facet_of. Where float32 range
    rounding leaves a point within 2 mm of a facet edge, any of the touching facets is accepted.
    """
    from irsim.geometry.camera import pixel_rays

    pose, fac, t_model = ctx.frames.poses[k], ctx.facets, ctx.thermal.t_frames_k[k]
    ny, nx = obj_id.shape
    rc = np.stack(np.meshgrid(np.arange(ny), np.arange(nx), indexing="ij"), axis=-1).astype(float)
    pts = pose.origin_m + rng_m[..., None].astype(float) * pixel_rays(pose, rc)
    tri = ctx.mesh.vertices[ctx.mesh.faces]
    x0, y0, cell, nxc, nyc = fac.ground_grid
    eps = 2e-3
    seen = {"plate": 0, "cells": 0, "far": 0}
    for r in range(ny):
        for c in range(nx):
            x, y = pts[r, c, :2]
            if obj_id[r, c] == 0:                       # horizontal plate: 2-D containment in each triangle
                a, b, d = tri[:, 0, :2], tri[:, 1, :2], tri[:, 2, :2]
                inside = np.ones(len(tri), bool)
                for p, q in ((a, b), (b, d), (d, a)):
                    e = q - p
                    side = (e[:, 0] * (y - p[:, 1]) - e[:, 1] * (x - p[:, 0])) / np.linalg.norm(e, axis=1)
                    inside &= side >= -eps
                ids, key = np.nonzero(inside)[0], "plate"
            else:
                cand = {(int(np.floor((x + sx - x0) / cell)), int(np.floor((y + sy - y0) / cell)))
                        for sx in (-eps, eps) for sy in (-eps, eps)}
                ids = [fac.n_object + iy * nxc + ix if 0 <= ix < nxc and 0 <= iy < nyc else fac.far_index[-1]
                       for ix, iy in cand]
                key = "far" if ids == [fac.far_index[-1]] else "cells"
            assert len(ids) and truth[r, c] in t_model[ids], (k, r, c, key, truth[r, c], t_model[ids])
            seen[key] += 1
    return seen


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
    ctx = _prepare(validate_ir_config(cfg), None, IrRunLog())         # same deterministic thermal run
    rng_m = np.load(out / "truth_range_m.npy")
    for k in range(2):
        checked = _check_pixel_temperatures(ctx, k, obj_id[k], truth[k], rng_m[k])
        assert checked["plate"] > 20 and checked["cells"] > 200 and checked["far"] > 200, checked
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
