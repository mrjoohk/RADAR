"""UF-03-02 build_solar_spectrum (IR:REQ-004)."""
from __future__ import annotations

import numpy as np
import pytest

from irsim.config.validate import simpson_weights
from irsim.errors import ConfigError, GeometryError
from irsim.geometry.solar import build_solar_spectrum
from irsim.types import SpectralGrid


def _grid(lo, hi, L):
    lam = np.linspace(lo, hi, L)
    return SpectralGrid(lam_m=lam, w_quad=simpson_weights(lo, hi, L), resp_rel=np.ones(L))


def test_blackbody_total_and_distance_scaling():
    g = _grid(0.05e-6, 100e-6, 400001)
    sol = build_solar_spectrum("blackbody", None, g)
    total = float(np.sum(g.w_quad * sol.e_sun(1.0)))
    assert total == pytest.approx(1361.0, rel=0.005)
    far = float(np.sum(g.w_quad * sol.e_sun(1.0167)))
    assert far / total == pytest.approx(1.0 / 1.0167 ** 2, rel=1e-12)
    assert "blackbody" in sol.source
    for d in (0.97, 1.03):
        with pytest.raises(GeometryError) as ei:
            sol.e_sun(d)
        assert ei.value.code == "earth_sun_distance"


def test_table_spectrum_units_and_coverage(tmp_path):
    p = tmp_path / "sun.csv"
    p.write_text("lambda_um,e_w_m2_um\n0.5,2000\n1.0,800\n2.0,100\n", encoding="utf-8")
    g = _grid(0.9e-6, 1.7e-6, 17)
    sol = build_solar_spectrum("table", p, g)
    expected = np.interp(g.lam_m * 1e6, [0.5, 1.0, 2.0], [2000, 800, 100]) * 1e6
    assert np.allclose(sol.e_sun(1.0), expected, rtol=1e-14, atol=0)
    with pytest.raises(ConfigError) as ei:
        build_solar_spectrum("table", p, _grid(0.4e-6, 1.0e-6, 17))
    assert ei.value.violated_rule == "table_coverage"
    neg = tmp_path / "neg.csv"
    neg.write_text("0.5,1\n2.0,-1\n", encoding="utf-8")
    with pytest.raises(ConfigError) as ei:
        build_solar_spectrum("table", neg, g)
    assert ei.value.violated_rule == "out_of_range"
    with pytest.raises(ConfigError) as ei:
        build_solar_spectrum("table", tmp_path / "missing.csv", g)
    assert ei.value.violated_rule == "source_unreadable"
    with pytest.raises(ConfigError) as ei:
        build_solar_spectrum("table", None, g)
    assert ei.value.violated_rule == "missing_required"
