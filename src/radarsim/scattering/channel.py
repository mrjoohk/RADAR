"""UF-03-16 pol_phases and UF-03-17 channel_response (REQ-028, REQ-030, P1-A10).

channel_response is the body of ChannelPattern.evaluate_complex: per pulse and scatterer it forms the local
scattering matrix of one sub-scatterer from the surface model, rotates it into the radar BSA basis and returns
the requested channel's effective RCS and phase.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..errors import SceneError, SignalError
from ..types import MaterialRecord, ScatteringSpec
from .basis import polarization_frame
from .surface import surface_backscatter

CHANNELS = ("HH", "HV", "VH", "VV")
TWO_PI = 2.0 * np.pi


def pol_phases(face_slices, n_total: int, rng_pol: np.random.Generator) -> np.ndarray:
    """Draw (phi', phi'') for the final points of each scattering face from the pol stream (UF-03-16).

    Faces are visited in target order; for each face phi' = 2 pi U[0,1) (n draws) then phi'' (n draws).
    The draws do not depend on the channel, so runs that differ only in polarization share them.

    Args:
        face_slices: list of (target_id, slice) in target order, ascending, non-overlapping, inside [0, N).
        n_total: total scatterer count N.
        rng_pol: IF-09 pol stream (PCG64).
    Returns:
        float64 [N, 2]; rows outside scattering faces are 0.
    Raises:
        SceneError: invalid slices (internal invariant).
    """
    n_total = int(n_total)
    out = np.zeros((n_total, 2), dtype=np.float64)
    prev = 0
    for _, sl in face_slices:
        start, stop = sl.start, sl.stop
        if start is None or stop is None or start < prev or stop < start or stop > n_total:
            raise SceneError("invalid face slices for polarimetric phases")
        prev = stop
    for _, sl in face_slices:
        n = sl.stop - sl.start
        if n == 0:
            continue
        out[sl, 0] = TWO_PI * rng_pol.random(n)
        out[sl, 1] = TWO_PI * rng_pol.random(n)
    return out


def _check(channel: str, los, sigma, phase0, pol, xp):
    if channel not in CHANNELS:
        raise SceneError("unknown polarization channel")
    los = xp.asarray(los, dtype=xp.float64)
    sigma = xp.asarray(sigma, dtype=xp.float64)
    phase0 = xp.asarray(phase0, dtype=xp.float64)
    pol = xp.asarray(pol, dtype=xp.float64)
    n = sigma.shape[0] if sigma.ndim == 1 else -1
    if (los.shape != (n, 3) or phase0.shape != (n,) or pol.shape != (n, 2)
            or not all(bool(xp.all(xp.isfinite(a))) for a in (los, sigma, phase0, pol))):
        raise SignalError("channel pattern input shape mismatch")
    return los, sigma, phase0, pol


def channel_response(channel: str, spec: ScatteringSpec, material: MaterialRecord, k_rad_per_m: float,
                     normal, los_unit, sigma_m2, phase0_rad, pol_phase_rad, xp=np) -> tuple[np.ndarray, np.ndarray]:
    """Effective RCS and phase of one radar channel for scattering-face points (UF-03-17).

    Local components without the common phase phi: s_hh = sqrt(s0_hh) u_hh,
    s_vv = sqrt(s0_vv) u_vv (|rho| + sqrt(1 - |rho|^2) e^{j(phi' - phi)}), s_hv = s_vh = sqrt(s0_hv) e^{j(phi'' - phi)}.
    m = (Q S_loc Q^T)_pq; HV and VH both use the (0, 1) expression (reciprocity, bit-identical outputs).

    Args:
        channel: HH | HV | VH | VV.
        spec, material, k_rad_per_m: surface model inputs (UF-03-14).
        normal: float64 [3] face normal.
        los_unit: float64 [n, 3]; sigma_m2 float64 [n] >= 0; phase0_rad float64 [n]; pol_phase_rad float64 [n, 2].
        xp: array module (numpy, or cupy in the GPU synthesizer: the same formula on the device).
    Returns:
        (sigma_eff_m2 float64 [n] = sigma |m|^2, phase_rad float64 [n] = phase0 + arg m);
        back-facing pairs and |m| = 0 give sigma_eff = 0 and phase = phase0.
    Raises:
        SceneError: unknown channel. SignalError: shape mismatch or non-finite input.
    """
    los, sigma, phase0, pol = _check(channel, los_unit, sigma_m2, phase0_rad, pol_phase_rad, xp)
    sigma_eff = xp.zeros(sigma.shape, dtype=xp.float64)
    phase = phase0.copy()
    theta, beta, front = polarization_frame(normal, los, xp)
    if not bool(xp.any(front)):
        return sigma_eff, phase
    phi_w = None
    if spec.model == "bragg_wind":                           # P1-5: the wind angle of each pair (UF-03-17)
        from .wind_sea import wind_angle
        phi_w = wind_angle(los[front], spec.wind_dir_rad, xp)
    r = surface_backscatter(spec, material, k_rad_per_m, theta[front], xp, phi_w=phi_w)
    ph = phase0[front]
    a = xp.abs(r.rho)
    s_hh = xp.sqrt(r.sigma0_hh) * r.u_hh
    s_vv = xp.sqrt(r.sigma0_vv) * r.u_vv * (a + xp.sqrt(xp.maximum(1.0 - a * a, 0.0))
                                            * xp.exp(1j * (pol[front, 0] - ph)))
    s_hv = xp.sqrt(r.sigma0_hv) * xp.exp(1j * (pol[front, 1] - ph))
    c, s = xp.cos(beta[front]), xp.sin(beta[front])
    if channel == "HH":
        m = c * c * s_hh - 2.0 * c * s * s_hv + s * s * s_vv
    elif channel == "VV":
        m = s * s * s_hh + 2.0 * c * s * s_hv + c * c * s_vv
    else:                                                    # HV and VH: the (0, 1) element
        m = c * s * (s_hh - s_vv) + (c * c - s * s) * s_hv
    mag2 = xp.abs(m) ** 2
    idx = xp.flatnonzero(front)
    sigma_eff[idx] = sigma[front] * mag2
    phase[idx] = xp.where(mag2 > 0.0, ph + xp.angle(m), ph)
    return sigma_eff, phase


@dataclass(frozen=True)
class ChannelPattern:
    """UF-03-04 (P1-2): aspect pattern of a scattering face for one radar channel (body: UF-03-17).

    evaluate(los, sigma) without the phases is undefined (the channel amplitude depends on phi' - phi and
    phi'' - phi), so it raises instead of falling back to a phase-free approximation."""
    name: str
    channel: str
    spec: ScatteringSpec
    material: MaterialRecord
    k_rad_per_m: float
    normal: tuple

    def evaluate(self, los_unit, sigma_m2):
        raise SignalError("channel pattern requires evaluate_complex")

    def evaluate_complex(self, los_unit, sigma_m2, phase0_rad, pol_phase_rad, xp=np):
        return channel_response(self.channel, self.spec, self.material, self.k_rad_per_m, self.normal, los_unit,
                                sigma_m2, phase0_rad, pol_phase_rad, xp)
