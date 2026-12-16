"""P14-D7 / REQ-037 regression check: configs without a geo target give the same products as before P1-4.

Reruns on the CPU, with the current code, the P0 reference configs (5), the P1-2 acceptance scenes (6, frozen configs of
evidence_pack/p1_raytracing) and the P1-1 acceptance scenes (5, frozen configs recorded before the P1-4 change), and
compares each product sha256 with the CPU records:
  evidence_pack/p1_speckle/p0_regression_hashes_20261205.json
  evidence_pack/p1_raytracing/p12_regression_hashes.json
  evidence_pack/p1_scene/p11_regression_hashes.json

Usage (from the project root): python evidence_pack/p1_scene/regression_check_p14.py [--only NAME ...]
Exit status: 0 all equal, 1 a hash differs."""
import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "evidence_pack" / "p1_speckle"))

from radarsim.runner import run_scenario  # noqa: E402
from record_p0_regression_hashes import P0_REGRESSION_CONFIGS  # noqa: E402

RECORDS = {"P0": ROOT / "evidence_pack" / "p1_speckle" / "p0_regression_hashes_20261205.json",
           "P12": ROOT / "evidence_pack" / "p1_raytracing" / "p12_regression_hashes.json",
           "P11": HERE / "p11_regression_hashes.json"}
CONFIGS = {"P12": ROOT / "evidence_pack" / "p1_raytracing" / "p12_configs.json", "P11": HERE / "p11_configs.json"}


def scenes() -> dict:
    out = {f"P0/{k}": make() for k, make in P0_REGRESSION_CONFIGS.items()}
    for s, p in CONFIGS.items():
        out.update({f"{s}/{k}": cfg for k, cfg in json.loads(p.read_text(encoding="utf-8")).items()})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    rec = {s: json.loads(p.read_text(encoding="utf-8")) for s, p in RECORDS.items()}
    bad = 0
    sc = scenes()
    names = [n for n in sc if not a.only or n in a.only]
    for name in names:
        s, k = name.split("/", 1)
        with tempfile.TemporaryDirectory() as d:
            t = time.perf_counter()
            r = run_scenario(sc[name], None, Path(d) / "run", {"backend": "cpu"})
            md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
            got = {p: v["sha256"] for p, v in sorted(md["products"].items())}
        ok = got == rec[s][k]
        bad += not ok
        print(f"{name:42s} cpu {time.perf_counter() - t:8.1f} s  {'equal' if ok else 'DIFFERENT'}", flush=True)
        if not ok:
            print("   want", rec[s][k], "\n   got ", got, flush=True)
    print(f"{len(names) - bad}/{len(names)} scenes equal to the CPU record", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
