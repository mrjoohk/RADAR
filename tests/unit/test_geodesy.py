"""UF-06-04 convert_enu_geodetic (REQ-022 round trip <= 1 mm)."""
import numpy as np
import pytest

from radarsim.calibration import convert_enu_geodetic, geodetic_to_ecef
from radarsim.types import EnuFrame


def test_enu_wgs84_round_trip_below_1mm():
    rng = np.random.default_rng(22)
    n = 10_000
    enu = np.column_stack([rng.uniform(-50e3, 50e3, n), rng.uniform(-50e3, 50e3, n), rng.uniform(0, 15e3, n)])
    enu = enu[np.hypot(enu[:, 0], enu[:, 1]) <= 50e3]
    for frame in (EnuFrame(36.0, 127.0, 30.0), EnuFrame(-45.0, -70.0, 0.0), EnuFrame(0.0, 0.0, 0.0)):
        geo = convert_enu_geodetic(enu, frame, "to_geodetic")
        back = convert_enu_geodetic(geo, frame, "to_enu")
        assert np.max(np.linalg.norm(back - enu, axis=1)) <= 1e-3
    assert convert_enu_geodetic(np.zeros((0, 3)), EnuFrame(), "to_geodetic").shape == (0, 3)


def test_known_reference_points():
    # equator/prime meridian: ECEF = (a + h, 0, 0); origin maps to the frame position
    e = geodetic_to_ecef(0.0, 0.0, 100.0)
    assert np.allclose(e, [6378137.0 + 100.0, 0, 0], atol=1e-6)
    np_ = geodetic_to_ecef(90.0, 0.0, 0.0)
    assert np_[2] == pytest.approx(6356752.314245, abs=1e-3)  # WGS84 semi-minor axis
    f = EnuFrame(37.5665, 126.978, 38.0)
    g0 = convert_enu_geodetic(np.zeros((1, 3)), f, "to_geodetic")[0]
    assert np.allclose(g0, [37.5665, 126.978, 38.0], atol=1e-9)
    # 1 km north at the equator ~ 0.00904 deg latitude
    g = convert_enu_geodetic(np.array([[0.0, 1000.0, 0.0]]), EnuFrame(0, 0, 0), "to_geodetic")[0]
    assert g[0] == pytest.approx(1000.0 / 110574.3, rel=1e-4)


def test_polar_origin():
    f = EnuFrame(89.95, 10.0, 0.0)
    enu = np.array([[1000.0, 2000.0, 500.0], [-30000.0, 10000.0, 12000.0], [0.0, 0.0, 0.0]])
    back = convert_enu_geodetic(convert_enu_geodetic(enu, f, "to_geodetic"), f, "to_enu")
    assert np.max(np.abs(back - enu)) <= 1e-3
    f90 = EnuFrame(90.0, 0.0, 0.0)
    back90 = convert_enu_geodetic(convert_enu_geodetic(enu[:1], f90, "to_geodetic"), f90, "to_enu")
    assert np.max(np.abs(back90 - enu[:1])) <= 1e-3
