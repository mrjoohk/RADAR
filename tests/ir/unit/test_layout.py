"""UF-12-19 place_assets: handoff assets placed from a layout file (IR:REQ-028)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config, write_cube_gltf  # noqa: E402

from irsim.config.validate import validate_ir_config
from irsim.errors import ConfigError
from irsim.interop.cli import main as irsim_map
from irsim.interop.layout import footprint, place_assets, rect_in_polygon, rects_overlap

TAGS = {"paint": {"material": "concrete_wall"}, "metal": {"material": "steel_galvanized"}}


def _asset(root: Path, aid: str, sx: float, sy: float, h: float = 1.0, dims=None):
    """A box asset in the handoff kit layout: sx × sy × 2h m, origin at the bottom centre."""
    (root / "assets" / aid / "export").mkdir(parents=True, exist_ok=True)
    write_cube_gltf(root / "assets" / aid / "export" / f"{aid}.glb", half=1.0, translate_m=(0.0, 0.0, h),
                    child_scale=(sx / 2, sy / 2, h), material_extras=TAGS)
    meta = {"id": aid, "dimensions_m": dims if dims is not None else {"x": sx, "y": sy, "z": 2 * h}}
    (root / "assets" / aid / "asset.json").write_text(json.dumps(meta), encoding="utf-8")


@pytest.fixture()
def kit(tmp_path):
    _asset(tmp_path, "house_a", 8.0, 6.0, 2.0)
    _asset(tmp_path, "conifer_a", 3.0, 3.0, 3.5)
    return tmp_path


def _gap(a: np.ndarray, b: np.ndarray) -> float:
    """Distance between two non-overlapping convex quads (vertex–edge minimum both ways)."""
    def seg(p, q0, q1):
        d = q1 - q0
        t = np.clip(np.dot(p - q0, d) / np.dot(d, d), 0.0, 1.0)
        return np.linalg.norm(p - (q0 + t * d))
    return min(min(seg(p, r[i], r[(i + 1) % 4]) for p in o for i in range(4)) for o, r in ((a, b), (b, a)))


POLY = [[-30.0, 8.0], [30.0, 8.0], [30.0, 30.0], [0.0, 20.0], [-30.0, 30.0]]          # concave (notch at top)
LAYOUT = {"assets_root": ".", "place": [
    {"asset": "house_a", "at_m": [-6.0, 0.0], "yaw_deg": 0.0},
    {"asset": "house_a", "id": "house_east", "at_m": [3.0, 0.0], "yaw_deg": 90.0},
    {"asset": "conifer_a", "scatter": {"polygon_m": POLY, "count": 10, "seed": 7, "min_gap_m": 0.5,
                                       "yaw_deg": "random"}}]}


def test_fixed_and_scattered_placement_is_deterministic_and_clear(kit, tmp_path):
    """Given two fixed houses and ten conifers scattered in a concave polygon (seed 7, gap 0.5 m), When the layout
    is placed twice, Then both results are equal, every tree footprint lies inside the polygon, no two footprints
    are closer than 0.5 m (fixed houses: not overlapping), and the config validates."""
    lay = dict(LAYOUT, assets_root=str(kit))
    base = p1_config(tmp_path, thermal_over={"ground_extent_m": [-40.0, 40.0, -20.0, 40.0]})
    cfg1, rep1 = place_assets(lay, base)
    cfg2, rep2 = place_assets(lay, base)
    assert cfg1 == cfg2 and rep1 == rep2
    ids = [o["id"] for o in cfg1["scene"]["objects"]]
    assert ids[:2] == ["house_a_1", "house_east"] and ids[2:] == [f"conifer_a_{k}" for k in range(1, 11)]
    rects = [np.asarray(p["footprint_m"]) for p in rep1["placed"]]
    poly = np.asarray(POLY)
    for r in rects[2:]:
        assert rect_in_polygon(r, poly)
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            assert not rects_overlap(rects[i], rects[j])
            if i >= 2 or j >= 2:
                assert _gap(rects[i], rects[j]) >= 0.5 - 1e-9
    o = cfg1["scene"]["objects"][1]
    assert Path(o["mesh_path"]).is_file() and o["position_m"] == [3.0, 0.0, 0.0] and o["yaw_deg"] == 90.0
    assert len({tuple(p["at_m"]) for p in rep1["placed"]}) == 12 and rep1["warnings"] == []
    validate_ir_config(cfg1)
    other, _ = place_assets(dict(lay, place=[dict(LAYOUT["place"][2], scatter=dict(LAYOUT["place"][2]["scatter"],
                                                                                    seed=8))]), base)
    assert other["scene"]["objects"][0]["position_m"] != cfg1["scene"]["objects"][2]["position_m"]


def test_footprint_and_overlap_geometry():
    """A 4 × 2 m footprint turned 90° spans 2 × 4 m; rectangles that only touch count as overlapping; a
    rectangle with all corners inside a concave polygon but crossing its notch is not inside."""
    r = footprint((4.0, 2.0), (10.0, 0.0), 90.0)
    np.testing.assert_allclose(r.min(axis=0), [9.0, -2.0], atol=1e-12)
    np.testing.assert_allclose(r.max(axis=0), [11.0, 2.0], atol=1e-12)
    a, b = footprint((2.0, 2.0), (0.0, 0.0), 0.0), footprint((2.0, 2.0), (2.0, 0.0), 0.0)
    assert rects_overlap(a, b) and not rects_overlap(a, footprint((2.0, 2.0), (2.01, 0.0), 0.0))
    notch = np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [5.0, 2.0], [0.0, 10.0]])
    assert rect_in_polygon(footprint((2.0, 1.0), (5.0, 1.0), 0.0), notch)
    assert not rect_in_polygon(footprint((8.0, 1.0), (5.0, 3.0), 0.0), notch)


def test_layout_errors(kit, tmp_path):
    """Overlapping fixed houses, an impossible scatter, a missing asset, asset.json without dimensions_m, a
    repeated id, unknown keys and both at_m and scatter raise ConfigError with the documented rule."""
    _asset(kit, "nodims", 2.0, 2.0, dims={})
    (kit / "assets" / "nodims" / "asset.json").write_text(json.dumps({"id": "nodims"}), encoding="utf-8")

    def rule(place, base=None):
        with pytest.raises(ConfigError) as ei:
            place_assets({"assets_root": str(kit), "place": place}, base)
        return ei.value.violated_rule, str(ei.value)

    r, msg = rule([{"asset": "house_a", "id": "a", "at_m": [0, 0]}, {"asset": "house_a", "id": "b", "at_m": [7.9, 0]}])
    assert r == "conflicting_fields" and "'a'" in msg and "'b'" in msg
    r, msg = rule([{"asset": "conifer_a", "scatter": {"polygon_m": [[0, 0], [7, 0], [7, 7], [0, 7]], "count": 9,
                                                       "seed": 1}}])
    assert r == "out_of_range" and "of 9" in msg
    assert rule([{"asset": "missing", "at_m": [0, 0]}])[0] == "source_unreadable"
    assert rule([{"asset": "nodims", "at_m": [0, 0]}])[0] == "missing_required"
    assert rule([{"asset": "house_a", "id": "x", "at_m": [0, 0]}, {"asset": "conifer_a", "id": "x", "at_m": [20, 0]}]
                )[0] == "conflicting_fields"
    base = {"scene": {"objects": [{"id": "house_a_1", "mesh_path": "m.obj"}]}}
    assert rule([{"asset": "house_a", "id": "house_a_1", "at_m": [0, 0]}], base)[0] == "conflicting_fields"
    assert rule([{"asset": "house_a", "at_m": [0, 0], "rotation": 3}])[0] == "unknown_key"
    assert rule([{"asset": "house_a", "at_m": [0, 0], "scatter": {}}])[0] == "conflicting_fields"
    assert rule([{"asset": "house_a"}])[0] == "missing_required"
    assert rule([{"asset": "conifer_a", "scatter": {"polygon_m": [[0, 0], [1, 1]], "count": 1, "seed": 0}}]
                )[0] == "invalid_polygon"


def test_ground_extent_warning_and_fit(kit, tmp_path):
    """Given footprints beyond the base config's ground extent, Then LAYOUT_OUTSIDE_GROUND is reported, and with
    fit_ground the extent grows to cover every footprint + 5 m (never shrinks)."""
    base = p1_config(tmp_path)                                         # ground ±12 m
    lay = {"assets_root": str(kit), "place": [{"asset": "house_a", "at_m": [15.0, 0.0]},
                                              {"asset": "conifer_a", "at_m": [-2.0, 2.0]}]}
    cfg, rep = place_assets(lay, base)
    assert [w.split(":")[0] for w in rep["warnings"]] == ["LAYOUT_OUTSIDE_GROUND"]
    assert cfg["thermal"]["ground_extent_m"] == [-12.0, 12.0, -12.0, 12.0]
    cfg, rep = place_assets(lay, base, fit_ground=True)
    assert rep["warnings"] == [] and cfg["thermal"]["ground_extent_m"] == [-12.0, 24.0, -12.0, 12.0]


def test_layout_cli_writes_config(kit, tmp_path, capsys):
    """irsim-map layout prints the placements and writes a YAML config relative to the layout file's folder, also
    with --fit-ground (the widened extent is written as plain numbers)."""
    import yaml
    (tmp_path / "base.json").write_text(json.dumps(p1_config(tmp_path)), encoding="utf-8")
    (kit / "village.yaml").write_text(yaml.safe_dump({"assets_root": ".", "place": LAYOUT["place"][:2]}),
                                      encoding="utf-8")
    code = irsim_map(["layout", str(kit / "village.yaml"), "--base", str(tmp_path / "base.json"), "-o",
                      str(tmp_path / "run.yaml")])
    out = capsys.readouterr().out
    assert code == 0 and "house_east" in out and "run.yaml" in out
    cfg = yaml.safe_load((tmp_path / "run.yaml").read_text(encoding="utf-8"))
    assert [o["id"] for o in cfg["scene"]["objects"]] == ["house_a_1", "house_east"]
    validate_ir_config(cfg)
    assert irsim_map(["layout", str(kit / "village.yaml"), "--base", str(tmp_path / "nope.yaml")]) == 1
    far = {"assets_root": ".", "place": [{"asset": "house_a", "at_m": [30.0, 0.0]}]}
    (kit / "far.yaml").write_text(yaml.safe_dump(far), encoding="utf-8")
    assert irsim_map(["layout", str(kit / "far.yaml"), "--base", str(tmp_path / "base.json"), "--fit-ground",
                      "-o", str(tmp_path / "far_run.yaml")]) == 0
    ext = yaml.safe_load((tmp_path / "far_run.yaml").read_text(encoding="utf-8"))["thermal"]["ground_extent_m"]
    assert ext == [-12.0, 39.0, -12.0, 12.0] and all(type(v) is float for v in ext)


def test_layout_enclosures_become_thermal_enclosures(kit, tmp_path):
    """REQ-037: Given a fixed placement and a scatter of three with an enclosure each, When placed onto a P1 base,
    Then thermal.enclosures gets one item per placed object (ids, rate, h_inside, parts as given) after any the
    base already had, and the result validates; on a P0 base (no thermal section) they are left out with a
    LAYOUT_ENCLOSURE_WITHOUT_THERMAL warning; a non-mapping, an unknown key and a missing rate are ConfigErrors."""
    base = p1_config(tmp_path)
    base["thermal"]["enclosures"] = [{"object": "kept", "air_changes_per_hour": 2.0}]
    lay = {"assets_root": str(kit), "place": [
        {"asset": "house_a", "id": "h", "at_m": [0.0, 0.0], "enclosure": {"air_changes_per_hour": 0.5, "parts": ["paint"]}},
        {"asset": "conifer_a", "id": "car", "scatter": {"polygon_m": [[5, -10], [11, -10], [11, 10], [5, 10]], "count": 3,
                                                 "seed": 1}, "enclosure": {"air_changes_per_hour": 1.0, "h_inside_wm2k": 4.0}}]}
    cfg, rep = place_assets(lay, base)
    enc = cfg["thermal"]["enclosures"]
    assert enc[0]["object"] == "kept"
    assert enc[1] == {"object": "h", "air_changes_per_hour": 0.5, "parts": ["paint"]}
    assert [e["object"] for e in enc[2:]] == ["car_1", "car_2", "car_3"]
    assert all(e["h_inside_wm2k"] == 4.0 and e["air_changes_per_hour"] == 1.0 for e in enc[2:])
    assert rep["warnings"] == []
    assert validate_ir_config(cfg).get("thermal.enclosures")[1]["parts"] == ("paint",)
    cfg2, rep2 = place_assets(lay, {"scene": {}})
    assert "thermal" not in cfg2 and rep2["warnings"][0].startswith("LAYOUT_ENCLOSURE_WITHOUT_THERMAL")
    for bad, rule in (({"enclosure": 1.0}, "type_mismatch"), ({"enclosure": {"air_changes_per_hour": 1, "x": 2}},
                                                                "unknown_key"),
                      ({"enclosure": {"parts": ["paint"]}}, "missing_required")):
        lay_bad = {"assets_root": str(kit), "place": [{"asset": "house_a", "at_m": [0.0, 0.0], **bad}]}
        with pytest.raises(ConfigError, match=rule):
            place_assets(lay_bad, p1_config(tmp_path))


def test_asset_enclosure_parts_fill_in_missing_parts(kit, tmp_path):
    """REQ-037: Given house_a whose asset.json lists enclosure_parts ['paint'], When it is placed with an enclosure
    without parts, Then the item takes the asset's list; parts given in the layout win; a non-list or an empty list
    in asset.json is type_mismatch."""
    meta_path = kit / "assets" / "house_a" / "asset.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta_path.write_text(json.dumps({**meta, "enclosure_parts": ["paint"]}), encoding="utf-8")

    def place(enc):
        lay = {"assets_root": str(kit), "place": [{"asset": "house_a", "id": "h", "at_m": [0.0, 0.0],
                                                   "enclosure": enc}]}
        return place_assets(lay, p1_config(tmp_path))[0]["thermal"]["enclosures"][0]
    assert place({"air_changes_per_hour": 1.0})["parts"] == ["paint"]
    assert place({"air_changes_per_hour": 1.0, "parts": ["metal"]})["parts"] == ["metal"]
    for bad in ("paint", []):
        meta_path.write_text(json.dumps({**meta, "enclosure_parts": bad}), encoding="utf-8")
        with pytest.raises(ConfigError, match="type_mismatch"):
            place({"air_changes_per_hour": 1.0})
