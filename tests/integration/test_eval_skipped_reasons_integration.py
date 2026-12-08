"""UF-08-12 edge cases (IF-08): a requested metric whose inputs are absent is listed in `skipped` with a reason.

Found missing in the post-implementation validation of 2026-12-07: point_rcs, distributed and nesz were silently
omitted when the sigma0_db product was not written; the P1-3 skip paths had no test."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p1_support import backend, rect, tilted_face  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import geom0_config, resolution_units  # noqa: E402
from radarsim.types import StateVectors  # noqa: E402

ALL = ["psf", "point_rcs", "distributed", "nesz", "reference_bp", "face_radiometry", "texture", "speckle",
       "target_aspect"]


def _scene():
    _s, _g, az = resolution_units("X", 0.25)
    return [{"id": "p0", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 10.0},
            rect("flat", -10.0, 10.0, -16.0, -11.0),
            tilted_face("tilt", 10.0, 10.0, 1.5, center=(0.0, 13.0, 0.0),
                        texture={"model": "gamma", "nu": 2.0, "patch_m": 4.5 * az})]


def _evaluate(cfg, out, sv=None):
    res = run_scenario(cfg, sv, out, options={"evaluate": True, "eval_spec": {"metrics": ALL}, "backend": backend()})
    rep = Path(res.metrics_path).parent
    return (json.loads((rep / "metrics.json").read_text(encoding="utf-8")),
            json.loads((rep / "comparison.json").read_text(encoding="utf-8")))


def _reasons(skipped):
    out = {}
    for s in skipped:
        for m in (s["metric"] if isinstance(s["metric"], list) else [s["metric"]]):
            out[(m, s.get("target"))] = s["reason"]
    return out


def test_uf_08_12_missing_products_are_skipped_with_reason(tmp_path):
    """Given a scene with a point, a flat face and a textured 3D face, and only the slc product written,
    When every metric is requested, Then each metric that needs sigma0_db, beta0_db, raw or slc_subaperture is
    listed in skipped with a reason instead of being silently omitted."""
    cfg = geom0_config("X", targets=_scene(), grid_cells=(120, 60), products=("slc",))
    m, comp = _evaluate(cfg, tmp_path / "run")
    r = _reasons(m["skipped"])
    for key in (("point_rcs", "p0"), ("distributed", "flat"), ("distributed", "tilt"), ("nesz", None),
                ("face_radiometry", "flat"), ("face_radiometry", "tilt"), ("texture", "tilt"),
                ("speckle.subaperture", None), ("speckle.autocovariance", None), ("target_aspect", None)):
        assert r.get(key), (key, m["skipped"])
    assert "sigma0_db" in r[("point_rcs", "p0")] and "sigma0_db" in r[("distributed", "flat")]
    assert "sigma0_db" in r[("nesz", None)]
    assert "beta0_db" in r[("face_radiometry", "flat")] and "beta0_db" in r[("texture", "tilt")]
    assert "psf" in m["targets"]["p0"]                     # metrics that have their inputs are still computed
    assert _reasons(comp["skipped"]).get(("reference_bp", None)) == "raw required"


def test_uf_08_12_curved_track_skips_p1_metrics(tmp_path):
    """Given external state vectors with a 0.2 m lateral wobble (not a straight track) and a tilted face,
    When face_radiometry and texture are requested, Then the run completes and both are skipped with reason
    "trajectory not straight"."""
    cfg = geom0_config("X", targets=_scene(), grid_cells=(120, 60), products=("slc", "beta0_db", "sigma0_db"),
                       extra={"platform": {"mode": "external", "n_pulses": None}})
    vc = validate_config(cfg)
    d = vc.derived
    p0 = np.asarray(vc["platform.position_m"], float)
    v = float(vc["platform.speed_mps"])
    t = np.arange(d.t0_pulse_s - 0.1, d.t0_pulse_s + d.n_pulses / vc["radar.prf_hz"] + 0.1, 0.005)
    w = 3.0
    pos = np.column_stack([p0[0] + v * t, p0[1] + 0.2 * np.sin(w * t), np.full_like(t, p0[2])])
    vel = np.column_stack([np.full_like(t, v), 0.2 * w * np.cos(w * t), np.zeros_like(t)])
    m, _ = _evaluate(cfg, tmp_path / "run", StateVectors(t, pos, vel))
    r = _reasons(m["skipped"])
    for key in (("face_radiometry", "flat"), ("face_radiometry", "tilt"), ("texture", "tilt"), ("speckle", None)):
        assert r.get(key) == "trajectory not straight", (key, m["skipped"])
