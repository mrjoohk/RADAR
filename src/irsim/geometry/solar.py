"""IF-03 solar geometry and top-of-atmosphere solar spectrum.

UF-03-01 solar_position     UF-03-02 build_solar_spectrum

The Michalsky (1988) constants below match sunae.f (Michalsky's corrected Fortran); the atan2 azimuth
equals sunae.f's asin + quadrant branch to 1e-10° (southern hemisphere included). Refraction is
Sæmundsson's formula with the Meeus pressure/temperature factor, not sunae.f's fixed-atmosphere one.
The paper itself is still to be read (A10, reports/ir/sources/source_check.md).
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from radarsim.trace import traced

from ..constants import AU_M, R_SUN_M, T_SUN_K
from ..errors import ConfigError, GeometryError
from ..radiometry.planck import planck_radiance
from ..types import SpectralGrid, SunState, ro

_T_MIN = datetime(1950, 1, 1, tzinfo=timezone.utc)
_T_END = datetime(2051, 1, 1, tzinfo=timezone.utc)
_J2000 = 2451545.0
_UNIX_EPOCH_JD = 2440587.5


def julian_day(t_utc: datetime) -> float:
    """Julian day of an aware datetime."""
    return _UNIX_EPOCH_JD + t_utc.timestamp() / 86400.0


def refraction_deg(alt_true_deg: float, pressure_hpa: float, temp_c: float) -> float:
    """Sæmundsson refraction [deg] for true altitude h > −1°, else 0."""
    if alt_true_deg <= -1.0:
        return 0.0
    h = alt_true_deg
    r_arcmin = 1.02 / math.tan(math.radians(h + 10.3 / (h + 5.11)))
    return r_arcmin / 60.0 * (pressure_hpa / 1010.0) * (283.0 / (273.0 + temp_c))


@traced("irsim.geometry.solar_position", assumptions=("A10",))
def solar_position(t_utc: datetime, lat_rad: float, lon_rad: float,
                   pressure_hpa: float = 1013.25, temp_c: float = 15.0,
                   refraction: bool = True) -> SunState:
    """Refraction-corrected solar zenith/azimuth and Earth–Sun distance (UF-03-01).

    Args:
        t_utc: aware datetime (UTC) in [1950-01-01, 2050-12-31].
        lat_rad: geodetic latitude [rad], |lat| ≤ 89°.
        lon_rad: longitude [rad], east positive.
        pressure_hpa, temp_c: refraction inputs.
        refraction: False disables the refraction term (test use).
    Returns:
        SunState with azimuth clockwise from north in [0, 2π).
    Raises:
        GeometryError("naive_datetime"), ConfigError(scene.time_utc, out_of_range),
        GeometryError("non_finite").
    """
    if t_utc.tzinfo is None or t_utc.utcoffset() is None:
        raise GeometryError("naive_datetime", f"{t_utc!r} has no time zone")
    if not (_T_MIN <= t_utc < _T_END):
        raise ConfigError("scene.time_utc", "out_of_range", f"{t_utc.isoformat()} outside 1950–2050",
                          t_utc.isoformat())
    if not all(math.isfinite(v) for v in (lat_rad, lon_rad, pressure_hpa, temp_c)):
        raise GeometryError("non_finite", "solar_position input")
    jd = julian_day(t_utc)
    n = jd - _J2000
    mnlong = (280.460 + 0.9856474 * n) % 360.0
    mnanom = math.radians((357.528 + 0.9856003 * n) % 360.0)
    eclong = math.radians((mnlong + 1.915 * math.sin(mnanom) + 0.020 * math.sin(2 * mnanom)) % 360.0)
    oblqec = math.radians(23.439 - 0.0000004 * n)
    ra = math.atan2(math.cos(oblqec) * math.sin(eclong), math.cos(eclong)) % (2 * math.pi)
    dec = math.asin(math.sin(oblqec) * math.sin(eclong))
    t_day = t_utc.astimezone(timezone.utc)
    hour = t_day.hour + t_day.minute / 60.0 + (t_day.second + t_day.microsecond * 1e-6) / 3600.0
    # n already includes the fraction of the day, so 0.0657098242·n + hour = sidereal rate × hour.
    gmst = (6.697375 + 0.0657098242 * n + hour) % 24.0
    lmst = math.radians(((gmst + math.degrees(lon_rad) / 15.0) % 24.0) * 15.0)
    ha = (lmst - ra + math.pi) % (2 * math.pi) - math.pi
    sl, cl = math.sin(lat_rad), math.cos(lat_rad)
    el = math.asin(max(-1.0, min(1.0, math.sin(dec) * sl + math.cos(dec) * cl * math.cos(ha))))
    az = math.atan2(-math.sin(ha), math.tan(dec) * cl - sl * math.cos(ha)) % (2 * math.pi)
    el_deg = math.degrees(el)
    if refraction:
        el_deg += refraction_deg(el_deg, pressure_hpa, temp_c)
    zen = math.radians(90.0 - el_deg)
    sz = math.sin(zen)
    d = ro(np.array([sz * math.sin(az), sz * math.cos(az), math.cos(zen)]))
    au = 1.00014 - 0.01671 * math.cos(mnanom) - 0.00014 * math.cos(2 * mnanom)
    return SunState(zenith_rad=zen, azimuth_rad=az, dir_enu=d, earth_sun_au=au,
                    below_horizon=el_deg <= 0.0)


@dataclass(frozen=True)
class SolarSpectrum:
    """Top-of-atmosphere normal solar spectral irradiance bound to a spectral grid."""

    e_1au: np.ndarray        # float64 [L] W/(m²·m) at 1 AU
    source: str

    def e_sun(self, earth_sun_au: float) -> np.ndarray:
        if not (0.98 <= earth_sun_au <= 1.02):
            raise GeometryError("earth_sun_distance", f"d = {earth_sun_au} AU outside [0.98, 1.02]")
        return self.e_1au / earth_sun_au ** 2


def _read_solar_table(path: Path) -> tuple[np.ndarray, np.ndarray]:
    key = "solar.spectrum.table_path"
    try:
        with path.open(encoding="utf-8", newline="") as fh:
            rows = [r for r in csv.reader(fh) if r and not r[0].lstrip().startswith("#")]
    except OSError as exc:
        raise ConfigError(key, "source_unreadable", f"{path}: {exc}") from exc
    if rows and not _is_float(rows[0][0]):
        rows = rows[1:]
    try:
        arr = np.array([[float(r[0]), float(r[1])] for r in rows], dtype=np.float64)
    except (ValueError, IndexError) as exc:
        raise ConfigError(key, "parse_error", f"{path}: {exc}") from exc
    if arr.shape[0] < 2:
        raise ConfigError(key, "parse_error", f"{path}: fewer than 2 rows")
    lam_um, e = arr[:, 0], arr[:, 1]
    if np.any(~np.isfinite(arr)) or np.any(e < 0):
        raise ConfigError(key, "out_of_range", "negative or non-finite table value")
    if np.any(np.diff(lam_um) <= 0):
        raise ConfigError(key, "non_monotonic", "lambda_um must increase")
    return lam_um * 1e-6, e * 1e6


def _is_float(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False


@traced("irsim.geometry.build_solar_spectrum", assumptions=("A11",))
def build_solar_spectrum(model: str, table_path: str | Path | None, grid: SpectralGrid) -> SolarSpectrum:
    """TOA solar normal spectral irradiance model (UF-03-02).

    blackbody: π·B_λ(λ, 5772 K)·(R_sun / 1 AU)²; table: CSV (lambda_um, e_w_m2_um) at 1 AU,
    linear in λ, ×1e6 to W/(m²·m), no extrapolation.
    """
    lam = grid.lam_m
    if model == "blackbody":
        e = math.pi * planck_radiance(lam, np.array([T_SUN_K]))[0] * (R_SUN_M / AU_M) ** 2
        return SolarSpectrum(ro(e), f"blackbody {T_SUN_K:g} K, R_sun/1AU")
    if model == "table":
        if table_path is None:
            raise ConfigError("solar.spectrum.table_path", "missing_required", "model = table")
        path = Path(table_path)
        lt, et = _read_solar_table(path)
        if lam[0] < lt[0] or lam[-1] > lt[-1]:
            raise ConfigError("solar.spectrum.table_path", "table_coverage",
                              f"table [{lt[0]:.4g}, {lt[-1]:.4g}] m does not cover grid")
        return SolarSpectrum(ro(np.interp(lam, lt, et)), f"table {path.as_posix()}")
    raise ConfigError("solar.spectrum.model", "invalid_choice", str(model), model)
