"""GPU-accelerated backprojection kernel (UF-27).

Fused CUDA kernel: distance + interpolation + phase + accumulation
parallelized over output pixels, with all pulses processed per pixel.
"""
import numpy as np
import logging

logger = logging.getLogger(__name__)

C = 299792458.0

# CuPy RawKernel for fused backprojection
_BP_KERNEL_CODE = r'''
extern "C" __global__
void bp_kernel(
    const float* __restrict__ raw_real,     // [K, Nr] raw echo real part
    const float* __restrict__ raw_imag,     // [K, Nr] raw echo imag part
    const double* __restrict__ plat_pos,    // [K, 3] platform positions
    const float* __restrict__ grid_xyz,     // [M, 3] pixel coordinates
    const double tau_min,                    // range axis start
    const double dtau,                       // range bin spacing
    const int Nr,                            // number of range bins
    const double fc,                         // carrier frequency
    const int K,                             // number of pulses
    const int M,                             // number of pixels
    double* __restrict__ out_real,           // [M] output real
    double* __restrict__ out_imag            // [M] output imag
) {
    const double C_val = 299792458.0;
    const double PI = 3.14159265358979323846;

    int m = blockIdx.x * blockDim.x + threadIdx.x;
    if (m >= M) return;

    // Pixel position
    double px = (double)grid_xyz[m * 3 + 0];
    double py = (double)grid_xyz[m * 3 + 1];
    double pz = (double)grid_xyz[m * 3 + 2];

    double acc_real = 0.0;
    double acc_imag = 0.0;

    for (int k = 0; k < K; k++) {
        // Distance to platform
        double dx = px - plat_pos[k * 3 + 0];
        double dy = py - plat_pos[k * 3 + 1];
        double dz = pz - plat_pos[k * 3 + 2];
        double R = sqrt(dx * dx + dy * dy + dz * dz);

        // Two-way delay to range bin index
        double tau = 2.0 * R / C_val;
        double idx_float = (tau - tau_min) / dtau;
        int idx0 = (int)floor(idx_float);
        double frac = idx_float - (double)idx0;

        if (idx0 < 0 || idx0 >= Nr - 1) continue;

        // Linear interpolation of echo
        int base = k * Nr;
        double echo_r = raw_real[base + idx0] * (1.0 - frac) + raw_real[base + idx0 + 1] * frac;
        double echo_i = raw_imag[base + idx0] * (1.0 - frac) + raw_imag[base + idx0 + 1] * frac;

        // Phase compensation: exp(+j * 4*pi*fc*R/c)
        double phase = 4.0 * PI * fc * R / C_val;
        double cos_p = cos(phase);
        double sin_p = sin(phase);

        // Complex multiply: (echo_r + j*echo_i) * (cos_p + j*sin_p)
        acc_real += echo_r * cos_p - echo_i * sin_p;
        acc_imag += echo_r * sin_p + echo_i * cos_p;
    }

    out_real[m] = acc_real;
    out_imag[m] = acc_imag;
}
'''


def bp_kernel_gpu(raw_np, plat_pos_np, grid_xyz_np,
                  tau_min, dtau, Nr, fc):
    """GPU-accelerated backprojection for all pulses.

    Parallelizes over M output pixels, each pixel processes all K pulses.

    Args:
        raw_np: [K, Nr] complex64 numpy array (raw echo)
        plat_pos_np: [K, 3] float64 numpy array (platform positions)
        grid_xyz_np: [M, 3] float32 numpy array (pixel coordinates)
        tau_min: float, range time axis start
        dtau: float, range bin spacing
        Nr: int, number of range bins
        fc: float, carrier frequency

    Returns:
        result: [M] complex128 numpy array
    """
    import cupy as cp

    K = raw_np.shape[0]
    M = grid_xyz_np.shape[0]

    kernel = cp.RawKernel(_BP_KERNEL_CODE, 'bp_kernel')

    # Split complex raw into real/imag float32 for GPU
    d_raw_real = cp.asarray(raw_np.real.astype(np.float32))
    d_raw_imag = cp.asarray(raw_np.imag.astype(np.float32))
    d_plat_pos = cp.asarray(plat_pos_np.astype(np.float64))
    d_grid_xyz = cp.asarray(grid_xyz_np.astype(np.float32))

    d_out_real = cp.zeros(M, dtype=cp.float64)
    d_out_imag = cp.zeros(M, dtype=cp.float64)

    block_size = 256
    grid_size = (M + block_size - 1) // block_size

    kernel((grid_size,), (block_size,),
           (d_raw_real, d_raw_imag, d_plat_pos, d_grid_xyz,
            np.float64(tau_min), np.float64(dtau), np.int32(Nr),
            np.float64(fc), np.int32(K), np.int32(M),
            d_out_real, d_out_imag))

    cp.cuda.Device().synchronize()

    result = d_out_real.get() + 1j * d_out_imag.get()
    return result


def bp_full_gpu(raw_np, tau_axis_np, plat_pos_np, grid_xyz_np, fc, Ny, Nx):
    """Full backprojection on GPU.

    Args:
        raw_np: [K, Nr] complex array
        tau_axis_np: [Nr] range time axis
        plat_pos_np: [K, 3] platform positions
        grid_xyz_np: [M, 3] grid coordinates
        fc: carrier frequency
        Ny, Nx: output image dimensions

    Returns:
        image: [Ny, Nx] complex64 numpy array
    """
    Nr = len(tau_axis_np)
    tau_min = float(tau_axis_np[0])
    dtau = float(tau_axis_np[-1] - tau_axis_np[0]) / (Nr - 1) if Nr > 1 else 1.0

    result = bp_kernel_gpu(raw_np, plat_pos_np, grid_xyz_np,
                           tau_min, dtau, Nr, fc)

    return result.reshape(Ny, Nx).astype(np.complex64)
