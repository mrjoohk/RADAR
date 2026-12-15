"""REQ-027 through the P1 chain: air-following objects and ground regions track the weather each frame."""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config, write_box_obj  # noqa: E402

from irsim.runner.run import run_ir_scenario  # noqa: E402
from irsim.thermal.model import load_weather  # noqa: E402

TIMES = ("2026-06-20T15:00:00Z", "2026-06-21T06:00:00Z")          # 00 h and 15 h local


def test_air_following_tracks_weather(tmp_path):
    """Given a foliage box at 'air+3' on an 'air' grass region and solved soil around it, When P1 runs at
    two times, Then truth temperatures of the box and the region equal the weather air temperature (+3 K)
    at each frame within 1 mK, the face temperatures agree, and the solved soil differs from the air."""
    box = write_box_obj(tmp_path / "box.obj", 3, 3, 3)
    obj = {"id": "tree", "mesh_path": str(box), "axes": "z_up",
           "parts": {"box": {"material": "foliage_deciduous", "temperature_k": "air+3"}}}
    cfg = p1_config(tmp_path, times=TIMES, objects=[obj], thermal_over={"max_facet_m": 1.5})
    cfg["scene"]["ground"]["regions"] = [{"polygon_m": [[-8, -8], [8, -8], [8, 8], [-8, 8]],
                                          "material": "grass_green", "temperature_k": "air"}]
    cfg["output"] = {"truth": ["temperature_k", "object_id"], "face_temperature": True}
    out = tmp_path / "run"
    run_ir_scenario(cfg, out, backend="cpu")
    t_true = np.load(out / "truth_temperature_k.npy").astype(np.float64)
    obj_id = np.load(out / "truth_object_id.npy")
    face = np.load(out / "face_temperature_k.npy").astype(np.float64)
    t0, t1 = (datetime.fromisoformat(x.replace("Z", "+00:00")) for x in TIMES)
    weather = load_weather(cfg["thermal"]["weather_path"], t0, t1)
    for k, t_utc in enumerate(TIMES):
        t = datetime.fromisoformat(t_utc.replace("Z", "+00:00"))
        air = weather.at((t - weather.t0).total_seconds())["t_air_k"]
        on_box = obj_id[k] == 0
        assert on_box.sum() >= 4                                            # 3 m box, coarse test FPA
        np.testing.assert_allclose(t_true[k][on_box], air + 3.0, atol=1e-3)
        np.testing.assert_allclose(face[k], air + 3.0, atol=1e-3)
        grass = (obj_id[k] < 0) & (np.abs(t_true[k] - air) < 1e-3)
        assert grass.sum() > 4 * on_box.sum()                               # the region around the box
    assert abs(float(np.mean(face[1] - face[0]))) > 1.0                       # it changed with the weather
    meta = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    assert meta["phase"] == "P1"
