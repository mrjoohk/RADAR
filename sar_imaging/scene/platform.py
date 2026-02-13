"""Synthetic platform trajectory generation.

Generates stripmap-mode and spotlight-mode platform state vectors (SR-04b).
"""
import numpy as np
from ..data_contracts import PlatformMeta
import logging

logger = logging.getLogger(__name__)


def generate_stripmap_trajectory(
        altitude: float = 5000.0,
        velocity: float = 100.0,
        look_angle_deg: float = 45.0,
        azimuth_deg: float = 0.0,
        num_pulses: int = 256,
        prf: float = 500.0,
        scene_center: np.ndarray = None,
) -> PlatformMeta:
    """Generate a synthetic straight-line (stripmap) trajectory.

    The platform flies along the azimuth direction at constant altitude.
    The look direction is perpendicular to the flight path (side-looking).

    Args:
        altitude: Flight altitude above ground [m].
        velocity: Platform speed [m/s].
        look_angle_deg: Look angle from nadir [deg].
        azimuth_deg: Flight direction from North [deg]. 0=North(+y), 90=East(+x).
        num_pulses: Number of pulses (K).
        prf: Pulse repetition frequency [Hz].
        scene_center: [3] Scene center position [m]. None = [0,0,0].

    Returns:
        PlatformMeta with state vectors.
    """
    if scene_center is None:
        scene_center = np.array([0.0, 0.0, 0.0])

    K = num_pulses
    dt = 1.0 / prf
    t_k = np.arange(K, dtype=np.float64) * dt

    # Flight direction unit vector (in ENU x-y plane)
    az_rad = np.radians(azimuth_deg)
    flight_dir = np.array([np.sin(az_rad), np.cos(az_rad), 0.0])

    # Total aperture length
    aperture_length = velocity * (K - 1) * dt
    start_offset = -aperture_length / 2

    # Look direction (perpendicular to flight, pointing right)
    # For side-looking radar, offset the platform from scene center
    look_dir = np.array([np.cos(az_rad), -np.sin(az_rad), 0.0])  # perpendicular to flight
    ground_range = altitude * np.tan(np.radians(look_angle_deg))

    # Platform start position
    start_pos = scene_center.copy()
    start_pos[2] = altitude
    start_pos[:2] -= look_dir[:2] * ground_range  # offset from scene center
    start_pos[:2] += flight_dir[:2] * start_offset  # center aperture on scene

    positions = np.zeros((K, 3), dtype=np.float64)
    velocities = np.zeros((K, 3), dtype=np.float64)
    for k in range(K):
        positions[k, :] = start_pos + flight_dir * velocity * t_k[k]
        velocities[k, :] = flight_dir * velocity

    platform = PlatformMeta(t_k=t_k, positions=positions, velocities=velocities)
    platform.validate()

    slant_range = np.sqrt(ground_range**2 + altitude**2)
    logger.info(f"Platform trajectory: K={K}, altitude={altitude:.0f} m, "
                f"velocity={velocity:.0f} m/s, ground_range={ground_range:.0f} m, "
                f"slant_range={slant_range:.0f} m, aperture={aperture_length:.1f} m")

    return platform


def generate_spotlight_trajectory(
        altitude: float = 5000.0,
        velocity: float = 100.0,
        look_angle_deg: float = 45.0,
        azimuth_deg: float = 0.0,
        num_pulses: int = 256,
        prf: float = 500.0,
        target_enu: np.ndarray = None,
        scene_center: np.ndarray = None,
        aperture_time_s: float = None,
) -> PlatformMeta:
    """Generate a spotlight-mode platform trajectory.

    The platform flies a straight line (same geometry as stripmap) but:
    - The trajectory is centered so that mid-aperture closest approach
      is near the target point.
    - Per-pulse look_vectors point from the platform to the target.

    Args:
        altitude: Flight altitude above ground [m].
        velocity: Platform speed [m/s].
        look_angle_deg: Nominal look angle from nadir [deg].
        azimuth_deg: Flight direction from North [deg]. 0=North(+y), 90=East(+x).
        num_pulses: Number of pulses (K).
        prf: Pulse repetition frequency [Hz].
        target_enu: [3] Spotlight target point in ENU [m]. Defaults to [0,0,0].
        scene_center: [3] Scene center for geometry offset. If None, uses target_enu.
        aperture_time_s: If not None, overrides num_pulses = int(aperture_time_s * prf).

    Returns:
        PlatformMeta with state vectors and look_vectors.
    """
    if target_enu is None:
        target_enu = np.array([0.0, 0.0, 0.0])
    target_enu = np.asarray(target_enu, dtype=np.float64)

    if scene_center is None:
        scene_center = target_enu.copy()

    if aperture_time_s is not None:
        num_pulses = max(int(aperture_time_s * prf), 2)

    K = num_pulses
    dt = 1.0 / prf
    t_k = np.arange(K, dtype=np.float64) * dt

    # Flight direction unit vector (in ENU x-y plane)
    az_rad = np.radians(azimuth_deg)
    flight_dir = np.array([np.sin(az_rad), np.cos(az_rad), 0.0])

    # Total aperture length
    aperture_length = velocity * (K - 1) * dt
    start_offset = -aperture_length / 2

    # Look direction (perpendicular to flight, pointing right)
    look_dir = np.array([np.cos(az_rad), -np.sin(az_rad), 0.0])
    ground_range = altitude * np.tan(np.radians(look_angle_deg))

    # Platform start position: centered on target_enu
    start_pos = target_enu.copy()
    start_pos[2] = altitude
    start_pos[:2] -= look_dir[:2] * ground_range  # offset from target
    start_pos[:2] += flight_dir[:2] * start_offset  # center aperture on target

    positions = np.zeros((K, 3), dtype=np.float64)
    velocities = np.zeros((K, 3), dtype=np.float64)
    look_vectors = np.zeros((K, 3), dtype=np.float64)

    for k in range(K):
        positions[k, :] = start_pos + flight_dir * velocity * t_k[k]
        velocities[k, :] = flight_dir * velocity
        # Look vector: unit vector from platform to target
        diff = target_enu - positions[k, :]
        dist = np.linalg.norm(diff)
        if dist > 1e-6:
            look_vectors[k, :] = diff / dist
        else:
            look_vectors[k, :] = np.array([0.0, 0.0, -1.0])

    platform = PlatformMeta(t_k=t_k, positions=positions,
                            velocities=velocities, look_vectors=look_vectors)
    platform.validate()

    slant_range = np.sqrt(ground_range**2 + altitude**2)
    logger.info(f"Spotlight trajectory: K={K}, altitude={altitude:.0f} m, "
                f"velocity={velocity:.0f} m/s, ground_range={ground_range:.0f} m, "
                f"slant_range={slant_range:.0f} m, aperture={aperture_length:.1f} m, "
                f"target_enu={target_enu.tolist()}")

    return platform
