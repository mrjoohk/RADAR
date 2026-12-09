"""IF-07 radiance at the sensor aperture (P0).

UF-07-03 resolve_material_temperature   UF-07-04 p0_sample_radiance
UF-07-07 compute_radiometry (frame assembly; P1 path UF-07-05 is not implemented yet)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

from radarsim.trace import traced

from ..errors import RadiometryError
from ..types import AtmosphereState, GroundModel, SampleField, SampleRadiance, SceneMesh, SpectralGrid, SunState
from .band import BrightnessInverter, band_coefficients, pixel_average_radiance
from .planck import planck_radiance

DEFAULT_CHUNK = 1 << 16
GPU_CHUNK = 1 << 18


# ------------------------------------------------------------------ UF-07-03
@traced("irsim.radiometry.resolve_material_temperature")
def resolve_material_temperature(sample: SampleField, mesh: SceneMesh, ground: GroundModel,
                                 thermal=None, facets=None, k: int = 0
                                 ) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    """Material index, temperature and (P1) V_sky per sample (UF-07-03)."""
    hk = sample.hit_kind
    mat = np.full(hk.shape, ground.background_material_idx, dtype=np.int16)
    temp = np.full(hk.shape, ground.background_temperature_k, dtype=np.float64)
    obj = hk == 0
    if np.any(obj):
        f = sample.face_idx[obj]
        mat[obj] = mesh.material_idx[f]
        temp[obj] = mesh.fixed_temperature_k[f]
    reg = hk == 1
    if np.any(reg):
        r = sample.region_idx[reg]
        mat[reg] = np.array([x.material_idx for x in ground.regions], dtype=np.int16)[r]
        temp[reg] = np.array([x.fixed_temperature_k for x in ground.regions], dtype=np.float64)[r]
    v_sky = None
    if thermal is not None:
        if facets is None:
            raise RadiometryError("thermal_mapping_missing", "thermal result without facet mapping")
        if not 0 <= k < thermal.t_frames_k.shape[0]:
            raise RadiometryError("bad_frame_index", f"k = {k}")
        fo = facets.facet_of(sample)
        solved = np.isnan(facets.fixed_temperature_k[fo])
        temp = np.where(solved, thermal.t_frames_k[k][fo].astype(np.float64), temp)
        v_sky = thermal.v_sky[fo]
    if np.any(np.isnan(temp)):
        raise RadiometryError("missing_temperature", f"{int(np.isnan(temp).sum())} samples without a temperature")
    return mat, temp, v_sky


# ------------------------------------------------------------------ UF-07-04
def _reduce(lam_rows, c, xp=np):
    """Σ_j L[:, j]·c_j in fixed j order (no BLAS), so the sum order is defined."""
    acc = xp.zeros(lam_rows.shape[0])
    for j in range(c.size):
        acc += lam_rows[:, j] * c[j]
    return acc


@traced("irsim.radiometry.p0_sample_radiance", assumptions=("A4", "A5", "A12"))
def p0_sample_radiance(sample: SampleField, mat_idx: np.ndarray, temp_k: np.ndarray, eps_band: np.ndarray,
                       sun: SunState, e_sun: np.ndarray, atm: AtmosphereState, grid: SpectralGrid,
                       detector_kind: str, chunk: int = DEFAULT_CHUNK, xp=np) -> SampleRadiance:
    """L = τ_v·[ε·B(T) + (1 − ε)/π·(E_sun·τ_s·cos_i + E_sky)] + L_path, band-integrated (UF-07-04).

    cos_i = max(0, n_eff·ŝ)·sunlit, 0 below the horizon. B is evaluated once per distinct
    temperature and gathered per sample (same values as a per-sample evaluation). With a CuPy
    module the spectral arrays live on the device; results come back as host arrays.
    """
    shape = mat_idx.shape
    n = int(np.prod(shape))
    c_band = band_coefficients(grid, "resp")
    c_det = band_coefficients(grid, "det", detector_kind)
    eps = np.asarray(eps_band, dtype=np.float64)[mat_idx.reshape(-1)]
    t = np.asarray(temp_k, dtype=np.float64).reshape(-1)
    th = sample.view_zenith_rad.reshape(-1)
    if sun.below_horizon:
        cos_i = np.zeros(n)
        sun_term = np.zeros(grid.n)
    else:
        nrm = sample.normal_eff.reshape(-1, 3)
        cos_i = np.maximum(0.0, nrm @ np.asarray(sun.dir_enu)) * sample.sunlit.reshape(-1)
        sun_term = np.asarray(e_sun) * atm.tau_s
    l_band = np.empty(n)
    l_det = np.empty(n)
    if n == 0:
        return SampleRadiance(l_band.reshape(shape), l_det.reshape(shape), np.asarray(temp_k).reshape(shape))
    t_u, inv = np.unique(t, return_inverse=True)
    b_u = planck_radiance(grid.lam_m, t_u, xp)                       # [U, L] on the target device
    d_sun = xp.asarray(sun_term)
    d_sky = xp.asarray(np.asarray(atm.e_sky))
    for s in range(0, n, chunk):
        e = slice(s, min(s + chunk, n))
        d_eps = xp.asarray(eps[e])
        b = b_u[xp.asarray(inv.reshape(-1)[e])]
        d_th = xp.asarray(th[e])
        refl = ((1.0 - d_eps) / math.pi)[:, None] * (xp.asarray(cos_i[e])[:, None] * d_sun[None, :] + d_sky[None, :])
        rad = atm.tau_v(d_th, xp=xp) * (d_eps[:, None] * b + refl) + atm.l_path(d_th, xp=xp)
        if bool(xp.any(rad < 0)):
            raise RadiometryError("negative_radiance", "negative spectral radiance")
        lb = _reduce(rad, c_band, xp)
        ld = _reduce(rad, c_det, xp)
        l_band[e] = lb.get() if xp is not np else lb
        l_det[e] = ld.get() if xp is not np else ld
    return SampleRadiance(l_band.reshape(shape), l_det.reshape(shape), np.asarray(temp_k).reshape(shape))


# ------------------------------------------------------------------ UF-07-07
@dataclass(frozen=True)
class FrameRadiometry:
    rad: SampleRadiance
    radiance_ap: np.ndarray            # float32 [ny,nx]
    brightness_temp_k: np.ndarray      # float32 [ny,nx]
    truth_temperature_k: np.ndarray    # float32 [ny,nx]
    truth_v_sky: np.ndarray | None


def centre_samples(a: np.ndarray, s: int, margin: int, ny: int, nx: int) -> np.ndarray:
    """Pixel-centre samples [(r + M)s + ⌊s/2⌋, (c + M)s + ⌊s/2⌋]."""
    o = margin * s + s // 2
    return a[o:o + (ny - 1) * s + 1:s, o:o + (nx - 1) * s + 1:s]


@traced("irsim.radiometry.compute_radiometry")
def compute_radiometry(sample: SampleField, mesh: SceneMesh, ground: GroundModel, materials: Sequence,
                       sun: SunState, e_sun: np.ndarray, atm: AtmosphereState, grid: SpectralGrid,
                       detector_kind: str, s: int, margin: int, ny: int, nx: int, mode: str = "p0",
                       inverter: BrightnessInverter | None = None, thermal=None, facets=None, k: int = 0,
                       chunk: int = DEFAULT_CHUNK, xp=np) -> FrameRadiometry:
    """Temperatures → P0 radiance → pixel average and brightness temperature → truth (UF-07-07)."""
    if mode == "p0":
        bad = [m.id for m in materials if not (m.ir.emis.is_gray_isotropic and m.ir.brdf_kind == "lambert")]
        if bad:
            raise RadiometryError("mode_mismatch", f"p0 mode with non-gray or non-lambert material {bad[0]!r}")
    elif mode == "p1":
        raise RadiometryError("p1_not_implemented", "the P1 radiance path (UF-07-05) is not implemented yet")
    else:
        raise RadiometryError("mode_mismatch", f"unknown mode {mode!r}")
    mat, temp, v_sky = resolve_material_temperature(sample, mesh, ground, thermal, facets, k)
    eps_band = np.array([m.ir.emis.band_value for m in materials], dtype=np.float64)
    rad = p0_sample_radiance(sample, mat, temp, eps_band, sun, e_sun, atm, grid, detector_kind,
                             chunk if xp is np else GPU_CHUNK, xp)
    inv = inverter if inverter is not None else BrightnessInverter(grid)
    ap, tb = pixel_average_radiance(rad.l_band, s, margin, ny, nx, inv, xp)
    truth_t = centre_samples(temp, s, margin, ny, nx).astype(np.float32)
    truth_v = None if v_sky is None else centre_samples(v_sky, s, margin, ny, nx).astype(np.float32)
    return FrameRadiometry(rad, ap, tb, truth_t, truth_v)
