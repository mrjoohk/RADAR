"""Shared helpers for the P1-4 tests (REQ-037 .. REQ-042): synthetic GeoTIFF / GeoPackage writers and GEOREG0."""
from __future__ import annotations

import copy
import io
import sqlite3
import struct
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "radar_scene"
EVIDENCE = ROOT / "evidence_pack" / "p1_scene"

# GEOREG0 (Q-44, F-172): canonical centre, its UTM 52N value and the DEM height there (bilinear on the posts)
GEOREG0_LAT, GEOREG0_LON = 37.60795474, 127.13075599
GEOREG0_E, GEOREG0_N = 335008.0, 4163961.0
GEOREG0_H0 = 38.145
SOIL0 = {"name": "soil", "soil": {"mv": 0.20, "sand_pct": 40.0, "clay_pct": 20.0}}
SPM = {"model": "spm", "rms_height_m": 1e-3, "corr_length_m": 10e-3, "correlation": "gaussian"}


def rough_soil(density: int = 10) -> dict:
    return {"surface": "rough", "scattering": copy.deepcopy(SPM), "material": copy.deepcopy(SOIL0), "density": density}


def rough_concrete(density: int = 10) -> dict:
    return {"surface": "rough", "scattering": copy.deepcopy(SPM), "material": {"name": "concrete"}, "density": density}


def rough_sigma0(db: float, density: int = 10) -> dict:
    return {"surface": "rough", "sigma0_db": float(db), "density": density}


# ------------------------------------------------------------------ GeoTIFF
def geotiff_bytes(heights, tie_xy, scale_xy, epsg: int = 32652, raster_type: int = 2, nodata=None,
                  extra_tags: dict | None = None, mode: str = "F") -> bytes:
    """Single-band GeoTIFF with one tie point at pixel (0, 0) and the given GeoKeys."""
    from PIL import Image, TiffImagePlugin
    a = np.asarray(heights, np.float32)
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[33550] = (float(scale_xy[0]), float(scale_xy[1]), 0.0)
    ifd.tagtype[33550] = 12
    ifd[33922] = (0.0, 0.0, 0.0, float(tie_xy[0]), float(tie_xy[1]), 0.0)
    ifd.tagtype[33922] = 12
    model = 2 if epsg == 4326 else 1
    crs_key = 2048 if epsg == 4326 else 3072
    ifd[34735] = (1, 1, 0, 3, 1024, 0, 1, model, 1025, 0, 1, raster_type, crs_key, 0, 1, epsg)
    ifd.tagtype[34735] = 3
    if nodata is not None:
        ifd[42113] = str(nodata)
        ifd.tagtype[42113] = 2
    for tag, (typ, val) in (extra_tags or {}).items():
        ifd[tag] = val
        ifd.tagtype[tag] = typ
    img = Image.fromarray(a) if mode == "F" else Image.fromarray(a.astype(np.uint8))
    b = io.BytesIO()
    img.save(b, format="TIFF", tiffinfo=ifd)
    return b.getvalue()


def write_geotiff(path: Path, *args, **kw) -> Path:
    path.write_bytes(geotiff_bytes(*args, **kw))
    return path


def dem_around(f, half_m: float = 330.0, step: float = 30.0, e0: float = GEOREG0_E, n0: float = GEOREG0_N):
    """(heights [rows, cols], tie (E, N), scale): PixelIsPoint posts on a UTM 52N grid around (e0, n0), z = f(E, N)."""
    k = int(np.ceil(half_m / step))
    e = e0 - k * step + step * np.arange(2 * k + 1)
    n = n0 + k * step - step * np.arange(2 * k + 1)
    E, N = np.meshgrid(e, n)
    return f(E, N).astype(np.float32), (e[0], n[0]), (step, step)


# ------------------------------------------------------------------ GeoPackage
def wkb_polygon(rings, little: bool = True) -> bytes:
    bo = "<" if little else ">"
    out = bytes([1 if little else 0]) + struct.pack(bo + "II", 3, len(rings))
    for r in rings:
        r = np.asarray(r, np.float64)
        out += struct.pack(bo + "I", len(r)) + r.astype(bo + "f8").tobytes()
    return out


def wkb_multipolygon(polys, little: bool = True) -> bytes:
    bo = "<" if little else ">"
    return bytes([1 if little else 0]) + struct.pack(bo + "II", 6, len(polys)) + b"".join(wkb_polygon(p, little) for p in polys)


def wkb_point(x: float, y: float) -> bytes:
    return bytes([1]) + struct.pack("<Idd", 1, x, y)


def gpkg_blob(wkb: bytes | None, srs_id: int) -> bytes | None:
    if wkb is None:
        return None
    return b"GP" + bytes([0, 0b00000001]) + struct.pack("<i", srs_id) + wkb


def closed(ring):
    r = [list(map(float, p)) for p in ring]
    return r + [r[0]]


def write_gpkg(path: Path, rows: list, epsg: int = 4326, tables=("buildings",)) -> Path:
    """GeoPackage with one feature table per name in `tables`, each holding the same rows.

    rows: [{"geom": wkb bytes | None, "height": str | None, "levels": str | None, "building": str | None,
            "osm_id": str | None}] (fid = 1, 2, ... in order)."""
    if path.exists():
        path.unlink()
    c = sqlite3.connect(path)
    c.execute("create table gpkg_spatial_ref_sys (srs_name text, srs_id integer primary key, organization text, "
              "organization_coordsys_id integer, definition text, description text)")
    c.execute("insert into gpkg_spatial_ref_sys values ('epsg', ?, 'EPSG', ?, 'undefined', '')", (epsg, epsg))
    c.execute("create table gpkg_contents (table_name text primary key, data_type text, identifier text, "
              "description text, last_change text, min_x real, min_y real, max_x real, max_y real, srs_id integer)")
    c.execute("create table gpkg_geometry_columns (table_name text, column_name text, geometry_type_name text, "
              "srs_id integer, z integer, m integer)")
    for t in tables:
        c.execute(f'create table "{t}" (fid integer primary key autoincrement, geom blob, height text, '
                  f'"building:levels" text, building text, osm_id text)')
        c.execute("insert into gpkg_contents values (?, 'features', ?, '', '', 0, 0, 0, 0, ?)", (t, t, epsg))
        c.execute("insert into gpkg_geometry_columns values (?, 'geom', 'GEOMETRY', ?, 0, 0)", (t, epsg))
        for r in rows:
            c.execute(f'insert into "{t}" (geom, height, "building:levels", building, osm_id) values (?, ?, ?, ?, ?)',
                      (gpkg_blob(r.get("geom"), epsg), r.get("height"), r.get("levels"), r.get("building"),
                       r.get("osm_id")))
    c.commit()
    c.close()
    return path


def enu_ring_to_lonlat(xy, frame_lat=GEOREG0_LAT, frame_lon=GEOREG0_LON, h0=GEOREG0_H0, z=None):
    """ENU [n, 2] (on the plane z, default the frame height) -> [[lon, lat], ...] for EPSG 4326 test data."""
    from radarsim.calibration.geodesy import convert_enu_geodetic
    from radarsim.types import EnuFrame
    p = np.asarray(xy, np.float64)
    zz = np.zeros(len(p)) if z is None else np.full(len(p), z)
    g = convert_enu_geodetic(np.column_stack([p, zz]), EnuFrame(frame_lat, frame_lon, h0), "to_geodetic")
    return [[lon, lat] for lat, lon, _h in g]


# ------------------------------------------------------------------ configs
def geo_target(dem: str, buildings: str, *, gid: str = "g", table: str | None = "buildings", size=(500.0, 500.0),
               center=(GEOREG0_LAT, GEOREG0_LON), ground=None, walls=None, roof=None, height_rule=None) -> dict:
    t = {"id": gid, "kind": "geo", "dem": {"file": str(dem)}, "buildings": {"file": str(buildings)},
         "region": {"center_lat_deg": center[0], "center_lon_deg": center[1], "size_m": list(size)},
         "ground": ground or rough_sigma0(-15.0), "walls": walls or rough_sigma0(-10.0), "roof": roof or rough_sigma0(-15.0)}
    if table is not None:
        t["buildings"]["table"] = table
    if height_rule is not None:
        t["height_rule"] = height_rule
    return t


def frame(h0: float = GEOREG0_H0, lat: float = GEOREG0_LAT, lon: float = GEOREG0_LON) -> dict:
    return {"lat0_deg": lat, "lon0_deg": lon, "h0_m": h0}


def geo_config(target: dict, *, raytracing=None, polarization=None, h0: float = GEOREG0_H0, **kw) -> dict:
    """geom0_config X band with a geo target, the frame at GEOREG0 and raytracing {max_order 1} by default."""
    from radarsim.scenarios import mesh_config
    extra = kw.pop("extra", {}) or {}
    extra = {**extra, "frame": {**frame(h0), **extra.get("frame", {})}}
    return mesh_config([target], raytracing or {"max_order": 1}, polarization=polarization, extra=extra, **kw)


def small_geo(tmp_path: Path, rows=None, f=None, size=(100.0, 100.0), h0: float = 40.0, **kw) -> dict:
    """A geo target over a synthetic UTM 52N DEM (default flat at h0) with one 20 m x 10 m building of height 10 m at the
    frame origin (default)."""
    h, tie, sc = dem_around(f or (lambda e, n: h0 + 0.0 * e))
    dem = write_geotiff(tmp_path / "dem.tif", h, tie, sc)
    if rows is None:
        rows = [{"geom": wkb_polygon([closed(enu_ring_to_lonlat([[-10, -5], [10, -5], [10, 5], [-10, 5]], h0=h0))]),
                 "height": "10", "building": "yes", "osm_id": "w1"}]
    b = write_gpkg(tmp_path / "b.gpkg", rows)
    return geo_target(dem, b, size=size, **kw)


def tiny_geo_run(tmp: Path, products=("slc", "beta0_db", "truth_maps"), backend: str = "cpu", evaluate: bool = False):
    """A 40 m geo scene (flat DEM, one 20 m x 10 m x 10 m building) run end to end; returns the RunResult."""
    from radarsim.runner import run_scenario
    from radarsim.scenarios import grid_cells_for
    tmp.mkdir(parents=True, exist_ok=True)
    cfg = geo_config(small_geo(tmp, size=(40.0, 40.0)), aperture_fraction=0.25, h0=40.0, products=products,
                     grid_cells=grid_cells_for(25.0, 25.0, 0.25), extra={"run": {"backend": backend}})
    opts = {"backend": backend, "profile": True}
    if evaluate:
        opts.update({"evaluate": True, "eval_spec": {"metrics": ["truth_consistency"]}})
    return run_scenario(cfg, output_dir=tmp / "run", options=opts)


def georeg0_config(max_order: int = 1, shadow: bool = True, products=("slc", "beta0_db", "sigma0_db", "truth_maps"),
                   **kw) -> dict:
    """REQ-041 / P14-D5 GEOREG0 scene: real DEM and buildings, SOIL0 SPM ground, concrete SPM walls, -15 dB roofs,
    X band GEOM0, aperture_fraction 0.1, HH, grid +-250 m plus margin, frame at the region centre (h0 38.145 m);
    max_order 1 by default (Q-46)."""
    from radarsim.scenarios import grid_cells_for
    t = geo_target(DATA / "dem_clip.tif", DATA / "buildings_raw.gpkg", gid="geo", ground=rough_soil(),
                   walls=rough_concrete(), roof=rough_sigma0(-15.0))
    return geo_config(t, raytracing={"max_order": max_order, "shadow": shadow}, polarization="HH",
                      aperture_fraction=0.1, grid_cells=grid_cells_for(250.0, 250.0, 0.1), products=products, **kw)


def record(topic: str, name: str, obj) -> Path:
    """Evidence JSON under evidence_pack/p1_scene/<topic>/<name>.json."""
    import json
    d = ROOT / "evidence_pack" / "p1_scene" / topic
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.json"
    p.write_text(json.dumps(obj, indent=1, default=float, sort_keys=True) + "\n", encoding="utf-8")
    return p
