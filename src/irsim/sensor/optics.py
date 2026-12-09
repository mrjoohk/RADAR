"""IF-08 optics.

UF-08-01 focal_plane_irradiance   UF-08-02 build_system_mtf   UF-08-03 apply_mtf_and_sample
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy import fft as sfft

from radarsim.trace import traced

from ..constants import T_SUN_K
from ..errors import IrRunLog, SensorError
from ..radiometry.band import band_coefficients, detector_weight
from ..radiometry.planck import planck_radiance
from ..types import SpectralGrid

_CHUNK = 1 << 20


# ------------------------------------------------------------------ UF-08-01
@traced("irsim.sensor.focal_plane_irradiance")
def focal_plane_irradiance(l_det: np.ndarray, offaxis_cos: np.ndarray, f_number: float, tau_o: float, cos4: bool,
                           optics_emission: bool, t_optics_k: float, grid: SpectralGrid,
                           detector_kind: str) -> np.ndarray:
    """Camera equation e_fp = π·τ_o·l_det/(1 + 4F²)·cos⁴φ (+ optics self-emission, no cos⁴)."""
    if not np.all(np.isfinite(l_det)):
        raise SensorError("non_finite_irradiance", "l_det has NaN or Inf")
    if np.any(offaxis_cos <= 0):
        raise SensorError("bad_offaxis", "off-axis cosine ≤ 0")
    g = math.pi / (1.0 + 4.0 * f_number ** 2)
    e = g * tau_o * l_det * (offaxis_cos ** 4 if cos4 else 1.0)
    if optics_emission and tau_o < 1.0:
        c = band_coefficients(grid, "det", detector_kind)
        lb = float(_ordered_sum(planck_radiance(grid.lam_m, np.array([t_optics_k]))[0] * c))
        e = e + g * (1.0 - tau_o) * lb
    return e


def _ordered_sum(a: np.ndarray) -> float:
    acc = 0.0
    for x in a:
        acc += float(x)
    return acc


# ------------------------------------------------------------------ UF-08-02
def mtf_circ(x, xp=np):
    """Diffraction-limited circular-pupil MTF, x = ν λ F."""
    x = xp.asarray(x, dtype=xp.float64)
    xc = xp.clip(x, 0.0, 1.0)
    return xp.where(x < 1.0, (2.0 / math.pi) * (xp.arccos(xc) - xc * xp.sqrt(1.0 - xc * xc)), 0.0)


@dataclass
class SystemMtf:
    """System OTF: polychromatic diffraction × aberration × jitter × detector aperture sinc."""

    f_number: float
    focal_m: float
    aberration_sigma_m: float
    jitter_rad: float
    pitch_m: float
    fill_factor: float
    lam_m: np.ndarray
    weight: np.ndarray            # normalized, Σ = 1
    params: dict = field(default_factory=dict)
    _cache: dict = field(default_factory=dict, repr=False)

    @property
    def aperture_m(self) -> float:
        return math.sqrt(self.fill_factor) * self.pitch_m

    def diffraction(self, nu, xp=np):
        nu = xp.asarray(nu, dtype=xp.float64)
        flat = nu.reshape(-1)
        out = xp.zeros(flat.shape)
        step = _CHUNK if xp is np else _CHUNK * 8
        for s in range(0, flat.size, step):
            e = slice(s, s + step)
            acc = xp.zeros(flat[e].shape)
            for lam, w in zip(self.lam_m, self.weight):
                if w != 0.0:
                    acc += float(w) * mtf_circ(flat[e] * float(lam) * self.f_number, xp)
            out[e] = acc
        return out.reshape(nu.shape)

    def otf(self, nu_x, nu_y, xp=np):
        """Signed OTF at focal-plane frequencies (cyc/m); OTF(0, 0) = 1 exactly."""
        nx, ny = xp.broadcast_arrays(xp.asarray(nu_x, dtype=xp.float64), xp.asarray(nu_y, dtype=xp.float64))
        nu2 = nx * nx + ny * ny
        a = self.aperture_m
        out = self.diffraction(xp.sqrt(nu2), xp) * xp.sinc(a * nx) * xp.sinc(a * ny)
        if self.aberration_sigma_m > 0:
            out = out * xp.exp(-2.0 * math.pi ** 2 * self.aberration_sigma_m ** 2 * nu2)
        sj = self.focal_m * self.jitter_rad
        if sj > 0:
            out = out * xp.exp(-2.0 * math.pi ** 2 * sj ** 2 * nu2)
        return xp.where(nu2 == 0.0, 1.0, out)

    def eval(self, nu_x, nu_y=0.0) -> np.ndarray:
        return np.abs(self.otf(nu_x, nu_y))


def weight_spectrum(grid: SpectralGrid, band: str, detector_kind: str, t_ref_k: float) -> np.ndarray:
    """A8 weighting B(λ, T_w)·R·D with T_w = 5772 K (SW) or optics.weight_t_ref_k (MW, LW)."""
    t = T_SUN_K if band == "SW" else t_ref_k
    return planck_radiance(grid.lam_m, np.array([t]))[0] * grid.resp_rel * detector_weight(grid, detector_kind)


@traced("irsim.sensor.build_system_mtf", assumptions=("A8", "A9"))
def build_system_mtf(f_number: float, focal_m: float, aberration_sigma_m: float, jitter_rad: float,
                     pitch_m: float, fill_factor: float, grid: SpectralGrid, weight: np.ndarray) -> SystemMtf:
    """System MTF model (UF-08-02)."""
    w = np.asarray(weight, dtype=np.float64)                  # Σ_j W_j·MTF_circ / Σ_j W_j (REQ-009)
    tot = float(w.sum())
    if not tot > 0:
        raise SensorError("zero_weight_spectrum", "weighting spectrum sums to 0")
    params = {"f_number": f_number, "focal_m": focal_m, "aberration_sigma_m": aberration_sigma_m,
              "jitter_rad": jitter_rad, "pitch_m": pitch_m, "fill_factor": fill_factor,
              "aperture_m": math.sqrt(fill_factor) * pitch_m}
    return SystemMtf(f_number, focal_m, aberration_sigma_m, jitter_rad, pitch_m, fill_factor,
                     grid.lam_m, w / tot, params)


# ------------------------------------------------------------------ UF-08-03
def _centre(a: np.ndarray, s: int, margin: int, ny: int, nx: int) -> np.ndarray:
    o = margin * s + s // 2
    return a[o:o + (ny - 1) * s + 1:s, o:o + (nx - 1) * s + 1:s]


@traced("irsim.sensor.apply_mtf_and_sample")
def apply_mtf_and_sample(e_fp: np.ndarray, mtf: SystemMtf, s: int, margin: int, ny: int, nx: int,
                         log: IrRunLog | None = None, xp=np) -> tuple[np.ndarray, dict]:
    """Multiply the OTF on the supersample FFT grid, then take the pixel-centre samples (UF-08-03).

    Returns (irr_px float64 [ny,nx], diag). Edge-replicate padding to scipy next_fast_len.
    """
    hs, ws = e_fp.shape
    pitch = mtf.pitch_m
    delta = pitch / s
    diag: dict = {}
    if log is not None and delta > mtf.lam_m[0] * mtf.f_number / 2.0 and not log_has(log, "SUPERSAMPLING_LOW"):
        log.warn("SUPERSAMPLING_LOW", f"p/s = {delta:.3e} m > λ_min·F/2 = {mtf.lam_m[0] * mtf.f_number / 2:.3e} m")
    hp, wp = sfft.next_fast_len(hs, real=True), sfft.next_fast_len(ws, real=True)
    padded = np.pad(e_fp, ((0, hp - hs), (0, wp - ws)), mode="edge")
    key = (hp, wp, delta, "np" if xp is np else "dev")
    if key not in mtf._cache:
        fy = xp.asarray(np.fft.fftfreq(hp, d=delta))
        fx = xp.asarray(np.fft.rfftfreq(wp, d=delta))
        mtf._cache[key] = mtf.otf(fx[None, :], fy[:, None], xp)
    otf = mtf._cache[key]
    if xp is np:
        out = sfft.irfft2(sfft.rfft2(padded) * otf, s=(hp, wp))
    else:                                                    # pragma: no cover - GPU path
        out = xp.asnumpy(xp.fft.irfft2(xp.fft.rfft2(xp.asarray(padded)) * otf, s=(hp, wp)))
    out = out[:hs, :ws]
    px = np.array(_centre(out, s, margin, ny, nx), dtype=np.float64)
    neg = px < 0
    if np.any(neg):
        scale = max(float(np.max(np.abs(e_fp))), 1e-300)
        if np.min(px) < -1e-12 * scale:
            raise SensorError("negative_irradiance", f"min {float(np.min(px)):.3e} after MTF (scale {scale:.3e})")
        diag["negative_clipped"] = int(neg.sum())
        px[neg] = 0.0
    return px, diag


def log_has(log: IrRunLog, code: str) -> bool:
    return code in log.codes()
