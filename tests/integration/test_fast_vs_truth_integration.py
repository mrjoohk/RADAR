"""fast vs truth on the same point target (REQ-010): IRW <= 2 %, RCS <= 0.2 dB, differences reported."""
import json
from pathlib import Path

from radarsim.evaluation import fast_vs_truth_report
from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config
from radarsim.testing import preferred_backend

REPORTS = Path(__file__).resolve().parents[2] / "reports" / "fast_mode"


def test_fast_vs_truth_irw_rcs_differences_reported(tmp_path):
    spec = {"metrics": ["psf", "point_rcs"]}
    tg = [{"id": "p0", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 10.0}]
    for band in "LCX":
        runs = {}
        for mode in ("truth", "fast"):
            prods = ("raw", "slc", "sigma0_db") if mode == "truth" else ("rc", "slc", "sigma0_db")
            # TBP >= 800 as in REQ-005: the ideal (fast) response has no LFM spectral ripple, which at L band with
            # tp = 2 us (TBP 160) alone narrows the range IRW by 2.2 % (recorded in reports/fast_mode/)
            cfg = geom0_config(band, targets=tg, mode=mode, products=prods, grid_cells=(40.5, 40.5),
                               pulse_width_s=10e-6)
            res = run_scenario(cfg, output_dir=tmp_path / f"{band}_{mode}", options={"evaluate": True, "eval_spec": spec,
                                                                                       "backend": preferred_backend()})
            runs[mode] = json.loads(res.metrics_path.read_text(encoding="utf-8"))
        rep = fast_vs_truth_report(runs["truth"], runs["fast"], REPORTS / f"fast_vs_truth_{band}.json")
        d = rep["p0"]
        assert abs(d["range"]["irw_rel_diff"]) <= 0.02 and abs(d["azimuth"]["irw_rel_diff"]) <= 0.02
        assert abs(d["rcs_diff_db"]) <= 0.2
        assert "pslr_diff_db" in d["range"] and "islr_diff_db" in d["azimuth"]
