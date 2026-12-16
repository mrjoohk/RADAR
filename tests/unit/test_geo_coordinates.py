"""UF-11-03 convert_utm_geodetic and the reuse of UF-06-04 (REQ-037)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p14_support import GEOREG0_E, GEOREG0_H0, GEOREG0_LAT, GEOREG0_LON, GEOREG0_N  # noqa: E402

from radarsim.calibration.geodesy import convert_enu_geodetic  # noqa: E402
from radarsim.geo.utm import from_utm, to_utm  # noqa: E402
from radarsim.types import EnuFrame  # noqa: E402


def test_utm_round_trip_within_1e6_m():
    """UTM -> geodetic -> UTM over GEOREG0 (10^4 points) within 1e-6 m; the canonical centre maps to its UTM value."""
    rng = np.random.default_rng(0)
    E = GEOREG0_E + rng.uniform(-260, 260, 10000)
    N = GEOREG0_N + rng.uniform(-260, 260, 10000)
    lon, lat = from_utm(E, N, 52)
    E2, N2 = to_utm(lon, lat, 52)
    assert np.max(np.hypot(E2 - E, N2 - N)) <= 1e-6
    e, n = to_utm(np.array([GEOREG0_LON]), np.array([GEOREG0_LAT]), 52)
    assert abs(e[0] - GEOREG0_E) < 0.01 and abs(n[0] - GEOREG0_N) < 0.01


def test_central_meridian_scale_and_false_easting():
    """On the central meridian E = 500 km and N = k0 x meridian arc; at the equator N = 0."""
    e, n = to_utm(np.array([129.0, 129.0]), np.array([0.0, 37.6]), 52)
    assert abs(e[0] - 500000.0) < 1e-9 and abs(n[0]) < 1e-9 and abs(e[1] - 500000.0) < 1e-9
    # WGS84 meridian arc to 37.6 deg by numerical integration of a(1 - e^2)/(1 - e^2 sin^2)^1.5: 4 163 100.9405 m
    assert abs(n[1] / 0.9996 - 4_163_100.9405) < 1e-3


def test_southern_hemisphere_false_northing():
    """South zones add 10 000 km; the round trip is exact."""
    e, n = to_utm(np.array([151.2]), np.array([-33.87]), 56, north=False)
    assert 6.2e6 < n[0] < 6.3e6
    lon, lat = from_utm(e, n, 56, north=False)
    assert abs(lon[0] - 151.2) < 1e-11 and abs(lat[0] + 33.87) < 1e-11


def test_geodetic_enu_round_trip_with_uf_06_04():
    """Geodetic -> ENU -> geodetic with the shared IF-06 conversion stays within 1e-6 m over GEOREG0."""
    rng = np.random.default_rng(1)
    lon, lat = from_utm(GEOREG0_E + rng.uniform(-260, 260, 10000), GEOREG0_N + rng.uniform(-260, 260, 10000), 52)
    fr = EnuFrame(GEOREG0_LAT, GEOREG0_LON, GEOREG0_H0)
    enu = convert_enu_geodetic(np.column_stack([lat, lon, rng.uniform(20, 120, 10000)]), fr, "to_enu")
    again = convert_enu_geodetic(convert_enu_geodetic(enu, fr, "to_geodetic"), fr, "to_enu")
    assert np.max(np.linalg.norm(again - enu, axis=1)) <= 1e-6
