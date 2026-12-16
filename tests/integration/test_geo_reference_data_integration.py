"""REQ-037 integration: the reference copies in data/radar_scene read and convert like QGIS (PROJ) and GDAL."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p14_support import DATA  # noqa: E402

from radarsim.geo.readers import read_geopackage_buildings, read_geotiff_dem  # noqa: E402
from radarsim.geo.utm import from_lonlat  # noqa: E402


def test_reference_copies_read_and_convert():
    """dem_clip.tif: 64 x 62, EPSG 32652, statistics of the GDAL record within 1e-4 m. buildings_raw.gpkg: 563 rows
    (3 with several parts, 172 heights, 184 levels); every vertex converted to UTM 52N lies within 1 mm of the QGIS copy
    buildings_utm.gpkg, row by row and part by part."""
    from PIL import Image
    r = read_geotiff_dem(str(DATA / "dem_clip.tif"))
    assert r.heights.shape == (64, 62) and r.crs == 32652
    assert np.array_equal(r.heights, np.asarray(Image.open(DATA / "dem_clip.tif"), np.float32))
    md = {m.get("key"): float(m.text) for m in ET.parse(DATA / "dem_clip.tif.aux.xml").iter("MDI")}
    v = r.heights.astype(np.float64)
    for f, k in ((np.min, "STATISTICS_MINIMUM"), (np.max, "STATISTICS_MAXIMUM"), (np.mean, "STATISTICS_MEAN")):
        assert abs(f(v) - md[k]) <= 1e-4
    rows, crs, _t = read_geopackage_buildings(str(DATA / "buildings_raw.gpkg"), "buildings")
    ref, crs_u, _tu = read_geopackage_buildings(str(DATA / "buildings_utm.gpkg"), None)
    assert crs == 4326 and crs_u == 32652 and len(rows) == len(ref) == 563
    assert sum(len(x.parts) > 1 for x in rows) == 3
    assert sum(x.height_raw is not None for x in rows) == 172 and sum(x.levels_raw is not None for x in rows) == 184
    worst, n = 0.0, 0
    for a, b in zip(rows, ref):
        assert a.fid == b.fid and len(a.parts) == len(b.parts)
        for pa, pb in zip(a.parts, b.parts):
            for ra, rb in zip(pa, pb):
                e, nn = from_lonlat(ra[:, 0], ra[:, 1], 32652)
                worst = max(worst, float(np.max(np.hypot(e - rb[:, 0], nn - rb[:, 1]))))
                n += len(ra)
    assert n == 4469 and worst <= 1e-3, worst
