"""REQ-023 E2E: identical config and seed on the CPU give bit-identical raw and slc (noise on)."""
import json

from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config


def test_cpu_runs_bit_identical(tmp_path):
    cfg = geom0_config("C", noise=True, grid_cells=(12, 12), seed=77,
                       targets=[{"id": "p", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0},
                                {"id": "s", "kind": "surface", "polygon_m": [[-6, -2], [6, -2], [6, 2], [-6, 2]],
                                 "sigma0_db": -12.0}])
    a = run_scenario(cfg, output_dir=tmp_path / "a", options={"backend": "cpu"})
    b = run_scenario(cfg, output_dir=tmp_path / "b", options={"backend": "cpu"})
    ma = json.loads(a.bundle.metadata_path.read_text(encoding="utf-8"))
    mb = json.loads(b.bundle.metadata_path.read_text(encoding="utf-8"))
    for name in ("raw", "slc", "sigma0_db"):
        assert ma["products"][name]["sha256"] == mb["products"][name]["sha256"], name
        assert (tmp_path / "a" / f"{name}.npy").read_bytes() == (tmp_path / "b" / f"{name}.npy").read_bytes()
    assert a.backend_used == b.backend_used == "cpu" and a.input_hash == b.input_hash
    c = run_scenario({**cfg, "run": {**cfg["run"], "seed": 78}}, output_dir=tmp_path / "c", options={"backend": "cpu"})
    mc = json.loads(c.bundle.metadata_path.read_text(encoding="utf-8"))
    assert mc["products"]["raw"]["sha256"] != ma["products"]["raw"]["sha256"]
