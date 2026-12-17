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


# ------------------------------------------------------------------ REQ-034 angle dependence
def test_lossless_slab_matches_the_fresnel_formula():
    """REQ-034: Given a lossless pane (ε0 = 0, τ0 = 2n/(n² + 1) for n 1.5), When τ(θ) is taken at 0…89°, Then it
    equals the s/p mean of (1 − r)/(1 + r) with Fresnel r (1e-12) and ε stays 0."""
    from irsim.scene.materials import slab_angular
    n = 1.5
    th = np.radians(np.arange(0.0, 90.0, 1.0))
    c = np.cos(th)
    eps, tau = slab_angular(n, 0.0, 2 * n / (n * n + 1), c)
    ct = np.sqrt(1 - np.sin(th) ** 2 / n ** 2)
    rs = ((c - n * ct) / (c + n * ct)) ** 2
    rp = ((n * c - ct) / (n * c + ct)) ** 2
    assert np.allclose(tau, 0.5 * ((1 - rs) / (1 + rs) + (1 - rp) / (1 + rp)), rtol=0, atol=1e-12)
    assert np.allclose(eps, 0.0, atol=1e-12)


def test_glass_window_angles_normal_monotone_and_bounded():
    """REQ-034: Given glass_window's SW band values (ε0 0.239, τ0 0.698, n 1.51), When ε(θ), τ(θ), R(θ) are taken,
    Then θ = 0 returns ε0 and τ0 exactly, τ never rises with θ, R stays within 1e-4 of R0 below 15° (the longer
    path inside dims the back-face reflection slightly) and never falls above 15°, every value lies in [0, 1] with
    ε + τ + R = 1, and at 60° τ is 0.600 ± 0.002 (spectral slab 0.5998, glass_angles.json)."""
    from irsim.scene.materials import slab_angular
    th = np.radians(np.linspace(0.0, 90.0, 181))
    eps, tau = slab_angular(1.51, 0.239, 0.698, np.cos(th))
    refl = 1 - eps - tau
    assert eps[0] == 0.239 and tau[0] == 0.698
    assert np.all(np.diff(tau) <= 1e-15)
    assert np.all(refl[:31] >= 0.063 - 1e-4) and np.all(np.diff(refl[30:]) >= -1e-12)
    assert np.all((eps >= 0) & (eps <= 1) & (tau >= 0) & (refl >= 0) & (refl <= 1 + 1e-12))
    assert tau[120] == pytest.approx(0.600, abs=0.002)
    e0, t0 = slab_angular(1.51, 0.83, 0.0, np.cos(th[:5]))
    assert np.all(t0 == 0.0)


def test_refractive_index_field():
    """REQ-034: Given band_gray materials, When refractive_index is given, Then a transmissive band becomes
    angle-dependent (not gray-isotropic, τ(60°) < τ0, BRDF ρ(θ) = 1 − ε(θ) − τ(θ)), a band without transmittance
    or without an index stays isotropic, and a bad value is type_mismatch / unknown_key / out_of_range, on a
    non-band_gray model conflicting_fields."""
    em = build_emissivity_model("pane", _pane(refractive_index={"sw": 1.51, "mw": 1.46}), "SW", _grid())
    assert not em.is_gray_isotropic and em.slab_n == 1.51
    c60 = np.array([0.5])
    assert em.transmittance(c60)[0] < em.tau_value and em.transmittance(np.array([1.0]))[0] == em.tau_value
    brdf = build_brdf_model("pane", None, em)
    assert np.allclose(brdf.rho_dhr(c60), 1 - em.emissivity(c60) - em.transmittance(c60)[:, None], atol=1e-15)
    lw = build_emissivity_model("pane", _pane(refractive_index={"sw": 1.51}), "LW", _grid("LW0"))
    assert lw.is_gray_isotropic and lw.slab_n is None
    plain = build_emissivity_model("pane", _pane(), "SW", _grid())
    assert plain.is_gray_isotropic and np.all(plain.transmittance(c60) == plain.tau_value)
    for bad, rule in (({"sw": "x"}, "type_mismatch"), ({"vis": 1.5}, "unknown_key"), ({"sw": 1.0}, "out_of_range"),
                      ({"sw": 5.0}, "out_of_range"), ([1.5], "type_mismatch")):
        with pytest.raises(ConfigError, match=rule):
            build_emissivity_model("pane", _pane(refractive_index=bad), "SW", _grid())
    with pytest.raises(ConfigError, match="conflicting_fields"):
        build_emissivity_model("x", {"model": "nk", "n": 1.5, "k": 0.0, "refractive_index": {"sw": 1.5}}, "SW", _grid())
