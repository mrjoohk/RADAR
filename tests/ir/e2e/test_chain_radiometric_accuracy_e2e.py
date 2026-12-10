"""End-to-end radiometric and geometric accuracy (IR:REQ-017) judged by the independent IF-10 code."""
from __future__ import annotations

import pytest

from radarsim.runner import probe_gpu

from irsim.config.validate import validate_ir_config
from irsim.evaluation.evaluate import evaluate_products
from irsim.geometry.camera import pixel_rays
from irsim.geometry.frames import build_frame_set
from irsim.runner.run import run_ir_scenario
from irsim.scenarios import geom_ir0_config

GPU = probe_gpu()
BACKEND = "gpu" if GPU else "cpu"


def _ideal_optics(cfg):
    cfg["sensor"]["optics"] = {"tau": 1.0, "optics_emission": False, "cos4": False}
    cfg["sensor"]["detector"] = {"fpn_gain_pct": 0.0, "dead_fraction": 0.0}
    return cfg


@pytest.mark.slow
def test_blackbody_brightness_within_10mK(tmp_path):
    # full SENSSET FPA on the GPU; a 128 × 128 FPA keeps the CPU run short (ROI is the central 100 × 100)
    for preset in ("SW0", "MW0", "LW0"):
        for t in (250.0, 300.0, 400.0):
            cfg = _ideal_optics(geom_ir0_config(preset, background_material="blackbody", background_temperature_k=t))
            if not GPU:
                cfg["sensor"]["fpa"] = {"nx": 128, "ny": 128}
            r = run_ir_scenario(cfg, tmp_path / f"{preset}_{t:g}", backend=BACKEND)
            meta_proj = validate_ir_config(cfg)
            ny, nx = meta_proj.get("sensor.fpa.ny"), meta_proj.get("sensor.fpa.nx")
            r0, c0 = ny // 2 - 50, nx // 2 - 50
            m = evaluate_products({"brightness": {"bundle": r.bundle.output_dir, "roi": (r0, r0 + 100, c0, c0 + 100),
                                                  "expected_k": t}}, tmp_path / f"m_{preset}_{t:g}.json")
            b = m["items"]["brightness"]
            assert b["pass"], (preset, t, b)


@pytest.mark.slow
def test_point_targets_centroid_within_0p1px(tmp_path):
    for preset in ("SW0", "MW0", "LW0"):
        cfg = _ideal_optics(geom_ir0_config(preset, background_material="blackbody", background_temperature_k=300.0))
        cfg["sensor"]["fpa"] = {"nx": 256, "ny": 192}
        cfg["sensor"]["supersample"] = 8
        v = validate_ir_config(cfg)
        pose = build_frame_set(v).poses[0]
        half = 1.5 * max(v.derived.gsd_aim_m)                 # side = 3 × the larger aim-point GSD
        pts, regions = [], []
        for fr in (0.2, 0.5, 0.8):
            for fc in (0.2, 0.5, 0.8):
                d = pixel_rays(pose, [[fr * (pose.ny - 1), fc * (pose.nx - 1)]])[0]
                p = pose.origin_m - pose.origin_m[2] / d[2] * d
                x, y = float(p[0]), float(p[1])
                regions.append({"polygon_m": [[x - half, y - half], [x + half, y - half], [x + half, y + half],
                                              [x - half, y + half]], "material": "blackbody", "temperature_k": 330.0})
                pts.append([x, y, 0.0])
        cfg["scene"]["ground"]["regions"] = regions
        r = run_ir_scenario(cfg, tmp_path / preset, backend=BACKEND)
        m = evaluate_products({"geometry": {"bundle": r.bundle.output_dir, "points_enu": pts, "roi_half_px": 8}},
                              tmp_path / f"{preset}.json")
        g = m["items"]["geometry"]
        assert g["pass"] and not g["points_skipped"], (preset, g)
