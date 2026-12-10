"""Temporal NETD through the public API, judged by IF-10 (IR:REQ-010 E2E, UF-10-10 chain)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import small_run_config  # noqa: E402

from irsim.evaluation.evaluate import evaluate_products
from irsim.runner.run import run_ir_scenario


@pytest.mark.slow
def test_temporal_netd_mw0_lw0_within_5pct(tmp_path):
    for preset, det in (("MW0", {"fpn_gain_pct": 0.0, "fpn_offset_e": 0.0, "dead_fraction": 0.0}),
                        ("LW0", {"fpn_gain_pct": 0.0, "fpn_offset_dn": 0.0, "dead_fraction": 0.0})):
        def cfg(t, seed):
            c = small_run_config(tmp_path, preset=preset, n_frames=64, seed=seed, background_material="blackbody",
                                 background_temperature_k=t)
            c["scene"]["objects"] = []
            c["sensor"]["detector"] = dict(det)
            c["sensor"]["frame"]["frame_rate_hz"] = 30.0
            return c
        cold = run_ir_scenario(cfg(300.0, 1), tmp_path / f"{preset}c", backend="cpu").bundle.output_dir
        hot = run_ir_scenario(cfg(301.0, 2), tmp_path / f"{preset}h", backend="cpu").bundle.output_dir
        m = evaluate_products({"netd": {"hot": hot, "cold": cold, "roi": (8, 40, 8, 56)}}, tmp_path / f"{preset}.json")
        n = m["items"]["netd"]
        assert n["pass"], (preset, n)
        if preset == "LW0":
            assert abs(n["measured"] - 0.05) <= 0.0025
