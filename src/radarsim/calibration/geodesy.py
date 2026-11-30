"""UF-06-04 convert_enu_geodetic: exact ENU <-> WGS84 geodetic conversion."""
from __future__ import annotations

import math

import numpy as np

from ..constants import WGS84_A, WGS84_B, WGS84_E2
from ..errors import CalibrationError
from ..types import EnuFrame


def geodetic_to_ecef(lat_deg, lon_deg, h_m) -> np.ndarray:
    lat = np.radians(np.asarray(lat_deg, dtype=np.float64))
    lon = np.radians(np.asarray(lon_deg, dtype=np.float64))
    h = np.asarray(h_m, dtype=np.float64)
    n = WGS84_A / np.sqrt(1.0 - WGS84_E2 * np.sin(lat) ** 2)
    x = (n + h) * np.cos(lat) * np.cos(lon)
    y = (n + h) * np.cos(lat) * np.sin(lon)
    z = (n * (1.0 - WGS84_E2) + h) * np.sin(lat)
    return np.stack([x, y, z], axis=-1)


def ecef_to_geodetic(xyz: np.ndarray) -> np.ndarray:
    xyz = np.asarray(xyz, dtype=np.float64).reshape(-1, 3)
    x, y, z = xyz[:, 0], xyz[:, 1], xyz[:, 2]
    lon = np.arctan2(y, x)
    p = np.hypot(x, y)
    ep2 = (WGS84_A ** 2 - WGS84_B ** 2) / WGS84_B ** 2
    # Bowring initial value
    th = np.arctan2(z * WGS84_A, p * WGS84_B)
    lat = np.arctan2(z + ep2 * WGS84_B * np.sin(th) ** 3, p - WGS84_E2 * WGS84_A * np.cos(th) ** 3)
    h = np.zeros_like(lat)
    for _ in range(20):
        n = WGS84_A / np.sqrt(1.0 - WGS84_E2 * np.sin(lat) ** 2)
        cl = np.cos(lat)
        polar = np.abs(cl) < 1e-10
        h_new = np.where(polar, np.abs(z) - WGS84_B, p / np.where(polar, 1.0, cl) - n)
        lat_new = np.arctan2(z, p * (1.0 - WGS84_E2 * n / (n + h_new)))
        done = np.all(np.abs(h_new - h) <= 1e-6) and np.all(np.abs(lat_new - lat) <= 1e-14)
        lat, h = lat_new, h_new
        if done:
            break
    else:
        raise CalibrationError("geodetic iteration did not converge")
    return np.column_stack([np.degrees(lat), np.degrees(lon), h])


def _rotation(lat0_deg: float, lon0_deg: float) -> np.ndarray:
    la, lo = math.radians(lat0_deg), math.radians(lon0_deg)
    sl, cl, so, co = math.sin(la), math.cos(la), math.sin(lo), math.cos(lo)
    # rows: east, north, up in ECEF
    return np.array([[-so, co, 0.0], [-sl * co, -sl * so, cl], [cl * co, cl * so, sl]])


def convert_enu_geodetic(coords: np.ndarray, frame: EnuFrame, direction: str) -> np.ndarray:
    c = np.asarray(coords, dtype=np.float64).reshape(-1, 3)
    if not (-90.0 <= frame.lat0_deg <= 90.0):
        raise CalibrationError("frame latitude outside [-90, 90]")
    if c.shape[0] == 0:
        return np.zeros((0, 3))
    R = _rotation(frame.lat0_deg, frame.lon0_deg)
    o = geodetic_to_ecef(frame.lat0_deg, frame.lon0_deg, frame.h0_m)
    if direction == "to_geodetic":
        return ecef_to_geodetic(o + c @ R)
    if direction == "to_enu":
        e = geodetic_to_ecef(c[:, 0], c[:, 1], c[:, 2])
        return (e - o) @ R.T
    raise CalibrationError(f"invalid direction {direction!r}")
