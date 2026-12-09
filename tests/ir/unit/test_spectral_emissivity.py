"""UF-02-05 spectral, spectral_directional and nk emissivity (IR:REQ-013)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from radarsim.scattering.fresnel import fresnel_coefficients

from irsim.config.validate import build_spectral_grid
from irsim.errors import ConfigError
from irsim.scene.materials import build_emissivity_model, nk_emissivity

GRID, _ = build_spectral_grid({"band_um": (8e-6, 12e-6), "n_lambda": 17}, {"kind": "bolometer", "absorptance": 0.9})


def test_reflectance_table_to_emissivity():
    lam_um = list(np.linspace(8.0, 12.0, 9))                 # every second grid point is a table knot
    r = [0.05, 0.1, 0.2, 0.15, 0.3, 0.25, 0.1, 0.07, 0.02]
    m = build_emissivity_model("r", {"model": "spectral", "lambda_um": lam_um, "reflectance": r, "source": "s"},
                               "LW", GRID)
    e = m.emissivity([1.0, 0.2])
    assert e.shape == (2, 17) and np.array_equal(e[0], e[1])
    assert np.array_equal(e[0, ::2], 1.0 - np.array(r))      # bit-identical at knots
    assert e[0, 1] == pytest.approx(1.0 - 0.075)
    assert not m.is_gray_isotropic and m.clamp_count([0.0]) == 0
    m2 = build_emissivity_model("e", {"model": "spectral", "lambda_um": [7.0, 13.0], "emissivity": [0.9, 0.7],
                                      "source": "s"}, "LW", GRID)
    assert m2.emissivity([1.0])[0, 0] == pytest.approx(0.9 - 0.2 / 6)
    bad = [
        ({"lambda_um": [9.0, 12.0], "reflectance": [0.1, 0.1]}, "table_coverage"),
        ({"lambda_um": [8.0, 12.0], "reflectance": [0.1, 1.1]}, "out_of_range"),
        ({"lambda_um": [8.0, 12.0], "reflectance": [0.1]}, "shape_mismatch"),
        ({"lambda_um": [12.0, 8.0], "reflectance": [0.1, 0.1]}, "shape_mismatch"),
        ({"lambda_um": [8.0, 12.0], "reflectance": [0.1, 0.1], "emissivity": [0.9, 0.9]}, "shape_mismatch"),
    ]
    for ir, rule in bad:
        with pytest.raises(ConfigError) as ei:
            build_emissivity_model("x", {"model": "spectral", "source": "s", **ir}, "LW", GRID)
        assert ei.value.violated_rule == rule


def test_nk_normal_incidence_and_brewster():
    m = build_emissivity_model("glass", {"model": "nk", "lambda_um": [8.0, 12.0], "n": [1.5, 1.5], "k": [0.0, 0.0],
                                         "source": "s"}, "LW", GRID)
    assert np.max(np.abs(m.emissivity([1.0]) - 0.96)) <= 1e-12
    tb = math.atan(1.5)
    _, rv = fresnel_coefficients((1.5 - 0j) ** 2, np.array([tb]))
    assert abs(rv[0]) <= 1e-9
    # table interpolation in cos θ stays close to the direct formula
    th = np.radians([10.0, 45.0, 70.0, 85.0])
    direct = nk_emissivity(1.5, 0.0, th)
    assert np.max(np.abs(m.emissivity(np.cos(th))[:, 0] - direct)) <= 1e-4
    assert m.emissivity([0.0])[0, 0] == 0.0 and m.emissivity([-0.5])[0, 0] == 0.0     # grazing / clipped
    metal = build_emissivity_model("al", {"model": "nk", "lambda_um": [8.0, 12.0], "n": [20.0, 25.0],
                                          "k": [60.0, 70.0], "source": "s"}, "LW", GRID)
    e0 = metal.emissivity([1.0])[0]
    assert np.all((e0 > 0) & (e0 < 0.05))
    for ir, rule in (({"n": [0.9, 1.5], "k": [0, 0]}, "out_of_range"), ({"n": [1.5, 1.5], "k": [0, -1]}, "out_of_range"),
                     ({"n": [1.5], "k": [0.0]}, "shape_mismatch")):
        with pytest.raises(ConfigError) as ei:
            build_emissivity_model("x", {"model": "nk", "lambda_um": [8.0, 12.0], "source": "s", **ir}, "LW", GRID)
        assert ei.value.violated_rule == rule


def test_directional_table_clamp_warning():
    ir = {"model": "spectral_directional", "lambda_um": [8.0, 12.0], "theta_deg": [0.0, 40.0, 60.0],
          "emissivity": [[0.9, 0.8], [0.85, 0.75], [0.7, 0.6]], "source": "s"}
    m = build_emissivity_model("d", ir, "LW", GRID)
    cos = np.cos(np.radians([0.0, 20.0, 60.0, 75.0, 89.0]))
    e = m.emissivity(cos)
    assert e[0, 0] == pytest.approx(0.9) and e[0, -1] == pytest.approx(0.8)
    assert e[1, 0] == pytest.approx(0.875) and e[2, 0] == pytest.approx(0.7)
    assert np.allclose(e[3], e[2], rtol=0, atol=1e-12) and np.array_equal(e[4], e[3])   # θ > θ_max uses θ_max
    assert m.clamp_count(cos) == 2
    bad = [
        ({"theta_deg": [0.0, 60.0, 40.0]}, "shape_mismatch"),
        ({"theta_deg": [10.0, 40.0, 60.0]}, "table_coverage"),
        ({"emissivity": [[0.9, 0.8], [0.85, 0.75]]}, "shape_mismatch"),
        ({"emissivity": [[0.9, 0.8], [0.85, 0.75], [0.7, -0.1]]}, "out_of_range"),
    ]
    for over, rule in bad:
        with pytest.raises(ConfigError) as ei:
            build_emissivity_model("d", {**ir, **over}, "LW", GRID)
        assert ei.value.violated_rule == rule
