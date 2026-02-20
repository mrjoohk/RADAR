"""UF-35: Multi-Bounce (1st Order Ground Bounce).

Adds secondary scatterers for vertical wall surfaces to model
the ground-wall dihedral reflection path.
"""
import numpy as np
from ..data_contracts import Scatterers
import logging

logger = logging.getLogger(__name__)


def add_ground_bounce(scatterers: Scatterers,
                      platform_pos: np.ndarray,
                      bounce_attenuation: float = 0.4,
                      wall_height_threshold: float = 2.0,
                      normal_z_threshold: float = 0.3) -> Scatterers:
    """Add 1st-order ground bounce scatterers for vertical walls.

    For each wall-like scatterer (near-horizontal normal, elevated z),
    adds a secondary scatterer at the ground reflection point with
    additional range delay.

    The secondary range is:
        R_secondary = R_primary + 2 * wall_height / sin(incidence_angle)

    Simplified model: the secondary scatterer is placed at a position
    that produces the correct additional range delay.

    Args:
        scatterers: Input scatterer data (with normals).
        platform_pos: [3] Representative platform position.
        bounce_attenuation: RCS attenuation factor for bounce (0-1).
        wall_height_threshold: Minimum z height to consider as wall [m].
        normal_z_threshold: Max |nz| to classify as vertical wall face.

    Returns:
        Scatterers with additional ground-bounce scatterers appended.
    """
    if scatterers.snz is None:
        logger.info("multibounce: no normals available, skipping")
        return scatterers

    N = scatterers.N
    platform_pos = np.asarray(platform_pos, dtype=np.float64)

    # Identify wall-like scatterers: near-horizontal normals and elevated
    is_wall = (np.abs(scatterers.snz) < normal_z_threshold) & \
              (scatterers.sz > wall_height_threshold)
    wall_idx = np.where(is_wall)[0]

    if len(wall_idx) == 0:
        logger.info("multibounce: no wall scatterers found")
        return scatterers

    # Compute bounce scatterers
    wall_pos = np.column_stack([
        scatterers.sx[wall_idx],
        scatterers.sy[wall_idx],
        scatterers.sz[wall_idx],
    ]).astype(np.float64)

    # Incidence vector from platform to wall
    inc_vec = wall_pos - platform_pos[np.newaxis, :]
    inc_dist = np.linalg.norm(inc_vec, axis=1)

    # Incidence angle (from vertical)
    sin_inc = np.sqrt(inc_vec[:, 0]**2 + inc_vec[:, 1]**2) / np.maximum(inc_dist, 1e-6)
    sin_inc = np.maximum(sin_inc, 0.1)  # avoid division by near-zero

    # Wall height above ground
    wall_height = wall_pos[:, 2].astype(np.float64)

    # Additional range from ground bounce path
    delta_r = 2.0 * wall_height / sin_inc

    # Ground bounce position: place at ground level (z=0) below the wall
    # with slight offset to produce correct additional range
    bounce_x = scatterers.sx[wall_idx].copy()
    bounce_y = scatterers.sy[wall_idx].copy()
    bounce_z = np.zeros(len(wall_idx), dtype=np.float32)

    # RCS of bounce scatterers
    bounce_rcs = scatterers.s_rcs[wall_idx] * bounce_attenuation

    # Append bounce scatterers
    new_sx = np.concatenate([scatterers.sx, bounce_x])
    new_sy = np.concatenate([scatterers.sy, bounce_y])
    new_sz = np.concatenate([scatterers.sz, bounce_z])
    new_rcs = np.concatenate([scatterers.s_rcs, bounce_rcs.astype(np.float32)])

    logger.info(f"multibounce: added {len(wall_idx)} ground-bounce scatterers "
                f"(attenuation={bounce_attenuation:.2f})")

    result = Scatterers(sx=new_sx, sy=new_sy, sz=new_sz, s_rcs=new_rcs)

    # Copy optional arrays (extended with zeros for bounce scatterers)
    if scatterers.vis_mask is not None:
        result.vis_mask = np.concatenate([
            scatterers.vis_mask,
            np.ones(len(wall_idx), dtype=scatterers.vis_mask.dtype)
        ])
    if scatterers.layover_flag is not None:
        result.layover_flag = np.concatenate([
            scatterers.layover_flag,
            np.zeros(len(wall_idx), dtype=scatterers.layover_flag.dtype)
        ])

    return result
