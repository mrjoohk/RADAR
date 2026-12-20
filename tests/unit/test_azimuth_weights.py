"""UF-05-05 azimuth_weights."""
import math

import numpy as np

from radarsim.imaging.bp import azimuth_weights
from radarsim.types import WindowSpec


def _geom(n=200, R=7000.0, half=0.01):
    psi = np.linspace(-half, half, n)
    pos = np.column_stack([-R * np.tan(psi), np.full(n, R), np.zeros(n)])  # pixel at origin, track along x
    ua = np.tile([1.0, 0.0, 0.0], (n, 1))
    return psi, pos, ua


def test_weights_zero_outside_aperture():
    psi, pos, ua = _geom()
    ap = 0.01
    w = azimuth_weights(pos, ua, np.zeros((1, 3)), WindowSpec("uniform"), ap)
    inside = np.abs(psi) <= ap / 2
    assert np.all(w[inside, 0] == 1.0) and np.all(w[~inside, 0] == 0.0)
    assert azimuth_weights(pos, ua, np.zeros((0, 3)), WindowSpec("uniform"), ap).shape == (psi.size, 0)


def test_hamming_weights_profile():
    psi, pos, ua = _geom(half=0.005 * (1 - 1e-9))
    ap = 0.01
    w = azimuth_weights(pos, ua, np.zeros((1, 3)), WindowSpec("hamming"), ap)[:, 0]
    x = psi / ap + 0.5
    ref = 0.54 - 0.46 * np.cos(2 * math.pi * x)
    assert np.allclose(w, ref, atol=1e-9)
    assert w[psi.size // 2] == max(w) and abs(w[0] - 0.08) < 1e-6 and np.all(w > 0)


# ---------------------------------------------------------------- P2-1 (2026-12-18)
def test_aperture_ref_window_centred_on_beam_centre():
    """Given u_ref and per-pixel psi_c, When weighted, Then psi = asin(d . u_ref) and the window is
    window((psi - psi_c)/Psi + 1/2) over |psi - psi_c| <= Psi/2; u_ref without psi_c and a wrong psi_c length raise."""
    import pytest
    psi, pos, ua = _geom(half=0.02)
    ap = 0.01
    pix = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]])
    pc = np.array([0.0, 0.006])
    w = azimuth_weights(pos, None, pix, WindowSpec("hamming"), ap, u_ref=np.array([1.0, 0, 0]), psi_c=pc)
    for j in range(2):
        inside = np.abs(psi - pc[j]) <= ap / 2
        x = (psi - pc[j]) / ap + 0.5
        want = np.where(inside, 0.54 + 0.46 * np.cos(2 * math.pi * (x - 0.5)), 0.0)
        assert np.allclose(w[:, j], want, atol=1e-12)
    with pytest.raises(ValueError):
        azimuth_weights(pos, None, pix, WindowSpec("uniform"), ap, u_ref=np.array([1.0, 0, 0]))
    with pytest.raises(ValueError):
        azimuth_weights(pos, ua, pix, WindowSpec("uniform"), ap, psi_c=np.zeros(3))


def test_without_aperture_ref_bitwise_unchanged():
    """Given no u_ref and no psi_c, When weighted, Then the weights are those of the window centred on psi = 0 bit for
    bit; psi_c of zeros gives the same values too."""
    psi, pos, ua = _geom()
    pix = np.zeros((3, 3))
    a = azimuth_weights(pos, ua, pix, WindowSpec("taylor", 5, -35.0), 0.01)
    from radarsim.imaging.bp import _window_weights, squint_angles
    b = _window_weights(squint_angles(pos, ua, pix), WindowSpec("taylor", 5, -35.0), 0.0, 0.01)
    assert a.tobytes() == b.tobytes()
    c = azimuth_weights(pos, ua, pix, WindowSpec("taylor", 5, -35.0), 0.01, psi_c=np.zeros(3))
    assert np.array_equal(a, c)
