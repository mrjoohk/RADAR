"""REQ-053 / UF-02-11 build_antenna_axes, UF-02-12 find_beam_centre, UF-04-03 antenna_frame with axes (P2-1)."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import FRAME  # noqa: E402

from radarsim.attitude import aperture_reference, build_antenna_axes, find_beam_centre, r_e_from_ned  # noqa: E402
from radarsim.curvature import ellipsoid_normal_e  # noqa: E402
from radarsim.errors import SignalError, TrajectoryError  # noqa: E402
from radarsim.evaluation.platform_ref import pointing_axes  # noqa: E402
from radarsim.signal.geometry import antenna_frame  # noqa: E402
from radarsim.types import EnuFrame  # noqa: E402

FR = EnuFrame(FRAME["lat0_deg"], FRAME["lon0_deg"], FRAME["h0_m"])


def _angle(a, b):
    return np.arctan2(np.linalg.norm(np.cross(a, b), axis=-1), np.einsum("...i,...i->...", a, b))


def test_axes_match_independent_rotation_1e_12():
    """Given 10^4 random attitudes (roll +-60, pitch +-30, yaw 0-360 deg) at positions within 50 km, L in {30, 45,
    60} deg, s_m in {0, 10} deg, both sides, keeping the samples whose beam centre is 5 deg below the horizon,
    When the axes are built, Then line of sight, length and height axes are within 1e-12 rad of the independent
    rotation (UF-08-44 pointing_axes, its own geodesy and elementary rotations)."""
    rng = np.random.default_rng(11)
    n = 10_000
    pos = np.column_stack([rng.uniform(-35e3, 35e3, n), rng.uniform(-35e3, 35e3, n), rng.uniform(500, 15000, n)])
    att = np.column_stack([rng.uniform(-60, 60, n), rng.uniform(-30, 30, n), rng.uniform(0, 360, n)])
    worst, kept = 0.0, 0
    for L in (30.0, 45.0, 60.0):
        for sm in (0.0, 10.0):
            for side in ("right", "left"):
                mount = {"look_angle_deg": L, "mount_squint_deg": sm, "look_side": side}
                ref = pointing_axes(pos, np.zeros_like(pos), att, mount, "body_fixed", FRAME)
                down = np.einsum("kji,kj->ki", r_e_from_ned(pos, FR), ref[:, 2])[:, 2]
                ok = down >= math.sin(math.radians(5.0)) * (1 + 1e-9)
                ax = build_antenna_axes(pos[ok], np.radians(att[ok]), FR, math.radians(L), math.radians(sm), side,
                                        "body_fixed")
                worst = max(worst, float(np.max(_angle(ax, ref[ok]))))
                kept += int(ok.sum())
    assert kept > 30_000
    assert worst <= 1e-12, worst


def test_body_fixed_level_equals_a9_with_ellipsoid_normal():
    """Given roll = pitch = 0, yaw = velocity azimuth and s_m = 0, When body_fixed axes are built 5 km from the frame
    origin, Then they equal the A9 frame with the vertical replaced by the ellipsoid normal at the aircraft
    (1e-12 rad) and differ from plain A9 by about distance / R (7.9e-4 rad)."""
    pos = np.array([[0.0, 5000.0, 5000.0], [3000.0, -4000.0, 6000.0]])
    Rn = r_e_from_ned(pos, FR)
    az = np.radians([90.0, 30.0])
    vned = np.column_stack([np.cos(az), np.sin(az), np.zeros(2)]) * 100.0
    vel = np.einsum("kij,kj->ki", Rn, vned)
    att = np.column_stack([np.zeros(2), np.zeros(2), az])
    ax = build_antenna_axes(pos, att, FR, math.radians(45.0), 0.0, "right", "body_fixed")
    n = ellipsoid_normal_e(pos, FR)
    ua = vel / np.linalg.norm(vel, axis=1, keepdims=True)
    side = np.cross(ua, n)
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    bore = -math.cos(math.radians(45.0)) * n + math.sin(math.radians(45.0)) * side
    el = np.cross(bore, ua)
    assert np.max(_angle(ax[:, 0], ua)) <= 1e-12
    assert np.max(_angle(ax[:, 2], bore)) <= 1e-12
    assert np.max(_angle(ax[:, 1], el)) <= 1e-12
    a9 = antenna_frame(vel, "right", math.radians(45.0))
    assert 5e-4 < float(_angle(ax[0, 2], a9[2][0])) < 1.2e-3


def test_stabilized_ignores_roll_and_pitch():
    """Given the same yaw with different roll and pitch, When stabilized axes are built, Then they are bit identical;
    body_fixed axes differ."""
    pos = np.tile([0.0, 5000.0, 5000.0], (3, 1))
    att = np.radians([[0.0, 0.0, 90.0], [10.0, -5.0, 90.0], [-20.0, 7.0, 90.0]])
    st = build_antenna_axes(pos, att, FR, math.radians(45.0), 0.0, "right", "stabilized")
    assert st[0].tobytes() == st[1].tobytes() == st[2].tobytes()
    bf = build_antenna_axes(pos, att, FR, math.radians(45.0), 0.0, "right", "body_fixed")
    assert not np.allclose(bf[0], bf[1])


def test_beam_above_horizon_raises_with_time():
    """Given right look at 75 deg with a roll of -20 deg on the second pulse, When body_fixed axes are built, Then
    TrajectoryError('beam above horizon') at that pulse time; left gives the mirrored condition."""
    pos = np.tile([0.0, 5000.0, 5000.0], (3, 1))
    att = np.radians([[0.0, 0.0, 90.0], [-20.0, 0.0, 90.0], [0.0, 0.0, 90.0]])
    with pytest.raises(TrajectoryError) as e:
        build_antenna_axes(pos, att, FR, math.radians(75.0), 0.0, "right", "body_fixed", np.array([0.0, 0.1, 0.2]))
    assert "horizon" in e.value.detail and e.value.t_s == 0.1
    build_antenna_axes(pos, -att, FR, math.radians(75.0), 0.0, "right", "body_fixed")
    with pytest.raises(TrajectoryError):
        build_antenna_axes(pos, -att, FR, math.radians(75.0), 0.0, "left", "body_fixed")
    assert build_antenna_axes(pos[:0], att[:0], FR, 0.5, 0.0, "right", "body_fixed").shape == (0, 3, 3)


def _crab_track(K=900, crab_deg=-3.0):
    t = (np.arange(K) - K / 2) / 300.0
    pos = np.column_stack([100.0 * t, np.full(K, 5000.0), np.full(K, 5000.0)])
    vel = np.tile([100.0, 0.0, 0.0], (K, 1))
    att = np.column_stack([np.zeros(K), np.zeros(K), np.full(K, math.radians(90.0 + crab_deg))])
    ax = build_antenna_axes(pos, att, EnuFrame(37.5, 127.0, 0.0), math.radians(45.0), 0.0, "right", "body_fixed")
    return pos, vel, ax


def test_beam_centre_pulse_and_squint_for_crab():
    """Given a straight track with a 3 deg crab (nose left of track, right look), When the beam centre of a point
    is found, Then k_c is the pulse of minimum |d . a| (brute force) and psi_c is the squint of the line of sight at
    the u = 0 crossing, about +2.1 deg (forward), not the boresight's."""
    pos, vel, ax = _crab_track(3000)                  # +-500 m of track: the beam centre is ~260 m before broadside
    p = np.array([[0.0, 0.0, 0.0]])
    u_ref, bc = find_beam_centre(pos, vel, ax[:, 0], p)
    assert 0 < bc.pulse_index[0] < 2999
    d = (p - pos)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    u = np.einsum("ki,ki->k", d, ax[:, 0])
    assert bc.pulse_index[0] == int(np.argmin(np.abs(u)))
    k = int(bc.pulse_index[0])
    nb = k + 1 if np.sign(u[k + 1]) != np.sign(u[k]) else k - 1
    psi = np.arcsin(d @ u_ref)
    f = u[k] / (u[k] - u[nb])
    assert bc.squint_rad[0] == pytest.approx(psi[k] + f * (psi[nb] - psi[k]), abs=1e-15)
    assert 2.0 < math.degrees(bc.squint_rad[0]) < 2.2
    assert bc.u_min[0] == pytest.approx(abs(u[k]))
    assert bc.psi_first_rad[0] == pytest.approx(psi[0]) and bc.psi_last_rad[0] == pytest.approx(psi[-1])


def test_u_ref_is_mean_horizontal_direction():
    """Given velocities with headings spread over 118 deg, When u_ref is formed, Then it is the normalised mean of the
    unit horizontal directions; a round trip (spread > 240 deg) is refused."""
    h = np.radians(np.linspace(-59.0, 59.0, 200))
    v = np.column_stack([np.cos(h), np.sin(h), np.zeros(200)]) * 100.0
    u = aperture_reference(v)
    assert u == pytest.approx([1.0, 0.0, 0.0], abs=1e-12)
    v2 = v * np.array([[1.0, 1.0, 0.0]]) + np.array([[0.0, 0.0, 5.0]])     # vertical velocity is ignored
    assert aperture_reference(v2) == pytest.approx(u, abs=1e-15)
    h = np.radians(np.linspace(0.0, 300.0, 200))
    with pytest.raises(TrajectoryError) as e:
        aperture_reference(np.column_stack([np.cos(h), np.sin(h), np.zeros(200)]))
    assert "aperture reference" in e.value.detail


def test_beam_centre_ties_pick_first_pulse():
    """Given two pulses at the same |u| (symmetric about the point), When the beam centre is found, Then the earlier
    pulse is taken; a point on the platform is refused; no points give empty arrays."""
    pos = np.array([[-1.0, 5000.0, 5000.0], [1.0, 5000.0, 5000.0]])
    vel = np.tile([100.0, 0.0, 0.0], (2, 1))
    a = np.tile([1.0, 0.0, 0.0], (2, 1))
    _u, bc = find_beam_centre(pos, vel, a, np.array([[0.0, 0.0, 0.0]]))
    assert bc.pulse_index[0] == 0
    with pytest.raises(TrajectoryError):
        find_beam_centre(pos, vel, a, pos[:1])
    _u, bc = find_beam_centre(pos, vel, a, np.zeros((0, 3)))
    assert bc.pulse_index.shape == (0,)


def test_beam_centre_independent_of_block_size():
    """Given 3000 points and 900 pulses, When the beam centre is found with blocks 1, 7 and 256 and chunks 5 and 4096,
    Then every output is identical."""
    pos, vel, ax = _crab_track()
    rng = np.random.default_rng(3)
    pts = np.column_stack([rng.uniform(-30, 30, 3000), rng.uniform(-30, 30, 3000), np.zeros(3000)])
    outs = [find_beam_centre(pos, vel, ax[:, 0], pts, block=b, chunk=c)[1] for b, c in ((1, 4096), (7, 5), (256, 4096))]
    for o in outs[1:]:
        for f in ("pulse_index", "squint_rad", "u_min", "psi_first_rad", "psi_last_rad"):
            assert np.array_equal(getattr(o, f), getattr(outs[0], f)), f


def test_antenna_frame_uses_axes_when_given():
    """Given antenna_axes [k,3,3], When antenna_frame is called, Then it returns rows (a, e, d) unchanged; a length
    mismatch raises SignalError."""
    _pos, vel, ax = _crab_track(10)
    ua, ue, ub = antenna_frame(vel, "right", 0.7, ax)
    assert np.array_equal(ua, ax[:, 0]) and np.array_equal(ue, ax[:, 1]) and np.array_equal(ub, ax[:, 2])
    with pytest.raises(SignalError):
        antenna_frame(vel[:5], "right", 0.7, ax)


def test_antenna_frame_without_axes_bitwise_a9():
    """Given no axes, When antenna_frame is called, Then the result equals the A9 formula bit for bit (P1-5 path)."""
    rng = np.random.default_rng(1)
    v = rng.normal(size=(50, 3)) * np.array([100, 100, 5])
    ua, ue, ub = antenna_frame(v, "left", 0.8)
    z = np.array([0.0, 0.0, 1.0])
    a = v / np.linalg.norm(v, axis=1)[:, None]
    s = np.cross(a, z)
    s /= np.linalg.norm(s, axis=1)[:, None]
    s = -s
    zp = z[None, :] - (a @ z)[:, None] * a
    zp /= np.linalg.norm(zp, axis=1)[:, None]
    b = -math.cos(0.8) * zp + math.sin(0.8) * s
    e = np.cross(b, a)
    e /= np.linalg.norm(e, axis=1)[:, None]
    assert ua.tobytes() == a.tobytes() and ub.tobytes() == b.tobytes() and ue.tobytes() == e.tobytes()


# ---------------------------------------------------------------- 3-Gate review 2026-12-19 (A14)
def test_aperture_reference_refuses_zero_horizontal_speed():
    """Given velocities with one purely vertical sample, When u_ref is computed, Then TrajectoryError('aperture
    reference undefined') instead of a NaN vector."""
    v = np.array([[100.0, 0.0, 0.0], [0.0, 0.0, -5.0], [100.0, 1.0, 0.0]])
    with pytest.raises(TrajectoryError, match="aperture reference undefined"):
        aperture_reference(v)
