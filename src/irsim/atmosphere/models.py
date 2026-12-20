"""IF-06 atmosphere and illumination.

UF-06-01 load_atm_table      UF-06-02 resample_atm_table   UF-06-03 homogeneous_state
UF-06-04 table_state         UF-06-05 build_atmosphere_model
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np

from radarsim.products.metadata import sha256_file
from radarsim.trace import traced

from ..constants import SIGMA_SB, T_SUN_K
from ..errors import ConfigError, IrRunLog, RadiometryError
from ..numerics import interp_knots, interp_last_axis
from ..radiometry.planck import planck_radiance
from ..types import AtmosphereState, SpectralGrid, SunState, ro

TABLE_KEY = "atmosphere.table.path"
ARRAYS = ("lambda_um", "view_zenith_deg", "sun_zenith_deg", "tau_view", "path_radiance", "tau_sun",
          "sky_irradiance")
ATTRS = ("sensor_alt_m", "ground_alt_m", "source")
DIFFUSIVITY = 1.66
GRAZING_DEG = 89.9


# ------------------------------------------------------------------ UF-06-01
@dataclass(frozen=True)
class AtmTable:
    lam_m: np.ndarray            # [L]
    theta_v_rad: np.ndarray      # [V] increasing
    theta_s_rad: np.ndarray      # [Z] increasing
    tau_view: np.ndarray         # [V, L]
    l_path: np.ndarray           # [Z, V, L] W/(m²·sr·m)
    tau_sun: np.ndarray          # [Z, L]
    e_sky: np.ndarray            # [Z, L] W/(m²·m)
    sensor_alt_m: float
    ground_alt_m: float
    source: str


@traced("irsim.atmosphere.load_atm_table", assumptions=("A6",))
def load_atm_table(path: str | Path) -> AtmTable:
    """Read and validate an atmosphere .npz table, converting to SI (UF-06-01)."""
    p = Path(path)
    try:
        with np.load(p, allow_pickle=False) as z:
            data = {k: np.asarray(z[k]) for k in z.files}
    except (OSError, ValueError) as exc:
        raise ConfigError(TABLE_KEY, "source_unreadable", f"{p}: {exc}") from exc
    for k in ARRAYS + ATTRS:
        if k not in data:
            raise ConfigError(TABLE_KEY, "missing_required", f"{p}: array '{k}'")
    try:
        lam, tv, ts = (data[k].astype(np.float64) for k in ("lambda_um", "view_zenith_deg", "sun_zenith_deg"))
        tau_v, lp, tau_s, es = (data[k].astype(np.float64) for k in ("tau_view", "path_radiance", "tau_sun",
                                                                      "sky_irradiance"))
        alt_s, alt_g = float(data["sensor_alt_m"]), float(data["ground_alt_m"])
    except (TypeError, ValueError) as exc:
        raise ConfigError(TABLE_KEY, "shape_mismatch", f"{p}: {exc}") from exc
    L, V, Z = lam.size, tv.size, ts.size
    if lam.ndim != 1 or tv.ndim != 1 or ts.ndim != 1:
        raise ConfigError(TABLE_KEY, "shape_mismatch", "grids must be 1-D")
    shapes = {"tau_view": (tau_v, (V, L)), "path_radiance": (lp, (Z, V, L)), "tau_sun": (tau_s, (Z, L)),
              "sky_irradiance": (es, (Z, L))}
    for k, (a, shp) in shapes.items():
        if a.shape != shp:
            raise ConfigError(TABLE_KEY, "shape_mismatch", f"{k} {a.shape} != {shp}")
    for a in (lam, tv, ts, tau_v, lp, tau_s, es):
        if not np.all(np.isfinite(a)):
            raise ConfigError(TABLE_KEY, "out_of_range", "non-finite value")
    for k, a in (("lambda_um", lam), ("view_zenith_deg", tv), ("sun_zenith_deg", ts)):
        if a.size > 1 and np.any(np.diff(a) <= 0):
            raise ConfigError(TABLE_KEY, "non_monotonic", f"{k} must increase")
    if np.any((tau_v < 0) | (tau_v > 1)) or np.any((tau_s < 0) | (tau_s > 1)):
        raise ConfigError(TABLE_KEY, "out_of_range", "transmittance outside [0, 1]")
    if np.any(lp < 0) or np.any(es < 0):
        raise ConfigError(TABLE_KEY, "out_of_range", "negative radiance or irradiance")
    return AtmTable(ro(lam * 1e-6), ro(np.radians(tv)), ro(np.radians(ts)), ro(tau_v), ro(lp * 1e6),
                    ro(tau_s), ro(es * 1e6), alt_s, alt_g, str(data["source"]))


# ------------------------------------------------------------------ UF-06-02
@traced("irsim.atmosphere.resample_atm_table")
def resample_atm_table(table: AtmTable, grid: SpectralGrid) -> AtmTable:
    """Linear resampling of every spectral array onto the sensor grid (UF-06-02)."""
    lt, lam = table.lam_m, grid.lam_m
    if lt.size < 2 or lam[0] < lt[0] * (1 - 1e-12) or lam[-1] > lt[-1] * (1 + 1e-12):
        raise ConfigError(TABLE_KEY, "table_coverage", "table wavelengths do not cover the sensor grid")

    def rs(a):
        return ro(interp_last_axis(lam, lt, a))
    return replace(table, lam_m=grid.lam_m, tau_view=rs(table.tau_view), l_path=rs(table.l_path),
                   tau_sun=rs(table.tau_sun), e_sky=rs(table.e_sky))


# ------------------------------------------------------------------ UF-06-03
def _check_view(theta_v, xp=np):
    th = xp.asarray(theta_v, dtype=xp.float64).reshape(-1)
    if th.size and bool(xp.any(~(xp.isfinite(th) & (th < math.radians(GRAZING_DEG)) & (th >= 0)))):
        raise RadiometryError("grazing_view", "view zenith must be in [0, 89.9°)")
    return th


class _DeviceCache:
    """Per-array-module copies of constant host arrays (numpy arrays are used as they are)."""

    def __init__(self, **arrays):
        self._host = arrays
        self._dev: dict = {}

    def get(self, name: str, xp):
        if xp is np:
            return self._host[name]
        key = (name, id(xp))
        if key not in self._dev:
            self._dev[key] = xp.asarray(self._host[name])
        return self._dev[key]


def diffuse_sun_spectrum(lam_m: np.ndarray, dhi_wm2: float) -> np.ndarray:
    """Diffuse sunlight on a horizontal surface, W/(m²·m): DHI shaped like the 5772 K sun (REQ-041).

    E_d(λ) = DHI · π·B_λ(λ, T_sun) / (σ·T_sun⁴), so it integrates to DHI over the whole solar spectrum. The shape is
    grey (the same as the direct beam): real clear-sky diffuse light is bluer, so this overstates it in the SWIR.
    """
    b = planck_radiance(np.asarray(lam_m, dtype=np.float64), np.array([T_SUN_K]))[0]
    return float(dhi_wm2) * math.pi * b / (SIGMA_SB * T_SUN_K ** 4)


def absolute_humidity_gm3(t_air_k: float, q_gkg: float, p_kpa: float) -> float:
    """Water vapour density, g/m³, from specific humidity and pressure (REQ-042).

    e = p·q/(0.622 + 0.378·q) (q in kg/kg, e in hPa), ρ_w = 216.7·e/T — the forms make_extinction.py uses.
    """
    q = float(q_gkg) * 1e-3
    e_hpa = 10.0 * float(p_kpa) * q / (0.622 + 0.378 * q)
    return 216.7 * e_hpa / float(t_air_k)


@traced("irsim.atmosphere.homogeneous_state", assumptions=("A6",))
def homogeneous_state(beta_per_m, t_air_k: float, scale_height_m: float, h_sensor_m: float,
                      sun: SunState, grid: SpectralGrid, dhi_wm2: float = 0.0,
                      beta_mixed_per_m=None, mixed_scale_height_m: float = 8000.0, cloud_fraction: float = 0.0,
                      cloud_temperature_offset_k: float = 11.0, cloud_emissivity: float = 1.0) -> AtmosphereState:
    """Exponential-extinction isothermal layer (UF-06-03).

    τ_v(θ) = exp(−β·H_s·(1 − e^{−h/H_s})/cos θ), L_path = (1 − τ_v)·B(T_air),
    τ_s = exp(−β·H_s/cos θ_s) (0 below the horizon), E_sky = π·(1 − exp(−1.66·β·H_s))·B(T_air)
    + diffuse_sun_spectrum(λ, DHI) (REQ-041; DHI 0 unless atmosphere.homogeneous.diffuse_sun = weather).
    beta_mixed_per_m (REQ-043): a well-mixed gas with its own scale height H_m; its columns β_m·H_m·(1 − e^{−h/H_m})
    and β_m·H_m add to the ones above. None leaves the state as without it, bit for bit.
    cloud_fraction c (REQ-044): one cloud layer above the sensor, emissivity ε_c, at T_air − ΔT_c, seen through the
    clear column below it, adds π·c·ε_c·exp(−1.66·col)·B(T_air − ΔT_c) to E_sky (Kimball et al. 1982 as Flerchinger
    et al. 2009 simplify it). τ_v, L_path and τ_s keep their values; c = 0 leaves the state as without it, bit for bit.
    """
    L = grid.n
    beta = np.broadcast_to(np.asarray(beta_per_m, dtype=np.float64), (L,)).copy()
    b_air = planck_radiance(grid.lam_m, np.array([t_air_k]))[0]
    col_v = beta * scale_height_m * (1.0 - math.exp(-h_sensor_m / scale_height_m))
    col = beta * scale_height_m
    if beta_mixed_per_m is not None:
        bm = np.broadcast_to(np.asarray(beta_mixed_per_m, dtype=np.float64), (L,))
        col_v = col_v + bm * mixed_scale_height_m * (1.0 - math.exp(-h_sensor_m / mixed_scale_height_m))
        col = col + bm * mixed_scale_height_m
    if sun.below_horizon:
        tau_s = np.zeros(L)
    else:
        tau_s = np.exp(-col / math.cos(sun.zenith_rad))
    e_sky = math.pi * (-np.expm1(-DIFFUSIVITY * col)) * b_air
    if dhi_wm2 > 0.0:
        e_sky = e_sky + diffuse_sun_spectrum(grid.lam_m, dhi_wm2)
    if cloud_fraction > 0.0:
        b_c = planck_radiance(grid.lam_m, np.array([t_air_k - cloud_temperature_offset_k]))[0]
        e_sky = e_sky + math.pi * cloud_fraction * cloud_emissivity * np.exp(-DIFFUSIVITY * col) * b_c

    dc = _DeviceCache(col_v=col_v, b_air=b_air)

    def tau_v(theta_v, xp=np):
        th = _check_view(theta_v, xp)
        return xp.exp(-dc.get("col_v", xp)[None, :] / xp.cos(th)[:, None])

    def l_path(theta_v, xp=np):
        th = _check_view(theta_v, xp)
        return -xp.expm1(-dc.get("col_v", xp)[None, :] / xp.cos(th)[:, None]) * dc.get("b_air", xp)[None, :]

    return AtmosphereState(tau_v, l_path, ro(tau_s), ro(e_sky))


def none_state(grid: SpectralGrid) -> AtmosphereState:
    L = grid.n

    def tau_v(theta_v, xp=np):
        return xp.ones((_check_view(theta_v, xp).size, L))

    def l_path(theta_v, xp=np):
        return xp.zeros((_check_view(theta_v, xp).size, L))

    return AtmosphereState(tau_v, l_path, ro(np.ones(L)), ro(np.zeros(L)))


# ------------------------------------------------------------------ UF-06-04
def _bracket(x: np.ndarray, q: float) -> tuple[int, float]:
    i = int(np.clip(np.searchsorted(x, q, side="right") - 1, 0, x.size - 2)) if x.size > 1 else 0
    if x.size == 1:
        return 0, 0.0
    return i, (q - x[i]) / (x[i + 1] - x[i])


@traced("irsim.atmosphere.table_state", assumptions=("A6",))
def table_state(table_g: AtmTable, sun: SunState) -> AtmosphereState:
    """Interpolate a resampled table at the frame's sun zenith (UF-06-04).

    Below the horizon (or solar disabled) τ_s = 0 and E_sky, L_path use the max-θ_s row
    (night row, ≥ 90°).
    """
    ts = table_g.theta_s_rad
    if sun.below_horizon:
        if ts[-1] < math.pi / 2:
            raise ConfigError(TABLE_KEY, "table_coverage", "no night row (max sun zenith < 90°)")
        lp, es, tau_s = table_g.l_path[-1], table_g.e_sky[-1], np.zeros(table_g.lam_m.size)
    else:
        z = sun.zenith_rad
        if z < ts[0] or z > ts[-1]:
            raise ConfigError(TABLE_KEY, "table_coverage",
                              f"sun zenith {math.degrees(z):.3f}° outside the table")
        i, w = _bracket(ts, z)
        if w == 0.0:
            lp, es, tau_s = table_g.l_path[i], table_g.e_sky[i], table_g.tau_sun[i]
        else:
            lp = table_g.l_path[i] * (1 - w) + table_g.l_path[i + 1] * w
            es = table_g.e_sky[i] * (1 - w) + table_g.e_sky[i + 1] * w
            tau_s = table_g.tau_sun[i] * (1 - w) + table_g.tau_sun[i + 1] * w
    tv_host = table_g.theta_v_rad
    dc = _DeviceCache(tv=tv_host, tau_view=table_g.tau_view, l_path=np.asarray(lp))

    def _view(theta_v, name, xp):
        tv, tab = dc.get("tv", xp), dc.get(name, xp)
        th = xp.asarray(theta_v, dtype=xp.float64).reshape(-1)
        if th.size and bool(xp.any(th < tv_host[0]) | xp.any(th > tv_host[-1]) | xp.any(~xp.isfinite(th))):
            raise RadiometryError("table_coverage", "view zenith outside the table")
        i = xp.clip(xp.searchsorted(tv, th, side="right") - 1, 0, tv_host.size - 2)
        w = ((th - tv[i]) / (tv[i + 1] - tv[i]))[:, None]
        out = tab[i] * (1 - w) + tab[i + 1] * w
        exact = (w[:, 0] == 0.0)
        out[exact] = tab[i[exact]]
        return out

    return AtmosphereState(lambda th, xp=np: _view(th, "tau_view", xp), lambda th, xp=np: _view(th, "l_path", xp),
                           ro(tau_s), ro(es))


# ------------------------------------------------------------------ UF-06-05
@dataclass(frozen=True)
class AtmosphereModel:
    kind: str
    source: dict
    frame_state: Callable[..., AtmosphereState]          # (sun, h_sensor_m, frame = 0)
    table: AtmTable | None = None


@traced("irsim.atmosphere.build_atmosphere_model")
def build_atmosphere_model(values, grid: SpectralGrid, h_sensor_m: float,
                           theta_v_range: tuple[float, float], suns: Sequence[SunState],
                           log: IrRunLog | None = None,
                           t_air_frames: Sequence[float] | None = None,
                           dhi_frames: Sequence[float] | None = None,
                           humidity_frames: Sequence[float] | None = None,
                           cloud_frames: Sequence[float] | None = None) -> AtmosphereModel:
    """Dispatch on atmosphere.model, check coverage/altitude, record the source (UF-06-05).

    values: normalized config mapping (IrConfigValue values). t_air_frames: air temperature (K) of
    each frame, needed when atmosphere.homogeneous.t_air_source = weather. dhi_frames: weather diffuse
    horizontal irradiance (W/m²) of each frame, needed when atmosphere.homogeneous.diffuse_sun = weather (REQ-041).
    humidity_frames: weather water vapour density (g/m³) of each frame, needed when atmosphere.homogeneous.
    humidity_source = weather; then β = max(0, β_ref + k_w·(ρ_frame − ρ_ref)) for the path and the sky (REQ-042).
    atmosphere.homogeneous.mixed_extinction_per_km, when given, is a well-mixed gas (CO₂) stacked over its own
    mixed_scale_height_m (absent = 8000 m) and added to the optical depths; the humidity term leaves it alone (REQ-043).
    cloud_frames: weather cloud fraction (0-1) of each frame, needed when atmosphere.homogeneous.clouds = weather; the
    sky then adds a cloud layer at T_air − cloud_temperature_offset_k (absent = 11 K), emissivity cloud_emissivity
    (absent = 1) (REQ-044).
    """
    log = log if log is not None else IrRunLog()

    def g(k, d=None):
        v = values.get(k)
        return d if v is None else v.value

    kind = g("atmosphere.model")
    if kind == "none":
        st = none_state(grid)
        return AtmosphereModel("none", {"model": "none"}, lambda sun, h, frame=0: st)
    if kind == "homogeneous":
        ext = g("atmosphere.homogeneous.extinction_per_km")
        if isinstance(ext, dict):
            beta = interp_knots(grid.lam_m, np.asarray(ext["lambda_m"]), np.asarray(ext["value"]))
            lt = ext["lambda_m"]
            if grid.lam_m[0] < lt[0] * (1 - 1e-12) or grid.lam_m[-1] > lt[-1] * (1 + 1e-12):
                raise ConfigError("atmosphere.homogeneous.extinction_per_km", "table_coverage",
                                  "extinction table does not cover the sensor grid")
            ext_src: Any = {"lambda_m": list(ext["lambda_m"]), "value_per_m": list(ext["value"])}
        else:
            beta = np.full(grid.n, float(ext))
            ext_src = float(ext)
        if g("atmosphere.homogeneous.t_air_source") == "weather":
            if t_air_frames is None:
                raise ConfigError("thermal.weather_path", "missing_required", "t_air_source = weather")
            t_air: Any = [float(t) for t in t_air_frames]
            extra = {"t_air_source": "weather"}
        else:
            t_air, extra = g("atmosphere.homogeneous.t_air_k"), {}
        dhi = None
        if g("atmosphere.homogeneous.diffuse_sun", "none") == "weather":
            if dhi_frames is None:
                raise ConfigError("thermal.weather_path", "missing_required", "diffuse_sun = weather")
            dhi = [max(0.0, float(x)) for x in dhi_frames]
            extra = {**extra, "diffuse_sun": "weather", "dhi_wm2": dhi}
        betas = None
        if g("atmosphere.homogeneous.humidity_source") == "weather":
            if humidity_frames is None:
                raise ConfigError("thermal.weather_path", "missing_required", "humidity_source = weather")
            wx = g("atmosphere.homogeneous.water_extinction_per_km")
            if isinstance(wx, dict):
                lw_ = wx["lambda_m"]
                if grid.lam_m[0] < lw_[0] * (1 - 1e-12) or grid.lam_m[-1] > lw_[-1] * (1 + 1e-12):
                    raise ConfigError("atmosphere.homogeneous.water_extinction_per_km", "table_coverage",
                                      "water extinction table does not cover the sensor grid")
                k_w = interp_knots(grid.lam_m, np.asarray(wx["lambda_m"]), np.asarray(wx["value"]))
                wx_src: Any = {"lambda_m": list(wx["lambda_m"]), "value_per_m_per_gm3": list(wx["value"])}
            else:
                k_w, wx_src = np.full(grid.n, float(wx)), float(wx)
            rho_ref = float(g("atmosphere.homogeneous.reference_humidity_gm3"))
            rho = [float(x) for x in humidity_frames]
            betas = [beta if r == rho_ref else np.maximum(0.0, beta + k_w * (r - rho_ref)) for r in rho]
            extra = {**extra, "humidity_source": "weather", "humidity_gm3": rho, "reference_humidity_gm3": rho_ref,
                     "water_extinction_per_m": wx_src}
        beta_m, hm = None, 8000.0
        mx = g("atmosphere.homogeneous.mixed_extinction_per_km")                                 # REQ-043
        if mx is not None:
            if isinstance(mx, dict):
                lm = mx["lambda_m"]
                if grid.lam_m[0] < lm[0] * (1 - 1e-12) or grid.lam_m[-1] > lm[-1] * (1 + 1e-12):
                    raise ConfigError("atmosphere.homogeneous.mixed_extinction_per_km", "table_coverage",
                                      "mixed-gas extinction table does not cover the sensor grid")
                beta_m = interp_knots(grid.lam_m, np.asarray(mx["lambda_m"]), np.asarray(mx["value"]))
                mx_src: Any = {"lambda_m": list(mx["lambda_m"]), "value_per_m": list(mx["value"])}
            else:
                beta_m, mx_src = np.full(grid.n, float(mx)), float(mx)
            hm = float(g("atmosphere.homogeneous.mixed_scale_height_m", 8000.0))
            extra = {**extra, "mixed_extinction_per_m": mx_src, "mixed_scale_height_m": hm}
        clouds, c_dt, c_eps = None, 11.0, 1.0
        if g("atmosphere.homogeneous.clouds") == "weather":                                          # REQ-044
            if cloud_frames is None:
                raise ConfigError("thermal.weather_path", "missing_required", "clouds = weather")
            clouds = [min(1.0, max(0.0, float(x))) for x in cloud_frames]
            c_dt = float(g("atmosphere.homogeneous.cloud_temperature_offset_k", 11.0))
            c_eps = float(g("atmosphere.homogeneous.cloud_emissivity", 1.0))
            extra = {**extra, "clouds": "weather", "cloud_fraction": clouds, "cloud_temperature_offset_k": c_dt,
                     "cloud_emissivity": c_eps}
        hs = g("atmosphere.homogeneous.scale_height_m", 2000.0)
        src = {"model": "homogeneous", "extinction_per_m": ext_src, "t_air_k": t_air, "scale_height_m": hs,
               **extra}
        return AtmosphereModel("homogeneous", src,
                               lambda sun, h, frame=0: homogeneous_state(
                                   beta if betas is None else betas[frame],
                                   t_air[frame] if isinstance(t_air, list) else t_air, hs, h, sun, grid,
                                   0.0 if dhi is None or sun.below_horizon else dhi[frame], beta_m, hm,
                                   0.0 if clouds is None else clouds[frame], c_dt, c_eps))
    if kind == "table":
        path = Path(g("atmosphere.table.path"))
        tab = resample_atm_table(load_atm_table(path), grid)
        lo, hi = theta_v_range
        if lo < tab.theta_v_rad[0] or hi > tab.theta_v_rad[-1]:
            raise ConfigError(TABLE_KEY, "table_coverage",
                              f"view zenith [{math.degrees(lo):.3f}, {math.degrees(hi):.3f}]° not covered")
        up = [s.zenith_rad for s in suns if not s.below_horizon]
        if up and (min(up) < tab.theta_s_rad[0] or max(up) > tab.theta_s_rad[-1]):
            raise ConfigError(TABLE_KEY, "table_coverage", "sun zenith of a daytime frame not covered")
        if any(s.below_horizon for s in suns) and tab.theta_s_rad[-1] < math.pi / 2:
            raise ConfigError(TABLE_KEY, "table_coverage", "night frames need a sun zenith row ≥ 90°")
        if h_sensor_m > 0 and abs(tab.sensor_alt_m - h_sensor_m) / h_sensor_m > 0.05:
            log.warn("ATMOSPHERE_ALTITUDE_MISMATCH",
                     f"table sensor_alt_m {tab.sensor_alt_m:g} m vs platform mean {h_sensor_m:g} m")
        src = {"model": "table", "path": path.as_posix(), "sha256": sha256_file(path), "source": tab.source,
               "sensor_alt_m": tab.sensor_alt_m, "ground_alt_m": tab.ground_alt_m}
        return AtmosphereModel("table", src, lambda sun, h, frame=0: table_state(tab, sun), table=tab)
    raise ConfigError("atmosphere.model", "invalid_choice", str(kind), kind)
