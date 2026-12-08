"""IF-08 on chain products: metrics.json conventions (UF-08-12, REQ-012)."""
import json

import pytest

from radarsim.errors import EvaluationError
from radarsim.evaluation import evaluate_products
from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config
from radarsim.testing import preferred_backend, run_chain


def test_metrics_json_on_chain_products(tmp_path):
    tg = [{"id": "a", "kind": "point", "position_m": [-30.0, 0.0, 0.0], "sigma_m2": 5.0},
          {"id": "b", "kind": "point", "position_m": [30.0, 0.0, 0.0], "sigma_m2": 5.0}]
    cfg = geom0_config("C", targets=tg, grid_cells=(40.5, 70.5))
    spec = {"metrics": ["psf", "position", "point_rcs", "nesz", "reference_bp"]}
    res = run_scenario(cfg, output_dir=tmp_path / "run", options={"evaluate": True, "eval_spec": spec,
                                                                       "backend": preferred_backend()})
    m = json.loads(res.metrics_path.read_text(encoding="utf-8"))
    for tid in ("a", "b"):
        t = m["targets"][tid]
        for ax in ("range", "azimuth"):
            assert {"irw_m", "pslr_db", "islr_db"} <= set(t["psf"][ax])
        assert set(t["position_offset_px"]) == {"range", "azimuth"}
        assert abs(t["peak_rcs_dbsm"] - 6.99) <= 0.5
        assert abs(t["position_offset_px"]["range"]) <= 0.1 and abs(t["position_offset_px"]["azimuth"]) <= 0.1
    assert "nesz_db" not in m and {"metric": "nesz", "reason": "noise disabled"} in m["skipped"]
    comp = json.loads((tmp_path / "run" / "evaluation" / "comparison.json").read_text(encoding="utf-8"))
    assert comp["error_energy_db"] <= -40.0
    ch = run_chain(cfg, "scene")
    with pytest.raises(EvaluationError) as ei:
        evaluate_products(res.bundle, ch["sc"], ch["ps"], ch["vc"], spec)
    assert ei.value.metric == "report"
