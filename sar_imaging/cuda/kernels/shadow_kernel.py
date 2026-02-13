"""GPU-accelerated shadow mask computation (UF-20).

Ray-march CUDA kernel: one thread per scatterer, each marches
along ground-projected LOS toward radar checking DEM occlusion.
"""
import numpy as np
import logging

logger = logging.getLogger(__name__)

_SHADOW_KERNEL_CODE = r'''
extern "C" __global__
void shadow_kernel(
    const double* __restrict__ scat_pos,   // [N, 3] scatterer positions
    const double* __restrict__ dir_2d_unit, // [N, 2] unit vector toward radar on ground
    const double* __restrict__ tan_el,      // [N] tan(elevation angle)
    const double* __restrict__ dem,          // [Ny, Nx] DEM heights (row-major)
    const double x_min, const double y_min,
    const double dx, const double dy,
    const int Nx, const int Ny,
    const double step_size,
    const int actual_steps,
    const int N,
    float* __restrict__ vis_mask             // [N] output: 1=visible, 0=shadowed
) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;

    double sx = scat_pos[i * 3 + 0];
    double sy = scat_pos[i * 3 + 1];
    double sz = scat_pos[i * 3 + 2];

    double dux = dir_2d_unit[i * 2 + 0];
    double duy = dir_2d_unit[i * 2 + 1];
    double tel = tan_el[i];

    float visible = 1.0f;

    for (int step_i = 1; step_i < actual_steps; step_i++) {
        double ground_dist = step_i * step_size;

        // Sample position along LOS toward radar
        double sample_x = sx + dux * ground_dist;
        double sample_y = sy + duy * ground_dist;

        // Expected LOS height
        double z_los = sz + ground_dist * tel;

        // Check bounds
        if (sample_x < x_min || sample_x > x_min + (Nx - 1) * dx ||
            sample_y < y_min || sample_y > y_min + (Ny - 1) * dy)
            continue;

        // DEM grid index (nearest neighbor)
        int ix = min(max((int)((sample_x - x_min) / dx + 0.5), 0), Nx - 1);
        int iy = min(max((int)((sample_y - y_min) / dy + 0.5), 0), Ny - 1);

        double dem_h = dem[iy * Nx + ix];

        if (dem_h > z_los + 0.5) {
            visible = 0.0f;
            break;  // Early exit: scatterer is blocked
        }
    }

    vis_mask[i] = visible;
}
'''


def compute_shadow_mask_gpu(scat_pos_np, platform_pos_np,
                            dem_x_np, dem_y_np, dem_np,
                            num_steps=100):
    """GPU-accelerated shadow mask computation.

    Args:
        scat_pos_np: [N, 3] float64 scatterer positions
        platform_pos_np: [3] float64 platform position
        dem_x_np: [Nx] float64 DEM x-axis
        dem_y_np: [Ny] float64 DEM y-axis
        dem_np: [Ny, Nx] float64 DEM heights
        num_steps: max LOS sampling steps

    Returns:
        vis_mask: [N] float32 numpy array (1=visible, 0=shadowed)
    """
    import cupy as cp

    N = scat_pos_np.shape[0]
    Ny, Nx = dem_np.shape
    platform_pos = platform_pos_np.astype(np.float64)

    # Compute direction vectors and elevation angles on CPU (small)
    dir_to_plat = platform_pos[np.newaxis, :] - scat_pos_np  # [N, 3]
    dir_2d = dir_to_plat[:, :2]  # [N, 2]
    dist_2d = np.linalg.norm(dir_2d, axis=1, keepdims=True)
    dist_2d = np.maximum(dist_2d, 1e-6)
    dir_2d_unit = (dir_2d / dist_2d).astype(np.float64)  # [N, 2]

    dz = platform_pos[2] - scat_pos_np[:, 2]
    tan_el = (dz / dist_2d.ravel()).astype(np.float64)  # [N]

    x_min = float(dem_x_np[0])
    y_min = float(dem_y_np[0])
    dx = float(dem_x_np[1] - dem_x_np[0]) if len(dem_x_np) > 1 else 1.0
    dy = float(dem_y_np[1] - dem_y_np[0]) if len(dem_y_np) > 1 else 1.0
    step_size = min(abs(dx), abs(dy))

    x_max = float(dem_x_np[-1])
    y_max = float(dem_y_np[-1])
    dem_diag = np.sqrt((x_max - x_min)**2 + (y_max - y_min)**2)
    max_ground_dist = min(dem_diag, dist_2d.max())
    actual_steps = min(num_steps, int(max_ground_dist / step_size) + 1)
    actual_steps = max(actual_steps, 10)

    # Upload to GPU
    d_scat_pos = cp.asarray(scat_pos_np.astype(np.float64))
    d_dir_2d_unit = cp.asarray(dir_2d_unit)
    d_tan_el = cp.asarray(tan_el)
    d_dem = cp.asarray(dem_np.astype(np.float64))
    d_vis_mask = cp.ones(N, dtype=cp.float32)

    kernel = cp.RawKernel(_SHADOW_KERNEL_CODE, 'shadow_kernel')

    block_size = 256
    grid_size = (N + block_size - 1) // block_size

    kernel((grid_size,), (block_size,),
           (d_scat_pos, d_dir_2d_unit, d_tan_el, d_dem,
            np.float64(x_min), np.float64(y_min),
            np.float64(dx), np.float64(dy),
            np.int32(Nx), np.int32(Ny),
            np.float64(step_size), np.int32(actual_steps), np.int32(N),
            d_vis_mask))

    cp.cuda.Device().synchronize()
    return d_vis_mask.get()
