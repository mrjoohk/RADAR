"""UF-33: Motion Compensation (MoCo).

Provides trajectory error injection (for simulation testing)
and phase-based motion compensation.
"""
import numpy as np
from ..data_contracts import PlatformMeta, RadarMeta
import logging
import copy

logger = logging.getLogger(__name__)


def add_trajectory_error(platform: PlatformMeta,
                         std_m: float = 0.01,
                         seed: int = 42) -> PlatformMeta:
    """Inject random trajectory perturbations for MoCo validation.

    Adds Gaussian position errors to each pulse position,
    preserving the original platform as the "ideal" reference.

    Args:
        platform: Original (ideal) platform trajectory.
        std_m: Standard deviation of position error [m].
        seed: Random seed for reproducibility.

    Returns:
        New PlatformMeta with perturbed positions.
    """
    rng = np.random.RandomState(seed)
    K = platform.K

    errors = rng.randn(K, 3) * std_m
    perturbed_positions = platform.positions.copy() + errors

    perturbed = PlatformMeta(
        t_k=platform.t_k.copy(),
        positions=perturbed_positions,
        velocities=platform.velocities.copy(),
        look_vectors=platform.look_vectors.copy() if platform.look_vectors is not None else None,
    )
    perturbed.validate()

    logger.info(f"MoCo: injected trajectory error std={std_m:.4f} m, "
                f"max_error={np.max(np.abs(errors)):.4f} m")
    return perturbed


def motion_compensate(raw: np.ndarray,
                      platform_actual: PlatformMeta,
                      platform_ideal: PlatformMeta,
                      radar: RadarMeta) -> np.ndarray:
    """Apply first-order motion compensation via phase correction.

    Computes the range difference between actual and ideal platform
    positions for each pulse, and applies the corresponding phase
    correction to the raw echo data.

    Args:
        raw: [K, Nr] complex raw echo data.
        platform_actual: Perturbed (actual) platform trajectory.
        platform_ideal: Reference (ideal) platform trajectory.
        radar: Radar parameters (for wavelength).

    Returns:
        [K, Nr] phase-corrected raw echo data.
    """
    K, Nr = raw.shape
    wavelength = radar.wavelength

    # Compute position error for each pulse
    pos_error = platform_actual.positions - platform_ideal.positions  # [K, 3]

    # Range error: project position error onto look direction
    # Use scene-center direction as approximate look direction
    scene_center = np.mean(platform_ideal.positions, axis=0)
    scene_center[2] = 0.0  # ground level

    raw_corrected = raw.copy().astype(np.complex64)

    for k in range(K):
        # Look direction from platform to scene center
        look_dir = scene_center - platform_ideal.positions[k]
        look_dist = np.linalg.norm(look_dir)
        if look_dist < 1e-6:
            continue
        look_dir_unit = look_dir / look_dist

        # Range error: component of position error along look direction
        delta_r = np.dot(pos_error[k], look_dir_unit)

        # Two-way phase correction
        phase_correction = np.exp(1j * 4.0 * np.pi * delta_r / wavelength)
        raw_corrected[k, :] *= phase_correction

    logger.info(f"MoCo: applied phase correction, K={K}, "
                f"max_range_error={np.max(np.linalg.norm(pos_error, axis=1)):.4f} m")

    return raw_corrected
