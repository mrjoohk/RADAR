"""GPU-accelerated raw echo generation (UF-28).

Fused CUDA kernel: distance + phase + sinc interpolation + scatter-add
for all scatterers per pulse, parallelized over pulses.
Spotlight kernel adds Gaussian beam gain computation.
"""
import numpy as np
import logging

logger = logging.getLogger(__name__)

C = 299792458.0

# CuPy RawKernel for fused raw echo generation
_RAW_ECHO_KERNEL_CODE = r'''
extern "C" __global__
void raw_echo_kernel(
    const double* __restrict__ scat_pos,   // [N, 3] scatterer positions
    const double* __restrict__ rcs,        // [N] effective RCS (real)
    const double* __restrict__ plat_pos,   // [3] platform position for this pulse
    const double tau0,                      // tau_axis[0]
    const double dtau,                      // range bin spacing
    const int Nr,                           // number of range bins
    const double fc,                        // carrier frequency
    const double bandwidth,                 // radar bandwidth
    const int hw,                           // sinc half-width
    const int N,                            // number of scatterers
    double* __restrict__ raw_real,          // [Nr] output real part
    double* __restrict__ raw_imag           // [Nr] output imag part
) {
    const double C_val = 299792458.0;
    const double PI = 3.14159265358979323846;

    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;

    // Scatterer position
    double sx = scat_pos[i * 3 + 0];
    double sy = scat_pos[i * 3 + 1];
    double sz = scat_pos[i * 3 + 2];

    // Distance to platform
    double dx = sx - plat_pos[0];
    double dy = sy - plat_pos[1];
    double dz = sz - plat_pos[2];
    double R = sqrt(dx * dx + dy * dy + dz * dz);

    // Two-way delay
    double tau = 2.0 * R / C_val;

    // Phase term: exp(-j * 4*pi*fc*R/c)
    double phase = -4.0 * PI * fc * R / C_val;
    double amp_r = rcs[i] * cos(phase);
    double amp_i = rcs[i] * sin(phase);

    // Fractional range bin index
    double idx_float = (tau - tau0) / dtau;
    int idx_center = (int)round(idx_float);

    // Sinc accumulation within [-hw, +hw] window
    for (int off = -hw; off <= hw; off++) {
        int idx = idx_center + off;
        if (idx < 0 || idx >= Nr) continue;

        // Sinc value: sinc(B * (tau_bin - tau))
        double tau_bin = tau0 + idx * dtau;
        double arg = bandwidth * (tau_bin - tau);

        double sinc_val;
        if (fabs(arg) < 1e-12) {
            sinc_val = 1.0;
        } else {
            double pi_arg = PI * arg;
            sinc_val = sin(pi_arg) / pi_arg;
        }

        // Atomic add to output (handles concurrent writes from multiple scatterers)
        atomicAdd(&raw_real[idx], amp_r * sinc_val);
        atomicAdd(&raw_imag[idx], amp_i * sinc_val);
    }
}
'''


def generate_raw_echo_gpu(scat_pos_np, effective_rcs_np, plat_pos_np,
                          fc, bandwidth, Nr, tau_axis_np, sinc_halfwidth=8):
    """GPU-accelerated raw echo generation.

    Args:
        scat_pos_np: [N, 3] float64 scatterer positions (numpy)
        effective_rcs_np: [N] float64 effective RCS (numpy)
        plat_pos_np: [K, 3] float64 platform positions (numpy)
        fc: carrier frequency
        bandwidth: radar bandwidth
        Nr: number of range bins
        tau_axis_np: [Nr] range time axis (numpy)
        sinc_halfwidth: half-width of sinc window

    Returns:
        raw: [K, Nr] complex64 numpy array
        tau_axis: [Nr] float64 numpy array
    """
    import cupy as cp

    K = plat_pos_np.shape[0]
    N = scat_pos_np.shape[0]
    hw = sinc_halfwidth

    tau0 = float(tau_axis_np[0])
    dtau = float(tau_axis_np[1] - tau_axis_np[0]) if Nr > 1 else 1.0

    # Compile kernel
    kernel = cp.RawKernel(_RAW_ECHO_KERNEL_CODE, 'raw_echo_kernel')

    # Upload scatterer data to GPU (stays resident for all pulses)
    d_scat_pos = cp.asarray(scat_pos_np.astype(np.float64))
    d_rcs = cp.asarray(effective_rcs_np.astype(np.float64))

    # Output buffer on CPU
    raw = np.zeros((K, Nr), dtype=np.complex128)

    # Thread/block configuration
    block_size = 256
    grid_size = (N + block_size - 1) // block_size

    for k in range(K):
        # Upload platform position for this pulse
        d_plat = cp.asarray(plat_pos_np[k, :].astype(np.float64))

        # Allocate output on GPU (zeroed)
        d_raw_real = cp.zeros(Nr, dtype=cp.float64)
        d_raw_imag = cp.zeros(Nr, dtype=cp.float64)

        # Launch kernel
        kernel((grid_size,), (block_size,),
               (d_scat_pos, d_rcs, d_plat,
                np.float64(tau0), np.float64(dtau), np.int32(Nr),
                np.float64(fc), np.float64(bandwidth), np.int32(hw), np.int32(N),
                d_raw_real, d_raw_imag))

        # Copy result back
        raw[k, :] = d_raw_real.get() + 1j * d_raw_imag.get()

    return raw.astype(np.complex64), tau_axis_np


def generate_raw_echo_gpu_batched(scat_pos_np, effective_rcs_np, plat_pos_np,
                                  fc, bandwidth, Nr, tau_axis_np, sinc_halfwidth=8):
    """GPU-accelerated raw echo with CUDA streams for pulse batching.

    Uses multiple CUDA streams to overlap kernel execution and data transfer.
    """
    import cupy as cp

    K = plat_pos_np.shape[0]
    N = scat_pos_np.shape[0]
    hw = sinc_halfwidth

    tau0 = float(tau_axis_np[0])
    dtau = float(tau_axis_np[1] - tau_axis_np[0]) if Nr > 1 else 1.0

    kernel = cp.RawKernel(_RAW_ECHO_KERNEL_CODE, 'raw_echo_kernel')

    # Upload scatterer data (resident on GPU for all pulses)
    d_scat_pos = cp.asarray(scat_pos_np.astype(np.float64))
    d_rcs = cp.asarray(effective_rcs_np.astype(np.float64))

    # Pre-allocate per-stream output buffers
    n_streams = min(4, K)
    streams = [cp.cuda.Stream(non_blocking=True) for _ in range(n_streams)]

    block_size = 256
    grid_size = (N + block_size - 1) // block_size

    # Allocate all GPU output buffers upfront
    d_raw_reals = [cp.zeros(Nr, dtype=cp.float64) for _ in range(n_streams)]
    d_raw_imags = [cp.zeros(Nr, dtype=cp.float64) for _ in range(n_streams)]
    d_plats = [cp.empty(3, dtype=cp.float64) for _ in range(n_streams)]

    raw = np.zeros((K, Nr), dtype=np.complex128)

    for k in range(K):
        s_idx = k % n_streams
        stream = streams[s_idx]

        with stream:
            # Reset output buffers
            d_raw_reals[s_idx].fill(0)
            d_raw_imags[s_idx].fill(0)

            # Upload platform position
            d_plats[s_idx].set(plat_pos_np[k, :].astype(np.float64))

            # Launch kernel
            kernel((grid_size,), (block_size,),
                   (d_scat_pos, d_rcs, d_plats[s_idx],
                    np.float64(tau0), np.float64(dtau), np.int32(Nr),
                    np.float64(fc), np.float64(bandwidth), np.int32(hw), np.int32(N),
                    d_raw_reals[s_idx], d_raw_imags[s_idx]))

        # Synchronize before reading (needed when we wrap around streams)
        if k >= n_streams:
            prev_idx = (k - n_streams) % n_streams
            # Already synced below when we read

        # Read result (sync this stream)
        stream.synchronize()
        raw[k, :] = d_raw_reals[s_idx].get() + 1j * d_raw_imags[s_idx].get()

    return raw.astype(np.complex64), tau_axis_np


# --- Spotlight CUDA kernel with beam gain ---

_RAW_ECHO_SPOTLIGHT_KERNEL_CODE = r'''
extern "C" __global__
void raw_echo_spotlight_kernel(
    const double* __restrict__ scat_pos,   // [N, 3]
    const double* __restrict__ rcs,        // [N]
    const double* __restrict__ plat_pos,   // [3]
    const double* __restrict__ look_vec,   // [3] unit boresight vector
    const double tau0,
    const double dtau,
    const int Nr,
    const double fc,
    const double bandwidth,
    const int hw,
    const int N,
    const double beam_sigma,               // Gaussian beam sigma [rad]
    double* __restrict__ raw_real,
    double* __restrict__ raw_imag
) {
    const double C_val = 299792458.0;
    const double PI = 3.14159265358979323846;

    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;

    double sx = scat_pos[i * 3 + 0];
    double sy = scat_pos[i * 3 + 1];
    double sz = scat_pos[i * 3 + 2];

    double dx = sx - plat_pos[0];
    double dy = sy - plat_pos[1];
    double dz = sz - plat_pos[2];
    double R = sqrt(dx * dx + dy * dy + dz * dz);

    if (R < 1e-10) return;

    // Direction to scatterer (unit vector)
    double inv_R = 1.0 / R;
    double dir_x = dx * inv_R;
    double dir_y = dy * inv_R;
    double dir_z = dz * inv_R;

    // Off-boresight angle
    double cos_theta = dir_x * look_vec[0] + dir_y * look_vec[1] + dir_z * look_vec[2];
    if (cos_theta > 1.0) cos_theta = 1.0;
    if (cos_theta < -1.0) cos_theta = -1.0;
    double theta_off = acos(cos_theta);

    // Gaussian beam gain: G = exp(-theta^2 / (2*sigma^2))
    double gain = exp(-theta_off * theta_off / (2.0 * beam_sigma * beam_sigma));

    // Two-way delay
    double tau = 2.0 * R / C_val;

    // Phase
    double phase = -4.0 * PI * fc * R / C_val;
    double amp_r = rcs[i] * gain * cos(phase);
    double amp_i = rcs[i] * gain * sin(phase);

    // Sinc accumulation
    double idx_float = (tau - tau0) / dtau;
    int idx_center = (int)round(idx_float);

    for (int off = -hw; off <= hw; off++) {
        int idx = idx_center + off;
        if (idx < 0 || idx >= Nr) continue;

        double tau_bin = tau0 + idx * dtau;
        double arg = bandwidth * (tau_bin - tau);

        double sinc_val;
        if (fabs(arg) < 1e-12) {
            sinc_val = 1.0;
        } else {
            double pi_arg = PI * arg;
            sinc_val = sin(pi_arg) / pi_arg;
        }

        atomicAdd(&raw_real[idx], amp_r * sinc_val);
        atomicAdd(&raw_imag[idx], amp_i * sinc_val);
    }
}
'''


# --- 2D Raw Echo Kernel (M1-a: scatterer × pulse parallelism) ---

_RAW_ECHO_2D_KERNEL_CODE = r'''
extern "C" __global__
void raw_echo_2d_kernel(
    const double* __restrict__ scat_pos,   // [N, 3] scatterer positions
    const double* __restrict__ rcs,        // [N] effective RCS
    const double* __restrict__ plat_pos,   // [K, 3] ALL platform positions
    const double tau0,
    const double dtau,
    const int Nr,
    const double fc,
    const double bandwidth,
    const int hw,
    const int N,
    const int K,
    double* __restrict__ raw_real,         // [K * Nr] output real
    double* __restrict__ raw_imag          // [K * Nr] output imag
) {
    const double C_val = 299792458.0;
    const double PI = 3.14159265358979323846;

    int i = blockIdx.x * blockDim.x + threadIdx.x;  // scatterer index
    int k = blockIdx.y;                              // pulse index

    if (i >= N || k >= K) return;

    // Scatterer position
    double sx = scat_pos[i * 3 + 0];
    double sy = scat_pos[i * 3 + 1];
    double sz = scat_pos[i * 3 + 2];

    // Platform position for this pulse
    double px = plat_pos[k * 3 + 0];
    double py = plat_pos[k * 3 + 1];
    double pz = plat_pos[k * 3 + 2];

    double dx = sx - px;
    double dy = sy - py;
    double dz = sz - pz;
    double R = sqrt(dx * dx + dy * dy + dz * dz);

    double tau = 2.0 * R / C_val;
    double phase = -4.0 * PI * fc * R / C_val;
    double amp_r = rcs[i] * cos(phase);
    double amp_i = rcs[i] * sin(phase);

    double idx_float = (tau - tau0) / dtau;
    int idx_center = (int)round(idx_float);

    // Output row offset for pulse k
    int row_offset = k * Nr;

    for (int off = -hw; off <= hw; off++) {
        int idx = idx_center + off;
        if (idx < 0 || idx >= Nr) continue;

        double tau_bin = tau0 + idx * dtau;
        double arg = bandwidth * (tau_bin - tau);

        double sinc_val;
        if (fabs(arg) < 1e-12) {
            sinc_val = 1.0;
        } else {
            double pi_arg = PI * arg;
            sinc_val = sin(pi_arg) / pi_arg;
        }

        atomicAdd(&raw_real[row_offset + idx], amp_r * sinc_val);
        atomicAdd(&raw_imag[row_offset + idx], amp_i * sinc_val);
    }
}
'''


def _select_kernel_strategy(N, K, Nr, vram_gb):
    """Select optimal kernel strategy based on problem size and VRAM.

    Returns:
        str: '2d' (single 2D kernel launch) or '1d' (per-pulse loop fallback)
    """
    # 2D kernel VRAM: scat_pos(N*3*8) + rcs(N*8) + plat_pos(K*3*8) + output(K*Nr*16)
    vram_bytes = N * 3 * 8 + N * 8 + K * 3 * 8 + K * Nr * 16 + 64 * 1024 * 1024  # 64MB overhead
    if vram_bytes < vram_gb * 0.8e9:
        return '2d'
    return '1d'


def generate_raw_echo_gpu_2d(scat_pos_np, effective_rcs_np, plat_pos_np,
                              fc, bandwidth, Nr, tau_axis_np, sinc_halfwidth=8):
    """GPU-accelerated raw echo using 2D kernel (all pulses in single launch).

    Eliminates per-pulse host loop by using 2D grid (scatterers x pulses).
    Falls back to per-pulse kernel if VRAM is insufficient.

    Returns:
        raw: [K, Nr] complex64 numpy array
        tau_axis: [Nr] float64 numpy array
    """
    import cupy as cp
    from ...cuda.gpu_backend import get_free_vram_gb

    K = plat_pos_np.shape[0]
    N = scat_pos_np.shape[0]
    hw = sinc_halfwidth

    tau0 = float(tau_axis_np[0])
    dtau = float(tau_axis_np[1] - tau_axis_np[0]) if Nr > 1 else 1.0

    # Check if 2D kernel fits in VRAM
    free_vram = get_free_vram_gb()
    strategy = _select_kernel_strategy(N, K, Nr, free_vram)

    if strategy != '2d':
        logger.info("2D kernel: VRAM insufficient, falling back to per-pulse kernel")
        return generate_raw_echo_gpu(scat_pos_np, effective_rcs_np, plat_pos_np,
                                     fc, bandwidth, Nr, tau_axis_np, sinc_halfwidth)

    kernel = cp.RawKernel(_RAW_ECHO_2D_KERNEL_CODE, 'raw_echo_2d_kernel')

    # Upload ALL data to GPU at once
    d_scat_pos = cp.asarray(scat_pos_np.astype(np.float64))
    d_rcs = cp.asarray(effective_rcs_np.astype(np.float64))
    d_plat_pos = cp.asarray(plat_pos_np.astype(np.float64))

    # Allocate output for all pulses at once
    d_raw_real = cp.zeros(K * Nr, dtype=cp.float64)
    d_raw_imag = cp.zeros(K * Nr, dtype=cp.float64)

    # 2D grid: x=scatterers, y=pulses
    block_size = 256
    grid_x = (N + block_size - 1) // block_size
    grid_y = K

    kernel((grid_x, grid_y), (block_size,),
           (d_scat_pos, d_rcs, d_plat_pos,
            np.float64(tau0), np.float64(dtau), np.int32(Nr),
            np.float64(fc), np.float64(bandwidth), np.int32(hw),
            np.int32(N), np.int32(K),
            d_raw_real, d_raw_imag))

    # Transfer result back
    raw_real = d_raw_real.get().reshape(K, Nr)
    raw_imag = d_raw_imag.get().reshape(K, Nr)
    raw = (raw_real + 1j * raw_imag).astype(np.complex64)

    return raw, tau_axis_np


def generate_raw_echo_spotlight_gpu(scat_pos_np, effective_rcs_np, plat_pos_np,
                                     look_vectors_np, fc, bandwidth, Nr,
                                     tau_axis_np, sinc_halfwidth,
                                     beamwidth_az_rad, beamwidth_el_rad):
    """GPU-accelerated spotlight raw echo generation with beam gain.

    Args:
        scat_pos_np: [N, 3] float64
        effective_rcs_np: [N] float64
        plat_pos_np: [K, 3] float64
        look_vectors_np: [K, 3] float64 unit boresight vectors
        fc, bandwidth: radar parameters
        Nr: number of range bins
        tau_axis_np: [Nr] float64
        sinc_halfwidth: int
        beamwidth_az_rad: float, 3-dB beamwidth in azimuth [rad]
        beamwidth_el_rad: float, 3-dB beamwidth in elevation [rad]

    Returns:
        raw: [K, Nr] complex64
        tau_axis: [Nr] float64
    """
    import cupy as cp

    K = plat_pos_np.shape[0]
    N = scat_pos_np.shape[0]
    hw = sinc_halfwidth

    tau0 = float(tau_axis_np[0])
    dtau = float(tau_axis_np[1] - tau_axis_np[0]) if Nr > 1 else 1.0

    # Beam sigma from 3-dB beamwidth
    beamwidth = min(beamwidth_az_rad, beamwidth_el_rad)
    beam_sigma = beamwidth / (2.0 * np.sqrt(2.0 * np.log(2.0)))

    kernel = cp.RawKernel(_RAW_ECHO_SPOTLIGHT_KERNEL_CODE,
                           'raw_echo_spotlight_kernel')

    d_scat_pos = cp.asarray(scat_pos_np.astype(np.float64))
    d_rcs = cp.asarray(effective_rcs_np.astype(np.float64))

    raw = np.zeros((K, Nr), dtype=np.complex128)

    block_size = 256
    grid_size = (N + block_size - 1) // block_size

    for k in range(K):
        d_plat = cp.asarray(plat_pos_np[k, :].astype(np.float64))
        d_look = cp.asarray(look_vectors_np[k, :].astype(np.float64))

        d_raw_real = cp.zeros(Nr, dtype=cp.float64)
        d_raw_imag = cp.zeros(Nr, dtype=cp.float64)

        kernel((grid_size,), (block_size,),
               (d_scat_pos, d_rcs, d_plat, d_look,
                np.float64(tau0), np.float64(dtau), np.int32(Nr),
                np.float64(fc), np.float64(bandwidth), np.int32(hw), np.int32(N),
                np.float64(beam_sigma),
                d_raw_real, d_raw_imag))

        raw[k, :] = d_raw_real.get() + 1j * d_raw_imag.get()

    return raw.astype(np.complex64), tau_axis_np


# --- Stripmap Azimuth-Only Beam Kernel (2D: scatterers × pulses) ---

_RAW_ECHO_STRIPMAP_AZ_BEAM_KERNEL_CODE = r'''
extern "C" __global__
void raw_echo_stripmap_az_beam_kernel(
    const double* __restrict__ scat_pos,   // [N, 3]
    const double* __restrict__ rcs,        // [N]
    const double* __restrict__ plat_pos,   // [K, 3]
    const double* __restrict__ flight_dir, // [3] unit flight direction (constant)
    const double tau0,
    const double dtau,
    const int Nr,
    const double fc,
    const double bandwidth,
    const int hw,
    const int N,
    const int K,
    const double beam_sigma_az,            // azimuth-only beam sigma [rad]
    double* __restrict__ raw_real,         // [K * Nr]
    double* __restrict__ raw_imag          // [K * Nr]
) {
    const double C_val = 299792458.0;
    const double PI = 3.14159265358979323846;

    int i = blockIdx.x * blockDim.x + threadIdx.x;  // scatterer index
    int k = blockIdx.y;                              // pulse index

    if (i >= N || k >= K) return;

    double sx = scat_pos[i * 3 + 0];
    double sy = scat_pos[i * 3 + 1];
    double sz = scat_pos[i * 3 + 2];

    double px = plat_pos[k * 3 + 0];
    double py = plat_pos[k * 3 + 1];
    double pz = plat_pos[k * 3 + 2];

    double dx = sx - px;
    double dy = sy - py;
    double dz = sz - pz;
    double R = sqrt(dx * dx + dy * dy + dz * dz);

    if (R < 1e-10) return;

    // Direction to scatterer (unit vector)
    double inv_R = 1.0 / R;
    double dir_x = dx * inv_R;
    double dir_y = dy * inv_R;
    double dir_z = dz * inv_R;

    // Azimuth off-boresight angle: projection onto flight direction
    // sin(theta_az) = dot(scat_dir, flight_dir)
    double fd_x = flight_dir[0];
    double fd_y = flight_dir[1];
    double fd_z = flight_dir[2];
    double sin_theta_az = dir_x * fd_x + dir_y * fd_y + dir_z * fd_z;
    if (sin_theta_az > 1.0) sin_theta_az = 1.0;
    if (sin_theta_az < -1.0) sin_theta_az = -1.0;
    double theta_az = asin(sin_theta_az);

    // Azimuth-only Gaussian beam gain
    double gain = exp(-theta_az * theta_az / (2.0 * beam_sigma_az * beam_sigma_az));

    // Skip negligible contributions
    if (gain < 1e-6) return;

    double tau = 2.0 * R / C_val;
    double phase = -4.0 * PI * fc * R / C_val;
    double amp_r = rcs[i] * gain * cos(phase);
    double amp_i = rcs[i] * gain * sin(phase);

    double idx_float = (tau - tau0) / dtau;
    int idx_center = (int)round(idx_float);

    int row_offset = k * Nr;

    for (int off = -hw; off <= hw; off++) {
        int idx = idx_center + off;
        if (idx < 0 || idx >= Nr) continue;

        double tau_bin = tau0 + idx * dtau;
        double arg = bandwidth * (tau_bin - tau);

        double sinc_val;
        if (fabs(arg) < 1e-12) {
            sinc_val = 1.0;
        } else {
            double pi_arg = PI * arg;
            sinc_val = sin(pi_arg) / pi_arg;
        }

        atomicAdd(&raw_real[row_offset + idx], amp_r * sinc_val);
        atomicAdd(&raw_imag[row_offset + idx], amp_i * sinc_val);
    }
}
'''


def generate_raw_echo_stripmap_beam_gpu(scat_pos_np, effective_rcs_np, plat_pos_np,
                                         flight_dir_np, fc, bandwidth, Nr,
                                         tau_axis_np, sinc_halfwidth,
                                         beamwidth_az_rad):
    """GPU-accelerated stripmap raw echo with azimuth-only beam gain.

    Uses 2D kernel (scatterers x pulses) with azimuth-only Gaussian beam.
    The beam only filters in the along-track (azimuth) direction, leaving
    the cross-track (elevation/range) direction unconstrained — matching
    real stripmap SAR antenna patterns.

    Falls back to per-pulse kernel if VRAM is insufficient.
    """
    import cupy as cp
    from ...cuda.gpu_backend import get_free_vram_gb

    K = plat_pos_np.shape[0]
    N = scat_pos_np.shape[0]
    hw = sinc_halfwidth

    tau0 = float(tau_axis_np[0])
    dtau = float(tau_axis_np[1] - tau_axis_np[0]) if Nr > 1 else 1.0

    beam_sigma_az = beamwidth_az_rad / (2.0 * np.sqrt(2.0 * np.log(2.0)))

    # Check VRAM
    free_vram = get_free_vram_gb()
    vram_needed = (N * 3 * 8 + N * 8 + K * 3 * 8 + 3 * 8 +
                   K * Nr * 16 + 64 * 1024 * 1024) / 1e9
    if vram_needed > free_vram * 0.8:
        logger.info("Stripmap beam kernel: VRAM insufficient, falling back to per-pulse")
        return _generate_stripmap_beam_gpu_perpulse(
            scat_pos_np, effective_rcs_np, plat_pos_np,
            flight_dir_np, fc, bandwidth, Nr, tau_axis_np,
            sinc_halfwidth, beamwidth_az_rad)

    kernel = cp.RawKernel(_RAW_ECHO_STRIPMAP_AZ_BEAM_KERNEL_CODE,
                           'raw_echo_stripmap_az_beam_kernel')

    d_scat_pos = cp.asarray(scat_pos_np.astype(np.float64))
    d_rcs = cp.asarray(effective_rcs_np.astype(np.float64))
    d_plat_pos = cp.asarray(plat_pos_np.astype(np.float64))
    d_flight_dir = cp.asarray(flight_dir_np.astype(np.float64))

    d_raw_real = cp.zeros(K * Nr, dtype=cp.float64)
    d_raw_imag = cp.zeros(K * Nr, dtype=cp.float64)

    block_size = 256
    grid_x = (N + block_size - 1) // block_size
    grid_y = K

    kernel((grid_x, grid_y), (block_size,),
           (d_scat_pos, d_rcs, d_plat_pos, d_flight_dir,
            np.float64(tau0), np.float64(dtau), np.int32(Nr),
            np.float64(fc), np.float64(bandwidth), np.int32(hw),
            np.int32(N), np.int32(K), np.float64(beam_sigma_az),
            d_raw_real, d_raw_imag))

    raw_real = d_raw_real.get().reshape(K, Nr)
    raw_imag = d_raw_imag.get().reshape(K, Nr)
    raw = (raw_real + 1j * raw_imag).astype(np.complex64)

    return raw, tau_axis_np


def _generate_stripmap_beam_gpu_perpulse(scat_pos_np, effective_rcs_np, plat_pos_np,
                                          flight_dir_np, fc, bandwidth, Nr,
                                          tau_axis_np, sinc_halfwidth,
                                          beamwidth_az_rad):
    """Per-pulse fallback for stripmap beam when VRAM is insufficient."""
    import cupy as cp

    K = plat_pos_np.shape[0]
    N = scat_pos_np.shape[0]
    hw = sinc_halfwidth

    tau0 = float(tau_axis_np[0])
    dtau = float(tau_axis_np[1] - tau_axis_np[0]) if Nr > 1 else 1.0

    beam_sigma_az = beamwidth_az_rad / (2.0 * np.sqrt(2.0 * np.log(2.0)))

    kernel = cp.RawKernel(_RAW_ECHO_STRIPMAP_AZ_BEAM_KERNEL_CODE,
                           'raw_echo_stripmap_az_beam_kernel')

    d_scat_pos = cp.asarray(scat_pos_np.astype(np.float64))
    d_rcs = cp.asarray(effective_rcs_np.astype(np.float64))
    d_flight_dir = cp.asarray(flight_dir_np.astype(np.float64))

    raw = np.zeros((K, Nr), dtype=np.complex128)

    block_size = 256
    grid_x = (N + block_size - 1) // block_size

    for k in range(K):
        d_plat = cp.asarray(plat_pos_np[k:k+1, :].astype(np.float64))
        d_raw_real = cp.zeros(Nr, dtype=cp.float64)
        d_raw_imag = cp.zeros(Nr, dtype=cp.float64)

        kernel((grid_x, 1), (block_size,),
               (d_scat_pos, d_rcs, d_plat, d_flight_dir,
                np.float64(tau0), np.float64(dtau), np.int32(Nr),
                np.float64(fc), np.float64(bandwidth), np.int32(hw),
                np.int32(N), np.int32(1), np.float64(beam_sigma_az),
                d_raw_real, d_raw_imag))

        raw[k, :] = d_raw_real.get() + 1j * d_raw_imag.get()

    return raw.astype(np.complex64), tau_axis_np


# --- 2D Raw Echo Kernel with Beam Gain (sub-aperture streaming) ---

_RAW_ECHO_2D_BEAM_KERNEL_CODE = r'''
extern "C" __global__
void raw_echo_2d_beam_kernel(
    const double* __restrict__ scat_pos,   // [N, 3]
    const double* __restrict__ rcs,        // [N]
    const double* __restrict__ plat_pos,   // [K, 3]
    const double* __restrict__ look_vecs,  // [K, 3] per-pulse look vectors
    const double tau0,
    const double dtau,
    const int Nr,
    const double fc,
    const double bandwidth,
    const int hw,
    const int N,
    const int K,
    const double beam_sigma,
    double* __restrict__ raw_real,         // [K * Nr]
    double* __restrict__ raw_imag          // [K * Nr]
) {
    const double C_val = 299792458.0;
    const double PI = 3.14159265358979323846;

    int i = blockIdx.x * blockDim.x + threadIdx.x;  // scatterer index
    int k = blockIdx.y;                              // pulse index

    if (i >= N || k >= K) return;

    double sx = scat_pos[i * 3 + 0];
    double sy = scat_pos[i * 3 + 1];
    double sz = scat_pos[i * 3 + 2];

    double px = plat_pos[k * 3 + 0];
    double py = plat_pos[k * 3 + 1];
    double pz = plat_pos[k * 3 + 2];

    double dx = sx - px;
    double dy = sy - py;
    double dz = sz - pz;
    double R = sqrt(dx * dx + dy * dy + dz * dz);

    if (R < 1e-10) return;

    // Direction to scatterer (unit vector)
    double inv_R = 1.0 / R;
    double dir_x = dx * inv_R;
    double dir_y = dy * inv_R;
    double dir_z = dz * inv_R;

    // Beam gain: off-boresight angle
    double lx = look_vecs[k * 3 + 0];
    double ly = look_vecs[k * 3 + 1];
    double lz = look_vecs[k * 3 + 2];
    double cos_theta = dir_x * lx + dir_y * ly + dir_z * lz;
    if (cos_theta > 1.0) cos_theta = 1.0;
    if (cos_theta < -1.0) cos_theta = -1.0;
    double theta_off = acos(cos_theta);
    double gain = exp(-theta_off * theta_off / (2.0 * beam_sigma * beam_sigma));

    // Skip negligible contributions (beam cutoff)
    if (gain < 1e-6) return;

    double tau = 2.0 * R / C_val;
    double phase = -4.0 * PI * fc * R / C_val;
    double amp_r = rcs[i] * gain * cos(phase);
    double amp_i = rcs[i] * gain * sin(phase);

    double idx_float = (tau - tau0) / dtau;
    int idx_center = (int)round(idx_float);

    int row_offset = k * Nr;

    for (int off = -hw; off <= hw; off++) {
        int idx = idx_center + off;
        if (idx < 0 || idx >= Nr) continue;

        double tau_bin = tau0 + idx * dtau;
        double arg = bandwidth * (tau_bin - tau);

        double sinc_val;
        if (fabs(arg) < 1e-12) {
            sinc_val = 1.0;
        } else {
            double pi_arg = PI * arg;
            sinc_val = sin(pi_arg) / pi_arg;
        }

        atomicAdd(&raw_real[row_offset + idx], amp_r * sinc_val);
        atomicAdd(&raw_imag[row_offset + idx], amp_i * sinc_val);
    }
}
'''


def generate_raw_echo_gpu_2d_beam(scat_pos_np, effective_rcs_np, plat_pos_np,
                                   look_vectors_np, fc, bandwidth, Nr,
                                   tau_axis_np, sinc_halfwidth,
                                   beamwidth_az_rad, beamwidth_el_rad):
    """GPU-accelerated raw echo with beam gain using 2D kernel.

    Single kernel launch for all scatterers x pulses.
    Much faster than per-pulse kernel for sub-aperture processing.
    Falls back to per-pulse kernel if VRAM is insufficient.

    Args:
        scat_pos_np: [N, 3] float64
        effective_rcs_np: [N] float64
        plat_pos_np: [K, 3] float64
        look_vectors_np: [K, 3] float64
        fc, bandwidth: radar parameters
        Nr: number of range bins
        tau_axis_np: [Nr] float64
        sinc_halfwidth: int
        beamwidth_az_rad: float
        beamwidth_el_rad: float

    Returns:
        raw: [K, Nr] complex64
        tau_axis: [Nr] float64
    """
    import cupy as cp
    from ...cuda.gpu_backend import get_free_vram_gb

    K = plat_pos_np.shape[0]
    N = scat_pos_np.shape[0]
    hw = sinc_halfwidth

    tau0 = float(tau_axis_np[0])
    dtau = float(tau_axis_np[1] - tau_axis_np[0]) if Nr > 1 else 1.0

    beamwidth = min(beamwidth_az_rad, beamwidth_el_rad)
    beam_sigma = beamwidth / (2.0 * np.sqrt(2.0 * np.log(2.0)))

    # Check VRAM: output needs K*Nr*16 bytes
    free_vram = get_free_vram_gb()
    vram_needed = (N * 3 * 8 + N * 8 + K * 3 * 8 + K * 3 * 8 +
                   K * Nr * 16 + 64 * 1024 * 1024) / 1e9
    if vram_needed > free_vram * 0.8:
        logger.info("2D beam kernel: VRAM insufficient, falling back to per-pulse")
        return generate_raw_echo_spotlight_gpu(
            scat_pos_np, effective_rcs_np, plat_pos_np,
            look_vectors_np, fc, bandwidth, Nr, tau_axis_np,
            sinc_halfwidth, beamwidth_az_rad, beamwidth_el_rad)

    kernel = cp.RawKernel(_RAW_ECHO_2D_BEAM_KERNEL_CODE, 'raw_echo_2d_beam_kernel')

    d_scat_pos = cp.asarray(scat_pos_np.astype(np.float64))
    d_rcs = cp.asarray(effective_rcs_np.astype(np.float64))
    d_plat_pos = cp.asarray(plat_pos_np.astype(np.float64))
    d_look_vecs = cp.asarray(look_vectors_np.astype(np.float64))

    d_raw_real = cp.zeros(K * Nr, dtype=cp.float64)
    d_raw_imag = cp.zeros(K * Nr, dtype=cp.float64)

    block_size = 256
    grid_x = (N + block_size - 1) // block_size
    grid_y = K

    kernel((grid_x, grid_y), (block_size,),
           (d_scat_pos, d_rcs, d_plat_pos, d_look_vecs,
            np.float64(tau0), np.float64(dtau), np.int32(Nr),
            np.float64(fc), np.float64(bandwidth), np.int32(hw),
            np.int32(N), np.int32(K), np.float64(beam_sigma),
            d_raw_real, d_raw_imag))

    raw_real = d_raw_real.get().reshape(K, Nr)
    raw_imag = d_raw_imag.get().reshape(K, Nr)
    raw = (raw_real + 1j * raw_imag).astype(np.complex64)

    return raw, tau_axis_np
