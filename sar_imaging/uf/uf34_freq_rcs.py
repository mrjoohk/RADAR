"""UF-34: Frequency-Dependent RCS.

Applies material-dependent RCS scaling based on radar frequency.
"""
import numpy as np
from ..data_contracts import Scatterers
import logging

logger = logging.getLogger(__name__)

# Material frequency response models
# Each function takes (f, f_ref) and returns a scaling factor
MATERIAL_FREQ_RESPONSE = {
    'metal':      lambda f, f_ref: (f / f_ref) ** 0.1,
    'concrete':   lambda f, f_ref: 1.0,
    'vegetation': lambda f, f_ref: (f / f_ref) ** -0.3,
    'water':      lambda f, f_ref: (f / f_ref) ** 0.5,
}

# Reference frequency (X-band center)
F_REF = 9.65e9


def apply_freq_rcs(scatterers: Scatterers,
                   fc_hz: float,
                   material_map: np.ndarray = None,
                   f_ref: float = F_REF) -> Scatterers:
    """Apply frequency-dependent RCS scaling to scatterers.

    Args:
        scatterers: Input scatterer data.
        fc_hz: Radar center frequency [Hz].
        material_map: [N] integer array mapping scatterer index to material type.
            0=metal, 1=concrete, 2=vegetation, 3=water.
            If None, all scatterers treated as concrete (no change).
        f_ref: Reference frequency [Hz].

    Returns:
        Scatterers with scaled RCS.
    """
    N = scatterers.N
    rcs = scatterers.s_rcs.copy()

    if material_map is None:
        logger.info("freq-RCS: no material map, using concrete (no scaling)")
        return scatterers

    material_names = ['metal', 'concrete', 'vegetation', 'water']
    material_map = np.asarray(material_map, dtype=np.int32)
    assert material_map.shape == (N,), \
        f"material_map shape {material_map.shape} != ({N},)"

    for idx, name in enumerate(material_names):
        mask = material_map == idx
        count = np.sum(mask)
        if count == 0:
            continue
        scale = MATERIAL_FREQ_RESPONSE[name](fc_hz, f_ref)
        rcs[mask] *= scale
        logger.debug(f"freq-RCS: {name} ({count} scatterers) scale={scale:.4f}")

    logger.info(f"freq-RCS: applied to {N} scatterers at fc={fc_hz/1e9:.2f} GHz, "
                f"f_ref={f_ref/1e9:.2f} GHz")

    return Scatterers(
        sx=scatterers.sx, sy=scatterers.sy, sz=scatterers.sz,
        s_rcs=rcs.astype(np.float32),
        snx=scatterers.snx, sny=scatterers.sny, snz=scatterers.snz,
        s_area=scatterers.s_area,
        vis_mask=scatterers.vis_mask,
        layover_flag=scatterers.layover_flag,
    )


def compute_freq_rcs_scaling(fc_hz: float, material: str,
                              f_ref: float = F_REF) -> float:
    """Compute single frequency-dependent RCS scaling factor.

    Args:
        fc_hz: Radar center frequency [Hz].
        material: Material name ('metal', 'concrete', 'vegetation', 'water').
        f_ref: Reference frequency [Hz].

    Returns:
        Scaling factor (multiplicative).
    """
    if material not in MATERIAL_FREQ_RESPONSE:
        raise ValueError(f"Unknown material: {material}. "
                         f"Available: {list(MATERIAL_FREQ_RESPONSE.keys())}")
    return float(MATERIAL_FREQ_RESPONSE[material](fc_hz, f_ref))
