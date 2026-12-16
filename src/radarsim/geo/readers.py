"""UF-11-01 read_geotiff_dem and UF-11-02 read_geopackage_buildings (REQ-037). No new packages (Q-40): PIL reads the
GeoTIFF, sqlite3 reads the GeoPackage and the WKB geometry is decoded here."""
from __future__ import annotations

import hashlib
import io
import sqlite3
import struct
from pathlib import Path

import numpy as np

from ..errors import ConfigError
from ..types import GeoBuildingRow, GeoRaster
from .utm import utm_zone_of

TAG_PIXEL_SCALE, TAG_TIEPOINT, TAG_TRANSFORM, TAG_GEOKEYS, TAG_NODATA = 33550, 33922, 34264, 34735, 42113
KEY_RASTER_TYPE, KEY_GEOGRAPHIC, KEY_PROJECTED = 1025, 2048, 3072
WKB_NAMES = {1: "Point", 2: "LineString", 3: "Polygon", 4: "MultiPoint", 5: "MultiLineString", 6: "MultiPolygon",
             7: "GeometryCollection"}
ENVELOPE_BYTES = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}


def _path(file: str, base_dir) -> Path:
    p = Path(file)
    return p if p.is_absolute() or base_dir is None else Path(base_dir) / p


def _check_crs(epsg, key: str) -> int:
    if not isinstance(epsg, (int, np.integer)):
        raise ConfigError(key, "unsupported_crs", "no EPSG code", epsg)
    try:
        utm_zone_of(int(epsg))
    except ConfigError as exc:
        raise ConfigError(key, "unsupported_crs", exc.detail.split("] ", 1)[-1], epsg) from exc
    return int(epsg)


# ------------------------------------------------------------------ UF-11-01
def read_geotiff_dem(file: str, base_dir=None, key: str = "dem.file") -> GeoRaster:
    """Single-band float32 GeoTIFF with one tie point and a pixel scale -> GeoRaster.

    Raises:
        ConfigError: source_unreadable, unsupported_format (not a TIFF, several bands, not float32, rotated model, several
            tie points, no georeferencing), unsupported_crs.
    """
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
    if img.format != "TIFF":
        raise ConfigError(key, "unsupported_format", f"{path}: {img.format} is not a GeoTIFF", file)
    tags = img.tag_v2
    if img.mode != "F":
        raise ConfigError(key, "unsupported_format", f"{path}: mode {img.mode}, need one float32 band", file)
    if TAG_TRANSFORM in tags:
        raise ConfigError(key, "unsupported_format", f"{path}: rotated or sheared model transformation", file)
    tie, scale, gk = tags.get(TAG_TIEPOINT), tags.get(TAG_PIXEL_SCALE), tags.get(TAG_GEOKEYS)
    if tie is None or scale is None or gk is None:
        raise ConfigError(key, "unsupported_format", f"{path}: no tie point, pixel scale or GeoKeys", file)
    if len(tie) != 6:
        raise ConfigError(key, "unsupported_format", f"{path}: {len(tie) // 6} tie points, need one", file)
    keys = {gk[i]: (gk[i + 1], gk[i + 3]) for i in range(4, 4 + 4 * gk[3], 4)}
    raster_type = "point" if keys.get(KEY_RASTER_TYPE, (0, 1))[1] == 2 else "area"
    loc, epsg = keys.get(KEY_PROJECTED, keys.get(KEY_GEOGRAPHIC, (1, None)))
    epsg = _check_crs(epsg if loc == 0 else None, key)
    try:
        heights = np.asarray(img, dtype=np.float32)                 # pixels decode lazily: a truncated file fails here
    except (OSError, ValueError, SyntaxError) as exc:
        raise ConfigError(key, "source_unreadable", f"{path}: pixel data unreadable ({exc})", file) from exc
    rows, cols = heights.shape
    i, j, _k, X, Y, _Z = (float(v) for v in tie)
    dx, dy = float(scale[0]), float(scale[1])
    post_x = X + (np.arange(cols) - i) * dx
    post_y = Y - (np.arange(rows) - j) * dy
    if raster_type == "area":
        post_x, post_y = post_x + dx / 2.0, post_y - dy / 2.0
    nd = tags.get(TAG_NODATA)
    nodata = None
    if nd not in (None, ""):
        try:
            nodata = float(str(nd).strip("\x00 "))
        except ValueError as exc:
            raise ConfigError(key, "unsupported_format", f"{path}: nodata {nd!r}", file) from exc
    return GeoRaster(heights, post_x, post_y, epsg, nodata, raster_type, str(file), hashlib.sha256(data).hexdigest())


# ------------------------------------------------------------------ UF-11-02
def _read_wkb(w: memoryview, o: int):
    """(geom_type, parts, next offset); parts only for 2D Polygon / MultiPolygon."""
    bo = "<" if w[o] == 1 else ">"
    code = struct.unpack(bo + "I", w[o + 1:o + 5])[0]
    o += 5
    base, dims = code % 1000, code // 1000
    name = WKB_NAMES.get(base, f"WKB{base}") + ("", "Z", "M", "ZM")[dims if dims < 4 else 0]
    if dims or base not in (3, 6):
        return name, [], o
    if base == 3:
        rings = []
        k = struct.unpack(bo + "I", w[o:o + 4])[0]
        o += 4
        for _ in range(k):
            m = struct.unpack(bo + "I", w[o:o + 4])[0]
            o += 4
            rings.append(np.frombuffer(w[o:o + 16 * m], dtype=bo + "f8").reshape(m, 2).astype(np.float64))
            o += 16 * m
        return name, ([rings] if rings else []), o            # a polygon with no rings is empty
    parts = []
    k = struct.unpack(bo + "I", w[o:o + 4])[0]
    o += 4
    for _ in range(k):
        _n, p, o = _read_wkb(w, o)
        parts += p
    return name, parts, o


def decode_gpkg_geometry(blob):
    """(geom_type, parts) of a GeoPackage geometry BLOB."""
    if blob is None:
        return "Empty", []
    b = bytes(blob)
    if b[:2] != b"GP":
        raise ValueError("not a GeoPackage geometry")
    flags = b[3]
    if (flags >> 4) & 1:
        return "Empty", []
    env = ENVELOPE_BYTES.get((flags >> 1) & 7)
    if env is None:
        raise ValueError("bad envelope code")
    name, parts, _o = _read_wkb(memoryview(b), 8 + env)
    return name, parts


def read_geopackage_buildings(file: str, table: str | None = None, base_dir=None, key: str = "buildings"):
    """(rows: list[GeoBuildingRow] in fid order, crs EPSG, table) of a GeoPackage feature table.

    Raises:
        ConfigError: source_unreadable, missing_required (several feature tables and no name), invalid_choice (no such
            table), unsupported_crs.
    """
    path = _path(file, base_dir)
    if not path.is_file():
        raise ConfigError(f"{key}.file", "source_unreadable", f"{path}: no such file", file)
    try:
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            tables = [r[0] for r in con.execute(
                "select table_name from gpkg_contents where data_type = 'features' order by table_name")]
            if table is None:
                if len(tables) != 1:
                    raise ConfigError(f"{key}.table", "missing_required",
                                      f"{path}: {len(tables)} feature tables {tables}, name one", None)
                table = tables[0]
            elif table not in tables:
                raise ConfigError(f"{key}.table", "invalid_choice", f"{table!r} not in {tables}", table)
            gc = con.execute("select column_name, srs_id from gpkg_geometry_columns where table_name = ?",
                             (table,)).fetchone()
            if gc is None:
                raise ConfigError(f"{key}.file", "unsupported_format", f"{path}: no geometry column for {table!r}", None)
            col, srs = gc
            org = con.execute("select organization, organization_coordsys_id from gpkg_spatial_ref_sys where srs_id = ?",
                              (srs,)).fetchone()
            epsg = _check_crs(int(org[1]) if org and str(org[0]).upper() == "EPSG" else None, f"{key}.file")
            info = con.execute(f'pragma table_info("{table}")').fetchall()
            names = {r[1] for r in info}
            pk = next((r[1] for r in info if r[5]), "rowid")
            want = ["height", "building:levels", "building", "osm_id"]
            sel = ", ".join(f'"{c}"' if c in names else "NULL" for c in want)
            rows = []
            for fid, blob, h, lev, bld, oid in con.execute(
                    f'select "{pk}", "{col}", {sel} from "{table}" order by "{pk}"'):
                try:
                    gtype, parts = decode_gpkg_geometry(blob)
                except (ValueError, struct.error, IndexError):
                    gtype, parts = "Invalid", []
                s = lambda v: None if v is None or str(v) == "" else str(v)          # noqa: E731
                rows.append(GeoBuildingRow(int(fid), s(oid), s(bld), s(h), s(lev), gtype, parts))
        finally:
            con.close()
    except sqlite3.DatabaseError as exc:
        raise ConfigError(f"{key}.file", "source_unreadable", f"{path}: {exc}", file) from exc
    return rows, epsg, table


def file_sha256(file: str, base_dir=None) -> str:
    return hashlib.sha256(_path(file, base_dir).read_bytes()).hexdigest()
