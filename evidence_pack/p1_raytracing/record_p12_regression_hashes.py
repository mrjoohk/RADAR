"""REQ-031 regression baseline: product sha256 of the P1-2 acceptance scenes, recorded on the CPU before any P1-1
code change. One or two scenes per REQ-027 .. REQ-030, built exactly as in the acceptance tests.

Usage: python evidence_pack/p1_raytracing/record_p12_regression_hashes.py <out_dir> [--root <source tree>]
--root points at the tree whose src/ and tests/ are imported (an exported copy of the commit being recorded).
Writes p12_regression_hashes.json {scene: {product: sha256}}, p12_configs.json and p12_record_log.json."""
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
for p in ("src", "tests", "tests/integration"):
    sys.path.insert(0, str(ROOT / p))

import test_canonical_polarimetry_integration as canon  # noqa: E402
import test_incidence_dependent_sigma0_integration as inc  # noqa: E402
import test_polarimetric_coherence_integration as coh  # noqa: E402
from p12_support import OH, SPM, face, slope_face  # noqa: E402

from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import geom0_config, polarimetric_channel_configs  # noqa: E402


def _channel(cfg, ch):
    out = polarimetric_channel_configs(cfg, (ch,))
    cfg = out[ch] if isinstance(out, dict) else out[0]
    cfg.setdefault("run", {})["backend"] = "cpu"
    return cfg


def scenes():
    y0 = 42 * canon.GR + 25.0
    quad = canon.canonical_targets() + [face("soil", -30.0, 30.0, y0, y0 + 30.0)]
    slopes = [slope_face(f"w{int(o)}", o, 14.0, 14.0, center=(x, 0.0, 0.0)) for o, x in ((0.0, -45.0), (10.0, 0.0), (20.0, 45.0))]
    sl = geom0_config("X", targets=slopes, aperture_fraction=1.0, products=("slc", "beta0_db", "sigma0_db"),
                      grid_cells=(28 / canon.GR + 30, 118 / canon.AZ + 30))
    return {
        "REQ027_spm_look45_VV": _channel(inc.look_config(45.0, [face("f", -26.0, 26.0, -26.0, 26.0, scattering=SPM)], 26.0), "VV"),
        "REQ027_oh_look30_HV": _channel(inc.look_config(30.0, [face("f", -35.0, 35.0, -35.0, 35.0, scattering=OH)], 35.0), "HV"),
        "REQ028_oh_noise_HV": _channel(coh.cfg_for([face("f", -10.0, 10.0, -30.0, -10.0, scattering=OH)], 40.0, 40.0, noise=True), "HV"),
        "REQ029_canonical_HV": _channel(canon.canonical_config(canon.canonical_targets(), 42 * canon.GR + 4, 42 * canon.AZ + 4,
                                                               ("slc", "sigma0_db")), "HV"),
        "REQ029_quad_pol_VV": _channel(canon.canonical_config(quad, y0 + 32.0, 42 * canon.AZ + 4), "VV"),
        "REQ030_slopes_HV": _channel(sl, "HV"),
    }


def main():
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    prod, log, cfgs = {}, {}, {}
    with tempfile.TemporaryDirectory() as d:
        for name, cfg in scenes().items():
            cfgs[name] = json.loads(json.dumps(cfg, default=lambda o: o.tolist() if hasattr(o, "tolist") else float(o)))
            t0 = time.perf_counter()
            res = run_scenario(cfg, output_dir=Path(d) / name, options={"backend": "cpu"})
            md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
            prod[name] = {k: v["sha256"] for k, v in sorted(md["products"].items())}
            log[name] = {"seconds": round(time.perf_counter() - t0, 1), "backend_used": res.backend_used, "config_hash": md["config_hash"]}
            print(name, log[name], flush=True)
            for fn, obj in (("p12_regression_hashes.json", prod), ("p12_configs.json", cfgs), ("p12_record_log.json", log)):
                (out / fn).write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    os.environ.setdefault("RADARSIM_TEST_BACKEND", "cpu")
    main()
