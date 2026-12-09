"""UF-03-01 solar_position (IR:REQ-004).

The NREL SPA example values are taken from the requirement text; REQ-004 notes they are to be
confirmed against the original report.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import pytest

from irsim.errors import ConfigError, GeometryError
from irsim.evaluation.solar_reference import spencer_declination_rad
from irsim.geometry.solar import refraction_deg, solar_position

UTC = timezone.utc


def test_spa_reference_case():
    t = datetime(2003, 10, 17, 12, 30, 30, tzinfo=timezone(timedelta(hours=-7)))
    s = solar_position(t, math.radians(39.742476), math.radians(-105.1786), 820.0, 11.0)
    assert abs(math.degrees(s.zenith_rad) - 50.11162) <= 0.02
    assert abs(math.degrees(s.azimuth_rad) - 194.34024) <= 0.02
    assert not s.below_horizon
    assert s.dir_enu == pytest.approx([math.sin(s.zenith_rad) * math.sin(s.azimuth_rad),
                                       math.sin(s.zenith_rad) * math.cos(s.azimuth_rad),
                                       math.cos(s.zenith_rad)], abs=1e-15)
    # GEOM-IR0 check values (assumptions: zenith ≈ 14.5°, d ≈ 1.016 AU)
    g = solar_position(datetime(2026, 6, 21, 3, tzinfo=UTC), math.radians(36), math.radians(127))
    assert math.degrees(g.zenith_rad) == pytest.approx(14.5, abs=0.1)
    assert g.earth_sun_au == pytest.approx(1.016, abs=0.001)


def _min_zenith(day: datetime, lat_deg: float) -> tuple[float, datetime]:
    best, best_t = math.inf, day
    for m in range(24 * 60):
        t = day + timedelta(minutes=m)
        z = solar_position(t, math.radians(lat_deg), 0.0, refraction=False).zenith_rad
        if z < best:
            best, best_t = z, t
    return best, best_t


def test_solstice_noon_zenith():
    for day in (datetime(2026, 6, 21, tzinfo=UTC), datetime(2026, 12, 21, tzinfo=UTC)):
        for lat in (0.0, 36.0, 60.0):
            z, t = _min_zenith(day, lat)
            expected = abs(lat - math.degrees(spencer_declination_rad(t)))
            assert abs(math.degrees(z) - expected) <= 0.1, (day, lat)


def test_below_horizon_and_errors():
    night = solar_position(datetime(2026, 6, 21, 15, tzinfo=UTC), math.radians(36), math.radians(127))
    assert night.below_horizon and night.zenith_rad > math.pi / 2
    assert 0.0 <= night.azimuth_rad < 2 * math.pi
    polar = solar_position(datetime(2026, 6, 21, 12, tzinfo=UTC), math.radians(89), 0.0)
    assert 0.0 <= polar.azimuth_rad < 2 * math.pi and not polar.below_horizon
    # refraction lifts the sun near the horizon and is off below a true altitude of −1°
    assert refraction_deg(0.0, 1013.25, 15.0) == pytest.approx(0.48, abs=0.03)
    assert refraction_deg(-1.5, 1013.25, 15.0) == 0.0
    with pytest.raises(GeometryError) as ei:
        solar_position(datetime(2026, 6, 21, 3), 0.6, 2.2)
    assert ei.value.code == "naive_datetime"
    with pytest.raises(ConfigError) as ei:
        solar_position(datetime(1949, 12, 31, 23, tzinfo=UTC), 0.6, 2.2)
    assert (ei.value.key, ei.value.violated_rule) == ("scene.time_utc", "out_of_range")
    with pytest.raises(GeometryError) as ei:
        solar_position(datetime(2026, 6, 21, 3, tzinfo=UTC), float("nan"), 2.2)
    assert ei.value.code == "non_finite"
