"""Numerical part of the source check of the solar formulas (A10, REQ-004, UF-10-06).

Usage: python check_solar.py <out.json>

1. Azimuth: irsim's atan2 form against the asin + quadrant branch of sunae.f (Michalsky 1988 as corrected by
   Michalsky and Wiscombe, https://kcg.chpc.utah.edu/radiant/sunae.f), 20,000 random times 1950–2050 and
   latitudes −89…89°, refraction off. The constants (mean longitude, anomaly, ecliptic longitude, obliquity,
   GMST, Earth–Sun distance) were compared by reading; this checks the remaining formula difference.
2. NREL SPA example (inputs and outputs as in pvlib tests/test_spa.py; the NREL report host was unreachable on
   2026-12-19. On 2026-12-20 the same values were read in the report's Table A5.1, NREL/TP-560-34302 rev. 2008).
3. Spencer (1971) declination against the Michalsky declination, hourly over 2024–2027, for the day number d
   counted from 0 h on 1 January (the reprint's "0 on 1 January") and from 12 h (the convention used before).
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from irsim.evaluation.solar_reference import SPENCER_DEC  # noqa: E402
from irsim.geometry.solar import julian_day, solar_position  # noqa: E402

UTC = timezone.utc


def _orbit(t):
    n = julian_day(t) - 2451545.0
    mnlong = (280.460 + 0.9856474 * n) % 360.0
    ma = math.radians((357.528 + 0.9856003 * n) % 360.0)
    ecl = math.radians((mnlong + 1.915 * math.sin(ma) + 0.020 * math.sin(2 * ma)) % 360.0)
    ob = math.radians(23.439 - 0.0000004 * n)
    return n, ecl, ob


def sunae_el_az(t, lat, lon):
    """sunae.f lines transcribed (RA by atan + quadrant, azimuth by asin + quadrant branch)."""
    n, ecl, ob = _orbit(t)
    num, den = math.cos(ob) * math.sin(ecl), math.cos(ecl)
    ra = math.atan(num / den)
    if den < 0.0:
        ra += math.pi
    elif num < 0.0:
        ra += 2 * math.pi
    dec = math.asin(math.sin(ob) * math.sin(ecl))
    hour = t.hour + t.minute / 60 + t.second / 3600
    gmst = (6.697375 + 0.0657098242 * n + hour) % 24.0
    lmst = math.radians(((gmst + lon / 15.0) % 24.0) * 15.0)
    ha = lmst - ra
    if ha < -math.pi:
        ha += 2 * math.pi
    if ha > math.pi:
        ha -= 2 * math.pi
    la = math.radians(lat)
    el = math.asin(math.sin(dec) * math.sin(la) + math.cos(dec) * math.cos(la) * math.cos(ha))
    az = math.asin(-math.cos(dec) * math.sin(ha) / math.cos(el))
    if math.sin(dec) - math.sin(el) * math.sin(la) >= 0.0:
        if math.sin(az) < 0.0:
            az += 2 * math.pi
    else:
        az = math.pi - az
    return math.degrees(el), math.degrees(az) % 360.0


def spencer_deg(day_angle):
    c = SPENCER_DEC
    g = day_angle
    return math.degrees(c[0] + c[1] * math.cos(g) + c[2] * math.sin(g) + c[3] * math.cos(2 * g)
                        + c[4] * math.sin(2 * g) + c[5] * math.cos(3 * g) + c[6] * math.sin(3 * g))


def main(out: Path) -> None:
    rng = np.random.default_rng(1)
    d_el = d_az = 0.0
    for _ in range(20000):
        t = (datetime(1950, 1, 1, tzinfo=UTC) + timedelta(seconds=float(rng.uniform(0, 100 * 365.25 * 86400))))
        t = t.replace(microsecond=0)
        lat, lon = float(rng.uniform(-89, 89)), float(rng.uniform(-180, 180))
        s = solar_position(t, math.radians(lat), math.radians(lon), refraction=False)
        el, az = sunae_el_az(t, lat, lon)
        if abs(el) < 85.0:                       # azimuth is ill-defined at the zenith
            d_el = max(d_el, abs(90.0 - math.degrees(s.zenith_rad) - el))
            d_az = max(d_az, abs((math.degrees(s.azimuth_rad) - az + 180.0) % 360.0 - 180.0))
    t = datetime(2003, 10, 17, 19, 30, 30, tzinfo=UTC)
    s = solar_position(t, math.radians(39.742476), math.radians(-105.1786), pressure_hpa=820.0, temp_c=11.0)
    spa = {"zenith_ref": 50.11162, "azimuth_ref": 194.340241,
           "dz_deg": math.degrees(s.zenith_rad) - 50.11162, "daz_deg": math.degrees(s.azimuth_rad) - 194.340241}
    spencer = {}
    for yr in (2024, 2025, 2026, 2027):
        for name, off in (("d_from_0h", 0.0), ("d_from_12h", -12.0)):
            err = []
            for k in range(365 * 24):
                t = datetime(yr, 1, 1, tzinfo=UTC) + timedelta(hours=k)
                g = 2 * math.pi / 365 * (t.timetuple().tm_yday - 1 + (t.hour + off) / 24)
                n, ecl, ob = _orbit(t)
                err.append(abs(spencer_deg(g) - math.degrees(math.asin(math.sin(ob) * math.sin(ecl)))))
            spencer[f"{yr}_{name}"] = {"max_deg": round(max(err), 4), "mean_deg": round(float(np.mean(err)), 4)}
    doc = {"azimuth_vs_sunae": {"n": 20000, "max_del_deg": d_el, "max_daz_deg": d_az},
           "nrel_spa_example": spa, "spencer_vs_michalsky_declination": spencer}
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
