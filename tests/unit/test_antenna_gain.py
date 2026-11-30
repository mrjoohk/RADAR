"""UF-04-06 antenna_gain, UF-04-13 illumination_gate."""
import math

import numpy as np
import pytest

from radarsim.errors import ConfigError, SignalError
from radarsim.signal.geometry import antenna_gain, illumination_gate

LAM = 0.031
LA, HA = 1.0, 0.15


def test_gain_peak_equals_g0():
    G, g0 = antenna_gain(np.zeros((1, 1, 2)), np.ones((1, 1), bool), LA, HA, LAM)
    assert g0 == 4 * math.pi * LA * HA / LAM ** 2 and G[0, 0] == g0
    zero, _ = antenna_gain(np.array([[[LAM / LA, 0.0]]]), np.ones((1, 1), bool), LA, HA, LAM)
    assert zero[0, 0] == pytest.approx(0.0, abs=1e-25)  # first null
    with pytest.raises(SignalError):
        antenna_gain(np.zeros((2, 2)), np.ones((1, 1), bool), LA, HA, LAM)


def test_two_way_minus_6db_at_half_3db_beamwidth():
    th = 0.886 * LAM / LA
    u = math.sin(th / 2)
    G, g0 = antenna_gain(np.array([[[u, 0.0]]]), np.ones((1, 1), bool), LA, HA, LAM)
    two_way_db = 20 * math.log10(G[0, 0] / g0)  # amplitude^2 of the echo ~ G^2
    assert two_way_db == pytest.approx(-6.0, abs=0.1)


def test_backward_hemisphere_zero():
    G, _ = antenna_gain(np.zeros((1, 2, 2)), np.array([[True, False]]), LA, HA, LAM)
    assert G[0, 1] == 0.0 and G[0, 0] > 0


def test_gate_threshold_two_way():
    g0 = 100.0
    G = g0 * np.array([1.0, 10 ** (-29.9 / 20), 10 ** (-30.1 / 20), 0.0])  # (G/G0)^2 = 0, -29.9, -30.1 dB
    keep, n = illumination_gate(G, g0, -30.0)
    assert keep.tolist() == [True, True, False, False] and n == 2
    with pytest.raises(ConfigError) as ei:
        illumination_gate(G, g0, 3.0)
    assert ei.value.violated_rule == "gate_must_be_nonpositive"


def test_gate_none_keeps_all():
    G = np.array([[0.0, 1.0, 50.0]])
    for gate in (None, -math.inf):
        keep, n = illumination_gate(G, 100.0, gate)
        assert keep.all() and n == 0
