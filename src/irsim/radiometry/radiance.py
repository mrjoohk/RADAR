"""IF-07 radiance at the sensor aperture (P0).

UF-07-03 resolve_material_temperature   UF-07-04 p0_sample_radiance
UF-07-07 compute_radiometry (frame assembly)   UF-07-08 composite_glass
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

from radarsim.trace import traced

from ..errors import RadiometryError
from ..types import (AtmosphereState, GlassLayer, GroundModel, SampleField, SampleRadiance, SceneMesh, SpectralGrid,
                     SunState, is_air)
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
        mat[obj] = mesh.sample_material(f, sample.point_m[obj])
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
        ff = facets.fixed_temperature_k[fo]
        solved = np.isnan(ff) | is_air(ff)             # air-following values come from the thermal frames
        temp = np.where(solved, thermal.t_frames_k[k][fo].astype(np.float64), temp)
        v_sky = thermal.v_sky[fo]
    if np.any(np.isnan(temp)) or np.any(is_air(temp)):
        raise RadiometryError("missing_temperature", f"{int(np.sum(np.isnan(temp) | is_air(temp)))} samples "
                                                     "without a temperature")
    return mat, temp, v_sky


def _sun_factor(sample: SampleField) -> np.ndarray | float:
    return 1.0 if sample.sun_factor is None else np.asarray(sample.sun_factor, dtype=np.float64).reshape(-1)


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
                       detector_kind: str, chunk: int = DEFAULT_CHUNK, xp=np,
                       tau_band: np.ndarray | None = None) -> SampleRadiance:
    """L = τ_v·[ε·B(T) + (1 − ε − τ)/π·(E_sun·τ_s·cos_i + E_sky)] + L_path, band-integrated (UF-07-04).

    cos_i = max(0, n_eff·ŝ)·sunlit·f_sun, 0 below the horizon (f_sun: sun transmission through
    panes, 1 without). τ is the material's band transmittance (0 when tau_band is None). B is evaluated once per distinct
    temperature and gathered per sample (same values as a per-sample evaluation). With a CuPy
    module the spectral arrays live on the device; results come back as host arrays.
    """
    shape = mat_idx.shape
    n = int(np.prod(shape))
    c_band = band_coefficients(grid, "resp")
    c_det = band_coefficients(grid, "det", detector_kind)
    eps = np.asarray(eps_band, dtype=np.float64)[mat_idx.reshape(-1)]
    rho = 1.0 - eps - (0.0 if tau_band is None else np.asarray(tau_band, dtype=np.float64)[mat_idx.reshape(-1)])
    t = np.asarray(temp_k, dtype=np.float64).reshape(-1)
    th = sample.view_zenith_rad.reshape(-1)
    if sun.below_horizon:
        cos_i = np.zeros(n)
        sun_term = np.zeros(grid.n)
    else:
        nrm = sample.normal_eff.reshape(-1, 3)
        cos_i = np.maximum(0.0, nrm @ np.asarray(sun.dir_enu)) * sample.sunlit.reshape(-1) * _sun_factor(sample)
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
        refl = (xp.asarray(rho[e]) / math.pi)[:, None] * (xp.asarray(cos_i[e])[:, None] * d_sun[None, :] + d_sky[None, :])
        rad = atm.tau_v(d_th, xp=xp) * (d_eps[:, None] * b + refl) + atm.l_path(d_th, xp=xp)
        if bool(xp.any(rad < 0)):
            raise RadiometryError("negative_radiance", "negative spectral radiance")
        lb = _reduce(rad, c_band, xp)
        ld = _reduce(rad, c_det, xp)
        l_band[e] = lb.get() if xp is not np else lb
        l_det[e] = ld.get() if xp is not np else ld
    return SampleRadiance(l_band.reshape(shape), l_det.reshape(shape), np.asarray(temp_k).reshape(shape))


# ------------------------------------------------------------------ UF-07-05
@traced("irsim.radiometry.p1_sample_radiance", assumptions=("A4", "A5", "A12", "A15", "A18"))
def p1_sample_radiance(sample: SampleField, mat_idx: np.ndarray, temp_k: np.ndarray, v_sky: np.ndarray | None,
                       t_env_k: float | None, materials: Sequence, sun: SunState, e_sun: np.ndarray,
                       atm: AtmosphereState, grid: SpectralGrid, detector_kind: str, origin_m,
                       chunk: int = DEFAULT_CHUNK, xp=np, opaque: bool = False) -> tuple[SampleRadiance, int]:
    """L = τ_v·[ε(θ_r)·B(T) + f_r·E_sun·τ_s·cos_i + ρ_DHR(θ_r)·(E_sky/π·V + (1 − V)·B(T_env))] + L_path (UF-07-05).

    ρ_DHR = 1 − ε − τ (τ: band transmittance of a pane material, else 0; 0 for every sample when opaque, the
    opaque pass where a transmissive texel stands on a face drawn opaque); cos_i carries f_sun as in P0.

    Returns (radiance, number of samples whose view angle exceeded a directional table's θ_max).
    V = 1 when no thermal result is given. With a CuPy module, gray-lambert samples are computed
    on the device; other materials' ε and f_r are evaluated on the host and moved over.
    """
    shape = mat_idx.shape
    n = int(np.prod(shape))
    c_band = band_coefficients(grid, "resp")
    c_det = band_coefficients(grid, "det", detector_kind)
    lam = grid.lam_m
    mats = {m.index: m for m in materials}
    mi = mat_idx.reshape(-1)
    t = np.asarray(temp_k, dtype=np.float64).reshape(-1)
    v = np.ones(n) if v_sky is None else np.clip(np.asarray(v_sky, dtype=np.float64).reshape(-1), 0.0, 1.0)
    th = sample.view_zenith_rad.reshape(-1)
    cos_r = sample.cos_view.reshape(-1)
    nrm = sample.normal_eff.reshape(-1, 3)
    pts = sample.point_m.reshape(-1, 3)
    o = np.asarray(origin_m, dtype=np.float64).reshape(3)
    up = not sun.below_horizon
    s_dir = np.asarray(sun.dir_enu, dtype=np.float64)
    cos_i = np.maximum(0.0, nrm @ s_dir) * sample.sunlit.reshape(-1) * _sun_factor(sample) if up else np.zeros(n)
    sun_term = np.asarray(e_sun) * atm.tau_s if up else np.zeros(lam.size)
    e_sky = np.asarray(atm.e_sky)
    b_env = planck_radiance(lam, np.array([t_env_k]))[0] if (t_env_k is not None and v_sky is not None) else np.zeros(lam.size)
    if xp is not np:
        return _p1_device(shape, mi, t, v, th, cos_r, nrm, pts, o, up, s_dir, cos_i, sun_term, e_sky, b_env, mats,
                          atm, lam, c_band, c_det, temp_k, max(chunk, GPU_CHUNK), xp, opaque)
    l_band = np.empty(n)
    l_det = np.empty(n)
    clamped = 0
    t_u, inv = np.unique(t, return_inverse=True) if n else (np.zeros(0), np.zeros(0, int))
    b_u = planck_radiance(lam, t_u) if n else np.zeros((0, lam.size))
    inv = inv.reshape(-1)
    for s0 in range(0, n, chunk):
        e = slice(s0, min(s0 + chunk, n))
        m_c = mi[e]
        eps = np.empty((m_c.size, lam.size))
        f_r = np.zeros((m_c.size, lam.size))
        for midx in np.unique(m_c):
            sel = np.nonzero(m_c == midx)[0]
            model = mats[int(midx)].ir
            eps[sel] = model.emissivity(cos_r[e][sel])
            clamped += model.clamp_count(cos_r[e][sel])
            if up:
                lit = np.nonzero(cos_i[e][sel] > 0)[0]
                if lit.size:
                    rows = sel[lit]
                    wr = o[None, :] - pts[e][rows]
                    wr = wr / np.linalg.norm(wr, axis=1, keepdims=True)
                    f_r[rows] = model.brdf_eval(np.repeat(s_dir[None, :], rows.size, 0), wr, nrm[e][rows])
        tau_r = np.zeros(m_c.size)
        if not opaque:
            for midx in np.unique(m_c):
                sel = np.nonzero(m_c == midx)[0]
                tau_r[sel] = mats[int(midx)].ir.transmittance(cos_r[e][sel])      # τ(θ_r), REQ-034
        rho = 1.0 - eps - tau_r[:, None]
        b = b_u[inv[e]]
        refl = f_r * (cos_i[e, None] * sun_term[None, :]) + rho * (e_sky[None, :] / math.pi * v[e, None]
                                                                   + (1.0 - v[e, None]) * b_env[None, :])
        rad = atm.tau_v(th[e]) * (eps * b + refl) + atm.l_path(th[e])
        if np.any(rad < 0):
            raise RadiometryError("negative_radiance", "negative spectral radiance")
        l_band[e] = _reduce(rad, c_band)
        l_det[e] = _reduce(rad, c_det)
    return SampleRadiance(l_band.reshape(shape), l_det.reshape(shape), np.asarray(temp_k).reshape(shape)), clamped


def _p1_device(shape, mi, t, v, th, cos_r, nrm, pts, o, up, s_dir, cos_i, sun_term, e_sky, b_env, mats, atm, lam,
               c_band, c_det, temp_k, chunk, xp, opaque=False):      # pragma: no cover - device dependent
    """Device path of p1_sample_radiance (same expression, spectral arrays on the device)."""
    n = mi.size
    gray = {k: (m.ir.emis.is_gray_isotropic and m.ir.brdf_kind == "lambert") for k, m in mats.items()}
    eps_scalar = np.array([mats[k].ir.emis.band_value if k in mats and gray.get(k) else np.nan
                           for k in range(max(mats) + 1)]) if mats else np.zeros(0)
    tau_scalar = np.array([mats[k].ir.tau if k in mats and not opaque else 0.0 for k in range(max(mats) + 1)]) \
        if mats else np.zeros(0)
    t_u, inv = np.unique(t, return_inverse=True)
    inv = inv.reshape(-1)
    b_u = planck_radiance(lam, t_u, xp)
    d_sun, d_sky = xp.asarray(sun_term), xp.asarray(e_sky)
    d_benv = xp.asarray(b_env)
    l_band, l_det = np.empty(n), np.empty(n)
    clamped = 0
    for s0 in range(0, n, chunk):
        e = slice(s0, min(s0 + chunk, n))
        m_c = mi[e]
        d_th = xp.asarray(th[e])
        d_v = xp.asarray(v[e])[:, None]
        d_ci = xp.asarray(cos_i[e])[:, None]
        b = b_u[xp.asarray(inv[e])]
        tau, lp = atm.tau_v(d_th, xp=xp), atm.l_path(d_th, xp=xp)
        es = eps_scalar[m_c]
        g_mask = ~np.isnan(es)
        rad = xp.empty((m_c.size, lam.size))
        if np.any(g_mask):
            gi = xp.asarray(np.nonzero(g_mask)[0])
            eps = xp.asarray(es[g_mask])[:, None]
            rho = 1.0 - eps - xp.asarray(tau_scalar[m_c][g_mask])[:, None]
            refl = rho * (d_ci[gi] * d_sun[None, :] / math.pi + d_sky[None, :] / math.pi * d_v[gi]
                          + (1.0 - d_v[gi]) * d_benv[None, :])
            rad[gi] = eps * b[gi] + refl
        if not np.all(g_mask):
            hi = np.nonzero(~g_mask)[0]
            eps = np.empty((hi.size, lam.size))
            f_r = np.zeros((hi.size, lam.size))
            tau_h = np.zeros(hi.size)
            for midx in np.unique(m_c[hi]):
                sel = np.nonzero(m_c[hi] == midx)[0]
                model = mats[int(midx)].ir
                rows = hi[sel]
                eps[sel] = model.emissivity(cos_r[e][rows])
                if not opaque:
                    tau_h[sel] = model.transmittance(cos_r[e][rows])
                clamped += model.clamp_count(cos_r[e][rows])
                if up:
                    lit = np.nonzero(cos_i[e][rows] > 0)[0]
                    if lit.size:
                        wr = o[None, :] - pts[e][rows[lit]]
                        wr /= np.linalg.norm(wr, axis=1, keepdims=True)
                        f_r[sel[lit]] = model.brdf_eval(np.repeat(s_dir[None, :], lit.size, 0), wr, nrm[e][rows[lit]])
            hd = xp.asarray(hi)
            d_eps, d_fr = xp.asarray(eps), xp.asarray(f_r)
            refl = d_fr * (d_ci[hd] * d_sun[None, :]) + (1.0 - d_eps - xp.asarray(tau_h)[:, None]) * (
                d_sky[None, :] / math.pi * d_v[hd] + (1.0 - d_v[hd]) * d_benv[None, :])
            rad[hd] = d_eps * b[hd] + refl
        rad = tau * rad + lp
        if bool(xp.any(rad < 0)):
            raise RadiometryError("negative_radiance", "negative spectral radiance")
        l_band[e] = _reduce(rad, c_band, xp).get()
        l_det[e] = _reduce(rad, c_det, xp).get()
    return SampleRadiance(l_band.reshape(shape), l_det.reshape(shape), np.asarray(temp_k).reshape(shape)), clamped


# ------------------------------------------------------------------ UF-07-08
@traced("irsim.radiometry.composite_glass", assumptions=("A19",))
def composite_glass(behind: SampleRadiance, front: SampleRadiance, mask: np.ndarray, tau: np.ndarray,
                    view_zenith_rad: np.ndarray, atm: AtmosphereState, grid: SpectralGrid,
                    detector_kind: str) -> SampleRadiance:
    """L = L_front + τ·(L_behind − L_path) at the masked samples, band-integrated (UF-07-08).

    Both layers lie on one ray, so they share τ_v(θ) and L_path(θ); with τ gray in the band the
    spectral composite τ_v·(L_g + τ·L_b) + L_path reduces exactly to this band-space form.
    The temperature of the masked samples becomes the pane's (the first surface on the ray).
    """
    tau = np.asarray(tau, dtype=np.float64).reshape(-1)
    if mask.sum() != tau.size or front.l_band.size != tau.size:
        raise RadiometryError("glass_shape_mismatch", f"mask {int(mask.sum())}, tau {tau.size}, "
                                                      f"front {front.l_band.size}")
    if np.any(tau < 0) or np.any(tau > 1):
        raise RadiometryError("bad_transmittance", "pane transmittance outside [0, 1]")
    lp = np.asarray(atm.l_path(np.asarray(view_zenith_rad, dtype=np.float64).reshape(-1)), dtype=np.float64)
    out = []
    for arr, kind in ((behind.l_band, None), (behind.l_det, detector_kind)):
        c = band_coefficients(grid, "resp") if kind is None else band_coefficients(grid, "det", kind)
        full = np.array(arr, dtype=np.float64, copy=True)
        lp_b = _reduce(lp, c)
        f = front.l_band if kind is None else front.l_det
        full[mask] = np.asarray(f, dtype=np.float64).reshape(-1) + tau * (full[mask] - lp_b)
        out.append(full)
    temp = np.array(behind.temperature_k, dtype=np.float64, copy=True)
    temp[mask] = np.asarray(front.temperature_k, dtype=np.float64).reshape(-1)
    return SampleRadiance(out[0], out[1], temp)


# ------------------------------------------------------------------ UF-07-07
@dataclass(frozen=True)
class FrameRadiometry:
    rad: SampleRadiance
    radiance_ap: np.ndarray            # float32 [ny,nx]
    brightness_temp_k: np.ndarray      # float32 [ny,nx]
    truth_temperature_k: np.ndarray    # float32 [ny,nx]
    truth_v_sky: np.ndarray | None
    clamped: int = 0
    mapped_glass: int = 0              # opaque-pass samples whose texel material transmits (drawn opaque)


def centre_samples(a: np.ndarray, s: int, margin: int, ny: int, nx: int) -> np.ndarray:
    """Pixel-centre samples [(r + M)s + ⌊s/2⌋, (c + M)s + ⌊s/2⌋]."""
    o = margin * s + s // 2
    return a[o:o + (ny - 1) * s + 1:s, o:o + (nx - 1) * s + 1:s]


@traced("irsim.radiometry.compute_radiometry")
def compute_radiometry(sample: SampleField, mesh: SceneMesh, ground: GroundModel, materials: Sequence,
                       sun: SunState, e_sun: np.ndarray, atm: AtmosphereState, grid: SpectralGrid,
                       detector_kind: str, s: int, margin: int, ny: int, nx: int, mode: str = "p0",
                       inverter: BrightnessInverter | None = None, thermal=None, facets=None, k: int = 0,
                       chunk: int = DEFAULT_CHUNK, xp=np, origin_m=None, glass: GlassLayer | None = None
                       ) -> FrameRadiometry:
    """Temperatures → P0 or P1 radiance → glass composite → pixel average, brightness temperature, truth (UF-07-07)."""
    if mode == "p0":
        bad = [m.id for m in materials if not (m.ir.emis.is_gray_isotropic and m.ir.brdf_kind == "lambert")]
        if bad:
            raise RadiometryError("mode_mismatch", f"p0 mode with non-gray or non-lambert material {bad[0]!r}")
    elif mode == "p1":
        if origin_m is None:
            raise RadiometryError("mode_mismatch", "p1 needs the camera origin for BRDF view directions")
    else:
        raise RadiometryError("mode_mismatch", f"unknown mode {mode!r}")
    inv = inverter if inverter is not None else BrightnessInverter(grid)
    tau_of = np.array([getattr(m.ir, "tau", 0.0) for m in materials], dtype=np.float64)   # material-index order

    def layer(smp, opaque=False):
        # the opaque pass holds no pane faces; a transmissive texel there is drawn opaque, so it reflects 1 − ε
        mat_l, temp_l, v_l = resolve_material_temperature(smp, mesh, ground, thermal, facets, k)
        if mode == "p0":
            eps_band = np.array([m.ir.emis.band_value for m in materials], dtype=np.float64)
            r = p0_sample_radiance(smp, mat_l, temp_l, eps_band, sun, e_sun, atm, grid, detector_kind,
                                   chunk if xp is np else GPU_CHUNK, xp, tau_band=None if opaque else tau_of)
            return mat_l, temp_l, v_l, r, 0
        t_env = None if thermal is None else float(thermal.t_env_k[k])
        r, c = p1_sample_radiance(smp, mat_l, temp_l, v_l, t_env, materials, sun, e_sun, atm, grid,
                                  detector_kind, origin_m, chunk, xp, opaque=opaque)
        return mat_l, temp_l, v_l, r, c

    mat, temp, v_sky, rad, clamped = layer(sample, opaque=True)
    hit = np.asarray(sample.hit_kind).reshape(-1) == 0
    mapped = int(np.count_nonzero(tau_of[np.asarray(mat).reshape(-1)[hit]] > 0)) if tau_of.size else 0
    panes = []                                              # first pane, then the panes behind it (REQ-032)
    g = glass
    while g is not None and np.any(g.mask):
        panes.append(g)
        g = g.behind
    for g in reversed(panes):                               # composite from the back: L = L_g + τ·(L_behind − L_path)
        g_mat, g_temp, g_v, g_rad, g_cl = layer(g.sample)
        clamped += g_cl
        tau_g = tau_of[g_mat].copy()                        # τ at the view angle through the pane (REQ-034)
        for m in materials:
            sel = np.asarray(g_mat) == m.index
            if np.any(sel) and getattr(m.ir.emis, "slab_n", None) is not None:
                tau_g[sel] = m.ir.transmittance(np.asarray(g.sample.cos_view)[sel])
        rad = composite_glass(rad, g_rad, g.mask, tau_g, g.sample.view_zenith_rad, atm, grid,
                              detector_kind)
        temp = rad.temperature_k
        if v_sky is not None:
            v_sky = np.array(v_sky, dtype=np.float64, copy=True)
            v_sky[g.mask] = g_v
    ap, tb = pixel_average_radiance(rad.l_band, s, margin, ny, nx, inv, xp)
    truth_t = centre_samples(temp, s, margin, ny, nx).astype(np.float32)
    truth_v = None if v_sky is None else centre_samples(v_sky, s, margin, ny, nx).astype(np.float32)
    return FrameRadiometry(rad, ap, tb, truth_t, truth_v, clamped, mapped)
