"""P1-4 evidence: measured values of the REQ-037 ~ REQ-040 acceptance checks (the tests assert the same limits).

Usage (from the project root): python evidence_pack/p1_scene/record_p14_evidence.py
Writes geo_input/, terrain/, buildings/ and truth_maps/ JSON records under evidence_pack/p1_scene/."""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "tests" / "integration")]

from p11_support import scene_of  # noqa: E402
from p14_support import (DATA, GEOREG0_E, GEOREG0_H0, GEOREG0_LAT, GEOREG0_LON, GEOREG0_N, dem_around,  # noqa: E402
                         geo_config, georeg0_config, small_geo, write_geotiff)
from test_geo_scene_integration import _outside_area  # noqa: E402
from test_truth_maps_integration import _interval, _truth  # noqa: E402

from radarsim.calibration.geodesy import convert_enu_geodetic  # noqa: E402
from radarsim.config import validate_config  # noqa: E402
from radarsim.geo import build_terrain_mesh  # noqa: E402
from radarsim.geo.readers import read_geopackage_buildings, read_geotiff_dem  # noqa: E402
from radarsim.geo.utm import from_lonlat, from_utm, to_utm  # noqa: E402
from radarsim.scenarios import grid_cells_for  # noqa: E402
from radarsim.types import EnuFrame  # noqa: E402

FR = EnuFrame(GEOREG0_LAT, GEOREG0_LON, GEOREG0_H0)
REGION = {"center_lat_deg": GEOREG0_LAT, "center_lon_deg": GEOREG0_LON, "size_m": [500.0, 500.0]}


def write(topic, name, obj):
    d = HERE / topic
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.json").write_text(json.dumps(obj, indent=1, default=float, sort_keys=True) + "\n", encoding="utf-8")


def geo_input():
    rows, _c, _t = read_geopackage_buildings(str(DATA / "buildings_raw.gpkg"), "buildings")
    ref, _cu, _tu = read_geopackage_buildings(str(DATA / "buildings_utm.gpkg"), None)
    d = []
    for a, b in zip(rows, ref):
        for pa, pb in zip(a.parts, b.parts):
            for ra, rb in zip(pa, pb):
                e, n = from_lonlat(ra[:, 0], ra[:, 1], 32652)
                d.append(np.hypot(e - rb[:, 0], n - rb[:, 1]))
    d = np.concatenate(d)
    rng = np.random.default_rng(0)
    E, N = GEOREG0_E + rng.uniform(-260, 260, 10000), GEOREG0_N + rng.uniform(-260, 260, 10000)
    lon, lat = from_utm(E, N, 52)
    E2, N2 = to_utm(lon, lat, 52)
    enu = np.column_stack([rng.uniform(-260, 260, (10000, 2)), rng.uniform(-10, 60, 10000)])
    back = convert_enu_geodetic(convert_enu_geodetic(enu, FR, "to_geodetic"), FR, "to_enu")
    write("geo_input", "req037_conversion", {
        "n_vertices": int(d.size), "utm_vs_qgis_max_m": float(d.max()), "utm_vs_qgis_mean_m": float(d.mean()),
        "utm_round_trip_max_m": float(np.max(np.hypot(E2 - E, N2 - N))),
        "enu_round_trip_max_m": float(np.max(np.linalg.norm(back - enu, axis=1))), "limit_m": {"qgis": 1e-3,
                                                                                               "round_trip": 1e-6}})


def terrain(tmp):
    out = {}
    for name, f in (("flat_40m", lambda e, n: 40.0 + 0.0 * e), ("east_10pct", lambda e, n: 40.0 + 0.1 * (e - GEOREG0_E))):
        h, tie, sc = dem_around(f)
        r = read_geotiff_dem(str(write_geotiff(tmp / f"{name}.tif", h, tie, sc)))
        src, _i, _info = build_terrain_mesh(r, REGION, [], FR)
        t = src.vertices_m[src.triangles]
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        out[name] = {"n_triangles": int(len(t)), "max_angle_to_zenith_rad": float(np.max(np.arccos(np.clip(n[:, 2], -1, 1)))),
                     "spread_of_normals_rad": float(np.max(np.arccos(np.clip(n @ n.mean(axis=0) / np.linalg.norm(
                         n.mean(axis=0)), -1, 1))))}
    cfg = georeg0_config(products=("slc",))
    gs = validate_config(cfg).derived.geo_scene
    sc, _m = scene_of(cfg)
    g = sc.targets[0]
    want = _outside_area(gs.terrain.vertices_m[gs.terrain.triangles], gs.footprints_xy)
    got = float(np.sum(sc.sigma_m2[g.index]))
    out["georeg0"] = {**gs.terrain_info, "n_terrain_subscatterers": int(sc.sigma_m2[g.index].size), "n_scene_points": int(sc.n),
                      "sigma_sum_m2": got, "outside_area_m2": want, "sigma_ratio_minus_1": got / want - 1.0,
                      "timing_s": gs.timing_s}
    write("terrain", "req038_terrain", out)
    return gs


def buildings(gs):
    recs = [r.as_dict() for r in gs.records]
    inc = [r for r in recs if r["included"]]
    write("buildings", "req039_georeg0", {
        "n_rows": len(recs), "n_included": len(inc), "excluded": [r for r in recs if not r["included"]],
        "height_source": {k: sum(r["height_source"] == k for r in inc) for k in ("osm_height", "levels", "default")},
        "height_m_range": [min(r["height_m"] for r in inc), max(r["height_m"] for r in inc)],
        "roof_minus_base_minus_rule_m_max": max(r["roof_z_m"] - r["base_z_m"] - r["height_m"] for r in inc)})


def truth(tmp):
    t = small_geo(tmp, size=(100.0, 100.0), h0=0.0)
    tm, g, vc, o, _d = _truth(geo_config(t, h0=0.0, aperture_fraction=0.5, grid_cells=grid_cells_for(40.0, 30.0, 0.5)))
    side = 1.0 if o[1] > 0 else -1.0
    u, tan_i, h = side * g.y_m, abs(o[1]) / o[2], 10.0
    want = {"shadow": (-5.0 - h * tan_i, -5.0), "building": (-5.0, 5.0), "layover": (5.0, 5.0 + h / tan_i)}
    worst = {k: 0.0 for k in want}
    for j in np.flatnonzero(np.abs(g.x_m) <= 6.0):
        got = {"shadow": _interval(tm.shadow[:, j] == 1, u), "building": _interval(tm.building[:, j] != 0, u),
               "layover": _interval(tm.layover[:, j] == 1, u)}
        for k in want:
            worst[k] = max(worst[k], abs(got[k][0] - want[k][0]), abs(got[k][1] - want[k][1]))
    cell = vc.derived.ground_res_unit_m
    write("truth_maps", "req040_box0", {"incidence_deg": float(np.degrees(np.arctan(tan_i))), "expected_m": want,
                                         "worst_end_error_m": worst, "worst_end_error_cells": {k: v / cell for k, v in worst.items()},
                                         "ground_cell_m": cell})


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        geo_input()
        gs = terrain(tmp)
        buildings(gs)
        truth(tmp)
    print("written under", HERE)


if __name__ == "__main__":
    main()
