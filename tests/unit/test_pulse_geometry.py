"""UF-04-03 antenna_frame, UF-04-04 pulse_scatterer_geometry."""
import math

import numpy as np
import pytest

from radarsim.errors import SignalError
from radarsim.signal.geometry import antenna_frame, pulse_scatterer_geometry


def test_antenna_frame_orthonormal_right_handed():
    v = np.array([[100.0, 0, 0], [0, 150.0, 5.0], [-80.0, 60.0, -2.0]])
    ua, ue, ub = antenna_frame(v, "right", math.radians(40))
    for a, b in [(ua, ue), (ua, ub), (ue, ub)]:
        assert np.allclose(np.sum(a * b, axis=1), 0, atol=1e-14)
    for a in (ua, ue, ub):
        assert np.allclose(np.linalg.norm(a, axis=1), 1)
    assert np.allclose(np.cross(ua, ue), ub, atol=1e-14)
    # level flight east, right-looking, 40 deg off-nadir: boresight down and to the south
    assert np.allclose(ub[0], [0, -math.sin(math.radians(40)), -math.cos(math.radians(40))], atol=1e-14)


def test_antenna_frame_right_left_mirror():
    v = np.array([[100.0, 0, 0]])
    _, _, br = antenna_frame(v, "right", 0.7)
    _, _, bl = antenna_frame(v, "left", 0.7)
    assert np.allclose(br * [1, -1, 1], bl)
    one = antenna_frame(v, "right", 0.7)
    assert all(a.shape == (1, 3) for a in one)


def test_antenna_frame_rejects_vertical_velocity():
    with pytest.raises(SignalError) as ei:
        antenna_frame(np.array([[0.0, 0.0, 100.0]]), "right", 0.7)
    assert "nearly vertical" in ei.value.detail
    with pytest.raises(SignalError):
        antenna_frame(np.array([[0.0, 0.0, 0.0]]), "right", 0.7)
    with pytest.raises(SignalError):
        antenna_frame(np.array([[np.nan, 1.0, 0.0]]), "right", 0.7)


def test_range_and_los_against_hand_values():
    p = np.array([[0.0, 3000.0, 4000.0]])
    fr = antenna_frame(np.array([[100.0, 0, 0]]), "right", math.atan2(3000, 4000))
    R, los, dc, fwd = pulse_scatterer_geometry(p, fr, np.array([[0.0, 0.0, 0.0], [300.0, 0.0, 0.0]]))
    assert R[0, 0] == pytest.approx(5000.0, rel=1e-15)
    assert np.allclose(los[0, 0], [0, 0.6, 0.8])
    assert R[0, 1] == pytest.approx(math.hypot(5000.0, 300.0))
    assert dc[0, 1, 0] == pytest.approx(300.0 / R[0, 1])  # u = d·u_along
    assert fwd.all()
    with pytest.raises(SignalError):
        pulse_scatterer_geometry(p, fr, p + 0.1)


def test_direction_cosines_zero_at_boresight():
    look = math.radians(45)
    p = np.array([[0.0, 5000.0, 5000.0]])
    fr = antenna_frame(np.array([[100.0, 0, 0]]), "right", look)
    R, los, dc, fwd = pulse_scatterer_geometry(p, fr, np.array([[0.0, 0.0, 0.0], [0.0, 10000.0, 0.0]]))
    assert np.allclose(dc[0, 0], [0, 0], atol=1e-12) and fwd[0, 0]
    assert not fwd[0, 1]  # point behind the antenna plane


def test_geometry_empty_chunk():
    fr = antenna_frame(np.array([[100.0, 0, 0]] * 3), "right", 0.7)
    R, los, dc, fwd = pulse_scatterer_geometry(np.zeros((3, 3)) + [0, 5000, 5000], fr, np.zeros((0, 3)))
    assert R.shape == (3, 0) and los.shape == (3, 0, 3) and dc.shape == (3, 0, 2) and fwd.shape == (3, 0)
