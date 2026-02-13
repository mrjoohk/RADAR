"""Unit tests for spotlight trajectory generation."""
import numpy as np
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from sar_imaging.scene.platform import generate_spotlight_trajectory


def test_look_vectors_point_to_target():
    """Spotlight look vectors must point from platform to target."""
    target = np.array([0.0, 0.0, 0.0])
    platform = generate_spotlight_trajectory(
        altitude=5000.0, velocity=100.0, look_angle_deg=45.0,
        num_pulses=64, prf=500.0, target_enu=target,
    )

    assert platform.look_vectors is not None, "look_vectors must be set"
    assert platform.look_vectors.shape == (64, 3)

    for k in range(platform.K):
        # look_vector should be unit vector from platform[k] to target
        diff = target - platform.positions[k, :]
        expected = diff / np.linalg.norm(diff)
        cos_angle = np.dot(platform.look_vectors[k], expected)
        assert cos_angle > 0.9999, (
            f"Pulse {k}: look_vector not pointing to target, "
            f"cos(angle)={cos_angle:.6f}"
        )

    # Verify unit vectors
    norms = np.linalg.norm(platform.look_vectors, axis=1)
    assert np.allclose(norms, 1.0, atol=1e-10), "look_vectors must be unit vectors"

    print("  PASS: look vectors point to target")


def test_aperture_centered_on_target():
    """Mid-aperture platform position should have closest approach to target."""
    target = np.array([10.0, 20.0, 0.0])
    platform = generate_spotlight_trajectory(
        altitude=5000.0, velocity=100.0, look_angle_deg=45.0,
        num_pulses=128, prf=500.0, target_enu=target,
    )

    # Along-track distance from platform to target
    az_rad = np.radians(0.0)
    flight_dir = np.array([np.sin(az_rad), np.cos(az_rad)])

    along_track = np.array([
        np.dot(platform.positions[k, :2] - target[:2], flight_dir)
        for k in range(platform.K)
    ])

    # Mid-aperture should have near-zero along-track offset
    k_mid = platform.K // 2
    dt = 1.0 / 500.0
    max_offset = 100.0 * dt * 2  # 2 pulse intervals worth of travel
    assert abs(along_track[k_mid]) < max_offset, (
        f"Mid-aperture along-track offset {along_track[k_mid]:.2f} m too large "
        f"(max {max_offset:.2f} m)"
    )

    print("  PASS: aperture centered on target")


def test_stripmap_compatibility():
    """Spotlight trajectory should have same structure as stripmap."""
    platform = generate_spotlight_trajectory(
        altitude=5000.0, velocity=100.0, look_angle_deg=45.0,
        num_pulses=64, prf=500.0,
    )

    platform.validate()
    assert platform.K == 64
    assert platform.positions.shape == (64, 3)
    assert platform.velocities.shape == (64, 3)
    assert platform.look_vectors.shape == (64, 3)
    # Altitude should be constant
    assert np.allclose(platform.positions[:, 2], 5000.0)

    print("  PASS: stripmap-compatible structure")


def test_aperture_time_override():
    """aperture_time_s should override num_pulses."""
    prf = 500.0
    aperture_time = 0.5  # => 250 pulses
    platform = generate_spotlight_trajectory(
        altitude=5000.0, velocity=100.0, look_angle_deg=45.0,
        num_pulses=64, prf=prf, aperture_time_s=aperture_time,
    )
    expected_K = int(aperture_time * prf)
    assert platform.K == expected_K, f"K={platform.K} != expected {expected_K}"

    print("  PASS: aperture_time_s overrides num_pulses")


if __name__ == '__main__':
    test_look_vectors_point_to_target()
    test_aperture_centered_on_target()
    test_stripmap_compatibility()
    test_aperture_time_override()
    print("All spotlight trajectory tests passed.")
