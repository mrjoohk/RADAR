"""REQ-031 enclosed air through the P1 chain: a 6 × 6 × 3 m glass shell over a concrete slab at local noon."""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from irsim.errors import ConfigError
from irsim.runner.run import run_ir_scenario
from irsim.thermal.model import load_weather

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config  # noqa: E402

NOON = "2026-06-21T03:30:00Z"           # 12:00 local at 127° E


def _scene(tmp_path: Path) -> list:
    h, z = 3.0, 3.0
    c = [(-h, -h), (h, -h), (h, h), (-h, h)]
    v = [(x, y, 0.0) for x, y in c] + [(x, y, z) for x, y in c]
    shell = tmp_path / "glasshouse.obj"
    shell.write_text("\n".join([f"v {x} {y} {zz}" for x, y, zz in v] + ["usemtl glass"]
                               + ["f " + " ".join(map(str, q)) for q in
                                  [(1, 2, 6, 5), (2, 3, 7, 6), (3, 4, 8, 7), (4, 1, 5, 8), (5, 6, 7, 8)]]) + "\n",
                     encoding="utf-8")
    slab = tmp_path / "slab.obj"
    slab.write_text("v -2 -2 0.05\nv 2 -2 0.05\nv 2 2 0.05\nv -2 2 0.05\nusemtl slab\nf 1 2 3 4\n", encoding="utf-8")
    return [{"id": "glasshouse", "mesh_path": str(shell), "axes": "z_up", "parts": {"glass": {"material": "glass_window"}}},
            {"id": "slab", "mesh_path": str(slab), "axes": "z_up", "parts": {"slab": {"material": "concrete_pavement"}}}]


def _run(tmp_path: Path, name: str, enclosures, backend: str = "cpu"):
    d = tmp_path / name
    d.mkdir()
    cfg = p1_config(d, times=(NOON,), objects=_scene(tmp_path))
    cfg["thermal"]["enclosures"] = enclosures
    cfg["output"] = {"truth": ["object_id"], "face_temperature": True}
    run_ir_scenario(cfg, d / "run", backend=backend)
    meta = json.loads((d / "run" / "metadata.json").read_text(encoding="utf-8"))
    face = np.load(d / "run" / "face_temperature_k.npy")[0].astype(np.float64)
    return cfg, meta, face


ENC = [{"object": "glasshouse", "air_changes_per_hour": 1.0}]


def test_enclosed_air_warms_the_glasshouse(tmp_path):
    """Given the glass shell over a slab at local noon, When its air is an enclosure (1 air change per hour) versus
    no enclosure, Then the metadata reports a 108 m³ enclosure whose glass faces all have inward backs, its air is
    at least 3 K above the outdoor air, and the slab and the roof pane are at least 3 K and 1 K warmer."""
    cfg, meta0, open_ = _run(tmp_path, "none", [])
    _, meta, face = _run(tmp_path, "air", ENC)
    assert "enclosures" not in meta0["thermal"]
    e = meta["thermal"]["enclosures"]["glasshouse"]
    assert e["volume_m3"] == pytest.approx(108.0, abs=1e-9) and e["air_changes_per_hour"] == 1.0
    assert e["inside_fronts"] > 0 and e["inward_backs"] > 0
    t = datetime.fromisoformat(NOON.replace("Z", "+00:00"))
    w = load_weather(cfg["thermal"]["weather_path"], t, t)
    t_out = w.at((t - w.t0).total_seconds())["t_air_k"]
    assert len(e["air_k"]) == 1 and e["air_k"][0] >= t_out + 3.0, (e["air_k"], t_out)
    assert face[10] - open_[10] >= 3.0                       # the slab (source face 10 = first slab triangle)
    assert face[8:10].mean() - open_[8:10].mean() >= 1.0     # the roof pane, warmed from inside
    assert meta["thermal"]["energy_residual_rel"] < 1e-9


@pytest.mark.gpu
def test_enclosed_air_cpu_gpu_identical(tmp_path):
    """Given the enclosed glasshouse, When run on the CPU and the GPU backend, Then face temperatures agree to
    1e-4 K and the enclosure air to 1e-9 K."""
    pytest.importorskip("cupy")
    _, mc, fc = _run(tmp_path, "cpu", ENC, "cpu")
    _, mg, fg = _run(tmp_path, "gpu", ENC, "gpu")
    assert mc["backend_used"] == "cpu" and mg["backend_used"] == "gpu"
    assert np.max(np.abs(fc - fg)) <= 1e-4
    a, b = mc["thermal"]["enclosures"]["glasshouse"]["air_k"], mg["thermal"]["enclosures"]["glasshouse"]["air_k"]
    assert np.max(np.abs(np.array(a) - np.array(b))) <= 1e-9
    for key in ("init_sensitivity_k", "start_memory_k"):            # REQ-040: the probe's air on both backends
        assert mg["thermal"][key] == pytest.approx(mc["thermal"][key], abs=1e-6)
    assert [g["group"] for g in mc["thermal"].get("unconverged", [])] == \
        [g["group"] for g in mg["thermal"].get("unconverged", [])]


def test_enclosure_of_unknown_object_is_a_config_error(tmp_path):
    """Given thermal.enclosures naming an object that is not in the scene, When the run starts, Then it fails
    with ConfigError unknown_object at thermal.enclosures[0].object."""
    with pytest.raises(ConfigError, match="unknown_object") as e:
        _run(tmp_path, "bad", [{"object": "barn", "air_changes_per_hour": 1.0}])
    assert e.value.key == "thermal.enclosures[0].object"


def test_probe_has_its_own_air_and_the_start_error_sizes_the_warning(tmp_path):
    """REQ-040: the probe copy carries its own glasshouse air (+10 K at the start) and the air is compared like a
    facet ("glasshouse (air)", 24 h spin-up). The warning uses the probe difference scaled by how far each value's
    last-day mean is from the start temperature, never below the probe difference: after a 96 h spin-up the slab
    under glass, which starts at the air temperature far below its mean, keeps more than 1.5 times the probe's."""
    _, meta, _ = _run(tmp_path, "air", ENC)
    th = meta["thermal"]
    assert not th["converged"]
    groups = {g["group"]: g for g in th["unconverged"]}
    assert "glasshouse (air)" in groups and "slab/slab" in groups
    assert th["start_memory_k"] >= th["init_sensitivity_k"] > 0.1
    warn = [w["detail"] for w in meta["warnings"] if w["code"] == "THERMAL_NOT_CONVERGED"]
    assert len(warn) == 1 and "glasshouse (air)" in warn[0] and "for a 10 K start offset" in warn[0]

    d = tmp_path / "long"
    d.mkdir()
    cfg = p1_config(d, times=("2026-06-23T03:30:00Z",), objects=_scene(tmp_path), weather_hours=108.0)
    cfg["thermal"].update(enclosures=ENC, spinup_h=96.0)
    run_ir_scenario(cfg, d / "run", backend="cpu")
    th = json.loads((d / "run" / "metadata.json").read_text(encoding="utf-8"))["thermal"]
    groups = {g["group"]: g for g in th["unconverged"]}
    assert th["mean_resets"] == 2
    assert groups["slab/slab"]["max_k"] == pytest.approx(th["start_memory_k"], abs=1e-3)
    assert th["start_memory_k"] > 1.5 * th["init_sensitivity_k"], (th["start_memory_k"], th["init_sensitivity_k"])
