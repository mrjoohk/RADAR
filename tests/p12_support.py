"""Shared helpers for the P1-2 integration and e2e tests (REQ-026 .. REQ-030).

Heavy scenes run on the GPU when CuPy has a device (preferred_backend; REQ-023 makes GPU and CPU equivalent).
Channel runs of one scene differ only in radar.polarization (scenarios.polarimetric_channel_configs)."""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence_pack" / "p1_scattering"
SOIL0 = {"name": "soil", "soil": {"mv": 0.20, "sand_pct": 40.0, "clay_pct": 20.0}}
SPM = {"model": "spm", "rms_height_m": 1e-3, "corr_length_m": 10e-3, "correlation": "gaussian"}
OH = {"model": "oh", "rms_height_m": 5e-3}


def backend() -> str:
    from radarsim.testing import preferred_backend
    return preferred_backend()


def face(tid: str, x0: float, x1: float, y0: float, y1: float, scattering=None, material=None, density=10) -> dict:
    return {"id": tid, "kind": "surface", "polygon_m": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], "density": density,
            "scattering": copy.deepcopy(SPM if scattering is None else scattering),
            "material": copy.deepcopy(SOIL0 if material is None else material)}


def slope_face(tid: str, omega_deg: float, half_az: float, half_rg: float, center=(0.0, 0.0, 0.0), eta_deg=0.0,
               scattering=None, material=None, density=10) -> dict:
    """Planar face with azimuth slope omega and range slope eta in the IF-03 P1-2 convention for GEOM0 (radar at
    +y looking towards -y, heading +x): a = k x z / |k x z| = -x, so omega > 0 is uphill towards -x; eta > 0 is
    uphill away from the radar (-y). Height z = cz - tan(omega) (x - cx) - tan(eta) (y - cy), normal
    ~ (tan omega, tan eta, 1) (vertices counter-clockwise from above)."""
    to, te = math.tan(math.radians(omega_deg)), math.tan(math.radians(eta_deg))
    cx, cy, cz = center
    corners = [(-half_az, -half_rg), (half_az, -half_rg), (half_az, half_rg), (-half_az, half_rg)]
    poly = [[cx + a, cy + r, cz - to * a - te * r] for a, r in corners]
    return {"id": tid, "kind": "surface", "polygon_m": poly, "density": density,
            "scattering": copy.deepcopy(SPM if scattering is None else scattering),
            "material": copy.deepcopy(SOIL0 if material is None else material)}


def run_channels(cfg: dict, channels, tmp: Path, evaluate: dict | None = None) -> dict:
    """run_scenario per channel (+ the in-memory scene objects); returns {channel: (RunResult, chain dict)}."""
    from radarsim.runner import run_scenario
    from radarsim.scenarios import polarimetric_channel_configs
    from radarsim.testing import run_chain
    out = {}
    for c in polarimetric_channel_configs(cfg, channels):
        ch = c["radar"]["polarization"]
        opts = {"backend": c["run"].get("backend", "cpu")}
        if evaluate is not None:
            opts.update({"evaluate": True, "eval_spec": evaluate})
        res = run_scenario(c, output_dir=tmp / ch, options=opts)
        out[ch] = (res, run_chain(c, "scene"))
    return out


def pol_metrics(runs: dict, spec: dict, out: Path) -> dict:
    from radarsim.evaluation import evaluate_polarimetric_set
    from radarsim.types import PolarimetricSet
    first = next(iter(runs.values()))[1]
    ps = PolarimetricSet({c: r.bundle for c, (r, _) in runs.items()}, {c: ch["sc"] for c, (_, ch) in runs.items()},
                         first["ps"], {c: ch["vc"] for c, (_, ch) in runs.items()})
    p = evaluate_polarimetric_set(ps, spec, out)
    return json.loads(Path(p).read_text(encoding="utf-8"))


def metrics(res) -> dict:
    return json.loads(Path(res.metrics_path).read_text(encoding="utf-8"))


def product_sha(res) -> dict:
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    return {k: v["sha256"] for k, v in md["products"].items()}


def record(topic: str, name: str, obj) -> Path:
    """Evidence JSON under evidence_pack/p1_scattering/<topic>/."""
    d = EVIDENCE / topic
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.json"
    p.write_text(json.dumps(obj, indent=1, default=float, sort_keys=True) + "\n", encoding="utf-8")
    return p
