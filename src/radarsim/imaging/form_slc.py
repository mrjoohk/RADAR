"""UF-05-08 form_slc: IF-05 public entry point (range compression -> upsample -> BP).

backend.kind == "gpu" runs compression, upsampling and BP on the device (bp_gpu, same formulas,
run-to-run bit-identical); everything else (grid, delay model, coverage check, gain) is shared."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ..constants import C0
from ..errors import ImagingError, RunLog
from ..trace import traced
from ..types import BackendHandle, EchoData, PlatformState, SLCImage, ValidatedConfig
from ..signal.fast import mf_fft_length
from ..signal.geometry import antenna_frame, two_way_delay
from .bp import azimuth_weights, backproject_block, squint_angles, subaperture_weights
from .compression import compress_range, make_range_window
from .delay_model import select_processing_delay_model
from .grid import make_bp_grid
from .interp import half_taps, upsample_rc


def curvature_z_map(grid_spec: dict, frame) -> np.ndarray:
    """UF-05-04 (P2-1): grid.z_m read as ellipsoid height - h0, moved per pixel by the UF-03-28 point rule."""
    from ..curvature import move_points
    ox, oy = (float(v) for v in grid_spec["origin_m"])
    dx, dy = (float(v) for v in grid_spec["spacing_m"])
    nx, ny = (int(v) for v in grid_spec["size"])
    X, Y = np.meshgrid(ox + np.arange(nx) * dx, oy + np.arange(ny) * dy)
    Z = np.broadcast_to(np.asarray(grid_spec.get("z_m", 0.0), dtype=np.float64), (ny, nx))
    return move_points(np.column_stack([X.ravel(), Y.ravel(), Z.ravel()]), frame)[:, 2].reshape(ny, nx)


def pulse_along_axes(ps: PlatformState) -> np.ndarray:
    """Length axis of the pulses for UF-02-12: antenna_axes[:, 0] with attitude pointing, else v / |v|."""
    if ps.antenna_axes is not None:
        return np.asarray(ps.antenna_axes)[:, 0]
    v = np.asarray(ps.vel_mps, dtype=np.float64)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def aperture_coverage(bc, psi_ap: float) -> np.ndarray:
    """Covered fraction of [psi_c - Psi/2, psi_c + Psi/2] by the pulse span [min, max](psi_first, psi_last)."""
    lo = np.minimum(bc.psi_first_rad, bc.psi_last_rad)
    hi = np.maximum(bc.psi_first_rad, bc.psi_last_rad)
    ov = np.minimum(hi, bc.squint_rad + psi_ap / 2.0) - np.maximum(lo, bc.squint_rad - psi_ap / 2.0)
    return np.clip(ov / psi_ap, 0.0, 1.0)


def beam_centre_tiles(ps: PlatformState, pix_tiles: list, psi_ap: float, log: RunLog | None) -> list:
    """Per-tile psi_c (UF-02-12 on the pixels with u_ref = aperture_ref) and the APERTURE_TRUNCATED warning
    (UF-05-08, P21-D5)."""
    from ..attitude import find_beam_centre
    along = pulse_along_axes(ps)
    out, cov = [], []
    for pix in pix_tiles:
        _, bc = find_beam_centre(ps.pos_m, ps.vel_mps, along, pix, u_ref=ps.aperture_ref)
        out.append(bc.squint_rad)
        cov.append(aperture_coverage(bc, psi_ap))
    c = np.concatenate(cov) if cov else np.zeros(0)
    short = c < 1.0 - 1e-9
    if log is not None and np.any(short):
        log.warn("APERTURE_TRUNCATED", f"uncovered pixel fraction {np.count_nonzero(short) / c.size:.6f}, "
                                       f"minimum covered fraction {float(c.min()):.6f}")
    return out


def _flags(slc, *a, **k):
    return {"processing_delay_model": slc.processing_delay_model,
            "range_window": slc.range_gain.window.as_dict(),
            "range_compression": "matched_filter" if slc.range_gain.convention == "matched_filter_fft_rx"
            else "ideal_sinc",
            "az_window": slc.az_window.as_dict(),
            **({"subaperture": [s.as_dict() for s in slc.subapertures]} if slc.subapertures else {})}


@traced("IF-05.form_slc", flags=_flags)
def form_slc(echo: EchoData, platform_state: PlatformState, validated_config: ValidatedConfig,
             backend: BackendHandle, array_store=None, log: RunLog | None = None,
             pulse_block: int | None = None) -> SLCImage:
    from ..config import az_window_spec, range_window_spec
    from ..config.validate import grid_spacing_limits
    vc = validated_config
    d = vc.derived
    ps = platform_state
    if echo.kind == "raw" and echo.waveform is None:
        raise ImagingError("raw echo without waveform")
    if echo.kind == "rc" and echo.rc_gain is None:
        raise ImagingError("rc echo without rc_gain")
    if echo.kind not in ("raw", "rc"):
        raise ImagingError(f"unknown echo kind {echo.kind!r}")
    K = ps.n_pulses
    if echo.data.shape[0] != K:
        raise ImagingError("echo pulse count does not match platform state")
    B = vc["radar.bandwidth_hz"]
    f_s = vc["radar.f_s_hz"]
    f_c = vc["radar.f_c_hz"]
    up = vc["processing.upsample"]
    grid_spec = {"origin_m": vc["grid.origin_m"], "spacing_m": vc["grid.spacing_m"], "size": vc["grid.size"],
                 "z_m": vc["grid.z_m"]}
    apref = ps.aperture_ref                                  # P2-1: beam-centre processed aperture (P21-D4)
    if getattr(d, "earth_curvature", False):                 # P2-1 (UF-05-04): z map on the ellipsoid
        grid_spec["z_m"] = curvature_z_map(grid_spec, ps.frame)
    heading = None if apref is None else float(np.arctan2(apref[1], apref[0]))
    grid, tiles = make_bp_grid(grid_spec, ps.frame, vc["processing.tile_pixels"],
                               grid_spacing_limits(vc.values, d, heading))
    rw = range_window_spec(vc.values)
    aw = az_window_spec(vc.values)
    kappa = echo.waveform.chirp_rate_hz_per_s if (echo.kind == "raw" and echo.waveform is not None) else None
    model, budget = select_processing_delay_model(ps, grid, d, f_c, kappa, vc["radar.look_side"],
                                                  vc["radar.look_angle_rad"], vc["processing.delay_model"], log)
    if echo.kind == "raw":
        wf = echo.waveform
        n_rep = wf.n_rep
        n_fft = mf_fft_length(echo.data.shape[1], n_rep)
        S_rx = wf.spectrum(n_fft)
        W_f, _br, _loss, _cg = make_range_window(rw, B, f_s, n_fft)
        _, rc_ax, gain = compress_range(np.zeros((1, echo.data.shape[1]), np.complex64), S_rx, n_rep, W_f,
                                        echo.t0_s, f_s, rw, B)
    else:
        gain = echo.rc_gain
        rc_ax = (echo.t0_s, f_s, echo.data.shape[1])
    # coverage check: all pixel delays inside the rc axis
    corners = grid.tile_xyz((slice(0, grid.y_m.size, max(1, grid.y_m.size - 1)),
                             slice(0, grid.x_m.size, max(1, grid.x_m.size - 1))))
    atm = getattr(d, "atmosphere", None)                     # P2-2 (UF-05-08): compensation with the same model
    compensated = None if atm is None else bool(vc.get("processing.atmosphere_compensation"))
    atm_bp = atm if (compensated and atm.refractivity is not None) else None
    tau_c, _ = two_way_delay(ps.pos_m[[0, K // 2, K - 1]], ps.vel_mps[[0, K // 2, K - 1]], corners, "stop_and_go",
                             atm_bp)
    lo, hi = rc_ax[0], rc_ax[0] + (rc_ax[2] - 1) / rc_ax[1]
    if tau_c.min() < lo or tau_c.max() > hi:
        raise ImagingError(f"grid outside receive-window coverage: slant range "
                           f"[{tau_c.min() * C0 / 2:.3f}, {tau_c.max() * C0 / 2:.3f}] m vs "
                           f"[{lo * C0 / 2:.3f}, {hi * C0 / 2:.3f}] m")
    h = half_taps(vc["processing.interp_half_width_cells"], up * f_s, B)
    ny, nx = grid.shape
    acc = np.zeros((ny, nx), np.complex128)
    pix_tiles = [grid.tile_xyz(t) for t in tiles]
    atm_tiles = [None] * len(pix_tiles)
    if atm_bp is not None:
        from ..atmosphere import earth_radius_m, point_heights
        hk_all, uk_all = point_heights(ps.pos_m, atm_bp)
        atm_tiles = [(atm_bp, *point_heights(px, atm_bp), hk_all, uk_all) for px in pix_tiles]
    pb = pulse_block or vc["processing.pulse_block"]
    psi = d.processed_aperture_rad
    pc_tiles = [None] * len(pix_tiles)
    if apref is None:
        u_along_all = antenna_frame(ps.vel_mps, vc["radar.look_side"], vc["radar.look_angle_rad"])[0]
    else:
        u_along_all = np.broadcast_to(np.asarray(apref, dtype=np.float64), (K, 3)).copy()
        pc_tiles = beam_centre_tiles(ps, pix_tiles, psi, log)
    subs = tuple(d.subapertures)
    L = len(subs)
    acc_sub = np.zeros((L, ny, nx), np.complex128) if L else None
    rc_store = None
    if echo.kind == "raw" and array_store is not None and "rc" in vc["output.products"]:
        rc_store = array_store.allocate("rc", (K, rc_ax[2]), np.complex64)  # truth rc product (optional)
    if backend.kind == "gpu":
        from .bp_gpu import backproject_gpu
        a, a_sub = backproject_gpu(backend.xp, echo.data, echo.kind,
                                   np.conj(S_rx) * W_f if echo.kind == "raw" else None,
                                   n_fft if echo.kind == "raw" else 0, n_rep if echo.kind == "raw" else 1, rc_ax, up,
                                   ps.pos_m, ps.vel_mps, u_along_all, np.concatenate(pix_tiles), model, f_c, kappa,
                                   aw, psi, h, pb, rc_store, subapertures=subs,
                                   psi_c=None if apref is None else np.concatenate(pc_tiles),
                                   atmosphere=None if atm_bp is None else
                                   (atm_bp.refractivity, np.concatenate([a[1] for a in atm_tiles]), hk_all, uk_all,
                                    earth_radius_m(atm_bp.frame) if atm_bp.earth_curvature else 0.0))
        acc[...] = a.reshape(ny, nx)
        if L:
            acc_sub[...] = a_sub.reshape(L, ny, nx)
    else:
        # CPU: pixel tiles are disjoint row bands, so they run on worker threads; each tile still adds its
        # pulse blocks in ascending order, so the result does not depend on the thread count.
        from ..signal.contributions import DEFAULT_MAX_WORKERS
        workers = vc["processing.workers"] or min(os.cpu_count() or 1, DEFAULT_MAX_WORKERS)
        workers = max(1, min(int(workers), len(tiles)))

        def bp_tile(item, k0, k1, rc_up, up_ax):
            tile, pix, pc, at = item
            at = None if at is None else (at[0], at[1], at[2], at[3][k0:k1], at[4][k0:k1])
            if not L:
                w = azimuth_weights(ps.pos_m[k0:k1], u_along_all[k0:k1], pix, aw, psi, psi_c=pc)
                if not np.any(w):
                    return
                a = np.zeros(pix.shape[0], np.complex128)
                backproject_block(rc_up, up_ax, ps.pos_m[k0:k1], ps.vel_mps[k0:k1], pix, model, f_c, kappa, w, a, h,
                                  atm=at)
                acc[tile] += a.reshape(tile[0].stop - tile[0].start, nx)
                return
            # UF-05-11: one squint evaluation, full and sub-aperture weights, shared interpolation
            ang = squint_angles(ps.pos_m[k0:k1], u_along_all[k0:k1], pix)
            w = azimuth_weights(None, None, None, aw, psi, psi=ang, psi_c=pc)
            sw = [subaperture_weights(None, None, None, aw, s, psi=ang, psi_c=pc) for s in subs]
            full = bool(np.any(w))
            if not full and not any(np.any(x) for x in sw):
                return
            a = np.zeros(pix.shape[0], np.complex128)
            a_sub = np.zeros((L, pix.shape[0]), np.complex128)
            backproject_block(rc_up, up_ax, ps.pos_m[k0:k1], ps.vel_mps[k0:k1], pix, model, f_c, kappa, w, a, h,
                              sub_w=sw, sub_acc=a_sub, atm=at)
            rows = tile[0].stop - tile[0].start
            if full:
                acc[tile] += a.reshape(rows, nx)
            acc_sub[(slice(None),) + tuple(tile)] += a_sub.reshape(L, rows, nx)

        pool = ThreadPoolExecutor(max_workers=workers) if workers > 1 else None
        try:
            for k0 in range(0, K, pb):
                k1 = min(K, k0 + pb)
                blk = np.asarray(echo.data[k0:k1])
                if echo.kind == "raw":
                    rc, _, _ = compress_range(blk, S_rx, n_rep, W_f, echo.t0_s, f_s)
                    if rc_store is not None:
                        rc_store[k0:k1] = rc.astype(np.complex64)
                else:
                    rc = blk.astype(np.complex128)
                rc_up, up_ax = upsample_rc(rc, rc_ax, up)
                items = list(zip(tiles, pix_tiles, pc_tiles, atm_tiles))
                if pool is None:
                    for it in items:
                        bp_tile(it, k0, k1, rc_up, up_ax)
                else:
                    list(pool.map(lambda it: bp_tile(it, k0, k1, rc_up, up_ax), items))
        finally:
            if pool is not None:
                pool.shutdown()
    if rc_store is not None:
        rc_store.flush()
        del rc_store
    if not np.all(np.isfinite(acc)):
        raise ImagingError("non-finite SLC pixels")
    if array_store is not None:
        slc = array_store.allocate("slc", (ny, nx), np.complex64)
        slc[...] = acc.astype(np.complex64)
        slc.flush()
    else:
        slc = acc.astype(np.complex64)
    slc_sub = None
    if L:
        if not np.all(np.isfinite(acc_sub)):
            raise ImagingError("non-finite sub-aperture SLC pixels")
        if array_store is not None:
            slc_sub = array_store.allocate("slc_subaperture", (L, ny, nx), np.complex64)
            slc_sub[...] = acc_sub.astype(np.complex64)
            slc_sub.flush()
        else:
            slc_sub = acc_sub.astype(np.complex64)
    return SLCImage(slc, grid, gain, aw, int(up), model, budget, float(vc["processing.interp_half_width_cells"]),
                    "gpu" if backend.kind == "gpu" else "cpu", slc_sub, subs, atmosphere_compensated=compensated)
