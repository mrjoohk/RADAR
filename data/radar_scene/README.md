# data/radar_scene — P1-4 and P1-5 test data (REQ-037 ~ REQ-042, P1-5)

Copies of the files in `reference/SAR/SAR_TERRAIN` (not in git) that the P1-4 tests read (Q-45, 2026-12-14). The
copies are byte-identical to the originals (SHA-256 checked when they were made). The two P1-5 rasters are clips of downloaded tiles
(see the table and the licences below).

| File | Origin in `reference/SAR/SAR_TERRAIN` | Content | SHA-256 |
|---|---|---|---|
| `dem_clip.tif` | `04_processed/dem_clip.tif` | Copernicus GLO-30 DEM clipped to the AOI and reprojected to UTM 52N (EPSG 32652): 64 rows × 62 columns, 30 m, float32, PixelIsPoint, nodata −9999 | 9e0367aacb560073bce292f025f9e76f828df0f1c2489b9125387df8c3ae6f47 |
| `dem_clip.tif.aux.xml` | `04_processed/dem_clip.tif.aux.xml` | GDAL statistics of the DEM (minimum, maximum, mean), used as an independent reference | 8e24281822e0e506f5091453790b0afae072478bb325af2985ed29d1c66d9717 |
| `buildings_raw.gpkg` | `01_raw/osm/buildings_raw.gpkg` | OpenStreetMap buildings of the AOI, EPSG 4326, 563 rows. Two feature tables with the same rows: `buildings` and `buildings_raw__buildings` (the second has an extra column `sar_h`) | 02e476ba862442a0126ee1797b2d665b78a946a116f0a2aa74a6895b5e4f87e6 |
| `buildings_utm.gpkg` | `03_utm/buildings_utm.gpkg` | The same buildings reprojected to UTM 52N by QGIS (PROJ), used as the reference of the UTM conversion | 339cd553fccabe416743173779d219ab194a757ec7f51327597255d462abcfd2 |
| `worldcover_aoi.tif` | not in `reference/`: clipped from `ESA_WorldCover_10m_2021_v200_N36E126_Map.tif` (P1-5, Q-50, downloaded 2026-12-17) | ESA WorldCover 10 m 2021 v200 land cover, EPSG 4326, 263 rows × 309 columns of 1/12000°, uint8 class codes (10 tree, 30 grass, 40 crop, 50 built-up, 60 bare, 80 water), nodata 0, origin 127.1105° E, 37.62067° N. Source grid, no resampling | ab688263e27c36a7c65713d3fe18fc91bc8351127996cf50c759196bd8c826f4 |
| `canopy_height_aoi.tif` | not in `reference/`: clipped from `ETH_GlobalCanopyHeight_10m_2020_N36E126_Map.tif` (P1-5, Q-53, downloaded 2026-12-17) | ETH Global Canopy Height 10 m 2020 v1, canopy top height in m, uint8, nodata 255 (built-up areas), same grid and window as `worldcover_aoi.tif` | 7d1057913182e524ad909b3bd6c7117df84c0cc3ea52588b5dabd007eb4ae7f8 |

AOI: about 1.9 km × 2.0 km in eastern Seoul (longitude 127.1125 ~ 127.1342°, latitude 37.6008 ~ 37.6186°).

## Sources and licences

- **DEM:** Copernicus DEM GLO-30. © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under
  COPERNICUS by the European Union and ESA; all rights reserved. Free use with this attribution under the Copernicus DEM
  licence.
- **Buildings:** © OpenStreetMap contributors, available under the Open Database License (ODbL 1.0,
  https://opendatacommons.org/licenses/odbl/1-0/). The two GeoPackage files are derived databases of OpenStreetMap
  data and are distributed under the same licence.

- **Land cover:** © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA
  WorldCover consortium. Zanaga et al. (2022), ESA WorldCover 10 m 2021 v200, doi 10.5281/zenodo.7254221. Licence
  CC-BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Changes: clipped to the AOI window; values unchanged.
- **Canopy height:** Lang, N., Jetz, W., Schindler, K., Wegner, J. D. (2023), A high-resolution canopy height model
  of the Earth, Nature Ecology & Evolution, doi 10.1038/s41559-023-02206-6; dataset ETH_GlobalCanopyHeight_10m_2020_version1,
  doi 10.3929/ethz-b-000609802. Licence CC-BY 4.0. Changes: clipped to the AOI window; values unchanged.
- Download URLs, SHA-256 of the full source tiles and the clip check are in
  `evidence_pack/p1_volume/source_data/source_data_20261217.txt`.

The files are test inputs only. Do not edit them: the tests compare their SHA-256 with the values above.
