"""GPU-accelerated scene processing kernels.

Covers:
- dem_to_triangles (vectorized triangle index generation)
- compute_triangle_normals_and_areas
- facet_brdf_scatterers (BRDF computation)
- compute_layover_flag
- apply_power_normalization
- add_speckle
- texture_to_rcs (Sobel + RCS mapping)
"""
import numpy as np
import logging

logger = logging.getLogger(__name__)


def dem_to_triangles_gpu(x_axis_np, y_axis_np, dem_np):
    """GPU-accelerated DEM to triangle mesh conversion.

    Vectorizes the (Ny-1)*(Nx-1) double loop on GPU.

    Returns:
        vertices: [Nv, 3] float64 numpy
        triangles: [Nt, 3] int32 numpy
        centroids: [Nt, 3] float64 numpy
    """
    import cupy as cp

    Ny, Nx = dem_np.shape

    # Vertices (same as CPU - meshgrid is fast)
    xx, yy = np.meshgrid(x_axis_np, y_axis_np)
    vertices = np.column_stack([xx.ravel(), yy.ravel(), dem_np.ravel()])

    # Vectorized triangle index generation on GPU
    iy = cp.arange(Ny - 1, dtype=cp.int32)
    ix = cp.arange(Nx - 1, dtype=cp.int32)
    iy_grid, ix_grid = cp.meshgrid(iy, ix, indexing='ij')
    iy_flat = iy_grid.ravel()
    ix_flat = ix_grid.ravel()

    i00 = iy_flat * Nx + ix_flat
    i10 = iy_flat * Nx + (ix_flat + 1)
    i01 = (iy_flat + 1) * Nx + ix_flat
    i11 = (iy_flat + 1) * Nx + (ix_flat + 1)

    # Two triangles per cell
    Nc = (Ny - 1) * (Nx - 1)
    tri1 = cp.stack([i00, i10, i01], axis=1)  # [Nc, 3]
    tri2 = cp.stack([i10, i11, i01], axis=1)  # [Nc, 3]

    triangles_gpu = cp.concatenate([tri1, tri2], axis=0)  # [2*Nc, 3]
    triangles = triangles_gpu.get().astype(np.int32)

    # Centroids
    v0 = vertices[triangles[:, 0]]
    v1 = vertices[triangles[:, 1]]
    v2 = vertices[triangles[:, 2]]
    centroids = (v0 + v1 + v2) / 3.0

    return vertices, triangles, centroids


def compute_normals_and_areas_gpu(vertices_np, triangles_np):
    """GPU-accelerated triangle normals and areas.

    Returns:
        normals: [Nt, 3] float32 numpy
        areas: [Nt] float32 numpy
    """
    import cupy as cp

    d_verts = cp.asarray(vertices_np.astype(np.float64))
    d_tris = cp.asarray(triangles_np.astype(np.int32))

    v0 = d_verts[d_tris[:, 0]]
    v1 = d_verts[d_tris[:, 1]]
    v2 = d_verts[d_tris[:, 2]]

    edge1 = v1 - v0
    edge2 = v2 - v0
    cross = cp.cross(edge1, edge2)
    norms = cp.linalg.norm(cross, axis=1, keepdims=True)
    norms = cp.maximum(norms, 1e-12)
    normals = cross / norms
    areas = (norms.ravel() / 2.0)

    # Ensure normals point up (positive z)
    flip = normals[:, 2] < 0
    normals[flip] *= -1

    return normals.get().astype(np.float32), areas.get().astype(np.float32)


def facet_brdf_scatterers_gpu(centroids_np, normals_np, areas_np,
                              platform_pos_np,
                              alpha=0.7, beta=0.3, p=10.0):
    """GPU-accelerated BRDF RCS computation.

    Returns:
        sigma: [Nt] float32 numpy (RCS values)
    """
    import cupy as cp

    d_centroids = cp.asarray(centroids_np.astype(np.float64))
    d_normals = cp.asarray(normals_np.astype(np.float64))
    d_areas = cp.asarray(areas_np.astype(np.float64))
    d_plat = cp.asarray(platform_pos_np.astype(np.float64))

    # Incidence vector
    inc_vec = d_plat[cp.newaxis, :] - d_centroids  # [Nt, 3]
    inc_dist = cp.linalg.norm(inc_vec, axis=1, keepdims=True)
    inc_dist = cp.maximum(inc_dist, 1e-6)
    inc_hat = inc_vec / inc_dist

    # Incidence angle
    cos_theta = cp.sum(d_normals * inc_hat, axis=1)
    cos_theta = cp.clip(cos_theta, 0.0, 1.0)

    # Specular direction
    s_hat = 2 * cos_theta[:, cp.newaxis] * d_normals - inc_hat

    # For monostatic radar
    spec_cos = cp.sum(inc_hat * s_hat, axis=1)
    spec_cos = cp.clip(spec_cos, 0.0, 1.0)

    # BRDF RCS
    sigma = d_areas * (alpha * cos_theta + beta * (spec_cos ** p))
    sigma = cp.maximum(sigma, 0.0)

    return sigma.get().astype(np.float32)


def compute_layover_flag_gpu(scat_pos_np, normals_np, platform_pos_np):
    """GPU-accelerated layover flag computation.

    Returns:
        layover_flag: [N] float32 numpy
    """
    import cupy as cp

    d_scat = cp.asarray(scat_pos_np.astype(np.float64))
    d_normals = cp.asarray(normals_np.astype(np.float64))
    d_plat = cp.asarray(platform_pos_np.astype(np.float64))

    inc_vec = d_plat[cp.newaxis, :] - d_scat
    inc_dist = cp.linalg.norm(inc_vec, axis=1, keepdims=True)
    inc_dist = cp.maximum(inc_dist, 1e-6)
    inc_hat = inc_vec / inc_dist

    cos_inc = cp.sum(d_normals * inc_hat, axis=1)
    cos_inc = cp.clip(cos_inc, -1.0, 1.0)
    incidence_angle = cp.arccos(cp.abs(cos_inc))

    cos_slope = cp.abs(d_normals[:, 2])
    cos_slope = cp.clip(cos_slope, -1.0, 1.0)
    slope_angle = cp.arccos(cos_slope)

    layover_flag = (slope_angle > incidence_angle).astype(cp.float32)

    return layover_flag.get()


def apply_power_normalization_gpu(scat_pos_np, s_rcs_np, platform_pos_np,
                                  exponent=2.0):
    """GPU-accelerated power normalization.

    Returns:
        s_rcs_normalized: [N] float32 numpy
    """
    import cupy as cp

    d_scat = cp.asarray(scat_pos_np.astype(np.float64))
    d_plat = cp.asarray(platform_pos_np.astype(np.float64))
    d_rcs = cp.asarray(s_rcs_np.astype(np.float32))

    ranges = cp.linalg.norm(d_scat - d_plat[cp.newaxis, :], axis=1)
    R_ref = float(cp.median(ranges))

    if R_ref < 1e-3:
        return s_rcs_np.copy()

    gain = (ranges / R_ref) ** exponent
    gain = cp.maximum(gain, 1e-6).astype(cp.float32)

    result = d_rcs * gain
    return result.get()


def add_speckle_gpu(image_np, enl=1.0, seed=None):
    """GPU-accelerated speckle noise generation.

    Returns:
        speckled: [Ny, Nx] complex64 numpy
    """
    import cupy as cp

    Ny, Nx = image_np.shape
    d_image = cp.asarray(image_np)

    if enl <= 0:
        return image_np.copy()

    # CuPy random with seed
    rng = cp.random.RandomState(seed)

    speckle_intensity = rng.gamma(shape=enl, scale=1.0 / enl, size=(Ny, Nx))
    amplitude_factor = cp.sqrt(speckle_intensity).astype(cp.float32)
    phase_noise = rng.uniform(0, 2 * cp.pi, size=(Ny, Nx)).astype(cp.float32)

    speckled = d_image * amplitude_factor * cp.exp(1j * phase_noise)

    return speckled.get().astype(np.complex64)


def texture_to_rcs_gpu(texture_gray_np, rcs_min=0.01, rcs_max=5.0, edge_boost=2.0):
    """GPU-accelerated texture to RCS conversion with Sobel edge detection.

    Returns:
        rcs_map: [Ny, Nx] float32 numpy
    """
    import cupy as cp
    try:
        from cupyx.scipy.ndimage import sobel as gpu_sobel
        use_gpu_sobel = True
    except ImportError:
        use_gpu_sobel = False

    if use_gpu_sobel:
        d_tex = cp.asarray(texture_gray_np.astype(np.float64))
        d_rcs = rcs_min + (rcs_max - rcs_min) * d_tex

        edge_x = gpu_sobel(d_tex, axis=1)
        edge_y = gpu_sobel(d_tex, axis=0)
        edge_mag = cp.sqrt(edge_x**2 + edge_y**2)
        edge_max = float(cp.max(edge_mag))
        if edge_max > 1e-6:
            edge_mag /= edge_max

        d_rcs += edge_boost * edge_mag
        d_rcs = cp.clip(d_rcs, rcs_min, rcs_max * edge_boost).astype(cp.float32)
        return d_rcs.get()
    else:
        # Fallback to CPU scipy
        from scipy.ndimage import sobel
        rcs = rcs_min + (rcs_max - rcs_min) * texture_gray_np
        edge_x = sobel(texture_gray_np, axis=1)
        edge_y = sobel(texture_gray_np, axis=0)
        edge_mag = np.sqrt(edge_x**2 + edge_y**2)
        edge_mag /= max(edge_mag.max(), 1e-6)
        rcs += edge_boost * edge_mag
        rcs = np.clip(rcs, rcs_min, rcs_max * edge_boost).astype(np.float32)
        return rcs
