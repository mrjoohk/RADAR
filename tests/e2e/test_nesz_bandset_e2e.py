"""REQ-021 E2E: noise-only NESZ vs the independent prediction on every band; Pt x10 -> -10 dB."""
import json
from pathlib import Path

import pytest

from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config
from radarsim.testing import preferred_backend

REPORTS = Path(__file__).resolve().parents[2] / "reports" / "radiometry"


@pytest.mark.slow
def test_nesz_matches_prediction_within_0p5db(tmp_path):
    out = {}
    for band in "LCX":
        meas = {}
        for pt in (100.0, 1000.0):
            cfg = geom0_config(band, targets=[], noise=True, pt_w=pt, grid_cells=(50.5, 50.5))
            res = run_scenario(cfg, output_dir=tmp_path / f"{band}_{int(pt)}",
                               options={"evaluate": True, "eval_spec": {"metrics": ["nesz"]},
                                        "backend": preferred_backend()})
            m = json.loads(res.metrics_path.read_text(encoding="utf-8"))
            c = json.loads((res.bundle.output_dir / "evaluation" / "comparison.json").read_text(encoding="utf-8"))
            meas[pt] = (m["nesz_db"], c["nesz_predicted_db"])
            assert abs(m["nesz_db"] - c["nesz_predicted_db"]) <= 0.5, (band, pt, meas[pt])
        step = meas[1000.0][0] - meas[100.0][0]
        assert abs(step + 10.0) <= 0.3, (band, step)
        out[band] = {"pt100": meas[100.0], "pt1000": meas[1000.0], "pt_x10_step_db": step}
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "nesz_bandset.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
