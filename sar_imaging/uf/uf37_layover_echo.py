"""UF-37: Layover Echo Integration.

Adds overlapping echo paths for layover-flagged scatterers,
modeling the geometric distortion where elevated terrain
maps to the same range bin as lower terrain.
"""
import numpy as np
from ..data_contracts import Scatterers
import logging

logger = logging.getLogger(__name__)


def add_layover_echoes(scatterers: Scatterers,
                       platform_pos: np.ndarray,
                       layover_boost: float = 0.3) -> Scatterers:
    """Add secondary echo scatterers for layover regions.

    For scatterers flagged as layover, creates secondary scatterers
    at the projected ground position. This models the layover effect
    where the elevated surface echo overlaps with ground echoes.

    The secondary scatterer is placed at ground level (z=0) at the
    same (x, y) position, with reduced RCS.

    Args:
        scatterers: Input scatterer data with layover_flag.
        platform_pos: [3] Representative platform position.
        layover_boost: RCS multiplier for layover echo (0-1).

    Returns:
        Scatterers with added layover echo scatterers.
    """
    if scatterers.layover_flag is None:
        logger.info("layover_echo: no layover flags, skipping")
        return scatterers

    layover_idx = np.where(scatterers.layover_flag > 0.5)[0]
    if len(layover_idx) == 0:
        logger.info("layover_echo: no layover scatterers found")
        return scatterers

    # Create secondary scatterers at ground level
    sec_sx = scatterers.sx[layover_idx].copy()
    sec_sy = scatterers.sy[layover_idx].copy()
    sec_sz = np.zeros(len(layover_idx), dtype=np.float32)  # ground level
    sec_rcs = scatterers.s_rcs[layover_idx] * layover_boost

    # Append to original scatterers
    new_sx = np.concatenate([scatterers.sx, sec_sx])
    new_sy = np.concatenate([scatterers.sy, sec_sy])
    new_sz = np.concatenate([scatterers.sz, sec_sz])
    new_rcs = np.concatenate([scatterers.s_rcs, sec_rcs.astype(np.float32)])

    result = Scatterers(sx=new_sx, sy=new_sy, sz=new_sz, s_rcs=new_rcs)

    # Extend optional arrays
    if scatterers.vis_mask is not None:
        result.vis_mask = np.concatenate([
            scatterers.vis_mask,
            np.ones(len(layover_idx), dtype=scatterers.vis_mask.dtype)
        ])
    if scatterers.layover_flag is not None:
        result.layover_flag = np.concatenate([
            scatterers.layover_flag,
            np.ones(len(layover_idx), dtype=scatterers.layover_flag.dtype)
        ])

    logger.info(f"layover_echo: added {len(layover_idx)} secondary scatterers "
                f"(boost={layover_boost:.2f})")

    return result
