# data/radar_scene — P1-4 test data (REQ-037 ~ REQ-042)

Copies of the files in `reference/SAR/SAR_TERRAIN` (not in git) that the P1-4 tests read (Q-45, 2026-12-14). The
copies are byte-identical to the originals (SHA-256 checked when they were made).

| File | Origin in `reference/SAR/SAR_TERRAIN` | Content | SHA-256 |
|---|---|---|---|
| `dem_clip.tif` | `04_processed/dem_clip.tif` | Copernicus GLO-30 DEM clipped to the AOI and reprojected to UTM 52N (EPSG 32652): 64 rows × 62 columns, 30 m, float32, PixelIsPoint, nodata −9999 | 9e0367aacb560073bce292f025f9e76f828df0f1c2489b9125387df8c3ae6f47 |
| `dem_clip.tif.aux.xml` | `04_processed/dem_clip.tif.aux.xml` | GDAL statistics of the DEM (minimum, maximum, mean), used as an independent reference | 8e24281822e0e506f5091453790b0afae072478bb325af2985ed29d1c66d9717 |
| `buildings_raw.gpkg` | `01_raw/osm/buildings_raw.gpkg` | OpenStreetMap buildings of the AOI, EPSG 4326, 563 rows. Two feature tables with the same rows: `buildings` and `buildings_raw__buildings` (the second has an extra column `sar_h`) | 02e476ba862442a0126ee1797b2d665b78a946a116f0a2aa74a6895b5e4f87e6 |
| `buildings_utm.gpkg` | `03_utm/buildings_utm.gpkg` | The same buildings reprojected to UTM 52N by QGIS (PROJ), used as the reference of the UTM conversion | 339cd553fccabe416743173779d219ab194a757ec7f51327597255d462abcfd2 |

AOI: about 1.9 km × 2.0 km in eastern Seoul (longitude 127.1125 ~ 127.1342°, latitude 37.6008 ~ 37.6186°).

## Sources and licences

- **DEM:** Copernicus DEM GLO-30. © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under
  COPERNICUS by the European Union and ESA; all rights reserved. Free use with this attribution under the Copernicus DEM
  licence.
- **Buildings:** © OpenStreetMap contributors, available under the Open Database License (ODbL 1.0,
  https://opendatacommons.org/licenses/odbl/1-0/). The two GeoPackage files are derived databases of OpenStreetMap
  data and are distributed under the same licence.

The files are test inputs only. Do not edit them: the tests compare their SHA-256 with the values above.
