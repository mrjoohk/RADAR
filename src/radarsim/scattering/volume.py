"""UF-03-25 sample_volume_scatterers and UF-03-26 dipole_channel_amplitude (REQ-044, REQ-045, P1-A38 ~ P1-A40).

A vegetation canopy is a layer 0 <= z <= h_v above the ground filled with thin dipoles of uniformly random
orientation. Each volume row carries its dipole direction u; its channel amplitude for one pulse is
m = (p.u)(q.u) in the radar BSA basis (h = z x k / |z x k|, v = h x k, k = -los). The row RCS is chosen so that the
layer mean co-polar sigma0 per unit horizontal area is gamma0_v cos(theta) (1 - tau^2):
<m^2> = 1/5 for HH and VV of a random dipole, so sigma_i = 10 kappa h_v gamma0_v A_h / N. The two-way extinction
exp(-2 kappa d / (n.los)) with d = (h_v - z) cos(alpha) is applied per pulse by IF-04 (UF-04-17).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..errors import SceneError, SignalError

TWO_PI = 2.0 * math.pi
CHANNELS = ("HH", "HV", "VH", "VV")


@dataclass(frozen=True)
class VolumeRows:
    """Output of UF-03-25 (one region): partial rows of a canopy layer."""
    pos_m: np.ndarray            # float64 [m, 3]
    sigma_m2: np.ndarray         # float64 [m] > 0
    phase0_rad: np.ndarray       # float64 [m] in [0, 2 pi)
    dipole_u: np.ndarray         # float64 [m, 3] unit
    depth_m: np.ndarray          # float64 [m] >= 0, perpendicular distance to the layer top
    layer_normal: np.ndarray     # float64 [m, 3] unit
    kappa_np_per_m: np.ndarray   # float64 [m]

    @property
    def n(self) -> int:
        return int(self.pos_m.shape[0])


def _empty() -> VolumeRows:
    z = np.zeros(0)
    return VolumeRows(np.zeros((0, 3)), z, z.copy(), np.zeros((0, 3)), z.copy(), np.zeros((0, 3)), z.copy())


def _triangles_of(region) -> tuple[np.ndarray, np.ndarray]:
    """(triangles float64 [t, 3, 3], horizontal areas float64 [t]) of a horizontal polygon or one 3D triangle."""
    r = np.asarray(region, dtype=np.float64)
    if r.ndim == 2 and r.shape == (3, 3):
        tris = r[None]
    elif r.ndim == 2 and r.shape[1] == 2 and r.shape[0] >= 3:
        from ..scene import _ear_clip, _signed_area
        poly = r if _signed_area(r) > 0 else r[::-1]
        idx = np.array(_ear_clip(poly))
        p3 = np.column_stack([poly, np.zeros(len(poly))])
        tris = p3[idx]
    else:
        raise SceneError("volume region must be a horizontal polygon [M, 2] or a triangle [3, 3]")
    if not np.all(np.isfinite(tris)):
        raise SceneError("non-finite volume region")
    e1, e2 = tris[:, 1, :2] - tris[:, 0, :2], tris[:, 2, :2] - tris[:, 0, :2]
    area = 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
    return tris, area


def sample_volume_scatterers(region, h_v, kappa_np_per_m: float, gamma0_v: float, density: int, cell_m2: float,
                             layer_normal, rng_volume: np.random.Generator, base_z_m: float = 0.0, keep=None,
                             target_id: str = "volume") -> VolumeRows:
    """Volume rows of one canopy region (UF-03-25).

    Args:
        region: horizontal polygon float64 [M, 2] m (vertices of a kind volume target, at base_z_m) or one terrain
            triangle float64 [3, 3] m (geo land cover; ground points by barycentric interpolation).
        h_v: canopy height, m, float in (0, 60] or callable float64 [n, 2] -> float64 [n].
        kappa_np_per_m: one-way power extinction, Np/m, > 0.
        gamma0_v: co-polar volume reflectivity, linear, in [1e-4, 1].
        density: rows per resolution cell rho_r * rho_az of horizontal area, int >= 10.
        cell_m2: rho_r * rho_az, m^2, > 0.
        layer_normal: float64 [3] unit, normal of the layer top (= ground normal).
        rng_volume: the IF-09 volume stream.
        base_z_m: ground height of a polygon region, m.
        keep: callable float64 [n, 3] (ground points) -> bool [n] | None; rows where it is False are dropped after
            all draws (the stream consumption does not depend on it).
        target_id: id used in errors.
    Returns:
        VolumeRows. RNG order: [polygon only: N triangle selection] -> [2N] barycentric -> [N] height fraction
        -> [N] cos(theta_u) -> [N] phi_u -> [N] phase. Barycentric points use the folding rule of UF-03-21.
    Raises:
        SceneError: density < 10, invalid region, h_v <= 0 or non-finite, kappa or gamma0_v out of range.
        ValueError: layer_normal not a unit vector.
    """
    if not isinstance(density, (int, np.integer)) or density < 10:
        raise SceneError("density below 10 per resolution cell", target_id)
    if not (math.isfinite(kappa_np_per_m) and kappa_np_per_m > 0.0):
        raise SceneError("extinction must be > 0", target_id)
    if not (math.isfinite(gamma0_v) and 0.0 < gamma0_v <= 1.0):
        raise SceneError("gamma0_v out of range", target_id)
    if not cell_m2 > 0.0:
        raise SceneError("cell area must be > 0", target_id)
    nrm = np.asarray(layer_normal, dtype=np.float64)
    if nrm.shape != (3,) or not np.all(np.isfinite(nrm)) or abs(np.linalg.norm(nrm) - 1.0) > 1e-9:
        raise ValueError("layer_normal must be a unit vector")
    cos_a = float(nrm[2])
    is_poly = np.asarray(region).ndim == 2 and np.asarray(region).shape[1] == 2
    tris, areas = _triangles_of(region)
    a_h = float(areas.sum())
    n = int(math.ceil(int(density) * a_h / cell_m2)) if a_h > 0.0 else 0
    if n == 0:
        return _empty()
    if is_poly:
        cdf = np.cumsum(areas / a_h)
        cdf[-1] = 1.0
        sel = np.minimum(np.searchsorted(cdf, rng_volume.random(n), side="right"), len(tris) - 1)
    else:
        sel = np.zeros(n, np.int64)
    r = rng_volume.random(2 * n).reshape(2, n)
    fold = r[0] + r[1] > 1.0
    r1 = np.where(fold, 1.0 - r[0], r[0])
    r2 = np.where(fold, 1.0 - r[1], r[1])
    a, b, c = tris[sel, 0], tris[sel, 1], tris[sel, 2]
    ground = a + r1[:, None] * (b - a) + r2[:, None] * (c - a)
    if is_poly:
        ground[:, 2] = float(base_z_m)
    s = rng_volume.random(n)
    cz = 2.0 * rng_volume.random(n) - 1.0
    phu = TWO_PI * rng_volume.random(n)
    phase = TWO_PI * rng_volume.random(n)
    phase = np.where(phase >= TWO_PI, 0.0, phase)
    hv = h_v(ground[:, :2]) if callable(h_v) else np.full(n, float(h_v))
    hv = np.asarray(hv, dtype=np.float64)
    if hv.shape != (n,):
        raise SceneError(f"canopy height shape {hv.shape} != ({n},)", target_id)
    bad = ~(np.isfinite(hv) & (hv > 0.0))
    if np.any(bad):
        i = int(np.argmax(bad))
        raise SceneError(f"canopy height must be finite and > 0: {hv[i]!r} at {ground[i].tolist()}", target_id)
    z = hv * s
    sz = np.sqrt(np.maximum(1.0 - cz * cz, 0.0))
    u = np.column_stack([sz * np.cos(phu), sz * np.sin(phu), cz])
    pos = ground + z[:, None] * np.array([0.0, 0.0, 1.0])
    sigma = 10.0 * kappa_np_per_m * hv * gamma0_v * a_h / n
    depth = (hv - z) * cos_a
    if keep is not None:
        k = np.asarray(keep(ground), dtype=bool)
        pos, sigma, phase, u, depth, hv = pos[k], sigma[k], phase[k], u[k], depth[k], hv[k]
    m = len(pos)
    return VolumeRows(pos, sigma, phase, u, depth, np.broadcast_to(nrm, (m, 3)).copy(), np.full(m, kappa_np_per_m))


def _bsa_basis(los, xp):
    k = -los
    h = xp.stack([-k[:, 1], k[:, 0], xp.zeros(k.shape[0])], axis=1)          # z x k
    mag = xp.linalg.norm(h, axis=1)
    if bool(xp.any(mag < 1e-12)):
        raise SignalError("BSA basis undefined for a vertical line of sight")
    h = h / mag[:, None]
    v = xp.cross(h, k)
    return h, v


def dipole_channel_amplitude(channel: str, dipole_u, los_unit, xp=np):
    """Channel amplitude m = (p.u)(q.u) of thin dipoles in the radar BSA basis (UF-03-26).

    Args:
        channel: HH | HV | VH | VV.
        dipole_u: float64 [n, 3] unit dipole directions.
        los_unit: float64 [n, 3] unit, scatterer -> radar.
        xp: array module.
    Returns:
        float64 [n] in [-1, 1]; HV = VH (reciprocity).
    Raises:
        SignalError: unknown channel, shape mismatch, vertical line of sight.
    """
    if channel not in CHANNELS:
        raise SignalError(f"unknown polarization channel {channel!r}")
    u = xp.asarray(dipole_u, dtype=xp.float64)
    los = xp.asarray(los_unit, dtype=xp.float64)
    if u.ndim != 2 or u.shape[1] != 3 or los.shape != u.shape:
        raise SignalError("dipole amplitude shape mismatch")
    if u.shape[0] == 0:
        return xp.zeros(0, dtype=xp.float64)
    h, v = _bsa_basis(los, xp)
    uh = xp.sum(h * u, axis=1)
    uv = xp.sum(v * u, axis=1)
    if channel == "HH":
        return uh * uh
    if channel == "VV":
        return uv * uv
    return uh * uv


@dataclass(frozen=True)
class VolumePattern:
    """UF-03-04 (P1-5): aspect pattern of the volume rows of one canopy for one radar channel (body: UF-03-26).

    evaluate_complex takes the rows' dipole directions; sigma_eff = sigma m^2, phase = phase0 + pi [m < 0]."""
    name: str
    channel: str
    needs_dipole = True

    def evaluate(self, los_unit, sigma_m2):
        raise SignalError("volume pattern requires evaluate_complex")

    def evaluate_complex(self, los_unit, sigma_m2, phase0_rad, pol_phase_rad=None, xp=np, dipole_u=None):
        if dipole_u is None:
            raise SignalError("volume pattern requires dipole directions")
        m = dipole_channel_amplitude(self.channel, dipole_u, los_unit, xp)
        sig = xp.asarray(sigma_m2, dtype=xp.float64) * m * m
        ph = xp.asarray(phase0_rad, dtype=xp.float64) + xp.where(m < 0.0, math.pi, 0.0)
        return sig, ph
