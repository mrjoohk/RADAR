"""UF-03-01 solar_position (IR:REQ-004).

The NREL SPA example values are those of the report's Table A5.1 (NREL/TP-560-34302, revised 2008), read in the
report on 2026-12-20; pvlib tests/test_spa.py carries the same values (reports/ir/sources/source_check.md).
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
    assert abs(math.degrees(s.azimuth_rad) - 194.340241) <= 0.02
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


def test_spencer_reference_counts_days_from_0h_on_1_january():
    """Spencer's d is 0 on 1 January: at 2024-01-01T00Z the day angle is 0, and over 2024 (hourly) the series
    stays within 0.05° of the chain's Michalsky declination (counting d from noon gives 0.24°)."""
    from irsim.evaluation.solar_reference import SPENCER_DEC

    assert spencer_declination_rad(datetime(2024, 1, 1, tzinfo=UTC)) == pytest.approx(
        SPENCER_DEC[0] + SPENCER_DEC[1] + SPENCER_DEC[3] + SPENCER_DEC[5], abs=1e-15)
    worst = 0.0
    for k in range(366 * 24):
        t = datetime(2024, 1, 1, tzinfo=UTC) + timedelta(hours=k)
        s = solar_position(t, 0.0, 0.0, refraction=False)
        # at latitude 0: sin δ = cos(elevation)·cos(azimuth) = sin(zenith)·cos(azimuth)
        dec = math.degrees(math.asin(math.sin(s.zenith_rad) * math.cos(s.azimuth_rad)))
        worst = max(worst, abs(math.degrees(spencer_declination_rad(t)) - dec))
    assert worst <= 0.05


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
