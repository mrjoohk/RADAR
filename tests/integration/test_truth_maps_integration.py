"""REQ-040 integration: IF-11 (geo data -> GeoScene) and IF-12 (truth maps) on the real platform track and BP grid."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p14_support import geo_config, georeg0_config, small_geo  # noqa: E402

from radarsim.calibration.geodesy import convert_enu_geodetic  # noqa: E402
from radarsim.config import validate_config  # noqa: E402
from radarsim.geo.utm import from_lonlat  # noqa: E402
from radarsim.imaging import make_bp_grid  # noqa: E402
from radarsim.scenarios import grid_cells_for  # noqa: E402
from radarsim.trajectory import build_platform_state  # noqa: E402
from radarsim.truth import assemble_truth_maps  # noqa: E402


def _truth(cfg):
    """(TruthMaps, BPGrid, ValidatedConfig, track origin, track direction) as run_scenario computes them."""
    vc = validate_config(cfg)
    ps = build_platform_state(vc, None)
    spec = {k: vc[f"grid.{k}"] for k in ("origin_m", "spacing_m", "size", "z_m")}
    g, _t = make_bp_grid(spec, ps.frame)
    k = ps.pos_m.shape[0] // 2
    o, d = ps.pos_m[k], ps.vel_mps[k] / np.linalg.norm(ps.vel_mps[k])
    return assemble_truth_maps(vc.derived.geo_scene, g, o, d), g, vc, o, d


def _interval(mask_col, y):
    on = y[mask_col]
    return (float(on.min()), float(on.max())) if on.size else (None, None)


def test_box0_truth_intervals(tmp_path):
    """Flat DEM at 0 m, a 20 m x 10 m x 10 m building at the frame origin, aperture_fraction 0.5: over the middle 60 %
    of the building in azimuth, shadow = [y_b - h tan(theta), y_b], building = [y_b, y_f], layover = [y_f, y_f + h
    cot(theta)] within one ground-range cell (the axis measured toward the radar), material 2 in the layover, 0 under the
    footprint and 1 elsewhere."""
    t = small_geo(tmp_path, size=(100.0, 100.0), h0=0.0)
    cfg = geo_config(t, h0=0.0, aperture_fraction=0.5, grid_cells=grid_cells_for(40.0, 30.0, 0.5))
    tm, g, vc, o, _d = _truth(cfg)
    side = 1.0 if o[1] > 0 else -1.0                      # +1: radar on the +y side
    u = side * g.y_m                                       # ground range toward the radar
    tan_i = abs(o[1]) / o[2]                               # incidence at the building (track straight along x)
    h, y_b, y_f = 10.0, -5.0, 5.0
    cell = vc.derived.ground_res_unit_m
    cols = np.flatnonzero(np.abs(g.x_m) <= 6.0)
    assert cols.size >= 3
    for j in cols:
        sh = _interval(tm.shadow[:, j] == 1, u)
        bd = _interval(tm.building[:, j] != 0, u)
        ly = _interval(tm.layover[:, j] == 1, u)
        for got, want in ((sh, (y_b - h * tan_i, y_b)), (bd, (y_b, y_f)), (ly, (y_f, y_f + h / tan_i))):
            assert got[0] is not None and abs(got[0] - want[0]) <= cell and abs(got[1] - want[1]) <= cell, (got, want)
        mat = tm.material[:, j]
        inner_lay = (u > y_f + cell) & (u < y_f + h / tan_i - cell)
        inner_fp = (u > y_b + cell) & (u < y_f - cell)
        far = ((u < y_b - h * tan_i - cell) | (u > y_f + h / tan_i + cell)) & ~np.isnan(tm.terrain_height_m[:, j])
        assert (mat[inner_lay] == 2).all() and (mat[inner_fp] == 0).all() and (mat[far] == 1).all()
    assert tm.terrain_foldover_pixels == 0


def test_tilted_plane_truth_heights(tmp_path):
    """DEM rising 10 % to UTM north, no building: each truth height equals an independent solution of the same range
    and azimuth condition on the DEM converted with geodetic -> ENU (fixed point on the height, bisection on the ground
    range) within 0.01 m; shadow and layover are all 0."""
    from p14_support import GEOREG0_N
    t = small_geo(tmp_path, rows=[], f=lambda e, n: 40.0 + 0.1 * (n - GEOREG0_N), size=(100.0, 100.0), h0=40.0)
    cfg = geo_config(t, h0=40.0, aperture_fraction=0.5, grid_cells=grid_cells_for(35.0, 30.0, 0.5))
    tm, g, vc, o, d = _truth(cfg)
    fr = build_platform_state(vc, None).frame
    n_hat = np.cross([0.0, 0.0, 1.0], d)
    n_hat /= np.linalg.norm(n_hat)

    def ground_z(x, y):
        z = 0.0
        for _ in range(8):
            lat, lon, hh = convert_enu_geodetic(np.array([[x, y, z]]), fr, "to_geodetic")[0]
            _e, n = from_lonlat(np.array([lon]), np.array([lat]), 32652)
            z += 40.0 + 0.1 * (float(n[0]) - GEOREG0_N) - hh
        return z

    checked = 0
    for i in range(10, len(g.y_m) - 10, 37):
        for j in range(3, len(g.x_m) - 3, 11):
            p = np.array([g.x_m[j], g.y_m[i], float(g.z_m)])
            s = (p - o) @ d
            w = p - o - s * d
            rho = np.linalg.norm(w)
            sgn = 1.0 if w @ n_hat > 0 else -1.0
            base = o + s * d

            def f(tq):
                q = base + sgn * tq * n_hat
                z = ground_z(q[0], q[1])
                return np.hypot(tq, z - o[2]) - rho
            lo, hi = abs(w @ n_hat) - 30.0, abs(w @ n_hat) + 30.0
            for _ in range(50):
                mid = 0.5 * (lo + hi)
                lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
            q = base + sgn * 0.5 * (lo + hi) * n_hat
            want = ground_z(q[0], q[1])
            got = float(tm.terrain_height_m[i, j])
            assert np.isfinite(got) and abs(got - want) <= 0.01, (i, j, got, want)
            checked += 1
    assert checked >= 20 and not tm.shadow.any() and not tm.layover.any()



def test_truth_maps_record_omitted_targets(tmp_path):
    """IF-12: the maps cover the geo terrain and buildings only; another scene target (here a point) is listed in
    metadata.truth_maps.omitted_targets (3-Gate 2026-12-16)."""
    from radarsim.runner import run_scenario
    cfg = geo_config(small_geo(tmp_path, size=(40.0, 40.0)), aperture_fraction=0.25, h0=40.0,
                     products=("slc", "truth_maps"), grid_cells=grid_cells_for(25.0, 25.0, 0.25))
    cfg["scene"]["targets"].append({"id": "p1", "kind": "point", "position_m": [12.0, 12.0, 0.0], "sigma_m2": 1.0})
    r = run_scenario(cfg, output_dir=tmp_path / "run", options={"backend": "cpu"})
    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    assert md["truth_maps"]["omitted_targets"] == ["p1"]
    assert [t["id"] for t in md["scene_geo"]["buildings"]] == ["g:b1"]

@pytest.mark.slow
def test_georeg0_truth_maps_written(tmp_path):
    """GEOREG0 run with truth_maps: five maps of the SLC shape, metadata.truth_maps with the legend and the track, the
    five files in the products sha256 list. The maps are computed on the CPU, so the GPU is used for the image when
    present."""
    from radarsim.runner import run_scenario
    from radarsim.runner.core import probe_gpu
    b = "gpu" if probe_gpu() else "cpu"
    r = run_scenario(georeg0_config(max_order=1, products=("slc", "truth_maps")), output_dir=tmp_path / "run",
                     options={"backend": b})
    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    p = md["products"]
    for k in ("truth_terrain_height_m", "truth_building", "truth_shadow", "truth_layover", "truth_material"):
        assert p[k]["shape"] == p["slc"]["shape"] and len(p[k]["sha256"]) == 64
    tmd = md["truth_maps"]
    assert tmd["legend"] == {"0": "none", "1": "ground", "2": "roof", "3": "wall"}
    assert len(tmd["track_origin_m"]) == 3 and abs(np.linalg.norm(tmd["track_dir"]) - 1.0) < 1e-12
    assert sum(b_["included"] for b_ in md["scene_geo"]["buildings"]) == 88
