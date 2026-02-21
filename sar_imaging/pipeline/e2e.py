"""E2E Pipeline for Urban SAR Simulator/Imager.

Implements the integration design from 04_integration_design_urban_sar.md.
Stages: Config → Scene → Platform/Raw → Imaging → Metrics → Visual.
"""
import numpy as np
import os
import json
import time
import logging
import yaml
from typing import Dict, Any, Optional

from ..config import load_config, validate_config, _get_nested
from ..data_contracts import RadarMeta, PlatformMeta, Scatterers, BPGrid
from ..scene.synthetic_dem import (
    make_flat_dem, make_slope_dem, make_box_dem, make_wall_dem,
    dem_to_triangles, compute_triangle_normals_and_areas,
)
from ..scene.scatterers import facet_brdf_scatterers, centroid_scatterers, add_point_targets
from ..scene.platform import generate_stripmap_trajectory, generate_spotlight_trajectory
from ..uf.uf20_shadow import compute_shadow_mask, apply_shadow_mask
from ..uf.uf21_layover import compute_layover_flag, apply_layover_flag
from ..uf.uf22_enu import create_bp_grid_from_dem
from ..uf.uf25_power_norm import apply_power_normalization
from ..uf.uf28_raw_echo import generate_raw_echo, generate_raw_echo_spotlight, generate_raw_echo_stripmap_beam
from ..uf.uf27_streaming_bp import backproject_full, backproject_tiled, _get_window
from ..metrics.uf17_metrics import compute_all_metrics
from ..metrics.uf29_visual import run_visual_verification

logger = logging.getLogger(__name__)


def setup_logging(output_dir: str, level: str = 'INFO'):
    """Configure logging to file and console."""
    os.makedirs(output_dir, exist_ok=True)
    log_file = os.path.join(output_dir, 'log.txt')

    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Clear existing handlers
    root.handlers.clear()

    formatter = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(name)s: %(message)s')

    fh = logging.FileHandler(log_file, mode='w')
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(formatter)
    root.addHandler(fh)

    ch = logging.StreamHandler()
    ch.setLevel(getattr(logging, level.upper(), logging.INFO))
    ch.setFormatter(formatter)
    root.addHandler(ch)


def run_pipeline(config_path: str = None, config_override: dict = None) -> Dict[str, Any]:
    """Run the full E2E SAR pipeline.

    Args:
        config_path: Path to YAML config file.
        config_override: Dict to override config values.

    Returns:
        Dict with results: metrics, paths, timing.
    """
    t_pipeline_start = time.time()

    # --- Stage 0: Config Validation ---
    cfg = load_config(config_path)
    if config_override:
        _deep_update(cfg, config_override)
    validate_config(cfg)

    seed = cfg.get('seed', 42)
    np.random.seed(seed)

    run_id = _get_nested(cfg, 'output.run_id') or 'run_001'
    root_dir = _get_nested(cfg, 'output.root_dir') or 'results'
    output_dir = os.path.join(root_dir, run_id)
    os.makedirs(output_dir, exist_ok=True)

    log_level = _get_nested(cfg, 'logging.level') or 'INFO'
    setup_logging(output_dir, log_level)
    logger.info(f"=== Pipeline start: {run_id} ===")
    logger.info(f"Config: seed={seed}, method={_get_nested(cfg, 'imaging.method')}")

    # Save config
    with open(os.path.join(output_dir, 'config.yaml'), 'w') as f:
        yaml.dump(cfg, f, default_flow_style=False)

    # Save meta
    meta = {
        'seed': seed,
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S'),
        'run_id': run_id,
    }
    with open(os.path.join(output_dir, 'meta.json'), 'w') as f:
        json.dump(meta, f, indent=2)

    results = {'run_id': run_id, 'output_dir': output_dir}

    # --- Stage 1: Scene Pre-stage ---
    logger.info("--- Stage 1: Scene Pre-stage ---")
    t_scene_start = time.time()

    scene_cfg = cfg.get('scene', {})
    texture_path = scene_cfg.get('texture_path', None)

    texture_gray = None  # Will be set if real texture is loaded

    if texture_path and os.path.exists(texture_path):
        # *** Real urban data path: load texture TIF ***
        from ..scene.texture_loader import (
            load_texture_tif, texture_to_rcs, texture_to_flat_dem,
        )
        target_spacing = scene_cfg.get('grid_spacing_m', 1.0)
        x_axis, y_axis, texture_gray, dem_spacing = load_texture_tif(
            texture_path, target_spacing_m=target_spacing)

        # Pseudo-DEM from texture brightness
        building_cfg = scene_cfg.get('building_detection', {})
        dem = texture_to_flat_dem(
            x_axis, y_axis, texture_gray,
            base_height=building_cfg.get('base_height_m', 0.0),
            building_height=building_cfg.get('building_height_m', 25.0),
            building_threshold=building_cfg.get('threshold', 0.65),
        )

        # Texture-based RCS map
        rcs_map = texture_to_rcs(texture_gray,
                                  rcs_min=scene_cfg.get('rcs_min', 0.01),
                                  rcs_max=scene_cfg.get('rcs_max', 5.0))

        logger.info(f"Real texture loaded: {texture_path}")
        logger.info(f"  Grid: {len(x_axis)}x{len(y_axis)}, spacing={dem_spacing:.2f}m")
        logger.info(f"  ENU x=[{x_axis[0]:.1f},{x_axis[-1]:.1f}], "
                     f"y=[{y_axis[0]:.1f},{y_axis[-1]:.1f}]")
    else:
        # *** Synthetic DEM path ***
        rcs_map = None
        synthetic_cfg = scene_cfg.get('synthetic', {})
        dem_type = synthetic_cfg.get('type', 'flat')
        dem_size = tuple(synthetic_cfg.get('size', [128, 128]))
        dem_spacing = synthetic_cfg.get('spacing_m', 1.0)

        if dem_type == 'flat':
            x_axis, y_axis, dem = make_flat_dem(size=dem_size, spacing=dem_spacing)
        elif dem_type == 'slope':
            slope_deg = synthetic_cfg.get('slope_deg', 15.0)
            x_axis, y_axis, dem = make_slope_dem(size=dem_size, spacing=dem_spacing,
                                                 slope_deg=slope_deg)
        elif dem_type == 'box':
            box_h = synthetic_cfg.get('box_height_m', 30.0)
            box_w = synthetic_cfg.get('box_width_m', 50.0)
            x_axis, y_axis, dem = make_box_dem(size=dem_size, spacing=dem_spacing,
                                               box_height=box_h, box_width=box_w)
        elif dem_type == 'wall':
            wall_h = synthetic_cfg.get('wall_height_m', 30.0)
            x_axis, y_axis, dem = make_wall_dem(size=dem_size, spacing=dem_spacing,
                                                wall_height=wall_h)
        else:
            raise ValueError(f"Unknown DEM type: {dem_type}")

        logger.info(f"DEM created: {dem_type}, size={dem.shape}, spacing={dem_spacing}m")

    # BP grid from DEM
    bp_grid = create_bp_grid_from_dem(x_axis, y_axis)

    # Generate scatterers
    scatter_cfg = cfg.get('scatter', {})
    model = scatter_cfg.get('model', 'facet_brdf')

    # We need a representative platform position for scattering
    plat_cfg = cfg.get('platform', {})
    altitude = plat_cfg.get('altitude_m', 5000.0)
    look_angle = plat_cfg.get('look_angle_deg', 45.0)
    ground_range = altitude * np.tan(np.radians(look_angle))
    # Approx platform position (side-looking from negative x)
    repr_platform_pos = np.array([-ground_range, 0.0, altitude])

    if model == 'facet_brdf':
        vertices, triangles, centroids = dem_to_triangles(x_axis, y_axis, dem)
        normals, areas = compute_triangle_normals_and_areas(vertices, triangles)
        brdf_cfg = scatter_cfg.get('brdf', {})
        scatterers = facet_brdf_scatterers(
            vertices, triangles, centroids, normals, areas,
            platform_pos=repr_platform_pos,
            alpha=brdf_cfg.get('alpha', 0.7),
            beta=brdf_cfg.get('beta', 0.3),
            p=brdf_cfg.get('p', 10.0),
        )
    else:
        scatterers = centroid_scatterers(x_axis, y_axis, dem)

    # Apply texture-based RCS modulation if rcs_map is available
    if rcs_map is not None:
        from scipy.interpolate import RegularGridInterpolator
        interp = RegularGridInterpolator(
            (y_axis, x_axis), rcs_map.astype(np.float64),
            method='nearest', bounds_error=False, fill_value=0.01)
        pts = np.column_stack([scatterers.sy.astype(np.float64),
                                scatterers.sx.astype(np.float64)])
        rcs_values = interp(pts).astype(np.float32)
        scatterers.s_rcs = scatterers.s_rcs * rcs_values
        logger.info(f"Texture RCS applied: rcs range=[{scatterers.s_rcs.min():.4f}, "
                     f"{scatterers.s_rcs.max():.4f}]")

    # Add point targets
    point_targets = scene_cfg.get('point_targets', [])
    if point_targets:
        scatterers = add_point_targets(scatterers, point_targets)
        logger.info(f"Added {len(point_targets)} point target(s)")

    logger.info(f"Scatterers: N={scatterers.N}, model={model}")

    # Shadow mask & Layover flag (multi-strip for large scenes)
    azimuth_deg_scatter = plat_cfg.get('azimuth_deg', 0.0)
    scatterers = _compute_scatter_effects_multistrip(
        scatterers, x_axis, y_axis, dem, scatter_cfg,
        altitude, ground_range, azimuth_deg_scatter)

    # Power normalization
    if scatter_cfg.get('enable_power_norm', True):
        scatterers = apply_power_normalization(scatterers, repr_platform_pos)

    scatterers.validate()
    t_scene_end = time.time()
    results['scene_time_s'] = t_scene_end - t_scene_start

    # --- Stage 2: Platform & Raw Generation ---
    logger.info("--- Stage 2: Platform & Raw Generation ---")
    t_raw_start = time.time()

    radar_cfg = cfg.get('radar', {})
    radar = RadarMeta(
        fc=radar_cfg.get('fc_hz', 9.65e9),
        bandwidth=radar_cfg.get('bandwidth_hz', 300e6),
        prf=radar_cfg.get('prf_hz', 500.0),
        tp=radar_cfg.get('tp_s', 10e-6),
    )
    radar.validate()

    platform_mode = plat_cfg.get('mode', 'stripmap')
    logger.info(f"Platform mode: {platform_mode}")

    stripmap_cfg = plat_cfg.get('stripmap', {})
    use_subaperture = False
    enable_beam = False

    if platform_mode == 'spotlight':
        spotlight_cfg = plat_cfg.get('spotlight', {})
        target_enu = spotlight_cfg.get('target_enu', [0.0, 0.0, 0.0])
        aperture_time_s = spotlight_cfg.get('aperture_time_s', None)
        platform = generate_spotlight_trajectory(
            altitude=plat_cfg.get('altitude_m', 5000.0),
            velocity=plat_cfg.get('velocity_m_s', 100.0),
            look_angle_deg=plat_cfg.get('look_angle_deg', 45.0),
            azimuth_deg=plat_cfg.get('azimuth_deg', 0.0),
            num_pulses=plat_cfg.get('num_pulses', 256),
            prf=radar.prf,
            target_enu=np.array(target_enu, dtype=np.float64),
            aperture_time_s=aperture_time_s,
        )
        # For spotlight, use mid-aperture position as representative
        k_mid = platform.K // 2
        repr_platform_pos = platform.positions[k_mid, :].copy()
    else:
        # --- Stripmap: auto-aperture for large texture scenes ---
        velocity = plat_cfg.get('velocity_m_s', 100.0)
        azimuth_deg = plat_cfg.get('azimuth_deg', 0.0)
        num_pulses = plat_cfg.get('num_pulses', 256)

        auto_aperture = stripmap_cfg.get('auto_aperture', False)
        enable_beam = stripmap_cfg.get('enable_beam_gain', False)

        if auto_aperture and texture_path:
            num_pulses = _compute_auto_aperture(
                x_axis, y_axis, azimuth_deg, velocity, radar.prf)
            logger.info(f"Auto-aperture: num_pulses={num_pulses} "
                        f"(scene-adaptive)")

        platform = generate_stripmap_trajectory(
            altitude=plat_cfg.get('altitude_m', 5000.0),
            velocity=velocity,
            look_angle_deg=plat_cfg.get('look_angle_deg', 45.0),
            azimuth_deg=azimuth_deg,
            num_pulses=num_pulses,
            prf=radar.prf,
        )

        # Compute flight direction and broadside look vectors for beam gain
        if enable_beam:
            flight_dir = _compute_flight_direction(azimuth_deg)
            look_vectors = _compute_broadside_look_vectors(
                platform, plat_cfg.get('look_angle_deg', 45.0), azimuth_deg)
            platform = PlatformMeta(
                t_k=platform.t_k,
                positions=platform.positions,
                velocities=platform.velocities,
                look_vectors=look_vectors,
            )
            platform.validate()
            use_subaperture = (platform.K > 1024)
            logger.info(f"Stripmap beam gain enabled: beamwidth_az="
                        f"{stripmap_cfg.get('beamwidth_az_deg', 3.0)} deg "
                        f"(azimuth-only), "
                        f"sub-aperture={'yes' if use_subaperture else 'no'}")

    # --- Check tiled mosaic mode ---
    use_tiled_mosaic = False
    if platform_mode == 'stripmap':
        mosaic_cfg = stripmap_cfg.get('tile_mosaic', {})
        if mosaic_cfg.get('enable', False):
            use_tiled_mosaic = True

    # --- Generate raw echo + BP ---
    if use_tiled_mosaic:
        # Tiled mosaic: per-tile trajectory + raw echo + BP, then mosaic
        logger.info("--- Stage 2+3: Tiled Mosaic Processing ---")
        image = _run_tiled_mosaic_pipeline(
            scatterers, bp_grid, radar_cfg, plat_cfg, cfg)

        t_raw_end = time.time()
        results['raw_time_s'] = t_raw_end - t_raw_start
        results['bp_time_s'] = 0.0  # included in raw_time_s for tiled mosaic
        logger.info(f"BP image: shape={image.shape}, dtype={image.dtype}")

    elif use_subaperture:
        # Sub-aperture streaming: interleave raw echo + BP
        bp_cfg = cfg.get('bp', {})
        bp_window = bp_cfg.get('window', 'uniform')
        bp_kaiser_beta = bp_cfg.get('kaiser_beta', 6.0)

        image = _run_subaperture_pipeline(
            scatterers, platform, radar, bp_grid,
            flight_dir=flight_dir,
            beamwidth_az_deg=stripmap_cfg.get('beamwidth_az_deg', 3.0),
            subaperture_pulses=stripmap_cfg.get('subaperture_pulses', 512),
            window=bp_window, kaiser_beta=bp_kaiser_beta,
        )

        t_raw_end = time.time()
        results['raw_time_s'] = t_raw_end - t_raw_start
        results['bp_time_s'] = 0.0  # included in raw_time_s for subaperture
        logger.info(f"BP image: shape={image.shape}, dtype={image.dtype}")
    else:
        # Standard single-pass processing
        if platform_mode == 'spotlight' and spotlight_cfg.get('enable_beam_gain', True):
            raw, tau_axis = generate_raw_echo_spotlight(
                scatterers, platform, radar,
                beamwidth_az_deg=spotlight_cfg.get('beamwidth_az_deg', 3.0),
                beamwidth_el_deg=spotlight_cfg.get('beamwidth_el_deg', 3.0),
            )
        elif platform_mode == 'stripmap' and enable_beam:
            flight_dir = _compute_flight_direction(azimuth_deg)
            raw, tau_axis = generate_raw_echo_stripmap_beam(
                scatterers, platform, radar,
                flight_dir=flight_dir,
                beamwidth_az_deg=stripmap_cfg.get('beamwidth_az_deg', 3.0),
            )
        else:
            raw, tau_axis = generate_raw_echo(scatterers, platform, radar)
        t_raw_end = time.time()
        results['raw_time_s'] = t_raw_end - t_raw_start

        # --- Stage 3: Imaging (BP) ---
        logger.info("--- Stage 3: Imaging (BP) ---")
        t_bp_start = time.time()

        bp_cfg = cfg.get('bp', {})
        bp_window = bp_cfg.get('window', 'uniform')
        bp_kaiser_beta = bp_cfg.get('kaiser_beta', 6.0)
        if bp_cfg.get('enable_streaming', False):
            tile_size = tuple(bp_cfg.get('tile_size', [128, 128]))
            k_batch = bp_cfg.get('k_batch', 64)
            overlap = bp_cfg.get('overlap', 16)
            stitch = bp_cfg.get('stitch_method', 'linear_blend')
            image = backproject_tiled(raw, tau_axis, platform, radar, bp_grid,
                                      tile_size=tile_size, k_batch=k_batch,
                                      overlap=overlap, stitch_method=stitch,
                                      window=bp_window, kaiser_beta=bp_kaiser_beta)
        else:
            image = backproject_full(raw, tau_axis, platform, radar, bp_grid,
                                     window=bp_window, kaiser_beta=bp_kaiser_beta)

        t_bp_end = time.time()
        results['bp_time_s'] = t_bp_end - t_bp_start
        logger.info(f"BP image: shape={image.shape}, dtype={image.dtype}")

    # --- Stage 3.5: Speckle Noise (optional) ---
    speckle_cfg = cfg.get('speckle', {})
    if speckle_cfg.get('enable', False):
        logger.info("--- Stage 3.5: Speckle Noise ---")
        from ..uf.uf31_speckle import add_speckle
        enl = speckle_cfg.get('enl', 1.0)
        speckle_seed = seed + 1000  # derived seed for reproducibility
        # Save clean image first
        np.save(os.path.join(output_dir, 'slc_clean.npy'), image)
        image = add_speckle(image, enl=enl, seed=speckle_seed)

    # --- Stage 4: Metrics & Product ---
    logger.info("--- Stage 4: Metrics & Product ---")
    visual_cfg = cfg.get('visual', {})
    scene_type = visual_cfg.get('scene_type', 'point_target')
    metrics = compute_all_metrics(image, scene_type=scene_type)
    results['metrics'] = metrics

    # Stage timings (UF-32)
    stage_timings = {
        'scene_time_s': results.get('scene_time_s', 0),
        'raw_time_s': results.get('raw_time_s', 0),
        'bp_time_s': results.get('bp_time_s', 0),
    }
    metrics['stage_timings'] = stage_timings

    # Save products
    np.save(os.path.join(output_dir, 'slc.npy'), image)

    # Save intensity PNG
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    intensity = np.abs(image) ** 2
    intensity_db = 10.0 * np.log10(np.maximum(intensity, 1e-30))
    peak_db = np.max(intensity_db)
    fig, ax = plt.subplots(1, 1, figsize=(8, 8))
    ax.imshow(intensity_db - peak_db, cmap='gray', vmin=-40, vmax=0,
              aspect='equal', origin='lower')
    ax.set_title(f'SAR Intensity - {run_id}')
    fig.savefig(os.path.join(output_dir, 'intensity.png'), dpi=150, bbox_inches='tight')
    plt.close(fig)

    # Save metrics
    with open(os.path.join(output_dir, 'metrics.json'), 'w') as f:
        json.dump(metrics, f, indent=2)

    # --- Stage 5: Visual Verification ---
    if visual_cfg.get('enable', True):
        logger.info("--- Stage 5: Visual Verification ---")
        vis_report_dir = os.path.join(output_dir, 'visual_report')

        # Grid scatterer-level masks onto BP grid for visualization
        vis_mask_2d = _grid_scatterer_mask(
            scatterers, scatterers.vis_mask, bp_grid, default_val=1.0)
        layover_2d = _grid_scatterer_mask(
            scatterers, scatterers.layover_flag, bp_grid, default_val=0.0)

        visual_metrics = run_visual_verification(
            image, vis_report_dir,
            scene_type=scene_type,
            vis_mask=vis_mask_2d.ravel() if vis_mask_2d is not None else None,
            layover_flag=layover_2d.ravel() if layover_2d is not None else None,
            bp_grid_shape=(bp_grid.Ny, bp_grid.Nx),
            texture_gray=texture_gray,
        )
        results['visual_metrics'] = visual_metrics

    t_pipeline_end = time.time()
    results['total_time_s'] = t_pipeline_end - t_pipeline_start

    logger.info(f"=== Pipeline complete: {results['total_time_s']:.2f}s ===")
    logger.info(f"Results: {output_dir}")

    return results


def _compute_scatter_effects_multistrip(
        scatterers, x_axis, y_axis, dem, scatter_cfg,
        altitude, ground_range, azimuth_deg,
        strip_width_m=500.0, auto_threshold_m=1000.0):
    """Compute shadow/layover with multi-strip platform positions for large scenes.

    For large scenes, a single repr_platform_pos at scene center creates
    incorrect shadow ray directions for scatterers far from center. A 5km scene
    with azimuth=0 has ~27 deg shadow direction error at scene edges, reducing
    shadow detection from ~29% (crop) to ~10% (full).

    This function divides scatterers into strips along the flight direction,
    computes shadow/layover per strip with strip-local platform positions,
    then merges results. If scene extent is below auto_threshold_m, falls back
    to single-pass (original behavior).

    Args:
        scatterers: Full scatterer set (after BRDF).
        x_axis, y_axis: DEM axes.
        dem: [Ny, Nx] DEM heights.
        scatter_cfg: Scatter config dict.
        altitude: Platform altitude [m].
        ground_range: Horizontal distance to scene center [m].
        azimuth_deg: Flight azimuth [deg] (0=north).
        strip_width_m: Width of each strip along flight direction [m].
        auto_threshold_m: Scene extent threshold for multi-strip [m].

    Returns:
        scatterers: Modified with shadow/layover applied.
    """
    az_rad = np.radians(azimuth_deg)
    flight_dir_2d = np.array([np.sin(az_rad), np.cos(az_rad)])
    # Direction from scene toward platform (for azimuth=0: (-1, 0) -> platform at -X)
    look_dir_2d = np.array([-np.cos(az_rad), np.sin(az_rad)])

    enable_shadow = scatter_cfg.get('enable_shadow', True)
    enable_layover = (scatter_cfg.get('enable_layover', True)
                      and scatterers.snx is not None)

    # Project scatterer positions onto flight direction
    scat_xy = np.column_stack([
        scatterers.sx.astype(np.float64),
        scatterers.sy.astype(np.float64),
    ])
    along_track = scat_xy @ flight_dir_2d

    at_min, at_max = along_track.min(), along_track.max()
    scene_extent = at_max - at_min

    if scene_extent < auto_threshold_m:
        # Small scene: single-pass (original behavior)
        repr_plat = np.array([
            look_dir_2d[0] * ground_range,
            look_dir_2d[1] * ground_range,
            altitude,
        ], dtype=np.float64)

        if enable_shadow:
            vis_mask = compute_shadow_mask(
                scatterers, repr_plat, x_axis, y_axis, dem)
            scatterers = apply_shadow_mask(scatterers, vis_mask)

        if enable_layover:
            layover_flag = compute_layover_flag(scatterers, repr_plat)
            scatterers = apply_layover_flag(scatterers, layover_flag)

        return scatterers

    # Large scene: multi-strip
    n_strips = max(1, int(np.ceil(scene_extent / strip_width_m)))
    logger.info(f"Multi-strip scatter: extent={scene_extent:.0f}m along flight, "
                f"n_strips={n_strips}, strip_width={strip_width_m:.0f}m")

    vis_mask = np.ones(scatterers.N, dtype=np.float32)
    layover_flag = np.zeros(scatterers.N, dtype=np.float32)

    strip_edges = np.linspace(at_min - 0.1, at_max + 0.1, n_strips + 1)

    for i in range(n_strips):
        # Find scatterers in this strip
        if i < n_strips - 1:
            in_strip = ((along_track >= strip_edges[i])
                        & (along_track < strip_edges[i + 1]))
        else:
            in_strip = ((along_track >= strip_edges[i])
                        & (along_track <= strip_edges[i + 1]))

        strip_idx = np.where(in_strip)[0]
        if len(strip_idx) == 0:
            continue

        at_center = (strip_edges[i] + strip_edges[i + 1]) / 2.0

        # Platform position when broadside to this strip center
        strip_plat_pos = np.array([
            flight_dir_2d[0] * at_center + look_dir_2d[0] * ground_range,
            flight_dir_2d[1] * at_center + look_dir_2d[1] * ground_range,
            altitude,
        ], dtype=np.float64)

        # Create sub-scatterers for this strip
        sub_scat = Scatterers(
            sx=scatterers.sx[strip_idx].copy(),
            sy=scatterers.sy[strip_idx].copy(),
            sz=scatterers.sz[strip_idx].copy(),
            s_rcs=scatterers.s_rcs[strip_idx].copy(),
            snx=(scatterers.snx[strip_idx].copy()
                 if scatterers.snx is not None else None),
            sny=(scatterers.sny[strip_idx].copy()
                 if scatterers.sny is not None else None),
            snz=(scatterers.snz[strip_idx].copy()
                 if scatterers.snz is not None else None),
            s_area=(scatterers.s_area[strip_idx].copy()
                    if scatterers.s_area is not None else None),
        )

        # Shadow for this strip (uses full DEM for obstruction check)
        if enable_shadow:
            strip_vis = compute_shadow_mask(
                sub_scat, strip_plat_pos, x_axis, y_axis, dem)
            vis_mask[strip_idx] = strip_vis

        # Layover for this strip
        if enable_layover:
            strip_lay = compute_layover_flag(sub_scat, strip_plat_pos)
            layover_flag[strip_idx] = strip_lay

        n_in = len(strip_idx)
        n_sh = int(np.sum(vis_mask[strip_idx] < 0.5))
        n_lo = int(np.sum(layover_flag[strip_idx] > 0.5))
        logger.info(f"  Strip {i+1}/{n_strips}: N={n_in}, "
                    f"shadow={n_sh} ({100*n_sh/max(n_in,1):.1f}%), "
                    f"layover={n_lo} ({100*n_lo/max(n_in,1):.1f}%), "
                    f"plat_pos=({strip_plat_pos[0]:.0f}, "
                    f"{strip_plat_pos[1]:.0f}, {strip_plat_pos[2]:.0f})")

    # Apply merged masks
    if enable_shadow:
        n_shadowed = int(np.sum(vis_mask < 0.5))
        logger.info(f"Shadow mask (multi-strip total): {n_shadowed}/{scatterers.N} "
                    f"shadowed ({100*n_shadowed/max(scatterers.N,1):.1f}%)")
        scatterers = apply_shadow_mask(scatterers, vis_mask)

    if enable_layover:
        n_layover = int(np.sum(layover_flag > 0.5))
        logger.info(f"Layover (multi-strip total): {n_layover}/{scatterers.N} "
                    f"flagged ({100*n_layover/max(scatterers.N,1):.1f}%)")
        scatterers = apply_layover_flag(scatterers, layover_flag)

    return scatterers


def _compute_tile_auto_prf(tile_width_m, velocity, wavelength, slant_range, margin=1.5):
    """Compute PRF from Doppler Nyquist for given tile width.

    PRF must satisfy: PRF >= 4*v*tile_half_width / (lambda*R)
    We use tile_width (full) with margin.

    Args:
        tile_width_m: Along-track tile width [m].
        velocity: Platform velocity [m/s].
        wavelength: Radar wavelength [m].
        slant_range: Slant range to scene center [m].
        margin: Safety margin (>1.0).

    Returns:
        prf: Required PRF [Hz].
    """
    prf = margin * 4.0 * velocity * tile_width_m / (wavelength * slant_range)
    return prf


def _compute_tile_layout(y_axis, tile_width_m, overlap_m, scatterer_margin_m=50.0):
    """Compute tile layout along the along-track (y) axis.

    Args:
        y_axis: BP grid y-axis [m].
        tile_width_m: Tile width along track [m].
        overlap_m: Overlap between adjacent tiles [m].
        scatterer_margin_m: Extra margin for scatterer selection [m].

    Returns:
        List of tile dicts with keys:
          center_y, y_min, y_max, scat_y_min, scat_y_max,
          bp_idx_start, bp_idx_end, overlap_prev_px, overlap_next_px
    """
    y_min_scene = y_axis[0]
    y_max_scene = y_axis[-1]
    extent = y_max_scene - y_min_scene
    dy = y_axis[1] - y_axis[0] if len(y_axis) > 1 else 1.0

    step = tile_width_m - overlap_m
    if step <= 0:
        step = tile_width_m

    n_tiles = max(1, int(np.ceil((extent - overlap_m) / step)))

    tiles = []
    for i in range(n_tiles):
        y_start = y_min_scene + i * step
        y_end = min(y_start + tile_width_m, y_max_scene)
        if i == n_tiles - 1:
            y_end = y_max_scene  # ensure last tile covers to end

        center_y = (y_start + y_end) / 2.0

        # BP grid indices
        bp_idx_start = max(0, int(np.round((y_start - y_min_scene) / dy)))
        bp_idx_end = min(len(y_axis), int(np.round((y_end - y_min_scene) / dy)))
        if i == n_tiles - 1:
            bp_idx_end = len(y_axis)

        # Overlap in pixels
        overlap_px = max(0, int(np.round(overlap_m / dy)))
        overlap_prev_px = overlap_px if i > 0 else 0
        overlap_next_px = overlap_px if i < n_tiles - 1 else 0

        # Scatterer selection bounds (wider than BP tile for edge quality)
        scat_y_min = y_start - scatterer_margin_m
        scat_y_max = y_end + scatterer_margin_m

        tiles.append({
            'index': i,
            'center_y': center_y,
            'y_min': y_start,
            'y_max': y_end,
            'scat_y_min': scat_y_min,
            'scat_y_max': scat_y_max,
            'bp_idx_start': bp_idx_start,
            'bp_idx_end': bp_idx_end,
            'overlap_prev_px': overlap_prev_px,
            'overlap_next_px': overlap_next_px,
        })

    return tiles


def _compute_mosaic_blend_weight_1d(ny, overlap_prev, overlap_next,
                                     method='linear'):
    """Compute 1D blend weight for a tile along the y (along-track) axis.

    Args:
        ny: Number of pixels in this tile's y dimension.
        overlap_prev: Overlap pixels at the start (from previous tile).
        overlap_next: Overlap pixels at the end (toward next tile).
        method: 'linear' or 'hann'.

    Returns:
        weight: [ny] float64 blend weight.
    """
    w = np.ones(ny, dtype=np.float64)

    if method == 'hann':
        ramp_fn = lambda n: 0.5 * (1 - np.cos(np.linspace(0, np.pi, n)))
    else:
        ramp_fn = lambda n: np.linspace(0, 1, n)

    if overlap_prev > 0 and overlap_prev <= ny:
        w[:overlap_prev] = ramp_fn(overlap_prev)
    if overlap_next > 0 and overlap_next <= ny:
        w[-overlap_next:] = ramp_fn(overlap_next)[::-1]

    return w


def _compute_auto_aperture(x_axis, y_axis, azimuth_deg, velocity, prf):
    """Compute num_pulses to cover the scene extent along the flight direction.

    The platform must fly the full scene length so that the beam
    illuminates all areas in the along-track direction.

    Returns:
        num_pulses: int, automatically computed.
    """
    az_rad = np.radians(azimuth_deg)
    flight_dir = np.array([np.sin(az_rad), np.cos(az_rad)])

    # Scene extent in ENU
    scene_extent_x = x_axis[-1] - x_axis[0]
    scene_extent_y = y_axis[-1] - y_axis[0]

    # Project scene extent onto flight direction
    # Use bounding box corners to find max along-track extent
    corners = np.array([
        [scene_extent_x / 2, scene_extent_y / 2],
        [-scene_extent_x / 2, scene_extent_y / 2],
        [scene_extent_x / 2, -scene_extent_y / 2],
        [-scene_extent_x / 2, -scene_extent_y / 2],
    ])
    along_track = np.abs(corners @ flight_dir)
    extent_along = np.max(along_track) * 2

    # Flight time = extent / velocity, with 10% margin for beam overlap
    flight_time = extent_along * 1.1 / velocity
    num_pulses = max(int(flight_time * prf), 128)

    logger.info(f"Auto-aperture: scene_along_track={extent_along:.0f}m, "
                f"flight_time={flight_time:.1f}s, K={num_pulses}")
    return num_pulses


def _compute_flight_direction(azimuth_deg):
    """Compute unit flight direction vector from azimuth angle.

    Args:
        azimuth_deg: flight azimuth from north (0=north, 90=east).

    Returns:
        flight_dir: [3] unit vector along flight direction.
    """
    az_rad = np.radians(azimuth_deg)
    # Flight direction in ENU: azimuth 0=north(+Y), 90=east(+X)
    flight_dir = np.array([np.sin(az_rad), np.cos(az_rad), 0.0])
    return flight_dir.astype(np.float64)


def _compute_broadside_look_vectors(platform, look_angle_deg, azimuth_deg):
    """Compute broadside look vectors for stripmap beam gain.

    In stripmap mode, the antenna always points broadside (perpendicular
    to the flight path) at the configured look angle from nadir.

    Returns:
        look_vectors: [K, 3] unit vectors from platform toward ground.
    """
    K = platform.K
    altitude = platform.positions[0, 2]

    az_rad = np.radians(azimuth_deg)
    # Horizontal look direction (perpendicular to flight, toward scene)
    look_horiz = np.array([np.cos(az_rad), -np.sin(az_rad), 0.0])

    ground_range = altitude * np.tan(np.radians(look_angle_deg))

    # 3D look vector: from platform toward broadside ground point
    look_3d = np.array([
        look_horiz[0] * ground_range,
        look_horiz[1] * ground_range,
        -altitude,
    ])
    look_3d = look_3d / np.linalg.norm(look_3d)

    look_vectors = np.tile(look_3d, (K, 1))
    return look_vectors.astype(np.float64)


def _run_subaperture_pipeline(scatterers, platform, radar, bp_grid,
                               flight_dir, beamwidth_az_deg=3.0,
                               subaperture_pulses=512,
                               window='uniform', kaiser_beta=6.0):
    """Sub-aperture streaming pipeline for large stripmap scenes.

    Uses azimuth-only beam gain: narrow beam in along-track direction,
    unconstrained in elevation/range — matching real stripmap SAR.

    Instead of generating the full raw[K, Nr] matrix at once:
    1. Divide K pulses into sub-apertures of K_sub each
    2. For each sub-aperture, generate raw echo with azimuth beam gain
    3. BP accumulate each sub-aperture's contribution into the image
    4. Discard raw, process next sub-aperture

    This reduces peak memory from O(K*Nr) to O(K_sub*Nr) and enables
    processing of scenes requiring thousands of pulses.
    """
    K = platform.K
    K_sub = min(subaperture_pulses, K)
    n_sub = (K + K_sub - 1) // K_sub

    Ny, Nx = bp_grid.Ny, bp_grid.Nx
    image = np.zeros((Ny, Nx), dtype=np.complex128)

    # Full-aperture window (applied per sub-aperture slice)
    w_full = _get_window(window, K, kaiser_beta=kaiser_beta)

    logger.info(f"Sub-aperture pipeline: K={K}, K_sub={K_sub}, "
                f"n_sub={n_sub}, grid={Nx}x{Ny}, beam=azimuth-only")

    t0 = time.time()
    for i_sub in range(n_sub):
        k_start = i_sub * K_sub
        k_end = min(k_start + K_sub, K)

        # Extract sub-aperture platform
        sub_platform = PlatformMeta(
            t_k=platform.t_k[k_start:k_end].copy(),
            positions=platform.positions[k_start:k_end].copy(),
            velocities=platform.velocities[k_start:k_end].copy(),
            look_vectors=(platform.look_vectors[k_start:k_end].copy()
                          if platform.look_vectors is not None else None),
        )

        # Generate raw echo with azimuth-only beam gain
        raw_sub, tau_sub = generate_raw_echo_stripmap_beam(
            scatterers, sub_platform, radar,
            flight_dir=flight_dir,
            beamwidth_az_deg=beamwidth_az_deg,
        )

        # Apply full-aperture window slice
        w_slice = w_full[k_start:k_end]
        raw_sub = raw_sub * w_slice[:, np.newaxis]

        # BP accumulate (window='uniform' since we already applied the window)
        image_sub = backproject_full(
            raw_sub, tau_sub, sub_platform, radar, bp_grid,
            window='uniform')
        image += image_sub

        elapsed = time.time() - t0
        logger.info(f"  Sub-aperture {i_sub+1}/{n_sub}: K=[{k_start},{k_end}], "
                    f"raw_shape={raw_sub.shape}, {elapsed:.1f}s")

        del raw_sub, tau_sub, image_sub

    elapsed = time.time() - t0
    logger.info(f"Sub-aperture pipeline complete: {n_sub} sub-apertures, "
                f"{elapsed:.1f}s total")

    return image.astype(np.complex64)


def _run_tiled_mosaic_pipeline(scatterers, bp_grid, radar_cfg, plat_cfg, cfg):
    """Tiled mosaic pipeline: divide scene into along-track tiles, process each
    with its own trajectory and scatterer subset, mosaic with overlap blending.

    This solves the azimuth aliasing problem for large scenes: each tile is small
    enough that a moderate PRF satisfies the Doppler Nyquist criterion.

    Args:
        scatterers: Full scene scatterers (after shadow/layover/power norm).
        bp_grid: Full scene BP grid.
        radar_cfg: Radar config dict.
        plat_cfg: Platform config dict.
        cfg: Full config dict (for BP settings).

    Returns:
        image: [Ny, Nx] complex64 mosaic SLC image.
    """
    C = 299792458.0

    stripmap_cfg = plat_cfg.get('stripmap', {})
    mosaic_cfg = stripmap_cfg.get('tile_mosaic', {})

    tile_width_m = mosaic_cfg.get('tile_width_m', 800.0)
    overlap_m = mosaic_cfg.get('overlap_m', 100.0)
    aperture_time_s = mosaic_cfg.get('aperture_time_s', 0.5)
    auto_prf = mosaic_cfg.get('auto_prf', True)
    prf_margin = mosaic_cfg.get('prf_nyquist_margin', 1.5)
    scatterer_margin_m = mosaic_cfg.get('scatterer_margin_m', 50.0)
    blend_method = mosaic_cfg.get('blend_method', 'linear')

    altitude = plat_cfg.get('altitude_m', 5000.0)
    velocity = plat_cfg.get('velocity_m_s', 100.0)
    look_angle_deg = plat_cfg.get('look_angle_deg', 45.0)
    azimuth_deg = plat_cfg.get('azimuth_deg', 0.0)

    fc = radar_cfg.get('fc_hz', 9.65e9)
    wavelength = C / fc
    ground_range = altitude * np.tan(np.radians(look_angle_deg))
    slant_range = np.sqrt(ground_range**2 + altitude**2)

    # Compute PRF
    if auto_prf:
        tile_prf = _compute_tile_auto_prf(
            tile_width_m, velocity, wavelength, slant_range, prf_margin)
        # Round to nice number
        tile_prf = float(np.ceil(tile_prf))
    else:
        tile_prf = radar_cfg.get('prf_hz', 500.0)

    # Compute K per tile
    K_tile = max(int(tile_prf * aperture_time_s), 64)

    # Create tile-local radar with tile PRF
    tile_radar = RadarMeta(
        fc=fc,
        bandwidth=radar_cfg.get('bandwidth_hz', 300e6),
        prf=tile_prf,
        tp=radar_cfg.get('tp_s', 10e-6),
    )

    # Compute tile layout
    tiles = _compute_tile_layout(bp_grid.y_axis, tile_width_m, overlap_m,
                                  scatterer_margin_m)
    n_tiles = len(tiles)

    # Azimuth resolution
    az_res = wavelength * slant_range / (2 * velocity * aperture_time_s)
    unambiguous_zone = tile_prf * wavelength * slant_range / (4 * velocity)

    logger.info(f"=== Tiled Mosaic Pipeline ===")
    logger.info(f"  Tiles: {n_tiles}, width={tile_width_m:.0f}m, "
                f"overlap={overlap_m:.0f}m, blend={blend_method}")
    logger.info(f"  PRF={tile_prf:.0f} Hz (auto={auto_prf}), K={K_tile}, "
                f"aperture_time={aperture_time_s:.2f}s")
    logger.info(f"  Azimuth resolution: {az_res:.2f}m, "
                f"unambiguous zone: +/-{unambiguous_zone:.0f}m")

    # BP config
    bp_cfg = cfg.get('bp', {})
    bp_window = bp_cfg.get('window', 'uniform')
    bp_kaiser_beta = bp_cfg.get('kaiser_beta', 6.0)

    # Output image and weight accumulator
    Ny, Nx = bp_grid.Ny, bp_grid.Nx
    image = np.zeros((Ny, Nx), dtype=np.complex128)
    weight = np.zeros((Ny, 1), dtype=np.float64)

    t0 = time.time()
    for tile in tiles:
        i = tile['index']
        center_y = tile['center_y']
        bp_start = tile['bp_idx_start']
        bp_end = tile['bp_idx_end']
        tile_ny = bp_end - bp_start

        if tile_ny <= 0:
            continue

        # 1) Select scatterers within tile bounds (with margin)
        in_tile = ((scatterers.sy >= tile['scat_y_min']) &
                   (scatterers.sy <= tile['scat_y_max']))
        tile_idx = np.where(in_tile)[0]

        if len(tile_idx) == 0:
            logger.warning(f"  Tile {i+1}/{n_tiles}: no scatterers, skipping")
            continue

        sub_scat = Scatterers(
            sx=scatterers.sx[tile_idx].copy(),
            sy=scatterers.sy[tile_idx].copy(),
            sz=scatterers.sz[tile_idx].copy(),
            s_rcs=scatterers.s_rcs[tile_idx].copy(),
            snx=(scatterers.snx[tile_idx].copy()
                 if scatterers.snx is not None else None),
            sny=(scatterers.sny[tile_idx].copy()
                 if scatterers.sny is not None else None),
            snz=(scatterers.snz[tile_idx].copy()
                 if scatterers.snz is not None else None),
            s_area=(scatterers.s_area[tile_idx].copy()
                    if scatterers.s_area is not None else None),
        )
        # Copy effective RCS masks
        if scatterers.vis_mask is not None:
            sub_scat.vis_mask = scatterers.vis_mask[tile_idx].copy()
        if scatterers.layover_flag is not None:
            sub_scat.layover_flag = scatterers.layover_flag[tile_idx].copy()

        # 2) Generate per-tile trajectory centered on tile
        scene_center = np.array([0.0, center_y, 0.0])
        tile_platform = generate_stripmap_trajectory(
            altitude=altitude,
            velocity=velocity,
            look_angle_deg=look_angle_deg,
            azimuth_deg=azimuth_deg,
            num_pulses=K_tile,
            prf=tile_prf,
            scene_center=scene_center,
        )

        # 3) Generate raw echo (no beam gain — spatial selection handles aliasing)
        raw_tile, tau_tile = generate_raw_echo(sub_scat, tile_platform, tile_radar)

        # 4) BP on tile sub-grid
        tile_bp_grid = BPGrid(
            x_axis=bp_grid.x_axis,
            y_axis=bp_grid.y_axis[bp_start:bp_end],
            z_val=bp_grid.z_val,
        )
        tile_img = backproject_full(
            raw_tile, tau_tile, tile_platform, tile_radar, tile_bp_grid,
            window=bp_window, kaiser_beta=bp_kaiser_beta)

        # 5) Blend weight and accumulate
        blend_w = _compute_mosaic_blend_weight_1d(
            tile_ny,
            tile['overlap_prev_px'],
            tile['overlap_next_px'],
            method=blend_method)

        image[bp_start:bp_end, :] += tile_img * blend_w[:, np.newaxis]
        weight[bp_start:bp_end, 0] += blend_w

        elapsed = time.time() - t0
        logger.info(f"  Tile {i+1}/{n_tiles}: y=[{tile['y_min']:.0f}, "
                    f"{tile['y_max']:.0f}]m, N_scat={len(tile_idx)}, "
                    f"BP=[{bp_start}:{bp_end}], {elapsed:.1f}s")

        del raw_tile, tau_tile, tile_img, sub_scat

    # Normalize by accumulated weight
    nonzero = weight[:, 0] > 1e-12
    image[nonzero, :] /= weight[nonzero, :]

    elapsed = time.time() - t0
    logger.info(f"Tiled mosaic complete: {n_tiles} tiles, {elapsed:.1f}s total")

    return image.astype(np.complex64)


def _grid_scatterer_mask(scatterers: Scatterers, mask_1d,
                         bp_grid: BPGrid, default_val: float = 1.0):
    """Grid a per-scatterer mask onto the BP grid using nearest-neighbor.

    Scatterers from facet BRDF model have centroids that don't align 1:1
    with BP grid pixels. This function bins scatterer values onto the grid.

    Returns:
        mask_2d: [Ny, Nx] gridded mask, or None if mask_1d is None.
    """
    if mask_1d is None:
        return None

    Ny, Nx = bp_grid.Ny, bp_grid.Nx
    x_axis = bp_grid.x_axis
    y_axis = bp_grid.y_axis

    # Grid with accumulation
    mask_sum = np.full((Ny, Nx), 0.0, dtype=np.float64)
    mask_count = np.zeros((Ny, Nx), dtype=np.int32)

    dx = x_axis[1] - x_axis[0] if Nx > 1 else 1.0
    dy = y_axis[1] - y_axis[0] if Ny > 1 else 1.0

    # Map scatterer positions to grid indices
    ix = np.round((scatterers.sx - x_axis[0]) / dx).astype(np.int64)
    iy = np.round((scatterers.sy - y_axis[0]) / dy).astype(np.int64)

    valid = (ix >= 0) & (ix < Nx) & (iy >= 0) & (iy < Ny)
    v = np.where(valid)[0]

    np.add.at(mask_sum, (iy[v], ix[v]), mask_1d[v].astype(np.float64))
    np.add.at(mask_count, (iy[v], ix[v]), 1)

    # Average where we have data, default elsewhere
    result = np.full((Ny, Nx), default_val, dtype=np.float32)
    has_data = mask_count > 0
    result[has_data] = (mask_sum[has_data] / mask_count[has_data]).astype(np.float32)

    return result


def _deep_update(d: dict, u: dict):
    """Recursively update dict d with dict u."""
    for k, v in u.items():
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            _deep_update(d[k], v)
        else:
            d[k] = v
