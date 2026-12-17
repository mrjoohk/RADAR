"""REQ-035 angle-dependent solar transmittance of panes through the P1 chain (glass shell over a slab)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import yaml

from irsim.runner.run import run_ir_scenario
from irsim.scenarios import REFERENCE_MATERIALS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ir_support import p1_config  # noqa: E402
from test_enclosure_integration import _scene  # noqa: E402

AFTERNOON = "2026-06-21T07:30:00Z"      # 16:30 local at 127° E: the sun meets the roof obliquely


def test_oblique_sun_through_glass_warms_the_slab_less(tmp_path):
    """REQ-035: Given the 6 × 6 × 3 m glass shell over a concrete slab in the afternoon, When glass_window's thermal
    refractive index 1.52 makes its solar transmittance follow the incidence angle versus the same glass without
    it, Then the slab under the glass is at least 0.15 K cooler (less direct and diffuse sun gets in) while the glass
    shell itself changes by at most 0.05 K (its absorptance is not angle-dependent; only the scene-mean environment
    temperature it exchanges with moves)."""
    env = yaml.safe_load((REFERENCE_MATERIALS / "irsim_environment.yaml").read_text(encoding="utf-8"))
    glass = next(m for m in env["materials"] if m["id"] == "glass_window")
    assert glass["thermal"]["refractive_index"] == 1.52
    flat = json.loads(json.dumps(glass))
    flat["id"] = "glass_flat_test"
    del flat["thermal"]["refractive_index"]
    face = {}
    for name, mat in (("angle", "glass_window"), ("flat", "glass_flat_test")):
        d = tmp_path / name
        d.mkdir()
        db = d / "flat.yaml"
        db.write_text(json.dumps({"materials": [flat]}), encoding="utf-8")
        objects = _scene(d)
        objects[0]["parts"]["glass"]["material"] = mat
        cfg = p1_config(d, times=(AFTERNOON,), objects=objects)
        cfg["scene"]["materials_db"] = [str(REFERENCE_MATERIALS), str(db)]
        cfg["output"] = {"truth": ["object_id"], "face_temperature": True}
        run_ir_scenario(cfg, d / "run", backend="cpu")
        face[name] = np.load(d / "run" / "face_temperature_k.npy")[0].astype(np.float64)
    assert face["flat"][10] - face["angle"][10] >= 0.15                  # source face 10: first slab triangle
    assert np.all(np.abs(face["angle"][0:10] - face["flat"][0:10]) <= 0.05)   # the glass shell
