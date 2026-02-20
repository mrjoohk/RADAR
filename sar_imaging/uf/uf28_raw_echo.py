"""UF-28: Raw Echo Generation.

Generates range-compressed echo data from scatterer list + platform trajectory.
Implements SR-04.

Optimized with sparse range-bin accumulation instead of dense [N, Nr] matrices.
GPU path uses fused CUDA kernel (distance + phase + sinc + scatter-add).
"""
import numpy as np
import time
from ..data_contracts import Scatterers, PlatformMeta, RadarMeta
from ..cuda.gpu_backend import is_gpu_available
import logging

logger = logging.getLogger(__name__)

C = 299792458.0  # speed of light


def _compute_range_extent(scat_pos, plat_pos, K):
    """Compute global min/max range across all pulses."""
    if K > 16:
        return _compute_range_extent_fast(scat_pos, plat_pos, K)
    R_min = np.inf
    R_max = -np.inf
    for k in range(K):
        diff = scat_pos - plat_pos[k, :]
        R = np.sqrt(np.sum(diff ** 2, axis=1))
        R_min = min(R_min, R.min())
        R_max = max(R_max, R.max())
    return R_min, R_max


def _compute_range_extent_fast(scat_pos, plat_pos, K):
    """Fast range extent estimation using sampled pulses.

    For straight-line trajectories, checking first/mid/last pulses
    gives accurate min/max range without iterating all K pulses.
    O(N) instead of O(K*N).
    """
    sample_indices = list(set([0, K // 4, K // 2, 3 * K // 4, K - 1]))
    R_min = np.inf
    R_max = -np.inf
    for k in sample_indices:
        diff = scat_pos - plat_pos[k, :]
        R = np.sqrt(np.sum(diff ** 2, axis=1))
        R_min = min(R_min, R.min())
        R_max = max(R_max, R.max())
    # Add 1% margin for safety
    margin = 0.01 * (R_max - R_min)
    return R_min - margin, R_max + margin


def _compute_tau_axis(R_min, R_max, bandwidth, Nr):
    """Compute range time axis from range extent."""
    range_res = C / (2.0 * bandwidth)
    if Nr is None:
        range_extent = R_max - R_min
        Nr = max(int(range_extent / range_res * 2) + 64, 128)
        # No hard cap — let Nr scale with scene size
    tau_min = 2.0 * R_min / C
    tau_max = 2.0 * R_max / C
    tau_axis = np.linspace(tau_min - 2 * range_res / C,
                           tau_max + 2 * range_res / C, Nr)
    return tau_axis, Nr, range_res


def _generate_cpu(scat_pos, effective_rcs, plat_pos, K, N, Nr, tau_axis,
                  fc, B, sinc_halfwidth, range_compressed):
    """CPU path: sparse sinc accumulation."""
    dtau = tau_axis[1] - tau_axis[0] if Nr > 1 else 1.0
    raw = np.zeros((K, Nr), dtype=np.complex128)
    hw = sinc_halfwidth
    offsets = np.arange(-hw, hw + 1)

    for k in range(K):
        diff = scat_pos - plat_pos[k, :]
        R = np.sqrt(np.sum(diff ** 2, axis=1))
        tau = 2.0 * R / C
        phase = -4.0 * np.pi * fc * R / C
        amp = effective_rcs * np.exp(1j * phase)

        if range_compressed:
            idx_float = (tau - tau_axis[0]) / dtau
            idx_center = np.round(idx_float).astype(np.int64)
            for off in offsets:
                idx = idx_center + off
                valid = (idx >= 0) & (idx < Nr)
                v = np.where(valid)[0]
                if len(v) == 0:
                    continue
                tau_bin = tau_axis[0] + idx[v] * dtau
                sinc_val = np.sinc(B * (tau_bin - tau[v]))
                np.add.at(raw[k, :], idx[v], amp[v] * sinc_val)
        else:
            idx_float = (tau - tau_axis[0]) / dtau
            idx0 = np.floor(idx_float).astype(np.int64)
            frac = idx_float - idx0
            valid = (idx0 >= 0) & (idx0 < Nr - 1)
            v = np.where(valid)[0]
            np.add.at(raw[k, :], idx0[v], amp[v] * (1 - frac[v]))
            np.add.at(raw[k, :], idx0[v] + 1, amp[v] * frac[v])

    return raw.astype(np.complex64)


def generate_raw_echo(scatterers: Scatterers,
                      platform: PlatformMeta,
                      radar: RadarMeta,
                      Nr: int = None,
                      range_compressed: bool = True,
                      sinc_halfwidth: int = 8,
                      use_gpu: bool = True) -> np.ndarray:
    """Generate raw echo data (range-compressed by default).

    Range-compressed echo:
      s_rc(k, n) = sum_i sigma_i * sinc(B * (tau_n - 2*R_i(k)/c))
                   * exp(-j * 4*pi*fc * R_i(k) / c)

    Uses GPU (fused CUDA kernel) when available, falls back to CPU.

    Args:
        scatterers: Scatterer data.
        platform: Platform state vectors.
        radar: Radar parameters.
        Nr: Number of range bins. If None, auto-computed.
        range_compressed: If True, generate range-compressed echo.
        sinc_halfwidth: Half-width of sinc window in range bins.
        use_gpu: If True, attempt GPU acceleration.

    Returns:
        raw: [K, Nr] complex64 array.
        tau_axis: [Nr] range time axis.
    """
    K = platform.K
    effective_rcs = scatterers.get_effective_rcs().astype(np.float64)
    scat_pos = scatterers.positions.astype(np.float64)  # [N, 3]
    N = scatterers.N
    plat_pos = platform.positions.astype(np.float64)  # [K, 3]

    logger.info(f"Generating raw echo: K={K} pulses, N={N} scatterers, "
                f"range_compressed={range_compressed}")

    # Compute range extent and tau axis
    R_min, R_max = _compute_range_extent(scat_pos, plat_pos, K)
    tau_axis, Nr, range_res = _compute_tau_axis(R_min, R_max, radar.bandwidth, Nr)
    logger.info(f"Range: R=[{R_min:.1f}, {R_max:.1f}] m, Nr={Nr}, "
                f"range_res={range_res:.3f} m")

    fc = radar.fc
    B = radar.bandwidth
    t0 = time.time()

    # GPU path
    if use_gpu and is_gpu_available() and range_compressed:
        try:
            from ..cuda.kernels.raw_echo_kernel import generate_raw_echo_gpu_2d
            logger.info("Raw echo: using GPU (2D CUDA kernel)")
            raw, _ = generate_raw_echo_gpu_2d(
                scat_pos, effective_rcs, plat_pos,
                fc, B, Nr, tau_axis, sinc_halfwidth)
            elapsed = time.time() - t0
            energy = np.sum(np.abs(raw) ** 2)
            logger.info(f"Raw echo (GPU 2D): shape={raw.shape}, energy={energy:.2e}, "
                        f"time={elapsed:.2f}s")
            if energy < 1e-30:
                logger.warning("Raw echo energy is near zero!")
            return raw, tau_axis
        except Exception as e:
            logger.warning(f"GPU raw echo failed ({e}), falling back to CPU")

    # CPU path
    logger.info("Raw echo: using CPU")
    raw = _generate_cpu(scat_pos, effective_rcs, plat_pos, K, N, Nr,
                        tau_axis, fc, B, sinc_halfwidth, range_compressed)
    elapsed = time.time() - t0
    energy = np.sum(np.abs(raw) ** 2)
    logger.info(f"Raw echo (CPU): shape={raw.shape}, energy={energy:.2e}, "
                f"time={elapsed:.2f}s")
    if energy < 1e-30:
        logger.warning("Raw echo energy is near zero!")
    return raw, tau_axis


def _compute_beam_gain(scat_pos, plat_pos_k, look_vec_k,
                       beamwidth_az_rad, beamwidth_el_rad=None):
    """Compute Gaussian beam gain for each scatterer at pulse k.

    G(theta) = exp(-theta_off^2 / (2 * sigma^2))
    where sigma = beamwidth / (2 * sqrt(2 * ln(2)))

    Args:
        scat_pos: [N, 3] scatterer positions
        plat_pos_k: [3] platform position for pulse k
        look_vec_k: [3] unit boresight vector for pulse k
        beamwidth_az_rad: 3-dB beamwidth in azimuth [rad]
        beamwidth_el_rad: 3-dB beamwidth in elevation [rad] (if None, uses az)

    Returns:
        gain: [N] beam gain values in [0, 1], float64
    """
    if beamwidth_el_rad is None:
        beamwidth_el_rad = beamwidth_az_rad

    beamwidth = min(beamwidth_az_rad, beamwidth_el_rad)
    sigma = beamwidth / (2.0 * np.sqrt(2.0 * np.log(2.0)))

    # Direction from platform to each scatterer
    diff = scat_pos - plat_pos_k[np.newaxis, :]  # [N, 3]
    dist = np.sqrt(np.sum(diff**2, axis=1))       # [N]
    dist = np.maximum(dist, 1e-10)
    scat_dir = diff / dist[:, np.newaxis]          # [N, 3] unit vectors

    # Off-boresight angle
    cos_theta = np.clip(
        np.sum(scat_dir * look_vec_k[np.newaxis, :], axis=1), -1.0, 1.0)
    theta_off = np.arccos(cos_theta)

    # Gaussian gain
    gain = np.exp(-theta_off**2 / (2.0 * sigma**2))
    return gain.astype(np.float64)


def _generate_cpu_spotlight(scat_pos, effective_rcs, plat_pos, look_vectors,
                            K, N, Nr, tau_axis, fc, B, sinc_halfwidth,
                            beamwidth_az_rad, beamwidth_el_rad):
    """CPU path: sparse sinc accumulation with beam gain."""
    dtau = tau_axis[1] - tau_axis[0] if Nr > 1 else 1.0
    raw = np.zeros((K, Nr), dtype=np.complex128)
    hw = sinc_halfwidth
    offsets = np.arange(-hw, hw + 1)

    for k in range(K):
        diff = scat_pos - plat_pos[k, :]
        R = np.sqrt(np.sum(diff ** 2, axis=1))
        tau = 2.0 * R / C
        phase = -4.0 * np.pi * fc * R / C

        # Beam gain
        gain = _compute_beam_gain(scat_pos, plat_pos[k, :], look_vectors[k, :],
                                  beamwidth_az_rad, beamwidth_el_rad)

        amp = effective_rcs * gain * np.exp(1j * phase)

        idx_float = (tau - tau_axis[0]) / dtau
        idx_center = np.round(idx_float).astype(np.int64)
        for off in offsets:
            idx = idx_center + off
            valid = (idx >= 0) & (idx < Nr)
            v = np.where(valid)[0]
            if len(v) == 0:
                continue
            tau_bin = tau_axis[0] + idx[v] * dtau
            sinc_val = np.sinc(B * (tau_bin - tau[v]))
            np.add.at(raw[k, :], idx[v], amp[v] * sinc_val)

    return raw.astype(np.complex64)


def generate_raw_echo_spotlight(
        scatterers: Scatterers,
        platform: PlatformMeta,
        radar: RadarMeta,
        Nr: int = None,
        sinc_halfwidth: int = 8,
        beamwidth_az_deg: float = 3.0,
        beamwidth_el_deg: float = 3.0,
        use_gpu: bool = True):
    """Generate beam-gain-weighted raw echo for spotlight mode.

    s(k, n) = sum_i sigma_i * G(theta_off(i,k))
              * sinc(B*(tau_n - 2*R_i(k)/c))
              * exp(-j*4*pi*fc*R_i(k)/c)

    Args:
        scatterers: Scatterer data.
        platform: Platform state vectors with look_vectors.
        radar: Radar parameters.
        Nr: Number of range bins. If None, auto-computed.
        sinc_halfwidth: Half-width of sinc window.
        beamwidth_az_deg: 3-dB azimuth beamwidth [deg].
        beamwidth_el_deg: 3-dB elevation beamwidth [deg].
        use_gpu: If True, attempt GPU acceleration.

    Returns:
        raw: [K, Nr] complex64 array.
        tau_axis: [Nr] range time axis.
    """
    assert platform.look_vectors is not None, \
        "Spotlight mode requires platform.look_vectors"

    K = platform.K
    effective_rcs = scatterers.get_effective_rcs().astype(np.float64)
    scat_pos = scatterers.positions.astype(np.float64)
    N = scatterers.N
    plat_pos = platform.positions.astype(np.float64)
    look_vectors = platform.look_vectors.astype(np.float64)

    beamwidth_az_rad = np.radians(beamwidth_az_deg)
    beamwidth_el_rad = np.radians(beamwidth_el_deg)

    logger.info(f"Generating spotlight raw echo: K={K}, N={N}, "
                f"beamwidth_az={beamwidth_az_deg:.1f} deg, "
                f"beamwidth_el={beamwidth_el_deg:.1f} deg")

    R_min, R_max = _compute_range_extent(scat_pos, plat_pos, K)
    tau_axis, Nr, range_res = _compute_tau_axis(R_min, R_max, radar.bandwidth, Nr)
    logger.info(f"Range: R=[{R_min:.1f}, {R_max:.1f}] m, Nr={Nr}, "
                f"range_res={range_res:.3f} m")

    fc = radar.fc
    B = radar.bandwidth
    t0 = time.time()

    # GPU path
    if use_gpu and is_gpu_available():
        try:
            from ..cuda.kernels.raw_echo_kernel import generate_raw_echo_spotlight_gpu
            logger.info("Spotlight raw echo: using GPU (fused CUDA kernel)")
            raw, _ = generate_raw_echo_spotlight_gpu(
                scat_pos, effective_rcs, plat_pos, look_vectors,
                fc, B, Nr, tau_axis, sinc_halfwidth,
                beamwidth_az_rad, beamwidth_el_rad)
            elapsed = time.time() - t0
            energy = np.sum(np.abs(raw) ** 2)
            logger.info(f"Spotlight raw echo (GPU): shape={raw.shape}, "
                        f"energy={energy:.2e}, time={elapsed:.2f}s")
            if energy < 1e-30:
                logger.warning("Spotlight raw echo energy is near zero!")
            return raw, tau_axis
        except Exception as e:
            logger.warning(f"GPU spotlight failed ({e}), falling back to CPU")

    # CPU path
    logger.info("Spotlight raw echo: using CPU")
    raw = _generate_cpu_spotlight(
        scat_pos, effective_rcs, plat_pos, look_vectors,
        K, N, Nr, tau_axis, fc, B, sinc_halfwidth,
        beamwidth_az_rad, beamwidth_el_rad)

    elapsed = time.time() - t0
    energy = np.sum(np.abs(raw) ** 2)
    logger.info(f"Spotlight raw echo (CPU): shape={raw.shape}, "
                f"energy={energy:.2e}, time={elapsed:.2f}s")
    if energy < 1e-30:
        logger.warning("Spotlight raw echo energy is near zero!")
    return raw, tau_axis


def _compute_azimuth_beam_gain(scat_pos, plat_pos_k, flight_dir, beamwidth_az_rad):
    """Compute azimuth-only Gaussian beam gain for stripmap mode.

    Only applies gain in the along-track (azimuth) direction.
    The cross-track (elevation/range) direction is unconstrained,
    matching real stripmap SAR antenna patterns.

    Args:
        scat_pos: [N, 3] scatterer positions
        plat_pos_k: [3] platform position for pulse k
        flight_dir: [3] unit flight direction vector
        beamwidth_az_rad: 3-dB azimuth beamwidth [rad]

    Returns:
        gain: [N] beam gain values in [0, 1], float64
    """
    sigma_az = beamwidth_az_rad / (2.0 * np.sqrt(2.0 * np.log(2.0)))

    # Direction from platform to each scatterer
    diff = scat_pos - plat_pos_k[np.newaxis, :]  # [N, 3]
    dist = np.sqrt(np.sum(diff**2, axis=1))       # [N]
    dist = np.maximum(dist, 1e-10)
    scat_dir = diff / dist[:, np.newaxis]          # [N, 3] unit vectors

    # Azimuth off-boresight: projection onto flight direction
    sin_theta_az = np.clip(
        np.sum(scat_dir * flight_dir[np.newaxis, :], axis=1), -1.0, 1.0)
    theta_az = np.arcsin(sin_theta_az)

    # Azimuth-only Gaussian gain
    gain = np.exp(-theta_az**2 / (2.0 * sigma_az**2))
    return gain.astype(np.float64)


def _generate_cpu_stripmap_beam(scat_pos, effective_rcs, plat_pos, flight_dir,
                                 K, N, Nr, tau_axis, fc, B, sinc_halfwidth,
                                 beamwidth_az_rad):
    """CPU path: sparse sinc accumulation with azimuth-only beam gain."""
    dtau = tau_axis[1] - tau_axis[0] if Nr > 1 else 1.0
    raw = np.zeros((K, Nr), dtype=np.complex128)
    hw = sinc_halfwidth
    offsets = np.arange(-hw, hw + 1)

    for k in range(K):
        diff = scat_pos - plat_pos[k, :]
        R = np.sqrt(np.sum(diff ** 2, axis=1))
        tau = 2.0 * R / C
        phase = -4.0 * np.pi * fc * R / C

        # Azimuth-only beam gain
        gain = _compute_azimuth_beam_gain(
            scat_pos, plat_pos[k, :], flight_dir, beamwidth_az_rad)

        amp = effective_rcs * gain * np.exp(1j * phase)

        idx_float = (tau - tau_axis[0]) / dtau
        idx_center = np.round(idx_float).astype(np.int64)
        for off in offsets:
            idx = idx_center + off
            valid = (idx >= 0) & (idx < Nr)
            v = np.where(valid)[0]
            if len(v) == 0:
                continue
            tau_bin = tau_axis[0] + idx[v] * dtau
            sinc_val = np.sinc(B * (tau_bin - tau[v]))
            np.add.at(raw[k, :], idx[v], amp[v] * sinc_val)

    return raw.astype(np.complex64)


def generate_raw_echo_stripmap_beam(
        scatterers: Scatterers,
        platform: PlatformMeta,
        radar: RadarMeta,
        flight_dir: np.ndarray,
        Nr: int = None,
        sinc_halfwidth: int = 8,
        beamwidth_az_deg: float = 3.0,
        use_gpu: bool = True):
    """Generate beam-gain-weighted raw echo for stripmap mode (azimuth-only beam).

    Unlike the spotlight beam which uses a symmetric 3D cone, stripmap beam
    only applies Gaussian gain in the azimuth (along-track) direction.
    The elevation (range/cross-track) direction is unconstrained, allowing
    the full range swath to be imaged.

    Args:
        scatterers: Scatterer data.
        platform: Platform state vectors.
        radar: Radar parameters.
        flight_dir: [3] unit vector along flight direction.
        Nr: Number of range bins. If None, auto-computed.
        sinc_halfwidth: Half-width of sinc window.
        beamwidth_az_deg: 3-dB azimuth beamwidth [deg].
        use_gpu: If True, attempt GPU acceleration.

    Returns:
        raw: [K, Nr] complex64 array.
        tau_axis: [Nr] range time axis.
    """
    K = platform.K
    effective_rcs = scatterers.get_effective_rcs().astype(np.float64)
    scat_pos = scatterers.positions.astype(np.float64)
    N = scatterers.N
    plat_pos = platform.positions.astype(np.float64)
    flight_dir = flight_dir.astype(np.float64)

    beamwidth_az_rad = np.radians(beamwidth_az_deg)

    logger.info(f"Generating stripmap beam raw echo: K={K}, N={N}, "
                f"beamwidth_az={beamwidth_az_deg:.1f} deg (azimuth-only)")

    R_min, R_max = _compute_range_extent(scat_pos, plat_pos, K)
    tau_axis, Nr, range_res = _compute_tau_axis(R_min, R_max, radar.bandwidth, Nr)
    logger.info(f"Range: R=[{R_min:.1f}, {R_max:.1f}] m, Nr={Nr}, "
                f"range_res={range_res:.3f} m")

    fc = radar.fc
    B = radar.bandwidth
    t0 = time.time()

    # GPU path
    if use_gpu and is_gpu_available():
        try:
            from ..cuda.kernels.raw_echo_kernel import generate_raw_echo_stripmap_beam_gpu
            logger.info("Stripmap beam raw echo: using GPU (azimuth-only CUDA kernel)")
            raw, _ = generate_raw_echo_stripmap_beam_gpu(
                scat_pos, effective_rcs, plat_pos, flight_dir,
                fc, B, Nr, tau_axis, sinc_halfwidth,
                beamwidth_az_rad)
            elapsed = time.time() - t0
            energy = np.sum(np.abs(raw) ** 2)
            logger.info(f"Stripmap beam raw echo (GPU): shape={raw.shape}, "
                        f"energy={energy:.2e}, time={elapsed:.2f}s")
            if energy < 1e-30:
                logger.warning("Stripmap beam raw echo energy is near zero!")
            return raw, tau_axis
        except Exception as e:
            logger.warning(f"GPU stripmap beam failed ({e}), falling back to CPU")

    # CPU path
    logger.info("Stripmap beam raw echo: using CPU")
    raw = _generate_cpu_stripmap_beam(
        scat_pos, effective_rcs, plat_pos, flight_dir,
        K, N, Nr, tau_axis, fc, B, sinc_halfwidth,
        beamwidth_az_rad)

    elapsed = time.time() - t0
    energy = np.sum(np.abs(raw) ** 2)
    logger.info(f"Stripmap beam raw echo (CPU): shape={raw.shape}, "
                f"energy={energy:.2e}, time={elapsed:.2f}s")
    if energy < 1e-30:
        logger.warning("Stripmap beam raw echo energy is near zero!")
    return raw, tau_axis
