"""P14-D7 regression baseline: product sha256 of P1-1 acceptance scenes, recorded on the CPU before any P1-4 code change.

One scene per REQ-031 .. REQ-035, built as in the acceptance tests. REQ-035's first scene is the pulse-update run, which
needs the GPU (one block per pulse); the default-block run (0.8 deg, update = block) of the same scene is recorded instead.

Usage: python evidence_pack/p1_scene/record_p11_regression_hashes.py <out_dir> [--root <source tree>]
--root points at the tree whose src/ and tests/ are imported (an exported copy of the commit being recorded).
Writes p11_regression_hashes.json {scene: {product: sha256}}, p11_configs.json and p11_record_log.json."""
import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
a = ap.parse_args()
ROOT = Path(a.root)
for p in ("src", "tests"):
    sys.path.insert(0, str(ROOT / p))

from p11_support import canonical_config  # noqa: E402

from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import (box0_building, box0_shadow_building, box1_config, geom0_config, grid_cells_for,  # noqa: E402
                                ground0, mesh_config)


def scenes():
    kw32 = dict(aperture_fraction=0.5, range_window="taylor", az_window="taylor", products=("slc", "beta0_db"),
                grid_cells=grid_cells_for(40.0, 30.0, 0.5))
    return {
        "REQ031_box0_building": mesh_config([box0_building()], {"max_order": 1, "shadow": False}, aperture_fraction=0.25,
                                            grid_cells=(90, 20)),
        "REQ032_box0_shadow": mesh_config([ground0((80.0, 80.0), sigma0_db=-15.0), box0_shadow_building()], {"max_order": 1},
                                          polarization="HH", **kw32),
        "REQ033_canonical_HH": canonical_config(3, "HH"),
        "REQ034_box1_HH": box1_config(),
        "REQ035_box1_block_0p8": box1_config(aperture_fraction=1.0, raytracing={"update": "block", "block_deg": 0.8}),
    }


def main():
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    prod, log, cfgs = {}, {}, {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        for name, cfg in scenes().items():
            cfg.setdefault("run", {})["backend"] = "cpu"
            cfgs[name] = json.loads(json.dumps(cfg, default=lambda o: o.tolist() if hasattr(o, "tolist") else float(o)))
            t0 = time.perf_counter()
            res = run_scenario(cfg, output_dir=Path(d) / name, options={"backend": "cpu"})
            md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
            prod[name] = {k: v["sha256"] for k, v in sorted(md["products"].items())}
            log[name] = {"seconds": round(time.perf_counter() - t0, 1), "backend_used": res.backend_used,
                         "config_hash": md["config_hash"]}
            print(name, log[name], flush=True)
            for fn, obj in (("p11_regression_hashes.json", prod), ("p11_configs.json", cfgs), ("p11_record_log.json", log)):
                (out / fn).write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    os.environ.setdefault("RADARSIM_TEST_BACKEND", "cpu")
    main()
