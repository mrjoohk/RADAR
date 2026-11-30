"""REQ-011 E2E: a truth run with every product validates against the schema and matches metadata."""
import hashlib
import json

import numpy as np

from radarsim.products import validate_metadata
from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config


def test_full_truth_run_products_match_metadata(tmp_path):
    cfg = geom0_config("X", noise=True, products=("raw", "rc", "slc", "beta0_db", "sigma0_db"), grid_cells=(10, 10),
                       targets=[{"id": "p", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 2.0},
                                {"id": "s", "kind": "surface", "polygon_m": [[-4, -1], [4, -1], [4, 1], [-4, 1]],
                                 "sigma0_db": -15.0}])
    res = run_scenario(cfg, output_dir=tmp_path / "run")
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    assert validate_metadata(md) is True
    assert set(md["products"]) == {"raw", "rc", "slc", "beta0_db", "sigma0_db"}
    for name, ent in md["products"].items():
        path = tmp_path / "run" / ent["file"]
        a = np.load(path, mmap_mode="r")
        assert list(a.shape) == ent["shape"] and str(a.dtype) == ent["dtype"], name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == ent["sha256"]
    assert md["products"]["raw"]["shape"] == [md["platform"]["n_pulses"], md["fast_time"]["n_samples"]]
    assert md["scene_truth"][1]["kind"] == "surface" and md["receiver_filter"]["kind"] == "ideal_nyquist"
    assert {f.name for f in res.bundle.files} == {"raw", "rc", "slc", "beta0_db", "sigma0_db", "platform_state"}
    assert not (tmp_path / "run" / ".partial").exists()
