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
