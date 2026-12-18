"""Shared helpers for the P1-5 tests (REQ-043 .. REQ-049): synthetic land-cover rasters and the reference scenes."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from p14_support import DATA, ROOT, geotiff_bytes  # noqa: F401

EVIDENCE = ROOT / "evidence_pack" / "p1_volume"
WORLDCOVER = DATA / "worldcover_aoi.tif"
CANOPY = DATA / "canopy_height_aoi.tif"
STEP = 1.0 / 12000.0
GEOREG0_CLASS_PIXELS = {10: 583, 30: 10, 40: 53, 50: 3014, 60: 12}


def landcover_tif(path: Path, codes, lon0: float, lat0: float, step: float = STEP, epsg: int = 4326) -> Path:
    """uint8 GeoTIFF (PixelIsArea, tie point at the top-left corner) of class codes or canopy heights."""
    Path(path).write_bytes(geotiff_bytes(np.asarray(codes), (lon0, lat0), (step, step), epsg=epsg, raster_type=1,
                                         mode="L"))
    return Path(path)


# ------------------------------------------------------------------ reference scenes (REQ-044 .. REQ-047)
GEOM0_ALT = 5000.0


def square(half: float) -> list:
    return [[-half, -half], [half, -half], [half, half], [-half, half]]


def volume_target(tid: str = "forest", half: float = 50.0, h_v: float = 5.0, ke_db: float = 0.5, g0_db: float = -10.0,
                  ground_sigma0_db: float | None = -40.0, ground: dict | None = None, density: int = 10,
                  vertices=None) -> dict:
    """FOREST0-type kind volume target: a horizontal square, a sigma0 ground by default."""
    g = ground if ground is not None else {"surface": "rough", "sigma0_db": float(ground_sigma0_db), "density": 10}
    return {"id": tid, "kind": "volume", "vertices": vertices or square(half), "base_z_m": 0.0, "canopy_height_m": h_v,
            "extinction_db_per_m": ke_db, "gamma0_db": g0_db, "density": density, "ground": g}


def look_config(look_deg: float, targets: list, half: float, band: str = "X", pol: str = "VV", af: float = 0.5,
                backend: str = "cpu", products=("slc", "beta0_db", "sigma0_db"), margin_cells: int = 32,
                extra: dict | None = None) -> dict:
    """GEOM0 at another look angle (the boresight hits the origin), aperture_fraction af, grid over +-half at half the
    resolution units, channel pol."""
    import math
    from radarsim.scenarios import BAND_RADAR, geom0_config, resolution_units, _deep_update
    _sl, _gr, az = resolution_units(band, af)
    bw = BAND_RADAR[band][1]
    gr = 299_792_458.0 / (2 * bw) / math.sin(math.radians(look_deg))
    y = GEOM0_ALT * math.tan(math.radians(look_deg))
    dx, dy = az / 2, gr / 2
    nx, ny = int(2 * half / dx) + margin_cells, int(2 * half / dy) + margin_cells
    grid = {"origin_m": [-(nx - 1) * dx / 2, -(ny - 1) * dy / 2], "spacing_m": [dx, dy], "size": [nx, ny], "z_m": 0.0}
    ex = {"run": {"backend": backend}, "platform": {"position_m": [0.0, y, GEOM0_ALT]},
          "radar": {"look_angle_deg": look_deg, "polarization": pol}, "grid": grid}
    if extra:
        _deep_update(ex, extra)
    return geom0_config(band, targets=targets, aperture_fraction=af, products=products, extra=ex)


TREE_CLASS = {"kind": "volume", "canopy_height_m": 15.0, "extinction_db_per_m": 0.8, "gamma0_db": -7.0}


def tiny_land_cover_geo(tmp: Path, h0: float = 40.0):
    """small_geo (40 m flat region, one 20 m x 10 m x 10 m building) with a land-cover raster: tree class 10 west of the
    frame origin, built-up 50 east, canopy 12 m (one nodata pixel)."""
    from p14_support import GEOREG0_LAT, GEOREG0_LON, small_geo
    n = 120
    codes = np.full((n, n), 50, np.uint8)
    codes[:, : n // 2] = 10
    canopy = np.full((n, n), 12, np.uint8)
    canopy[n // 2, n // 2 - 1] = 255                 # inside the 40 m region, tree class
    lon0, lat0 = GEOREG0_LON - (n // 2) * STEP, GEOREG0_LAT + (n // 2) * STEP
    lc = landcover_tif(Path(tmp) / "lc.tif", codes, lon0, lat0)
    ch = landcover_tif(Path(tmp) / "ch.tif", canopy, lon0, lat0)
    geo = small_geo(Path(tmp), size=(40.0, 40.0), h0=h0)
    geo["land_cover"] = {"file": str(lc), "canopy_height": {"file": str(ch), "codes": [10], "min_height_m": 2.0},
                         "classes": {"10": dict(TREE_CLASS), "50": {"kind": "ground"}}}
    return geo


def tiny_land_cover_run(tmp: Path, products=("slc", "beta0_db", "sigma0_db", "truth_maps"), backend: str = "cpu"):
    from p14_support import geo_config
    from radarsim.runner import run_scenario
    from radarsim.scenarios import grid_cells_for
    Path(tmp).mkdir(parents=True, exist_ok=True)
    cfg = geo_config(tiny_land_cover_geo(tmp), aperture_fraction=0.25, h0=40.0, products=products, polarization="HH",
                     grid_cells=grid_cells_for(25.0, 25.0, 0.25), extra={"run": {"backend": backend}})
    return run_scenario(cfg, output_dir=Path(tmp) / "run", options={"backend": backend})


def backend() -> str:
    from radarsim.testing import preferred_backend
    return preferred_backend()


def record(topic: str, name: str, obj) -> Path:
    """Evidence JSON under evidence_pack/p1_volume/<topic>/<name>.json."""
    import json
    d = EVIDENCE / topic
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.json"
    p.write_text(json.dumps(obj, indent=1, default=float, sort_keys=True) + "\n", encoding="utf-8")
    return p


def forest0(ground_sigma0_db: float = -40.0) -> dict:
    """FOREST0 (FOREST0B with 0 dB ground): 100 m x 100 m, h_v 5 m, 0.5 dB/m, -10 dB, density 10, sigma0 ground."""
    return volume_target("forest", half=50.0, h_v=5.0, ke_db=0.5, g0_db=-10.0, ground_sigma0_db=ground_sigma0_db)


WATER0 = {"id": "sea", "kind": "surface", "polygon_m": square(100.0), "density": 10,
          "scattering": {"model": "bragg_wind", "u10_m_s": 10.0, "wind_dir_deg": 0.0},
          "material": {"name": "water", "water": {"salinity_ppt": 35.0, "temp_c": 20.0}}}


# ---------------------------------------------------------------- GEOREG0 with land cover (REQ-048)
LAND_COVER = {"file": str(WORLDCOVER), "canopy_height": {"file": str(CANOPY), "codes": [10], "min_height_m": 2.0},
              "classes": {"10": {"kind": "volume", "canopy_height_m": 15.0, "extinction_db_per_m": 0.8, "gamma0_db": -7.0},
                          "20": {"kind": "volume", "canopy_height_m": 2.0, "extinction_db_per_m": 1.5, "gamma0_db": -10.0},
                          "30": {"kind": "volume", "canopy_height_m": 0.5, "extinction_db_per_m": 3.0, "gamma0_db": -13.0},
                          "40": {"kind": "volume", "canopy_height_m": 1.0, "extinction_db_per_m": 2.5, "gamma0_db": -11.0},
                          "50": {"kind": "ground"}, "60": {"kind": "ground"},
                          "80": {"kind": "water", "u10_m_s": 5.0, "wind_dir_deg": 0.0,
                                 "material": {"name": "water", "water": {"salinity_ppt": 0.0, "temp_c": 15.0}}}}}


def georeg0_land_cover_config(**kw) -> dict:
    from p14_support import georeg0_config
    cfg = georeg0_config(**kw)
    geo = next(t for t in cfg["scene"]["targets"] if t["kind"] == "geo")
    geo["land_cover"] = LAND_COVER
    return cfg


def area_shares(gs, frame):
    """Class shares of the terrain-mesh area inside the region and outside the footprints (<= 1 m samples, slope area)."""
    from radarsim.geo.landcover import lookup_land_cover
    from radarsim.geo.terrain import point_in_polygon, region_enu
    _c, _h, sq = region_enu(gs.region, frame)
    lo, hi = sq.min(axis=0), sq.max(axis=0)
    v, tr = gs.terrain.vertices_m, gs.terrain.triangles
    codes, weights = [], []
    for a, b, c in v[tr]:
        n = np.cross(b - a, c - a)
        x0, y0 = np.floor(np.minimum.reduce([a, b, c])[:2]) + 0.5
        x1, y1 = np.maximum.reduce([a, b, c])[:2]
        xs, ys = np.meshgrid(np.arange(x0, x1, 1.0), np.arange(y0, y1, 1.0))
        p = np.column_stack([xs.ravel(), ys.ravel()])
        l1 = ((b[1] - c[1]) * (p[:, 0] - c[0]) + (c[0] - b[0]) * (p[:, 1] - c[1])) / ((b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1]))
        l2 = ((c[1] - a[1]) * (p[:, 0] - c[0]) + (a[0] - c[0]) * (p[:, 1] - c[1])) / ((b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1]))
        inside = (l1 >= 0) & (l2 >= 0) & (l1 + l2 <= 1) & np.all((p >= lo) & (p <= hi), axis=1)
        p = p[inside]
        if not len(p):
            continue
        z = a[2] - (n[0] * (p[:, 0] - a[0]) + n[1] * (p[:, 1] - a[1])) / n[2]
        keep = np.ones(len(p), bool)
        for f in gs.footprints_xy:
            keep &= ~point_in_polygon(p, f)
        p, z = p[keep], z[keep]
        cc, _, _ = lookup_land_cover(gs.land_cover, np.column_stack([p, z]), frame)
        codes.append(cc)
        weights.append(np.full(len(p), np.linalg.norm(n) / abs(n[2])))
    codes, weights = np.concatenate(codes), np.concatenate(weights)
    return {int(k): float(weights[codes == k].sum() / weights.sum()) for k in np.unique(codes)}


def vegetation_share_vs_lookup(run_dir: Path, cfg: dict) -> dict:
    """REQ-048 (Q-55): among the {1, 4, 5} truth pixels whose terrain point lies inside the region, the share of 4 and the
    volume-class share from an independent land-cover lookup (UF-11-09) at the true position of the same points (the
    image position moved back along ground range by (h - z_grid) cot theta_i)."""
    import json
    from radarsim.config import validate_config
    from radarsim.geo.landcover import lookup_land_cover
    from radarsim.geo.terrain import region_enu
    run_dir = Path(run_dir)
    md = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8"))
    g = md["imaging"]["grid"]
    x = g["origin_m"][0] + np.arange(g["size"][0]) * g["spacing_m"][0]
    y = g["origin_m"][1] + np.arange(g["size"][1]) * g["spacing_m"][1]
    X, Y = np.meshgrid(x, y)
    mat = np.load(run_dir / "truth_material.npy")
    h = np.load(run_dir / "truth_terrain_height_m.npy").astype(np.float64)
    gs = validate_config(cfg).derived.geo_scene
    _c, _h, sq = region_enu(gs.region, gs.frame)
    lo, hi = sq.min(axis=0), sq.max(axis=0)
    pc = np.asarray(md["truth_maps"]["track_origin_m"], np.float64)
    terr = np.isin(mat, (1, 4, 5)) & np.isfinite(h)
    d = pc[None, :2] - np.column_stack([X[terr], Y[terr]])
    rho = np.linalg.norm(d, axis=1)
    shift = (h[terr] - g["z_m"]) * rho / (pc[2] - g["z_m"])
    p = np.column_stack([X[terr] - d[:, 0] / rho * shift, Y[terr] - d[:, 1] / rho * shift, h[terr]])
    ins = np.all((p[:, :2] >= lo) & (p[:, :2] <= hi), axis=1)
    codes, _, _ = lookup_land_cover(gs.land_cover, p[ins], gs.frame)
    vol_codes = [int(k) for k, c in gs.land_cover.class_table.items() if c["kind"] == "volume"]
    m4 = mat[terr][ins] == 4
    lk = np.isin(codes, vol_codes)
    return {"n_pixels": int(ins.sum()), "share_truth_map": float(m4.mean()), "share_lookup": float(lk.mean()),
            "pixel_agreement": float(np.mean(m4 == lk))}
