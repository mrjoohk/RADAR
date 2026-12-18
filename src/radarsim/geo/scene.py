"""UF-11-07 assemble_geo_scene: geo target -> GeoScene (REQ-037 ~ REQ-039, P14-D1, P14-D2)."""
from __future__ import annotations

import copy
import time

import numpy as np

from ..errors import ConfigError
from ..trace import traced
from ..types import EnuFrame, GeoScene
from .buildings import DEFAULT_RULE, build_building_prisms, prepare_footprints, resolve_building_heights
from .readers import read_geopackage_buildings, read_geotiff_dem
from .terrain import build_terrain_mesh, region_enu


def _prefixed(exc: ConfigError, where: str, sub: str) -> ConfigError:
    key = exc.key or sub
    if not key.startswith("scene.targets"):
        key = f"{where}.{key}" if not key.startswith(where) else key
    detail = exc.detail.split("] ", 1)[-1]
    return ConfigError(key, exc.violated_rule, detail, exc.value)


@traced("IF-11.assemble_geo_scene")
def assemble_geo_scene(geo: dict, frame: EnuFrame, base_dir=None, where: str = "geo") -> GeoScene:
    """GeoScene of a normalized geo target in the frame's ENU.

    Raises:
        ConfigError: file, format, CRS, region and nodata errors of IF-11 (keys prefixed with `where`).
    """
    gid = geo["id"]
    rule = {**DEFAULT_RULE, **(geo.get("height_rule") or {})}
    rule["default_levels"] = {**DEFAULT_RULE["default_levels"], **(geo.get("height_rule") or {}).get("default_levels", {})}
    t0 = time.perf_counter()
    try:
        raster = read_geotiff_dem(geo["dem"]["file"], base_dir, key="dem.file")
        rows, crs, table = read_geopackage_buildings(geo["buildings"]["file"], geo["buildings"].get("table"), base_dir,
                                                     key="buildings")
        region = {"center_lat_deg": float(geo["region"]["center_lat_deg"]),
                  "center_lon_deg": float(geo["region"]["center_lon_deg"]),
                  "size_m": [float(v) for v in geo["region"]["size_m"]]}
        rc, rh, _sq = region_enu(region, frame)
        t1 = time.perf_counter()
        cover = [                                       # cleaned footprints: centroid in region, simple, inside the DEM
                 ring for row in rows for _p, ring, _h, why in prepare_footprints(row, crs, frame, rc, rh, raster, gid)
                 if ring is not None]
        terrain, idx, info = build_terrain_mesh(raster, region, cover, frame)
    except ConfigError as exc:
        raise _prefixed(exc, where, "dem.file") from exc
    t2 = time.perf_counter()
    buildings, records, foot = [], [], []
    for row in rows:
        height = resolve_building_heights(row, rule)
        for tgt, rec in build_building_prisms(row, height, crs, frame, terrain, rc, rh, raster, gid, geo["walls"],
                                              geo["roof"]):
            records.append(rec)
            if tgt is not None:
                buildings.append(tgt)
                foot.append(np.asarray(tgt["footprint_m"], np.float64))
    from .readers import file_sha256
    source = {"dem": {"file": geo["dem"]["file"], "sha256": raster.sha256, "crs": raster.crs},
              "buildings": {"file": geo["buildings"]["file"], "sha256": file_sha256(geo["buildings"]["file"], base_dir),
                            "crs": crs, "table": table}}
    t3 = time.perf_counter()
    lc = None
    if geo.get("land_cover") is not None:                  # P1-5 (UF-11-08, REQ-043)
        from .landcover import check_terrain_vertices, read_land_cover_rasters, summarize_region
        try:
            _c, _h, sq = region_enu(region, frame)
            lc = summarize_region(read_land_cover_rasters(geo["land_cover"], base_dir, key="land_cover"), sq, frame,
                                  "land_cover")
            lc = check_terrain_vertices(lc, terrain.vertices_m, frame, "land_cover")
        except ConfigError as exc:
            raise _prefixed(exc, where, "land_cover.file") from exc
    t4 = time.perf_counter()
    timing = {"read": t1 - t0, "terrain": t2 - t1, "buildings": t3 - t2}
    if lc is not None:                                     # P1-5: own profile stage (UF-09-02)
        timing["land_cover"] = t4 - t3
    return GeoScene(gid, terrain, idx, tuple(buildings), tuple(foot), tuple(records), source, copy.deepcopy(region), info,
                    timing, land_cover=lc, frame=frame)
