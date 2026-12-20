"""Independent solar references for evaluation (part of UF-10-06).

Must not import irsim chain modules (scene, geometry, render, thermal, atmosphere,
radiometry, sensor). Spencer (1971) coefficients were checked against a reprint of the paper
(reports/ir/sources/source_check.md).
"""
from __future__ import annotations

import math
from datetime import datetime, timezone


SPENCER_DEC = (0.006918, -0.399912, 0.070257, -0.006758, 0.000907, -0.002697, 0.00148)


def spencer_declination_rad(t_utc: datetime) -> float:
    """Solar declination by the Spencer (1971) Fourier series [rad].

    Day angle Γ = 2π·d/365 with d counted from 0 h UT on 1 January (Spencer: d = 0 on 1 January, from the
    1950 Nautical Almanac). Spencer's maximum error is 0.0006 rad (0.034°) for his data; for 2024–2027 the
    series departs from the Michalsky declination by up to 0.34° (leap-cycle phase and the calendar's
    drift since 1950), least near the solstices (evidence_pack/ir/source_check/solar_check.json).
    """
    t = t_utc.astimezone(timezone.utc)
    doy = t.timetuple().tm_yday
    hour = t.hour + t.minute / 60.0 + t.second / 3600.0
    g = 2.0 * math.pi / 365.0 * (doy - 1 + hour / 24.0)
    c = SPENCER_DEC
    return (c[0] + c[1] * math.cos(g) + c[2] * math.sin(g) + c[3] * math.cos(2 * g) + c[4] * math.sin(2 * g)
            + c[5] * math.cos(3 * g) + c[6] * math.sin(3 * g))


# ------------------------------------------------------------------ UF-10-06
# NREL SPA report example: NREL/TP-560-34302 (revised 2008), section A.5 and Table A5.1, read in the report itself
# (zenith 50.11162°, azimuth 194.34024° there; pvlib tests/test_spa.py carries 194.340241°, the same to the printed
# digits). Validated against the original on 2026-12-20 (reports/ir/sources/source_check.md).
REFERENCE_CASES = (
    {"case": "nrel_spa_example", "t_utc": "2003-10-17T19:30:30+00:00", "lat_deg": 39.742476, "lon_deg": -105.1786,
     "h_m": 1830.14, "p_hpa": 820.0, "t_c": 11.0, "zenith_ref": 50.11162, "azimuth_ref": 194.340241,
     "status": "validated", "source": "NREL/TP-560-34302 (rev. 2008) Table A5.1"},
)
SOLSTICE_CASES = tuple((day, lat) for day in ("2026-06-21", "2026-12-21") for lat in (0.0, 36.0, 60.0))


def evaluate_solar(sun_fn, cases=REFERENCE_CASES, solstices=SOLSTICE_CASES, tol_deg: float = 0.02,
                   tol_noon_deg: float = 0.1) -> list:
    """Judge a solar-position function (UF-10-06).

    sun_fn(t_utc, lat_deg, lon_deg, h_m, p_hpa, t_c, refraction) → (zenith_deg, azimuth_deg).
    Reference cases compare zenith/azimuth (zenith ≥ 80° recorded, not judged); solstice cases
    search the minimum zenith at 1-minute steps (refraction off) against |φ − δ_Spencer|.
    """
    from datetime import datetime as _dt, timedelta as _td

    from ..errors import EvaluationError

    out = []
    for c in cases:
        t = _dt.fromisoformat(c["t_utc"])
        try:
            z, a = sun_fn(t, c["lat_deg"], c["lon_deg"], c["h_m"], c["p_hpa"], c["t_c"], True)
        except Exception as exc:                       # noqa: BLE001 - reported as an evaluation error
            raise EvaluationError("solar", "sun_fn_failed", str(exc)) from exc
        dz, da = abs(z - c["zenith_ref"]), abs((a - c["azimuth_ref"] + 180.0) % 360.0 - 180.0)
        judged = c["zenith_ref"] < 80.0
        out.append({"case": c["case"], "dz_deg": dz, "daz_deg": da, "status": c.get("status", "validated"),
                    "pass": (dz <= tol_deg and da <= tol_deg) if judged else None})
    for day, lat in solstices:
        t0 = _dt.fromisoformat(day + "T00:00:00+00:00")
        best, best_t = math.inf, t0
        for m in range(24 * 60):
            t = t0 + _td(minutes=m)
            z, _ = sun_fn(t, lat, 0.0, 0.0, 1013.25, 15.0, False)
            if z < best:
                best, best_t = z, t
        ref = abs(lat - math.degrees(spencer_declination_rad(best_t)))
        out.append({"case": f"noon_{day}_lat{lat:g}", "dz_deg": abs(best - ref), "daz_deg": None,
                    "status": "unvalidated", "pass": abs(best - ref) <= tol_noon_deg})
    return out
