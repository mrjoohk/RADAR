"""IF-08 detectors.

UF-08-04 make_fpn_maps        UF-08-05 photon_detector     UF-08-06 bolometer_detector
UF-08-07 bolometer_reference  UF-08-08 run_sensor
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from radarsim.trace import traced

from ..errors import ConfigError, IrRunLog, SensorError
from ..radiometry.band import band_coefficients
from ..radiometry.planck import C2, planck_radiance
from ..types import DetectorOutput, FocalPlaneImage, FpnMaps, SampleRadiance, SpectralGrid
from .optics import SystemMtf, apply_mtf_and_sample, focal_plane_irradiance

POISSON_LIMIT = 1e12


# ------------------------------------------------------------------ UF-08-04
@traced("irsim.sensor.make_fpn_maps")
def make_fpn_maps(gain_sigma: float, offset_sigma: float, dead_fraction: float, ny: int, nx: int,
                  rng_fpn: np.random.Generator) -> tuple[FpnMaps, np.ndarray]:
    """Gain → offset → dead, drawn once per run in this fixed order; zero terms draw nothing."""
    if not 0.0 <= dead_fraction <= 0.1:
        raise ConfigError("sensor.detector.dead_fraction", "out_of_range", f"{dead_fraction}", dead_fraction)
    gain = np.ones((ny, nx))
    if gain_sigma > 0:
        gain = np.clip(rng_fpn.normal(1.0, gain_sigma, (ny, nx)), 0.0, 2.0)
    offset = np.zeros((ny, nx))
    if offset_sigma > 0:
        offset = rng_fpn.normal(0.0, offset_sigma, (ny, nx))
    dead = np.zeros((ny, nx), dtype=np.uint8)
    n_dead = int(math.floor(dead_fraction * ny * nx))
    if n_dead > 0:
        dead.reshape(-1)[rng_fpn.choice(ny * nx, size=n_dead, replace=False)] = 1
    return FpnMaps(gain, offset), dead


def _saturation_warning(log: IrRunLog | None, saturated: np.ndarray) -> None:
    n = int(saturated.sum())
    if n and log is not None:
        log.warn("PIXELS_SATURATED", f"{n} pixels ({n / saturated.size:.3%})")


# ------------------------------------------------------------------ UF-08-05
@traced("irsim.sensor.photon_detector", assumptions=("A13",))
def photon_detector(irr_px: np.ndarray, t_int_s: float, well_e: float, read_noise_e: float, dark_current_eps: float,
                    adc_bits: int, pitch_m: float, fill_factor: float, fpn: FpnMaps, dead: np.ndarray,
                    rng_noise: np.random.Generator, log: IrRunLog | None = None) -> DetectorOutput:
    """Electrons, Poisson shot + Gaussian read noise, FPN, well clipping and ADC (UF-08-05)."""
    if not np.all(np.isfinite(irr_px)):
        raise SensorError("non_finite_irradiance", "irradiance has NaN or Inf")
    if np.any(irr_px < 0):
        raise SensorError("negative_irradiance", "negative focal-plane irradiance")
    n_sig = irr_px * fill_factor * pitch_m ** 2 * t_int_s
    mu = fpn.gain * n_sig + dark_current_eps * t_int_s
    big = mu > POISSON_LIMIT
    n = rng_noise.poisson(np.where(big, 0.0, mu)).astype(np.float64)
    diag = {}
    if np.any(big):
        m = mu[big]
        n[big] = m + np.sqrt(m) * rng_noise.standard_normal(m.size)
        diag["poisson_normal_approx"] = int(big.sum())
    if read_noise_e > 0:
        n = n + rng_noise.normal(0.0, read_noise_e, n.shape)
    n = n + fpn.offset
    saturated = (n > well_e).astype(np.uint8)
    levels = 2 ** adc_bits - 1
    dn = np.rint(np.clip(n, 0.0, well_e) * levels / well_e)
    dn[dead == 1] = 0
    saturated[dead == 1] = 0
    _saturation_warning(log, saturated)
    return DetectorOutput(dn.astype(np.uint16), n_sig, saturated, dead, fpn, diag)


# ------------------------------------------------------------------ UF-08-07
@dataclass(frozen=True)
class BolometerRef:
    p_ref_w: float
    dpdt_w_per_k: float
    r_dn_per_w: float


def _dbdt(lam: np.ndarray, t: float) -> np.ndarray:
    x = C2 / (lam * t)
    b = planck_radiance(lam, np.array([t]))[0]
    return b * x * np.exp(x) / np.expm1(x) / t


@traced("irsim.sensor.bolometer_reference", assumptions=("A13",))
def bolometer_reference(f_number: float, tau_o: float, optics_emission: bool, t_optics_k: float, pitch_m: float,
                        fill_factor: float, grid: SpectralGrid, netd_ref_k: float, dn_per_k: float) -> BolometerRef:
    """P(T_ref), dP/dT and R = dn_per_k / (dP/dT) for a blackbody filling the view (UF-08-07)."""
    if not 150.0 <= netd_ref_k <= 400.0:
        raise ConfigError("sensor.detector.netd_ref_k", "out_of_range", f"{netd_ref_k}", netd_ref_k)
    c = band_coefficients(grid, "det", "bolometer")
    g = fill_factor * pitch_m ** 2 * math.pi / (1.0 + 4.0 * f_number ** 2)
    scene = float(planck_radiance(grid.lam_m, np.array([netd_ref_k]))[0] @ c)
    optics = float(planck_radiance(grid.lam_m, np.array([t_optics_k]))[0] @ c) if optics_emission else 0.0
    p_ref = g * (tau_o * scene + (1.0 - tau_o) * optics)
    dpdt = g * tau_o * float(_dbdt(grid.lam_m, netd_ref_k) @ c)
    if not dpdt > 0:
        raise SensorError("zero_responsivity", "dP/dT ≤ 0")
    return BolometerRef(p_ref, dpdt, dn_per_k / dpdt)


# ------------------------------------------------------------------ UF-08-06
@traced("irsim.sensor.bolometer_detector", assumptions=("A13",))
def bolometer_detector(irr_px: np.ndarray, pitch_m: float, fill_factor: float, ref: BolometerRef, netd_k: float,
                       dn_per_k: float, adc_bits: int, fpn: FpnMaps, dead: np.ndarray,
                       rng_noise: np.random.Generator, log: IrRunLog | None = None) -> DetectorOutput:
    """DN = 2^(b−1) + g·R·(P − P_ref) + o + N(0, NETD·dn_per_k), clipped and rounded (UF-08-06)."""
    if not np.all(np.isfinite(irr_px)):
        raise SensorError("non_finite_irradiance", "irradiance has NaN or Inf")
    p = irr_px * fill_factor * pitch_m ** 2
    mid = 2.0 ** (adc_bits - 1)
    ideal = mid + ref.r_dn_per_w * (p - ref.p_ref_w)
    dn_f = mid + fpn.gain * ref.r_dn_per_w * (p - ref.p_ref_w) + fpn.offset
    if netd_k > 0:
        dn_f = dn_f + rng_noise.normal(0.0, netd_k * dn_per_k, dn_f.shape)
    top = 2.0 ** adc_bits - 1
    saturated = ((dn_f < 0) | (dn_f > top)).astype(np.uint8)
    dn = np.rint(np.clip(dn_f, 0.0, top))
    dn[dead == 1] = 0
    saturated[dead == 1] = 0
    _saturation_warning(log, saturated)
    return DetectorOutput(dn.astype(np.uint16), ideal, saturated, dead, fpn, {})


# ------------------------------------------------------------------ UF-08-08
@traced("irsim.sensor.run_sensor")
def run_sensor(rad: SampleRadiance, offaxis_cos: np.ndarray, sensor: dict, grid: SpectralGrid, s: int, margin: int,
               mtf: SystemMtf, fpn: FpnMaps, dead: np.ndarray, ref: BolometerRef | None,
               rng_noise: np.random.Generator, log: IrRunLog | None = None, xp=np
               ) -> tuple[FocalPlaneImage, DetectorOutput]:
    """Focal-plane irradiance → MTF and sampling → detector (UF-08-08).

    sensor: plain dict of SI values with keys f_number, tau, cos4, optics_emission, t_optics_k, pitch_m,
    fill_factor, nx, ny, kind and the detector keys of that kind.
    """
    kind = sensor["kind"]
    if kind == "bolometer" and ref is None:
        raise SensorError("missing_reference", "bolometer needs a BolometerRef")
    e_fp = focal_plane_irradiance(rad.l_det, offaxis_cos, sensor["f_number"], sensor["tau"], sensor["cos4"],
                                  sensor["optics_emission"], sensor["t_optics_k"], grid, kind)
    irr, diag = apply_mtf_and_sample(e_fp, mtf, s, margin, sensor["ny"], sensor["nx"], log, xp)
    if kind == "photon":
        det = photon_detector(irr, sensor["t_int_s"], sensor["well_e"], sensor["read_noise_e"],
                              sensor["dark_current_eps"], sensor["adc_bits"], sensor["pitch_m"],
                              sensor["fill_factor"], fpn, dead, rng_noise, log)
    elif kind == "bolometer":
        det = bolometer_detector(irr, sensor["pitch_m"], sensor["fill_factor"], ref, sensor["netd_k"],
                                 sensor["dn_per_k"], sensor["adc_bits"], fpn, dead, rng_noise, log)
    else:
        raise SensorError("unknown_detector", str(kind))
    det.diag.update(diag)
    return FocalPlaneImage(irr, mtf), det


def sensor_params(values) -> dict:
    """Plain SI sensor dict from a ValidatedIrConfig mapping (IrConfigValue values)."""
    def g(k, d=None):
        v = values.get(k)
        return d if v is None else v.value
    out = {"f_number": g("sensor.optics.f_number"), "tau": g("sensor.optics.tau"),
           "cos4": g("sensor.optics.cos4", True), "optics_emission": g("sensor.optics.optics_emission", True),
           "t_optics_k": g("sensor.optics.t_optics_k", 293.0), "focal_m": g("sensor.optics.focal_mm"),
           "aberration_sigma_m": g("sensor.optics.aberration_sigma_um", 0.0),
           "jitter_rad": g("sensor.optics.jitter_urad", 0.0), "weight_t_ref_k": g("sensor.optics.weight_t_ref_k", 300.0),
           "pitch_m": g("sensor.fpa.pitch_um"), "fill_factor": g("sensor.fpa.fill_factor", 1.0),
           "nx": g("sensor.fpa.nx"), "ny": g("sensor.fpa.ny"), "kind": g("sensor.detector.kind"),
           "adc_bits": g("sensor.detector.adc_bits"), "fpn_gain": g("sensor.detector.fpn_gain_pct", 0.0),
           "dead_fraction": g("sensor.detector.dead_fraction", 0.0)}
    if out["kind"] == "photon":
        out.update({"t_int_s": g("sensor.detector.t_int_s"), "well_e": g("sensor.detector.well_e"),
                    "read_noise_e": g("sensor.detector.read_noise_e"),
                    "dark_current_eps": g("sensor.detector.dark_current_eps"),
                    "fpn_offset": g("sensor.detector.fpn_offset_e", 0.0)})
    else:
        out.update({"netd_k": g("sensor.detector.netd_mk"), "netd_ref_k": g("sensor.detector.netd_ref_k", 300.0),
                    "dn_per_k": g("sensor.detector.dn_per_k"), "fpn_offset": g("sensor.detector.fpn_offset_dn", 0.0)})
    return out
