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
