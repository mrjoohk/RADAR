"""UF-11-08 read_land_cover_rasters and UF-11-09 lookup_land_cover (REQ-043, P15-D5); the region summary used by
UF-11-07 assemble_geo_scene.

The land-cover file is a single-band uint8 GeoTIFF of class codes in EPSG 4326 (ESA WorldCover style: 10 tree,
20 shrub, 30 grass, 40 crop, 50 built-up, 60 bare, 80 water; 0 = nodata). The optional canopy-height file is a
uint8 GeoTIFF on exactly the same grid (metres, 255 = nodata). A pixel is the square
[lon0 + c step, lon0 + (c + 1) step) x (lat0 - (r + 1) step, lat0 - r step] (PixelIsArea, tie point = top-left corner).
"""
from __future__ import annotations

import hashlib
import io
import math
from dataclasses import dataclass, field

import numpy as np

from ..calibration.geodesy import convert_enu_geodetic
from ..errors import ConfigError
from ..types import EnuFrame
from .readers import KEY_GEOGRAPHIC, KEY_PROJECTED, TAG_GEOKEYS, TAG_PIXEL_SCALE, TAG_TIEPOINT, TAG_TRANSFORM, _path

CANOPY_NODATA = 255
MAX_CANOPY_M = 60.0
SOURCE_NONE, SOURCE_DATA, SOURCE_DEFAULT, SOURCE_CLIPPED = 0, 1, 2, 3


@dataclass(frozen=True)
class LandCover:
    """IF-11 land cover of a geo target (GeoScene.land_cover)."""
    classes: np.ndarray                   # uint8 [rows, cols], 0 = nodata
    canopy_m: np.ndarray | None           # uint8 [rows, cols] m, 255 = nodata
    lon0_deg: float                       # top-left pixel corner
    lat0_deg: float
    step_deg: float
    files: tuple                          # ({path, sha256}, ...)
    class_table: dict                     # {code: normalized class spec}
    canopy_codes: tuple = ()
    min_height_m: float = 0.0
    class_pixels: dict = field(default_factory=dict)        # {code: pixels inside the region}
    codes_in_region: tuple = ()
    canopy_height_source: dict = field(default_factory=dict)  # {data, default, clipped}: region pixels of canopy codes

    def as_metadata(self) -> dict:
        return {"files": [dict(f) for f in self.files], "class_pixels": {str(k): int(v) for k, v in self.class_pixels.items()},
                "canopy_height_source": {k: int(v) for k, v in self.canopy_height_source.items()},
                "classes": {str(k): v for k, v in self.class_table.items()}}


def _read_uint8(file: str, base_dir, key: str):
    from PIL import Image, UnidentifiedImageError
    path = _path(file, base_dir)
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ConfigError(key, "source_unreadable", f"{path}: {exc}", file) from exc
    try:
        img = Image.open(io.BytesIO(data))
    except (UnidentifiedImageError, OSError) as exc:
        raise ConfigError(key, "unsupported_format", f"{path}: not an image", file) from exc
    if img.format != "TIFF" or img.mode not in ("L", "P"):
        raise ConfigError(key, "unsupported_format", f"{path}: need a single-band uint8 GeoTIFF ({img.format} {img.mode})", file)
    tags = img.tag_v2
    if TAG_TRANSFORM in tags:
        raise ConfigError(key, "unsupported_format", f"{path}: rotated or sheared model transformation", file)
    tie, scale, gk = tags.get(TAG_TIEPOINT), tags.get(TAG_PIXEL_SCALE), tags.get(TAG_GEOKEYS)
    if tie is None or scale is None or gk is None or len(tie) != 6:
        raise ConfigError(key, "unsupported_format", f"{path}: one tie point, a pixel scale and GeoKeys needed", file)
    keys = {gk[i]: (gk[i + 1], gk[i + 3]) for i in range(4, 4 + 4 * gk[3], 4)}
    if KEY_PROJECTED in keys or keys.get(KEY_GEOGRAPHIC, (1, None))[1] != 4326:
        epsg = keys.get(KEY_PROJECTED, keys.get(KEY_GEOGRAPHIC, (0, None)))[1]
        raise ConfigError(key, "unsupported_crs", f"{path}: land cover must be EPSG 4326, got {epsg}", file)
    if abs(float(scale[0]) - float(scale[1])) > 1e-12 or float(scale[0]) <= 0.0 or tie[0] != 0 or tie[1] != 0:
        raise ConfigError(key, "unsupported_format", f"{path}: square pixels and a top-left tie point needed", file)
    try:
        arr = np.asarray(img, dtype=np.uint8)
    except (OSError, ValueError, SyntaxError) as exc:
        raise ConfigError(key, "source_unreadable", f"{path}: pixel data unreadable ({exc})", file) from exc
    return arr, float(tie[3]), float(tie[4]), float(scale[0]), {"path": str(file), "sha256": hashlib.sha256(data).hexdigest()}


# ------------------------------------------------------------------ UF-11-08
def read_land_cover_rasters(spec: dict, base_dir=None, key: str = "land_cover") -> LandCover:
    """Land-cover classes and the optional canopy height on the same grid (UF-11-08).

    Args:
        spec: normalized land_cover {file, canopy_height {file, codes, min_height_m} | absent, classes {code: spec}}.
        base_dir: directory of relative paths.
        key: config key prefix for errors.
    Returns:
        LandCover without the region summary (UF-11-07 adds it).
    Raises:
        ConfigError: source_unreadable, unsupported_format, unsupported_crs; conflicting_fields (grids differ);
            missing_required (a canopy code without a class).
    """
    cls, lon0, lat0, step, f1 = _read_uint8(spec["file"], base_dir, f"{key}.file")
    canopy, codes, hmin, files = None, (), 0.0, [f1]
    ch = spec.get("canopy_height")
    if ch is not None:
        canopy, lon1, lat1, step1, f2 = _read_uint8(ch["file"], base_dir, f"{key}.canopy_height.file")
        if canopy.shape != cls.shape or abs(lon1 - lon0) > 1e-12 or abs(lat1 - lat0) > 1e-12 or abs(step1 - step) > 1e-12:
            raise ConfigError(f"{key}.canopy_height.file", "conflicting_fields",
                              "canopy height grid differs from the land-cover grid", ch["file"])
        codes = tuple(int(c) for c in ch["codes"])
        for c in codes:
            if c not in spec["classes"]:
                raise ConfigError(f"{key}.canopy_height.codes", "missing_required", f"code {c} has no class", c)
        hmin = float(ch["min_height_m"])
        files.append(f2)
    return LandCover(cls, canopy, lon0, lat0, step, tuple(files), {int(k): v for k, v in spec["classes"].items()},
                     codes, hmin)


def _pixel_index(lc: LandCover, lat, lon):
    r = np.floor((lc.lat0_deg - np.asarray(lat, np.float64)) / lc.step_deg).astype(np.int64)
    c = np.floor((np.asarray(lon, np.float64) - lc.lon0_deg) / lc.step_deg).astype(np.int64)
    return r, c


def _canopy_of(lc: LandCover, codes, raw):
    """(h_v m, source) of points with class codes and canopy pixel values raw (uint8 or None)."""
    n = len(codes)
    h = np.zeros(n)
    src = np.zeros(n, np.int8)
    for code, cs in lc.class_table.items():
        if cs.get("kind") != "volume":
            continue
        sel = codes == code
        if not sel.any():
            continue
        h[sel] = float(cs["canopy_height_m"])
        src[sel] = SOURCE_DEFAULT
        if code in lc.canopy_codes and raw is not None:
            v = raw[sel].astype(np.float64)
            ok = (raw[sel] != CANOPY_NODATA) & (v >= lc.min_height_m)
            hv = np.where(ok, np.minimum(v, MAX_CANOPY_M), h[sel])
            s = np.where(ok, np.where(v > MAX_CANOPY_M, SOURCE_CLIPPED, SOURCE_DATA), SOURCE_DEFAULT)
            h[sel], src[sel] = hv, s
    return h, src


# ------------------------------------------------------------------ UF-11-09
def lookup_land_cover(lc: LandCover, points_enu, frame: EnuFrame):
    """Class code, canopy height and its source of ENU points (UF-11-09).

    Args:
        lc: LandCover; points_enu: float64 [n, 3] m; frame: EnuFrame of the scene.
    Returns:
        (codes uint8 [n], canopy_h_m float64 [n] (0 outside volume classes), source int8 [n] in {0, 1, 2, 3}).
    Raises:
        ValueError: a point outside the raster (UF-11-07 guarantees the region is covered).
    """
    p = np.asarray(points_enu, dtype=np.float64).reshape(-1, 3)
    if len(p) == 0:
        return np.zeros(0, np.uint8), np.zeros(0), np.zeros(0, np.int8)
    g = convert_enu_geodetic(p, frame, "to_geodetic")
    r, c = _pixel_index(lc, g[:, 0], g[:, 1])
    rows, cols = lc.classes.shape
    if np.any((r < 0) | (r >= rows) | (c < 0) | (c >= cols)):
        raise ValueError("land-cover lookup outside the raster")
    codes = lc.classes[r, c]
    raw = lc.canopy_m[r, c] if lc.canopy_m is not None else None
    h, src = _canopy_of(lc, codes, raw)
    return codes, h, src


def summarize_region(lc: LandCover, region_square_xy, frame: EnuFrame, key: str) -> LandCover:
    """Region summary of UF-11-07: coverage, class pixels (pixel centre inside the region square), table coverage,
    nodata, canopy-height sources. Returns the LandCover with class_pixels, codes_in_region and canopy_height_source.

    Raises:
        ConfigError: out_of_range (region not covered, nodata class in the region), missing_required (code without a class).
    """
    import dataclasses
    sq = np.asarray(region_square_xy, dtype=np.float64)
    corners = convert_enu_geodetic(np.column_stack([sq, np.zeros(len(sq))]), frame, "to_geodetic")
    rows, cols = lc.classes.shape
    r, c = _pixel_index(lc, corners[:, 0], corners[:, 1])
    if np.any((r < 0) | (r >= rows) | (c < 0) | (c >= cols)):
        raise ConfigError(f"{key}.file", "out_of_range", "the land-cover raster does not cover the region",
                          lc.files[0]["path"])
    r0, r1, c0, c1 = int(r.min()), int(r.max()), int(c.min()), int(c.max())
    rr, cc = np.mgrid[r0:r1 + 1, c0:c1 + 1]
    lat = lc.lat0_deg - (rr + 0.5) * lc.step_deg
    lon = lc.lon0_deg + (cc + 0.5) * lc.step_deg
    enu = convert_enu_geodetic(np.column_stack([lat.ravel(), lon.ravel(), np.full(lat.size, frame.h0_m)]), frame, "to_enu")
    lo, hi = sq.min(axis=0), sq.max(axis=0)
    inside = ((enu[:, 0] >= lo[0]) & (enu[:, 0] <= hi[0]) & (enu[:, 1] >= lo[1]) & (enu[:, 1] <= hi[1]))
    codes = lc.classes[rr.ravel()[inside], cc.ravel()[inside]]
    if np.any(codes == 0):
        raise ConfigError(f"{key}.file", "out_of_range", "nodata land-cover pixels inside the region", int(np.sum(codes == 0)))
    v, n = np.unique(codes, return_counts=True)
    pixels = {int(a): int(b) for a, b in zip(v, n)}
    missing = [k for k in pixels if k not in lc.class_table]
    if missing:
        raise ConfigError(f"{key}.classes", "missing_required", f"codes {missing} of the region have no class", missing)
    raw = lc.canopy_m[rr.ravel()[inside], cc.ravel()[inside]] if lc.canopy_m is not None else None
    canopy_codes = np.isin(codes, list(lc.canopy_codes)) if lc.canopy_codes else np.zeros(len(codes), bool)
    _, src = _canopy_of(lc, codes, raw)
    srcs = {"data": int(np.sum(canopy_codes & (src == SOURCE_DATA))),
            "default": int(np.sum(canopy_codes & (src == SOURCE_DEFAULT))),
            "clipped": int(np.sum(canopy_codes & (src == SOURCE_CLIPPED)))}
    return dataclasses.replace(lc, class_pixels=pixels, codes_in_region=tuple(sorted(pixels)), canopy_height_source=srcs)


def check_terrain_vertices(lc: LandCover, vertices_enu, frame: EnuFrame, key: str) -> LandCover:
    """UF-11-07 (3-Gate 2026-12-18): the raster must cover every terrain vertex (the terrain mesh reaches past the region
    square), no vertex may fall on nodata, and every vertex code needs a class. The vertex codes join codes_in_region,
    so the UF-01-12 rules and the volume rows of UF-03-27 see every class the terrain rows can take at a vertex.

    Raises:
        ConfigError: out_of_range (raster does not cover the terrain, nodata at a vertex), missing_required.
    """
    import dataclasses
    v = np.asarray(vertices_enu, dtype=np.float64)
    if not len(v):
        return lc
    try:
        codes, _h, _s = lookup_land_cover(lc, v, frame)
    except ValueError:
        raise ConfigError(f"{key}.file", "out_of_range", "the land-cover raster does not cover the terrain mesh",
                          lc.files[0]["path"]) from None
    if np.any(codes == 0):
        raise ConfigError(f"{key}.file", "out_of_range", "nodata land-cover class at terrain vertices",
                          int(np.sum(codes == 0)))
    found = sorted({int(k) for k in np.unique(codes)})
    missing = [k for k in found if k not in lc.class_table]
    if missing:
        raise ConfigError(f"{key}.classes", "missing_required", f"codes {missing} of the terrain have no class", missing)
    return dataclasses.replace(lc, codes_in_region=tuple(sorted(set(lc.codes_in_region) | set(found))))


def gamma0_linear(db: float) -> float:
    return 10.0 ** (float(db) / 10.0)


def kappa_np(db_per_m: float) -> float:
    return float(db_per_m) / (10.0 * math.log10(math.e))
