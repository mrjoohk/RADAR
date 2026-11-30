"""UF-08-03 predict_nesz (independent stripmap radar-equation NESZ)."""
import math

import numpy as np
import pytest

from radarsim.config import validate_config
from radarsim.evaluation.oracles import predict_nesz
from radarsim.scenarios import geom0_config
from radarsim.trajectory import build_platform_state

K_B, T0, C = 1.380649e-23, 290.0, 299_792_458.0


def test_nesz_closed_form_hand_values():
    cfg = geom0_config("X", pt_w=500.0, extra={"radar": {"loss_db": 2.0, "noise_figure_db": 4.0}})
    vc = validate_config(cfg)
    ps = build_platform_state(vc)
    nesz, deriv = predict_nesz(vc, np.array([0.0]), np.array([0.0]), 0.0, ps.pos_m, ps.vel_mps)
    # hand evaluation at the scene centre (boresight, closest approach R = 5000√2, θ = 45°)
    lam = C / 9.65e9
    R = 5000 * math.sqrt(2)
    g0 = 4 * math.pi * 1.0 * 0.15 / lam ** 2
    psi = vc.derived.processed_aperture_rad
    u = np.linspace(-psi / 2, psi / 2, 20001)
    g2 = np.mean((g0 * np.sinc(1.0 * np.sin(u) / lam) ** 2) ** 2)  # <G²> over the processed aperture (uniform)
    F, L = 10 ** 0.4, 10 ** 0.2
    hand = 4 * (4 * math.pi) ** 3 * R ** 3 * 100.0 * K_B * T0 * F * L * 600e6 * math.sin(math.pi / 4) / (
        500.0 * g2 * lam ** 3 * C * 2e-6 * 300.0)
    assert nesz[0, 0] == pytest.approx(10 * math.log10(hand), abs=0.02)
    assert "window losses cancel" in deriv


def test_nesz_pt_scaling_minus_10db():
    vals = []
    for pt in (100.0, 1000.0):
        vc = validate_config(geom0_config("C", pt_w=pt))
        ps = build_platform_state(vc)
        n, _ = predict_nesz(vc, np.array([-5.0, 0.0, 5.0]), np.array([-3.0, 0.0, 3.0]), 0.0, ps.pos_m, ps.vel_mps)
        vals.append(n)
    assert np.allclose(vals[1] - vals[0], -10.0, atol=1e-9)
