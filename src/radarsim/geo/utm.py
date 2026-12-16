"""UF-11-03 convert_utm_geodetic: WGS84 UTM <-> geodetic by the 6th-order Krueger series (Karney 2011, eqs. 35-36).

Checked against PROJ (the QGIS UTM 52N copy of the OSM buildings): 4,469 vertices within 5.1e-9 m
(evidence_pack/p1_scene/uf_design_check/coordinate_check_result.txt).
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import ConfigError

A_WGS84 = 6378137.0
F_WGS84 = 1.0 / 298.257223563
K0 = 0.9996
FALSE_EASTING = 500000.0
FALSE_NORTHING_SOUTH = 10000000.0

_N = F_WGS84 / (2.0 - F_WGS84)
_A = A_WGS84 / (1.0 + _N) * (1.0 + _N ** 2 / 4.0 + _N ** 4 / 64.0 + _N ** 6 / 256.0)
_E2 = F_WGS84 * (2.0 - F_WGS84)
_E = math.sqrt(_E2)
n = _N
_ALPHA = (n / 2 - 2 * n ** 2 / 3 + 5 * n ** 3 / 16 + 41 * n ** 4 / 180 - 127 * n ** 5 / 288 + 7891 * n ** 6 / 37800,
          13 * n ** 2 / 48 - 3 * n ** 3 / 5 + 557 * n ** 4 / 1440 + 281 * n ** 5 / 630 - 1983433 * n ** 6 / 1935360,
          61 * n ** 3 / 240 - 103 * n ** 4 / 140 + 15061 * n ** 5 / 26880 + 167603 * n ** 6 / 181440,
          49561 * n ** 4 / 161280 - 179 * n ** 5 / 168 + 6601661 * n ** 6 / 7257600,
          34729 * n ** 5 / 80640 - 3418889 * n ** 6 / 1995840,
          212378941 * n ** 6 / 319334400)
_BETA = (n / 2 - 2 * n ** 2 / 3 + 37 * n ** 3 / 96 - n ** 4 / 360 - 81 * n ** 5 / 512 + 96199 * n ** 6 / 604800,
         n ** 2 / 48 + n ** 3 / 15 - 437 * n ** 4 / 1440 + 46 * n ** 5 / 105 - 1118711 * n ** 6 / 3870720,
         17 * n ** 3 / 480 - 37 * n ** 4 / 840 - 209 * n ** 5 / 4480 + 5569 * n ** 6 / 90720,
         4397 * n ** 4 / 161280 - 11 * n ** 5 / 504 - 830251 * n ** 6 / 7257600,
         4583 * n ** 5 / 161280 - 108847 * n ** 6 / 3991680,
         20648693 * n ** 6 / 638668800)
del n


def _check(zone: int, *arrays) -> None:
    if not (isinstance(zone, (int, np.integer)) and 1 <= int(zone) <= 60):
        raise ConfigError(None, "out_of_range", f"UTM zone {zone!r} not in [1, 60]", zone)
    for a in arrays:
        if not np.all(np.isfinite(a)):
            raise ConfigError(None, "out_of_range", "non-finite coordinate")


def central_meridian_deg(zone: int) -> float:
    return 6.0 * int(zone) - 183.0


def to_utm(lon_deg, lat_deg, zone: int, north: bool = True):
    """(E, N) m of geodetic (lon, lat) deg in the given UTM zone."""
    lon = np.asarray(lon_deg, np.float64)
    lat = np.asarray(lat_deg, np.float64)
    _check(zone, lon, lat)
    lam = np.radians(lon - central_meridian_deg(zone))
    phi = np.radians(lat)
    tau_p = np.sinh(np.arctanh(np.sin(phi)) - _E * np.arctanh(_E * np.sin(phi)))     # conformal latitude tangent
    xi = np.arctan2(tau_p, np.cos(lam))
    eta = np.arcsinh(np.sin(lam) / np.hypot(tau_p, np.cos(lam)))
    x = eta + sum(a * np.cos(2 * j * xi) * np.sinh(2 * j * eta) for j, a in enumerate(_ALPHA, 1))
    y = xi + sum(a * np.sin(2 * j * xi) * np.cosh(2 * j * eta) for j, a in enumerate(_ALPHA, 1))
    return FALSE_EASTING + K0 * _A * x, K0 * _A * y + (0.0 if north else FALSE_NORTHING_SOUTH)


def from_utm(E, N, zone: int, north: bool = True):
    """(lon, lat) deg of UTM (E, N) m."""
    e = np.asarray(E, np.float64)
    nn = np.asarray(N, np.float64)
    _check(zone, e, nn)
    xi = (nn - (0.0 if north else FALSE_NORTHING_SOUTH)) / (K0 * _A)
    eta = (e - FALSE_EASTING) / (K0 * _A)
    xp = xi - sum(b * np.sin(2 * j * xi) * np.cosh(2 * j * eta) for j, b in enumerate(_BETA, 1))
    ep = eta - sum(b * np.cos(2 * j * xi) * np.sinh(2 * j * eta) for j, b in enumerate(_BETA, 1))
    tau_p = np.sin(xp) / np.sqrt(np.sinh(ep) ** 2 + np.cos(xp) ** 2)
    lam = np.arctan2(np.sinh(ep), np.cos(xp))
    tau = tau_p.copy()
    for _ in range(6):                                   # Newton: conformal -> geodetic latitude (Karney 2011, eq. 19)
        s = np.sinh(_E * np.arctanh(_E * tau / np.sqrt(1 + tau * tau)))
        tp = tau * np.sqrt(1 + s * s) - s * np.sqrt(1 + tau * tau)
        tau = tau + (tau_p - tp) / np.sqrt(1 + tp * tp) * (1 + (1 - _E2) * tau * tau) / ((1 - _E2) * np.sqrt(1 + tau * tau))
    return np.degrees(lam) + central_meridian_deg(zone), np.degrees(np.arctan(tau))


def utm_zone_of(epsg: int):
    """(zone, north) of EPSG 326xx / 327xx, None for 4326."""
    if epsg == 4326:
        return None
    if 32601 <= epsg <= 32660:
        return epsg - 32600, True
    if 32701 <= epsg <= 32760:
        return epsg - 32700, False
    raise ConfigError(None, "unsupported_crs", f"EPSG {epsg} not in 4326, 326xx, 327xx", epsg)


def to_lonlat(x, y, epsg: int):
    """(lon, lat) deg of coordinates in EPSG 4326 (x = lon, y = lat) or UTM."""
    z = utm_zone_of(epsg)
    if z is None:
        return np.asarray(x, np.float64), np.asarray(y, np.float64)
    return from_utm(x, y, *z)


def from_lonlat(lon, lat, epsg: int):
    """Coordinates in EPSG 4326 or UTM of (lon, lat) deg."""
    z = utm_zone_of(epsg)
    if z is None:
        return np.asarray(lon, np.float64), np.asarray(lat, np.float64)
    return to_utm(lon, lat, *z)
