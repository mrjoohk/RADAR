"""Independent solar references for evaluation (part of UF-10-06).

Must not import irsim chain modules (scene, geometry, render, thermal, atmosphere,
radiometry, sensor). Spencer (1971) coefficients are the commonly cited form, pending
comparison with the original (rd/ir/uf_if_coverage_review.md).
"""
from __future__ import annotations

import math
from datetime import datetime, timezone


def spencer_declination_rad(t_utc: datetime) -> float:
    """Solar declination by the Spencer (1971) Fourier series (literature max error ≈ 0.035°)."""
    t = t_utc.astimezone(timezone.utc)
    doy = t.timetuple().tm_yday
    hour = t.hour + t.minute / 60.0 + t.second / 3600.0
    g = 2.0 * math.pi / 365.0 * (doy - 1 + (hour - 12.0) / 24.0)
    return (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g)
            - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
            - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))


# ------------------------------------------------------------------ UF-10-06
# NREL SPA report example (values from IR:REQ-004; status unvalidated until compared with the original)
REFERENCE_CASES = (
    {"case": "nrel_spa_example", "t_utc": "2003-10-17T19:30:30+00:00", "lat_deg": 39.742476, "lon_deg": -105.1786,
     "h_m": 1830.14, "p_hpa": 820.0, "t_c": 11.0, "zenith_ref": 50.11162, "azimuth_ref": 194.34024,
     "status": "unvalidated", "source": "NREL SPA report example (IR:REQ-004, pending original check)"},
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
