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
