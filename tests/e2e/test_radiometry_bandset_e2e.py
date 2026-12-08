"""REQ-007 / REQ-021 E2E: point RCS and sigma0 within 0.5 dB on every band (noise off)."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from radarsim.evaluation import distributed_stats
from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config, resolution_units
from radarsim.testing import preferred_backend

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integration"))
from test_slc_to_sigma0_integration import surface_config  # noqa: E402

REPORTS = Path(__file__).resolve().parents[2] / "reports" / "radiometry"


@pytest.mark.slow
def test_point_rcs_and_sigma0_within_0p5db_all_bands(tmp_path):
    summary = {}
    for band in "LCX":
        cfg = geom0_config(band, grid_cells=(40.5, 40.5),
                           targets=[{"id": "p0", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 10.0}])
        res = run_scenario(cfg, output_dir=tmp_path / f"{band}_pt",
                           options={"evaluate": True, "eval_spec": {"metrics": ["point_rcs"]},
                                    "backend": preferred_backend()})
        rcs = json.loads(res.metrics_path.read_text(encoding="utf-8"))["targets"]["p0"]["peak_rcs_dbsm"]
        scfg, poly, (gr, az) = surface_config(band, cells=(64, 40))
        res2 = run_scenario(scfg, output_dir=tmp_path / f"{band}_srf", options={"backend": preferred_backend()})
        md = json.loads(res2.bundle.metadata_path.read_text(encoding="utf-8"))
        g = md["imaging"]["grid"]
        x = g["origin_m"][0] + np.arange(g["size"][0]) * g["spacing_m"][0]
        y = g["origin_m"][1] + np.arange(g["size"][1]) * g["spacing_m"][1]
        sig = 10 ** (np.load(tmp_path / f"{band}_srf" / "sigma0_db.npy").astype(np.float64) / 10)
        st = distributed_stats(sig, x, y, poly, (0.886 * gr, 0.886 * az), spacing_m=(az, gr), min_cells=1000)
        summary[band] = {"point_rcs_dbsm": rcs, "sigma0_mean_db": st["mean_db"], "n_cells": st["n_cells"],
                         "rcs_convention": md.get("calibration", {}).get("point_rcs_convention")}
        assert abs(rcs - 10.0) <= 0.5, summary[band]
        assert abs(st["mean_db"] + 10.0) <= 0.5 and st["n_cells"] >= 1000, summary[band]
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
