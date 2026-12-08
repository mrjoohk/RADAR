"""Shared helpers for the P1-3 integration and e2e tests (REQ-014 .. REQ-019).

The heavy scenes run on the GPU when CuPy has a device (REQ-023 makes GPU and CPU equivalent); without one
they run on the CPU, which is much slower but gives the same acceptance decision."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence_pack" / "p1_speckle"


def backend() -> str:
    """GPU first (radarsim.testing.preferred_backend; RADARSIM_TEST_BACKEND overrides)."""
    from radarsim.testing import preferred_backend
    return preferred_backend()


def tilted_face(tid: str, deg: float, half_az: float, half_in_plane: float, center=(0.0, 0.0, 0.0),
                sigma0_db: float = -10.0, density: int = 10, **extra) -> dict:
    """3D square-ish face tilted about the azimuth (x) axis; normal = (0, sin deg, cos deg), i.e. towards the
    radar (+y) for deg > 0 (local incidence 45° − deg in GEOM0). half_in_plane is measured along the face."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    q = np.array([[-half_az, -half_in_plane * c, half_in_plane * s], [half_az, -half_in_plane * c, half_in_plane * s],
                  [half_az, half_in_plane * c, -half_in_plane * s], [-half_az, half_in_plane * c, -half_in_plane * s]])
    q = q + np.asarray(center, float)
    return {"id": tid, "kind": "surface", "polygon_m": q.tolist(), "sigma0_db": sigma0_db, "density": density,
            **extra}


def rect(tid: str, x0: float, x1: float, y0: float, y1: float, sigma0_db: float = -10.0, density: int = 10,
         **extra) -> dict:
    return {"id": tid, "kind": "surface", "polygon_m": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
            "sigma0_db": sigma0_db, "density": density, **extra}


def run(cfg: dict, out: Path, evaluate: dict | None = None):
    """run_scenario + the in-memory scene objects (deterministic rebuild) needed by evaluate_pair."""
    from radarsim.runner import run_scenario
    from radarsim.testing import run_chain
    opts = {"backend": cfg["run"].get("backend", "cpu")}
    if evaluate is not None:
        opts.update({"evaluate": True, "eval_spec": evaluate})
    res = run_scenario(cfg, output_dir=out, options=opts)
    return res, run_chain(cfg, "scene")


def metrics(res) -> dict:
    return json.loads(Path(res.metrics_path).read_text(encoding="utf-8"))


def product_sha(res) -> dict:
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    return {k: v["sha256"] for k, v in md["products"].items()}


def record(topic: str, name: str, obj) -> Path:
    """Evidence JSON under evidence_pack/p1_speckle/<topic>/ (REQ evidence paths)."""
    d = EVIDENCE / topic
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.json"
    p.write_text(json.dumps(obj, indent=1, default=float, sort_keys=True) + "\n", encoding="utf-8")
    return p


def pair(cfg_a: dict, cfg_b: dict, tmp: Path, regions: list, metrics_list=("coherence",), snr=None) -> dict:
    from radarsim.evaluation import evaluate_pair
    ra, ca = run(cfg_a, tmp / "a")
    rb, cb = run(cfg_b, tmp / "b")
    p = evaluate_pair(ra.bundle, rb.bundle, ca["sc"], cb["sc"], ca["ps"], cb["ps"], ca["vc"], cb["vc"],
                      {"regions": list(regions), "metrics": list(metrics_list), "snr": snr}, tmp / "pair")
    return json.loads(p.read_text(encoding="utf-8"))
