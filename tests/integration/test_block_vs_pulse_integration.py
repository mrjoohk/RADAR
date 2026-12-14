"""REQ-035: block update of the paths against the pulse-by-pulse reference (BOX1 scene, aperture fraction 1.0)."""
import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import EVIDENCE, gpu_or_skip  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.evaluation import evaluate_block_update  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import box1_config  # noqa: E402
from radarsim.trajectory import build_platform_state  # noqa: E402

CANDIDATES = (0.8, 0.4, 0.2, 0.1, 0.05, 0.025)


@pytest.mark.slow
def test_default_block_within_tolerance_of_pulse_update(tmp_path):
    """REQ-035: at the default block size the SLC differs from the pulse update by at most -30 dB, the shadow edges
    (read at max_order 1, Q-37) and the double-bounce line move by at most 0.1 cell, and every candidate is recorded."""
    gpu_or_skip()

    def run(name, max_order=2, **rt):
        cfg = box1_config(max_order=max_order, aperture_fraction=1.0, raytracing=rt, extra={"run": {"backend": "gpu"}})
        r = run_scenario(cfg, output_dir=tmp_path / name, options={"gpu_fallback": "forbid"})
        meta = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))["raytracing"]
        return r.bundle, validate_config(cfg), meta

    pulse, vc, meta = run("pulse", update="pulse")
    assert meta["update"] == "pulse" and meta["block_deg"] is None
    psi = math.degrees(vc.derived.processed_aperture_rad)
    bundles, vcs, stage = {}, {"pulse": vc}, {}
    dark = {"pulse": run("dark_pulse", 1, update="pulse")[0]}
    for deg in (c for c in CANDIDATES if c <= psi):
        bundles[deg], vcs[deg], m = run(f"b{deg}", update="block", block_deg=deg)
        assert m["update"] == "block" and m["block_deg"] == deg
        dark[deg] = run(f"dark_b{deg}", 1, update="block", block_deg=deg)[0]
        stage[deg] = sum(m["stage_s"].values())
    default = validate_config(box1_config(aperture_fraction=1.0)).derived.raytracing_block_deg
    path = evaluate_block_update(pulse, bundles, vcs, {
        "default_block_deg": default, "stage_s": stage, "pulse_stage_s": sum(meta["stage_s"].values()),
        "platform_state": build_platform_state(vc, None), "shadow_bundles": dark}, EVIDENCE / "block_update")
    out = json.loads(path.read_text(encoding="utf-8"))
    assert len(out["candidates"]) == len(bundles) and out["default_passes"], out
    assert all(c["shadow_edge_shift_cells"] is not None and c["line_shift_cells"] is not None for c in out["candidates"])
    assert out["next_larger_violates"] in (True, None)
