"""UF design check (2026-12-14) for UF-11-03 and the reuse of UF-06-04 (REQ-037).

1. Krueger 6th-order UTM forward / inverse (Karney 2011 coefficients) against the QGIS (PROJ) UTM 52N copy of the OSM
   buildings: every vertex of reference/SAR/SAR_TERRAIN/01_raw/osm/buildings_raw.gpkg (table buildings, EPSG 4326).
2. UTM -> geodetic -> UTM and geodetic -> ENU -> geodetic round trips over GEOREG0 (10^4 random points), with the
   existing radarsim.calibration.geodesy.convert_enu_geodetic (UF-06-04).
Usage: python coordinate_check.py   (reads reference/ read-only)"""
import math
import sqlite3
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from radarsim.calibration.geodesy import convert_enu_geodetic  # noqa: E402
from radarsim.types import EnuFrame  # noqa: E402

A_WGS, F_WGS, K0 = 6378137.0, 1 / 298.257223563, 0.9996
n = F_WGS / (2 - F_WGS)
A = A_WGS / (1 + n) * (1 + n ** 2 / 4 + n ** 4 / 64 + n ** 6 / 256)
ALPHA = [n / 2 - 2 * n ** 2 / 3 + 5 * n ** 3 / 16 + 41 * n ** 4 / 180 - 127 * n ** 5 / 288 + 7891 * n ** 6 / 37800,
         13 * n ** 2 / 48 - 3 * n ** 3 / 5 + 557 * n ** 4 / 1440 + 281 * n ** 5 / 630 - 1983433 * n ** 6 / 1935360,
         61 * n ** 3 / 240 - 103 * n ** 4 / 140 + 15061 * n ** 5 / 26880 + 167603 * n ** 6 / 181440,
         49561 * n ** 4 / 161280 - 179 * n ** 5 / 168 + 6601661 * n ** 6 / 7257600,
         34729 * n ** 5 / 80640 - 3418889 * n ** 6 / 1995840, 212378941 * n ** 6 / 319334400]
BETA = [n / 2 - 2 * n ** 2 / 3 + 37 * n ** 3 / 96 - n ** 4 / 360 - 81 * n ** 5 / 512 + 96199 * n ** 6 / 604800,
        n ** 2 / 48 + n ** 3 / 15 - 437 * n ** 4 / 1440 + 46 * n ** 5 / 105 - 1118711 * n ** 6 / 3870720,
        17 * n ** 3 / 480 - 37 * n ** 4 / 840 - 209 * n ** 5 / 4480 + 5569 * n ** 6 / 90720,
        4397 * n ** 4 / 161280 - 11 * n ** 5 / 504 - 830251 * n ** 6 / 7257600,
        4583 * n ** 5 / 161280 - 108847 * n ** 6 / 3991680, 20648693 * n ** 6 / 638668800]
E2 = F_WGS * (2 - F_WGS)
E1 = math.sqrt(E2)


def to_utm(lon, lat, zone):
    lam = np.radians(lon - (6 * zone - 183)); phi = np.radians(lat)
    t = np.sinh(np.arctanh(np.sin(phi)) - E1 * np.arctanh(E1 * np.sin(phi)))
    xi = np.arctan2(t, np.cos(lam)); eta = np.arctanh(np.sin(lam) / np.sqrt(1 + t * t))
    x = eta + sum(a * np.cos(2 * j * xi) * np.sinh(2 * j * eta) for j, a in enumerate(ALPHA, 1))
    y = xi + sum(a * np.sin(2 * j * xi) * np.cosh(2 * j * eta) for j, a in enumerate(ALPHA, 1))
    return 500000.0 + K0 * A * x, K0 * A * y


def from_utm(E, N, zone):
    xi = N / (K0 * A); eta = (E - 500000.0) / (K0 * A)
    xp = xi - sum(b * np.sin(2 * j * xi) * np.cosh(2 * j * eta) for j, b in enumerate(BETA, 1))
    ep = eta - sum(b * np.cos(2 * j * xi) * np.sinh(2 * j * eta) for j, b in enumerate(BETA, 1))
    tau_p = np.sin(xp) / np.sqrt(np.sinh(ep) ** 2 + np.cos(xp) ** 2)
    lam = np.arctan2(np.sinh(ep), np.cos(xp))
    tau = tau_p.copy()
    for _ in range(6):                               # Newton for tau from tau' (Karney 2011, eqs. 7-9 and 19-21)
        s = np.sinh(E1 * np.arctanh(E1 * tau / np.sqrt(1 + tau * tau)))
        tp = tau * np.sqrt(1 + s * s) - s * np.sqrt(1 + tau * tau)
        dt = (tau_p - tp) / np.sqrt(1 + tp * tp) * (1 + (1 - E2) * tau * tau) / ((1 - E2) * np.sqrt(1 + tau * tau))
        tau = tau + dt
    return np.degrees(lam) + (6 * zone - 183), np.degrees(np.arctan(tau))


def rings(path, table):
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    out = []
    for (b,) in c.execute(f'select geom from "{table}" order by fid'):
        env = (b[3] >> 1) & 7
        w = memoryview(b)[8 + [0, 32, 48, 48, 64][env]:]

        def rd(o):
            bo = "<" if w[o] == 1 else ">"
            t = struct.unpack(bo + "I", w[o + 1:o + 5])[0] % 1000
            o += 5
            if t == 3:
                k = struct.unpack(bo + "I", w[o:o + 4])[0]; o += 4; poly = []
                for _ in range(k):
                    m = struct.unpack(bo + "I", w[o:o + 4])[0]; o += 4
                    poly.append(np.frombuffer(w[o:o + 16 * m], dtype=bo + "f8").reshape(m, 2)); o += 16 * m
                return [poly], o
            k = struct.unpack(bo + "I", w[o:o + 4])[0]; o += 4; ps = []
            for _ in range(k):
                p, o = rd(o); ps += p
            return ps, o
        out.append(rd(0)[0])
    return out


R = ROOT / "reference/SAR/SAR_TERRAIN"
raw = rings(R / "01_raw/osm/buildings_raw.gpkg", "buildings")
utm = rings(R / "03_utm/buildings_utm.gpkg", "buildings_raw__buildings")
d = []
for pr, pu in zip(raw, utm):
    for qr, qu in zip(pr, pu):
        for rr, ru in zip(qr, qu):
            E, N = to_utm(rr[:, 0], rr[:, 1], 52)
            d.append(np.hypot(E - ru[:, 0], N - ru[:, 1]))
d = np.concatenate(d)
print(f"1. forward vs QGIS: {d.size} vertices, max {d.max():.3e} m, median {np.median(d):.3e} m (REQ-037 <= 1e-3 m)")
rng = np.random.default_rng(0)
E = 335008.0 + rng.uniform(-260, 260, 10000); N = 4163961.0 + rng.uniform(-260, 260, 10000)
lon, lat = from_utm(E, N, 52)
E2_, N2_ = to_utm(lon, lat, 52)
print(f"2a. UTM -> geodetic -> UTM: max {np.max(np.hypot(E2_ - E, N2_ - N)):.3e} m (<= 1e-6 m)")
fr = EnuFrame(37.60795474, 127.13075599, 38.145)
h = rng.uniform(20.0, 120.0, 10000)
enu = convert_enu_geodetic(np.column_stack([lat, lon, h]), fr, "to_enu")
back = convert_enu_geodetic(enu, fr, "to_geodetic")
enu2 = convert_enu_geodetic(back, fr, "to_enu")
print(f"2b. geodetic -> ENU -> geodetic -> ENU: max {np.max(np.linalg.norm(enu2 - enu, axis=1)):.3e} m (<= 1e-6 m)")
c_lon, c_lat = from_utm(np.array([335008.0]), np.array([4163961.0]), 52)
print(f"3. GEOREG0 centre from UTM (335008, 4163961): lat {c_lat[0]:.8f}, lon {c_lon[0]:.8f}")
