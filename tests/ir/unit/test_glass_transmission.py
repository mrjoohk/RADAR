"""IR:REQ-029 pane transmittance: material parsing (UF-02-05/06) and the band-space composite (UF-07-08)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from irsim.config.validate import validate_ir_config
from irsim.errors import ConfigError, RadiometryError
from irsim.radiometry.band import band_coefficients
from irsim.radiometry.planck import planck_radiance
from irsim.radiometry.radiance import composite_glass
from irsim.scenarios import geom_ir0_config
from irsim.scene.materials import build_brdf_model, build_emissivity_model
from irsim.types import AtmosphereState, SampleRadiance


def _grid(preset="SW0"):
    return validate_ir_config(geom_ir0_config(preset)).derived.spectral


def _pane(**over):
    ir = {"model": "band_gray", "sw": 0.24, "mw": 0.9, "lw": 0.83, "transmittance": {"sw": 0.7, "mw": 0.06},
          "source": "test"}
    ir.update(over)
    return ir


def test_band_transmittance_is_read_per_band_and_reduces_reflectance():
    """Given a band_gray pane with sw/mw transmittance, When it is built for SW, MW and LW, Then τ is the band's
    value (0 where the band is missing) and ρ_DHR = 1 − ε − τ."""
    for band, preset, eps, tau in (("SW", "SW0", 0.24, 0.7), ("MW", "MW0", 0.9, 0.06), ("LW", "LW0", 0.83, 0.0)):
        em = build_emissivity_model("pane", _pane(), band, _grid(preset))
        assert em.tau_value == tau
        rho = build_brdf_model("pane", None, em).rho_dhr(np.array([1.0, 0.5]))
        assert np.allclose(rho, 1.0 - eps - tau, rtol=0, atol=1e-15)


def test_opaque_material_has_zero_transmittance():
    em = build_emissivity_model("paint", {"model": "band_gray", "sw": 0.9, "source": "t"}, "SW", _grid())
    assert em.tau_value == 0.0
    assert np.allclose(build_brdf_model("paint", None, em).rho_dhr(np.array([1.0])), 0.1, atol=1e-15)


@pytest.mark.parametrize("ir, rule", [
    (_pane(transmittance={"sw": 0.8}), "out_of_range"),                    # 0.24 + 0.8 > 1
    (_pane(transmittance={"sw": -0.1}), "out_of_range"),
    (_pane(transmittance={"sw": "high"}), "type_mismatch"),
    (_pane(transmittance={"nir": 0.5}), "unknown_key"),
    (_pane(transmittance=0.7), "type_mismatch"),
    ({"model": "spectral", "lambda_um": [0.8, 2.0], "emissivity": [0.2, 0.2], "transmittance": {"sw": 0.5},
      "source": "t"}, "conflicting_fields"),
])
def test_bad_transmittance_is_rejected(ir, rule):
    with pytest.raises(ConfigError) as exc:
        build_emissivity_model("pane", ir, "SW", _grid())
    assert exc.value.violated_rule == rule


def _atm(grid, tau_v=0.8, path=2.0e5):
    L = grid.n

    def tv(th, xp=np):
        return xp.full((np.asarray(th).size, L), tau_v) * (1.0 - 0.05 * np.asarray(th))[:, None]

    def lp(th, xp=np):
        return xp.full((np.asarray(th).size, L), path) * (1.0 + 0.1 * np.asarray(th))[:, None]

    return AtmosphereState(tv, lp, np.ones(L), np.zeros(L))


def test_composite_equals_spectral_formula():
    """Given a pane (ε_g, τ, T_g) in front of a surface (ε_b, T_b) seen through a path with τ_v and L_path,
    When the band radiances of the two layers are composited, Then the result equals the band integral of the
    spectral form τ_v·(ε_g·B(T_g) + τ·ε_b·B(T_b)) + L_path to 1e-12 (relative)."""
    grid = _grid("MW0")
    atm = _atm(grid)
    th = np.array([0.1, 0.4, 0.7])
    eg, tau, eb = 0.25, np.array([0.5, 0.2, 0.0]), 0.9
    bg = planck_radiance(grid.lam_m, np.array([300.0, 310.0, 320.0]))
    bb = planck_radiance(grid.lam_m, np.array([350.0, 340.0, 360.0]))
    tv, lp = atm.tau_v(th), atm.l_path(th)
    out = {}
    for name, kind in (("resp", None), ("det", "photon")):
        c = band_coefficients(grid, name, kind)
        out[name] = ((tv * eg * bg + lp) @ c, (tv * eb * bb + lp) @ c,
                     (tv * (eg * bg + tau[:, None] * eb * bb) + lp) @ c)
    front = SampleRadiance(out["resp"][0], out["det"][0], np.array([300.0, 310.0, 320.0]))
    behind = SampleRadiance(np.concatenate([[7.0], out["resp"][1]]), np.concatenate([[8.0], out["det"][1]]),
                            np.array([290.0, 350.0, 340.0, 360.0]))
    mask = np.array([False, True, True, True])
    r = composite_glass(behind, front, mask, tau, th, atm, grid, "photon")
    assert np.allclose(r.l_band[1:], out["resp"][2], rtol=1e-12, atol=0)
    assert np.allclose(r.l_det[1:], out["det"][2], rtol=1e-12, atol=0)
    assert r.l_band[0] == 7.0 and r.l_det[0] == 8.0                       # unmasked sample untouched
    assert list(r.temperature_k) == [290.0, 300.0, 310.0, 320.0]           # the pane is the first surface


def test_composite_rejects_bad_inputs():
    grid = _grid()
    atm = _atm(grid)
    rad = SampleRadiance(np.ones(2), np.ones(2), np.full(2, 300.0))
    one = SampleRadiance(np.ones(1), np.ones(1), np.full(1, 300.0))
    with pytest.raises(RadiometryError, match="glass_shape_mismatch"):
        composite_glass(rad, one, np.array([True, True]), np.array([0.5, 0.5]), np.zeros(2), atm, grid, "photon")
    with pytest.raises(RadiometryError, match="bad_transmittance"):
        composite_glass(rad, one, np.array([True, False]), np.array([1.5]), np.zeros(1), atm, grid, "photon")
    assert math.isfinite(composite_glass(rad, one, np.array([False, True]), np.array([0.3]), np.zeros(1), atm, grid,
                                         "photon").l_band[1])
