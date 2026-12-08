"""REQ-020 E2E: PSF on BANDSET x {uniform, hamming}; error energy vs the reference BP for 12 combinations."""
import json
from pathlib import Path

import numpy as np
import pytest

from radarsim.evaluation import evaluate_products
from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config, resolution_units
from radarsim.testing import preferred_backend

REPORTS = Path(__file__).resolve().parents[2] / "reports" / "psf_bandset"


@pytest.mark.slow
def test_psf_all_bands_within_tolerance(tmp_path):
    summary = []
    for band in "LCX":
        _, gr, az = resolution_units(band)
        for window in ("uniform", "hamming"):
            for scene in ("point", "point+surface"):
                tg = [{"id": "p0", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0}]
                if scene == "point+surface":  # small sigma0 = -20 dB patch next to the target (<= 1e3 sub-scatterers)
                    tg.append({"id": "srf", "kind": "surface", "sigma0_db": -20.0, "density": 10,
                               "polygon_m": [[-6 * az, 4 * gr], [6 * az, 4 * gr], [6 * az, 12 * gr], [-6 * az, 12 * gr]]})
                cfg = geom0_config(band, targets=tg, range_window=window, az_window=window, grid_cells=(40.5, 40.5))
                metrics = ["reference_bp"] + (["psf"] if scene == "point" else [])
                res = run_scenario(cfg, output_dir=tmp_path / f"{band}_{window}_{scene.replace('+', '_')}",
                                   options={"evaluate": True, "eval_spec": {"metrics": metrics},
                                            "backend": preferred_backend()})
                m = json.loads(res.metrics_path.read_text(encoding="utf-8"))
                c = json.loads((res.bundle.output_dir / "evaluation" / "comparison.json").read_text(encoding="utf-8"))
                rec = {"band": band, "window": window, "scene": scene, "error_energy_db": c["error_energy_db"]}
                assert c["error_energy_db"] <= -40.0, rec
                if scene == "point":
                    t = m["targets"]["p0"]
                    for ax in ("range", "azimuth"):
                        meas, th = t["psf"][ax], t["theory"][ax]
                        rec[ax] = {k: meas[k] for k in ("irw_m", "pslr_db", "islr_db")}
                        rec[ax + "_theory"] = {k: th[k] for k in ("irw_m", "pslr_db", "islr_db")}
                        assert abs(meas["irw_m"] / th["irw_m"] - 1) <= 0.02, rec
                        assert abs(meas["pslr_db"] - th["pslr_db"]) <= 0.3, rec
                        assert abs(meas["islr_db"] - th["islr_db"]) <= 0.3, rec
                summary.append(rec)
    assert len(summary) == 12
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
