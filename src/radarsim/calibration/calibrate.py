"""IF-06 — radiometric calibration and geolocation.

UF-06-01 compute_incidence_map   UF-06-02 derive_calibration_map   UF-06-03 apply_calibration
UF-06-05 calibrate_slc (entry point). UF-06-04 is in geodesy.py.

Convention: K_g(x) = ∫|slc|² dA for a σ = 1 m² point target at x; E|slc|² = σ⁰·K_g for distributed
targets; cal_map = K_g·sinθ_i; β⁰ = |slc|²/cal_map; σ⁰ = β⁰·sinθ_i = |slc|²/K_g.

K_g from the ground-plane wavenumber Parseval relation (derivation in docs/calibration_derivation.md):
  K_g(x) = Σ_k  w_k² P_k c² / (4 sin²θ_k Δψ_k) · ∫ G(f)² |H_i(f)|² / (f_c + f) df
P_k = Pt G_k² λ² / ((4π)³ R_k⁴ L) (unit-σ received power), G(f) range-response spectral density
(RangeGain.spectrum_density), H_i the BP range interpolator response, θ_k the pulse-pixel
incidence, ψ_k the azimuth of the horizontal line of sight, w_k the azimuth weight (UF-05-05).
"""
from __future__ import annotations

import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy.interpolate import RectBivariateSpline

from ..constants import C0
from ..errors import CalibrationError, RunLog
from ..trace import traced
from ..types import (BackendHandle, BPGrid, CalibratedImage, GeoGrid, PlatformState, RangeGain, SLCImage,
                     ValidatedConfig, WindowSpec)
from ..signal.geometry import antenna_frame, antenna_gain, pulse_scatterer_geometry, radar_equation_amplitude
from ..imaging.bp import azimuth_weights
from ..imaging.interp import half_taps, interp_power_response
from .geodesy import convert_enu_geodetic

DB_FLOOR = -200.0
KG_CHUNK_ELEMS = 1 << 21   # pulses x points per K_g evaluation chunk (~16 MB per float64 array)


# ------------------------------------------------------------------ UF-06-01
def compute_incidence_map(grid: BPGrid, platform_state: PlatformState, tile_rows: int = 64,
                          backend: BackendHandle | None = None, workers: int = 1, ellipsoid_normal: bool = False):
    """θ_i per pixel at the closest-range pulse (flat normal ẑ). Returns (incidence float32, n_truncated).

    backend gpu: one CUDA thread per pixel (calib_gpu). CPU: row tiles, optionally on `workers` threads; tiles
    are independent, so the result does not depend on the thread count."""
    ny, nx = grid.shape
    pos = platform_state.pos_m
    K = pos.shape[0]
    if backend is not None and backend.kind == "gpu" and not ellipsoid_normal:
        from .calib_gpu import incidence_map_gpu
        th, n_trunc, first_bad = incidence_map_gpu(backend.xp, pos, grid.tile_xyz((slice(0, ny), slice(0, nx))))
        if first_bad >= 0:
            r0 = (first_bad // nx) // tile_rows * tile_rows
            raise CalibrationError(f"incidence outside (0, pi/2) in rows {r0}..{min(ny, r0 + tile_rows) - 1}")
        return th.reshape(ny, nx), n_trunc

    def tile(r0):
        rows = slice(r0, min(ny, r0 + tile_rows))
        pix = grid.tile_xyz((rows, slice(0, nx)))
        best = np.full(pix.shape[0], np.inf)
        bidx = np.zeros(pix.shape[0], np.int64)
        step = max(1, (1 << 21) // max(1, pix.shape[0]))
        for k0 in range(0, K, step):
            d = pos[k0:k0 + step, None, :] - pix[None, :, :]
            R = np.sqrt(np.einsum("kni,kni->kn", d, d))
            i = np.argmin(R, axis=0)
            m = R[i, np.arange(pix.shape[0])]
            better = m < best
            best = np.where(better, m, best)
            bidx = np.where(better, i + k0, bidx)
        u = pos[bidx] - pix
        if ellipsoid_normal:                     # P2-1 (UF-06-01): theta_i from the ellipsoid normal at the pixel
            from ..curvature import ellipsoid_normal_e
            cos_t = np.einsum("ni,ni->n", u, ellipsoid_normal_e(pix, grid.frame)) / np.linalg.norm(u, axis=1)
        else:
            cos_t = u[:, 2] / np.linalg.norm(u, axis=1)
        th = np.arccos(np.clip(cos_t, -1.0, 1.0))
        ok = bool(np.all((th > 0) & (th < math.pi / 2)))
        return rows, th.reshape(-1, nx).astype(np.float32), int(np.count_nonzero((bidx == 0) | (bidx == K - 1))), ok

    starts = list(range(0, ny, tile_rows))
    if workers > 1 and len(starts) > 1:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            results = list(ex.map(tile, starts))
    else:
        results = map(tile, starts)
    out = np.zeros((ny, nx), np.float32)
    n_trunc = 0
    for rows, th, nt, ok in results:
        if not ok:
            raise CalibrationError(f"incidence outside (0, pi/2) in rows {rows.start}..{rows.stop - 1}")
        out[rows] = th
        n_trunc += nt
    return out, n_trunc


# ------------------------------------------------------------------ UF-06-02
def range_response_integral(range_gain: RangeGain, f_c_hz: float, f_up_hz: float, h_taps: int) -> float:
    f = range_gain.spectrum_f_hz
    g = range_gain.spectrum_density
    if f is None or g is None:
        raise CalibrationError("range_gain has no spectral density")
    hi = interp_power_response(f, f_up_hz, h_taps)
    return float(np.trapezoid(g * g * hi / (f_c_hz + f), f))


def kg_at_points(pts: np.ndarray, platform_state: PlatformState, vc: ValidatedConfig, az_window: WindowSpec,
                 processed_aperture_rad: float, I_r: float, backend: BackendHandle | None = None,
                 workers: int = 1) -> np.ndarray:
    """K_g [n] at ENU points [n, 3].

    backend gpu: one CUDA thread per point (calib_gpu). CPU: point chunks of <= KG_CHUNK_ELEMS / workers
    pulse-point pairs, optionally on `workers` threads. Each point's sum over pulses does not depend on the
    chunking or the threads, so the CPU result is the same for any chunk size and thread count."""
    pts = np.asarray(pts, dtype=np.float64).reshape(-1, 3)
    ps = platform_state
    if ps.antenna_axes is not None or ps.aperture_ref is not None:
        backend = None                           # P2-1: attitude axes and beam-centre windows on the host (UF-06-02)
    if _compensated_attenuation(vc) is not None:
        backend = None                           # P2-2: the round-trip attenuation per pulse on the host (UF-06-02)
    if backend is not None and backend.kind == "gpu":
        from .calib_gpu import kg_at_points_gpu
        frame = antenna_frame(ps.vel_mps, vc["radar.look_side"], vc["radar.look_angle_rad"])
        return kg_at_points_gpu(backend.xp, pts, ps.pos_m, frame, vc["radar.antenna_length_m"],
                                vc["radar.antenna_height_m"], vc["radar.f_c_hz"], vc["radar.pt_w"],
                                vc["radar.loss_db"], az_window, processed_aperture_rad, I_r)
    workers = max(1, int(workers))
    step = max(1, KG_CHUNK_ELEMS // max(1, ps.n_pulses) // workers)
    if pts.shape[0] <= step:
        return _kg_chunk(pts, ps, vc, az_window, processed_aperture_rad, I_r)
    starts = range(0, pts.shape[0], step)

    def one(i):
        return _kg_chunk(pts[i:i + step], ps, vc, az_window, processed_aperture_rad, I_r)
    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            return np.concatenate(list(ex.map(one, starts)))
    return np.concatenate([one(i) for i in starts])


def _kg_chunk(pts: np.ndarray, platform_state: PlatformState, vc: ValidatedConfig, az_window: WindowSpec,
              processed_aperture_rad: float, I_r: float) -> np.ndarray:
    ps = platform_state
    f_c = vc["radar.f_c_hz"]
    lam = C0 / f_c
    frame = antenna_frame(ps.vel_mps, vc["radar.look_side"], vc["radar.look_angle_rad"], ps.antenna_axes)
    R, los, dc, fwd = pulse_scatterer_geometry(ps.pos_m, frame, pts)
    G, _ = antenna_gain(dc, fwd, vc["radar.antenna_length_m"], vc["radar.antenna_height_m"], lam)
    A = radar_equation_amplitude(vc["radar.pt_w"], vc["radar.loss_db"], lam, G, np.ones_like(G), R)
    atm = _compensated_attenuation(vc)
    if atm is not None:                          # P2-2 (P22-D5): P_k x 10^(-(A_tx + A_rx)/10), exact legs
        from ..atmosphere import pair_atmosphere
        from ..signal.geometry import two_way_delay
        tau, _ = two_way_delay(ps.pos_m, ps.vel_mps, pts, "exact")
        A = A * pair_atmosphere(ps.pos_m, ps.vel_mps, pts, tau, atm, vc.derived.polarization, "exact", R_tx_m=R,
                                terms="attenuation").amp_factor
    if ps.aperture_ref is None:
        w = azimuth_weights(ps.pos_m, frame[0], pts, az_window, processed_aperture_rad)
    else:                                        # P2-1: the window of the image (UF-05-05 with u_ref and psi_c)
        from ..attitude import find_beam_centre
        from ..imaging.form_slc import pulse_along_axes
        _, bc = find_beam_centre(ps.pos_m, ps.vel_mps, pulse_along_axes(ps), pts, u_ref=ps.aperture_ref)
        w = azimuth_weights(ps.pos_m, None, pts, az_window, processed_aperture_rad, u_ref=ps.aperture_ref,
                            psi_c=bc.squint_rad)
    uh = los[..., :2]
    sin_t = np.linalg.norm(uh, axis=-1)
    psi = np.unwrap(np.arctan2(uh[..., 1], uh[..., 0]), axis=0)
    dpsi = np.abs(np.gradient(psi, axis=0))
    with np.errstate(divide="ignore", invalid="ignore"):
        term = np.where(w > 0, (w * A) ** 2 * C0 ** 2 / (4.0 * sin_t ** 2 * dpsi), 0.0)
    return term.sum(axis=0) * I_r


def _compensated_attenuation(vc: ValidatedConfig):
    """The AtmosphereModel when the calibration must undo attenuation (compensation true, gases or rain)."""
    d = getattr(vc, "derived", None)
    atm = getattr(d, "atmosphere", None) if d is not None else None
    if atm is None or (atm.gases is None and atm.rain is None):
        return None
    return atm if bool(vc.get("processing.atmosphere_compensation")) else None


def _tie_axis(n: int, s: int) -> np.ndarray:
    return np.array([min(s * i, n - 1) for i in range(int(math.ceil(n / s)) + 1)], dtype=np.int64)


def derive_calibration_map(validated_config: ValidatedConfig, platform_state: PlatformState, grid: BPGrid,
                           incidence_rad: np.ndarray, range_gain: RangeGain, az_window: WindowSpec,
                           processed_aperture_rad: float, upsample: int, interp_half_width_cells: float,
                           tie_step_px: int = 32, backend: BackendHandle | None = None, workers: int = 1):
    vc = validated_config

    def kg_pts(p):
        return kg_at_points(p, platform_state, vc, az_window, processed_aperture_rad, I_r, backend, workers)

    f_s = vc["radar.f_s_hz"]
    B = vc["radar.bandwidth_hz"]
    f_up = upsample * f_s
    h = half_taps(interp_half_width_cells, f_up, B)
    I_r = range_response_integral(range_gain, vc["radar.f_c_hz"], f_up, h)
    ny, nx = grid.shape
    step = int(tie_step_px)
    while True:
        rows = np.unique(_tie_axis(ny, step))
        cols = np.unique(_tie_axis(nx, step))
        pts = np.array([[grid.x_m[c], grid.y_m[r], float(grid.z_at(slice(r, r + 1), slice(c, c + 1))[0, 0])]
                        for r in rows for c in cols])
        kg_t = kg_pts(pts).reshape(rows.size, cols.size)
        if np.any(~(kg_t > 0)) or not np.all(np.isfinite(kg_t)):
            bad = np.argwhere(~(kg_t > 0) | ~np.isfinite(kg_t))[0]
            raise CalibrationError(f"pixel outside processed aperture or invalid K_g near row {rows[bad[0]]}, "
                                   f"col {cols[bad[1]]}")
        if step <= 1 or (rows.size == ny and cols.size == nx):
            kg = kg_t if (rows.size == ny and cols.size == nx) else None
            interp_err_db = 0.0
            break
        kx = min(3, rows.size - 1)   # spline x = rows, y = cols
        ky = min(3, cols.size - 1)
        spl = RectBivariateSpline(rows, cols, np.log(kg_t), kx=kx, ky=ky)
        # check at mid points between ties
        mr = np.unique(np.clip(((rows[:-1] + rows[1:]) // 2), 0, ny - 1))
        mc = np.unique(np.clip(((cols[:-1] + cols[1:]) // 2), 0, nx - 1))
        mid = np.array([[grid.x_m[c], grid.y_m[r], float(grid.z_at(slice(r, r + 1), slice(c, c + 1))[0, 0])]
                        for r in mr for c in mc])
        kg_mid = kg_pts(mid).reshape(mr.size, mc.size)
        err = 10.0 / math.log(10.0) * np.max(np.abs(spl(mr, mc) - np.log(kg_mid))) if kg_mid.size else 0.0
        if err <= 0.01:
            kg = np.exp(spl(np.arange(ny), np.arange(nx)))
            interp_err_db = float(err)
            break
        if step <= 4:
            step = 1
            continue
        step //= 2
    if kg is None:
        kg = kg_t
    cal = kg * np.sin(np.asarray(incidence_rad, dtype=np.float64))
    if np.any(~(cal > 0)) or not np.all(np.isfinite(cal)):
        raise CalibrationError("cal_map <= 0 or non-finite")
    lam = C0 / vc["radar.f_c_hz"]
    deriv = {
        "formula": "beta0 = |slc|^2 / cal_map; cal_map = K_g sin(theta_i); "
                   "K_g = sum_k w_k^2 P_k c^2/(4 sin^2(theta_k) dpsi_k) * int G(f)^2 |H_i(f)|^2/(f_c+f) df; "
                   "P_k = Pt G_k^2 lambda^2/((4 pi)^3 R_k^4 L)",
        "Pt_w": vc["radar.pt_w"], "G0": 4 * math.pi * vc["radar.antenna_length_m"] * vc["radar.antenna_height_m"] / lam ** 2,
        "wavelength_m": lam, "loss_db": vc["radar.loss_db"],
        "range_peak_gain": range_gain.peak_gain, "range_noise_gain": range_gain.noise_gain,
        "range_window_loss_db": range_gain.loss_db, "range_convention": range_gain.convention,
        "range_response_integral": I_r, "interp_half_taps": int(h), "upsample": int(upsample),
        "az_window": az_window.as_dict(), "processed_aperture_rad": processed_aperture_rad,
        "tie_step_px": int(step), "tie_interp_error_db": interp_err_db,
        "calibration_backend": "gpu" if backend is not None and backend.kind == "gpu" else "cpu",
        "kg_min": float(np.min(kg)), "kg_max": float(np.max(kg)),
    }
    atm = getattr(vc.derived, "atmosphere", None)
    if atm is not None:                          # P2-2: record what the map undoes (UF-06-02)
        rec = {"compensated": bool(vc.get("processing.atmosphere_compensation"))}
        if _compensated_attenuation(vc) is not None:
            from ..atmosphere import pair_atmosphere
            from ..signal.geometry import two_way_delay
            ps = platform_state
            kc = [ps.n_pulses // 2]
            c4 = np.array([[grid.x_m[c], grid.y_m[r], float(grid.z_at(slice(r, r + 1), slice(c, c + 1))[0, 0])]
                           for r in (0, ny - 1) for c in (0, nx - 1)])
            tau, _ = two_way_delay(ps.pos_m[kc], ps.vel_mps[kc], c4, "exact")
            amp = pair_atmosphere(ps.pos_m[kc], ps.vel_mps[kc], c4, tau, atm, vc.derived.polarization, "exact",
                                  terms="attenuation").amp_factor
            rt = -20.0 * np.log10(amp)
            rec.update(round_trip_db_min=float(rt.min()), round_trip_db_max=float(rt.max()),
                       note="grid corners at the middle pulse")
        deriv["atmosphere"] = rec
    return cal, deriv, kg


# ------------------------------------------------------------------ UF-06-03
def apply_calibration(slc: np.ndarray, cal_map: np.ndarray, incidence_rad: np.ndarray):
    s = np.asarray(slc)
    if s.shape != cal_map.shape or s.shape != np.shape(incidence_rad):
        raise CalibrationError("shape mismatch slc/cal_map/incidence")
    p = np.abs(s.astype(np.complex128)) ** 2
    if not np.all(np.isfinite(p)):
        raise CalibrationError("non-finite slc")
    beta = p / cal_map
    sigma = beta * np.sin(np.asarray(incidence_rad, dtype=np.float64))
    floor = 10.0 ** (DB_FLOOR / 10.0)
    with np.errstate(divide="ignore"):
        b_db = np.where(beta >= floor, 10.0 * np.log10(np.maximum(beta, floor)), DB_FLOOR)
        s_db = np.where(sigma >= floor, 10.0 * np.log10(np.maximum(sigma, floor)), DB_FLOOR)
    n_floor = int(np.count_nonzero((beta < floor) | (sigma < floor)))
    return b_db.astype(np.float32), s_db.astype(np.float32), n_floor


# ------------------------------------------------------------------ UF-06-05
def geo_tie_points(grid: BPGrid, step: int = 32) -> GeoGrid:
    ny, nx = grid.shape
    rows = _tie_axis(ny, step)
    cols = _tie_axis(nx, step)
    pts = np.array([[grid.x_m[c], grid.y_m[r], float(grid.z_at(slice(r, r + 1), slice(c, c + 1))[0, 0])]
                    for r in rows for c in cols])
    g = convert_enu_geodetic(pts, grid.frame, "to_geodetic")
    shp = (rows.size, cols.size)
    return GeoGrid(step, g[:, 0].reshape(shp), g[:, 1].reshape(shp), g[:, 2].reshape(shp), rows, cols)


def _flags(cal, *a, **k):
    return {"calibration": cal.cal_derivation.get("range_convention")}


@traced("IF-06.calibrate_slc", flags=_flags, assumptions=(
    "earth_surface: flat local tangent plane (ENU), normal = z (A3)",
))
def calibrate_slc(slc_image: SLCImage, platform_state: PlatformState, validated_config: ValidatedConfig,
                  array_store=None, log: RunLog | None = None, backend: BackendHandle | None = None) -> CalibratedImage:
    """IF-06 entry point. backend gpu runs the incidence map and K_g on the GPU (calib_gpu); the CPU path uses
    processing.workers threads (None: min(cores, 8)). The rest (spline, β⁰/σ⁰, geo tie points) is on the CPU."""
    from ..signal.contributions import DEFAULT_MAX_WORKERS
    vc = validated_config
    grid = slc_image.grid
    workers = vc["processing.workers"] or min(os.cpu_count() or 1, DEFAULT_MAX_WORKERS)
    curv = bool(getattr(vc.derived, "earth_curvature", False))
    inc, n_trunc = compute_incidence_map(grid, platform_state, backend=backend, workers=workers,
                                         ellipsoid_normal=curv)
    cal, deriv, _kg = derive_calibration_map(vc, platform_state, grid, inc, slc_image.range_gain,
                                             slc_image.az_window, vc.derived.processed_aperture_rad,
                                             slc_image.upsample, slc_image.interp_half_width_cells,
                                             vc["calibration.tie_step_px"], backend, workers)
    deriv["truncated_aperture_pixels"] = int(n_trunc)
    deriv["surface_normal"] = "ellipsoid_normal" if curv else "flat_normal"
    deriv["point_rcs_convention"] = "sigma = sum_chip (sigma0_lin - background) * pixel_area_m2"
    b_db, s_db, n_floor = apply_calibration(slc_image.slc, cal, inc)
    if n_floor > 0 and log is not None:
        log.warn("DB_FLOOR_APPLIED", f"{n_floor} pixels floored at {DB_FLOOR} dB")
    if array_store is not None:
        bd = array_store.allocate("beta0_db", b_db.shape, np.float32)
        sd = array_store.allocate("sigma0_db", s_db.shape, np.float32)
        bd[...] = b_db
        sd[...] = s_db
        bd.flush()
        sd.flush()
        b_db, s_db = bd, sd
    geo = geo_tie_points(grid, vc["calibration.tie_step_px"])
    return CalibratedImage(b_db, s_db, inc, cal, deriv, geo)
