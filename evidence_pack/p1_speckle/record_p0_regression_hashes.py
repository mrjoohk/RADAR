"""REQ-014 regression baseline: raw/slc/sigma0_db sha256 of P0 configs recorded before any P1-3 code change.

Usage: python evidence_pack/p1_speckle/record_p0_regression_hashes.py <out.json>
The P1-3 regression test reruns the same configs (P0_REGRESSION_CONFIGS) and compares against the recorded file."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import geom0_config  # noqa: E402

SURF = [{"id": "s0", "kind": "surface", "polygon_m": [[-6.0, -10.0], [6.0, -10.0], [6.0, 10.0], [-6.0, 10.0]],
         "sigma0_db": -10.0, "density": 10}]
P0_REGRESSION_CONFIGS = {
    "X_point_truth": lambda: geom0_config("X", grid_cells=(10, 10)),
    "X_surface_noise": lambda: geom0_config("X", targets=SURF, grid_cells=(20, 10), noise=True, seed=11),
    "C_surface_taylor": lambda: geom0_config("C", targets=SURF, grid_cells=(12, 8), range_window="taylor",
                                             az_window="hamming", seed=4),
    "L_point_noise": lambda: geom0_config("L", grid_cells=(8, 8), noise=True, seed=2),
    "X_point_fast": lambda: geom0_config("X", grid_cells=(10, 10), mode="fast",
                                         products=("slc", "beta0_db", "sigma0_db")),
}


def run_hashes() -> dict:
    out = {}
    with tempfile.TemporaryDirectory() as d:
        for name, make in P0_REGRESSION_CONFIGS.items():
            res = run_scenario(make(), output_dir=Path(d) / name, options={"backend": "cpu"})
            md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
            out[name] = {k: v["sha256"] for k, v in sorted(md["products"].items())}
    return out


if __name__ == "__main__":
    h = run_hashes()
    Path(sys.argv[1]).write_text(json.dumps(h, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(h, indent=1))
