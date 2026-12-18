"""REQ-028 through the P1 chain: a placed layout runs and every placed asset is seen where it was put."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config, write_cube_gltf  # noqa: E402

from irsim.interop.layout import place_assets  # noqa: E402
from irsim.runner.run import run_ir_scenario  # noqa: E402

TAGS = {"paint": {"material": "concrete_wall"}, "metal": {"material": "roof_tile_clay"}}


def _asset(root: Path, aid: str, sx: float, sy: float, h: float):
    (root / "assets" / aid / "export").mkdir(parents=True, exist_ok=True)
    write_cube_gltf(root / "assets" / aid / "export" / f"{aid}.glb", half=1.0, translate_m=(0.0, 0.0, h),
                    child_scale=(sx / 2, sy / 2, h), material_extras=TAGS)
    (root / "assets" / aid / "asset.json").write_text(json.dumps({"dimensions_m": {"x": sx, "y": sy, "z": 2 * h}}),
                                                      encoding="utf-8")


def test_layout_config_runs(tmp_path):
    """Given a fixed block and three scattered small blocks placed from a layout onto a P1 base config, When the
    chain runs, Then it succeeds, all four placed objects show in the object truth, and no double-sided warning
    is raised."""
    _asset(tmp_path, "block", 4.0, 3.0, 1.5)
    _asset(tmp_path, "post", 1.0, 1.0, 1.0)
    lay = {"assets_root": str(tmp_path), "place": [
        {"asset": "block", "at_m": [-4.0, 0.0], "yaw_deg": 30.0},
        {"asset": "post", "scatter": {"polygon_m": [[1, -6], [9, -6], [9, 6], [1, 6]], "count": 3, "seed": 2,
                                      "min_gap_m": 1.0}}]}
    base = p1_config(tmp_path, n=96, thermal_over={"max_facet_m": 1.0})
    cfg, rep = place_assets(lay, base)
    cfg["output"] = {"truth": ["object_id"]}
    out = tmp_path / "run"
    run_ir_scenario(cfg, out, backend="cpu")
    obj = np.load(out / "truth_object_id.npy")[0]
    assert sorted(int(i) for i in np.unique(obj) if i >= 0) == [0, 1, 2, 3]
    meta = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    assert [w["code"] for w in meta["warnings"] if w["code"] == "DOUBLE_SIDED_SOLVED"] == []
    assert len(rep["placed"]) == 4 and rep["warnings"] == []


def test_layout_enclosure_reaches_the_thermal_report(tmp_path):
    """REQ-037: Given a closed 4 × 3 × 3 m block asset placed with enclosure {air_changes_per_hour 0.5} on a P1
    base, When the chain runs, Then the metadata reports an enclosure under the placed id with a 36 m³ volume,
    inward convective backs (the concrete part) and inside fronts (the back facets of the exposed roof-tile part),
    and the air at noon differs from the outdoor air."""
    _asset(tmp_path, "block", 4.0, 3.0, 1.5)
    lay = {"assets_root": str(tmp_path), "place": [
        {"asset": "block", "id": "shed", "at_m": [0.0, 0.0], "enclosure": {"air_changes_per_hour": 0.5}}]}
    base = p1_config(tmp_path, n=64, thermal_over={"max_facet_m": 1.0})
    cfg, rep = place_assets(lay, base)
    assert cfg["thermal"]["enclosures"] == [{"object": "shed", "air_changes_per_hour": 0.5}]
    cfg["output"] = {"truth": ["object_id"]}
    out = tmp_path / "run"
    run_ir_scenario(cfg, out, backend="cpu")
    meta = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    e = meta["thermal"]["enclosures"]["shed"]
    assert abs(e["volume_m3"] - 36.0) < 1e-6 and e["inward_backs"] > 0 and e["inside_fronts"] > 0
    from irsim.thermal.model import load_weather
    from datetime import datetime
    t = datetime.fromisoformat(cfg["scene"]["time_utc"].replace("Z", "+00:00"))
    w = load_weather(cfg["thermal"]["weather_path"], t, t)
    assert abs(e["air_k"][0] - w.at((t - w.t0).total_seconds())["t_air_k"]) > 0.1
