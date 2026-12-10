"""UF-07-05 p1_sample_radiance (IR:REQ-016, REQ-013)."""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import flat_sample_field  # noqa: E402

from irsim.atmosphere.models import homogeneous_state
from irsim.config.validate import build_spectral_grid
from irsim.radiometry.band import band_coefficients
from irsim.radiometry.planck import planck_radiance
from irsim.radiometry.radiance import p0_sample_radiance, p1_sample_radiance
from irsim.scene.materials import IrMaterialModel, build_brdf_model, build_emissivity_model
from irsim.types import SunState

G, _ = build_spectral_grid({"band_um": (3.7e-6, 4.8e-6), "n_lambda": 41}, {"kind": "photon", "qe": 0.8})


def _mat(idx, ir, brdf=None):
    e = build_emissivity_model(f"m{idx}", ir, "MW", G)
    return SimpleNamespace(index=idx, id=f"m{idx}", ir=IrMaterialModel(e, build_brdf_model(f"m{idx}", brdf, e)))


def _scene(n=6, view=0.5):
    sf = flat_sample_field(n, n, view_zenith_rad=view)
    origin = np.array([0.0, -1000.0 * math.tan(view), 1000.0])
    # points on the ground, unit view vectors towards the origin
    xs = np.linspace(-5, 5, n)
    sf.point_m[..., 0], sf.point_m[..., 1] = np.meshgrid(xs, xs)
    wr = origin - sf.point_m
    r = np.linalg.norm(wr, axis=-1)
    sf.range_m[:] = r
    sf.cos_view[:] = wr[..., 2] / r
    sf.view_zenith_rad[:] = np.arccos(sf.cos_view)
    sf.sunlit[:] = 1
    sf.sunlit[0, :] = 0
    return sf, origin


SUN = SunState(math.radians(35.0), 0.0, np.array([0.0, math.sin(math.radians(35)), math.cos(math.radians(35))]),
               1.0, False)
ATM = homogeneous_state(2e-4, 288.0, 2000.0, 3000.0, SUN, G)


def test_p1_reduces_to_p0_for_gray_lambert_open_sky():
    mats = [_mat(0, {"model": "band_gray", "mw": 0.9, "source": "s"}), _mat(1, {"model": "band_gray", "mw": 0.4, "source": "s"})]
    sf, origin = _scene()
    rng = np.random.default_rng(3)
    mi = rng.integers(0, 2, sf.shape).astype(np.int16)
    t = rng.uniform(280.0, 340.0, sf.shape)
    e_sun = np.full(G.n, 1e9)
    a = p0_sample_radiance(sf, mi, t, np.array([0.9, 0.4]), SUN, e_sun, ATM, G, "photon")
    b, clamped = p1_sample_radiance(sf, mi, t, None, None, mats, SUN, e_sun, ATM, G, "photon", origin, chunk=7)
    assert np.max(np.abs(b.l_band / a.l_band - 1.0)) <= 1e-12 and np.max(np.abs(b.l_det / a.l_det - 1.0)) <= 1e-12
    assert clamped == 0


def test_environment_term_and_specular_glint():
    gray = _mat(0, {"model": "band_gray", "mw": 0.6, "source": "s"})
    sf, origin = _scene()
    mi = np.zeros(sf.shape, np.int16)
    t = np.full(sf.shape, 300.0)
    e_sun = np.full(G.n, 1e9)
    v = np.full(sf.shape, 0.4)
    open_sky, _ = p1_sample_radiance(sf, mi, t, np.ones(sf.shape), 330.0, [gray], SUN, e_sun, ATM, G, "photon", origin)
    walled, _ = p1_sample_radiance(sf, mi, t, v, 330.0, [gray], SUN, e_sun, ATM, G, "photon", origin)
    th = sf.view_zenith_rad.reshape(-1)
    tau = ATM.tau_v(th)
    extra = tau * 0.4 * (-(ATM.e_sky / math.pi) * 0.6 + 0.6 * planck_radiance(G.lam_m, np.array([330.0]))[0])[None, :]
    expected = open_sky.l_band.reshape(-1) + extra @ band_coefficients(G, "resp")
    assert np.allclose(walled.l_band.reshape(-1), expected, rtol=1e-12, atol=0)
    # glint: a mirror-like lobe material is brightest where the view direction is the sun's mirror
    shiny = _mat(0, {"model": "band_gray", "mw": 0.1, "source": "s"},
                 {"model": "lobe", "specular_fraction": 1.0, "lobe_width_deg": 2.0})
    sun_mirror = SunState(0.5, 0.0, np.array([0.0, math.sin(0.5), math.cos(0.5)]), 1.0, False)
    sf2 = flat_sample_field(1, 3, view_zenith_rad=0.5)
    sf2.point_m[0, :, 1] = [0.0, 200.0, -200.0]
    o = np.array([0.0, -1000.0 * math.tan(0.5), 1000.0])
    wr = o - sf2.point_m[0]
    sf2.cos_view[0] = wr[:, 2] / np.linalg.norm(wr, axis=1)
    sf2.view_zenith_rad[0] = np.arccos(sf2.cos_view[0])
    atm2 = homogeneous_state(0.0, 288.0, 2000.0, 3000.0, sun_mirror, G)
    r, _ = p1_sample_radiance(sf2, np.zeros((1, 3), np.int16), np.full((1, 3), 300.0), None, None, [shiny],
                              sun_mirror, e_sun, atm2, G, "photon", o)
    assert r.l_band[0, 0] > 10 * max(r.l_band[0, 1], r.l_band[0, 2])
    # directional table beyond θ_max is counted
    dirm = _mat(0, {"model": "spectral_directional", "lambda_um": [3.0, 5.0], "theta_deg": [0.0, 20.0],
                    "emissivity": [[0.9, 0.9], [0.8, 0.8]], "source": "s"})
    _, clamped = p1_sample_radiance(sf, mi, t, None, None, [dirm], SUN, e_sun, ATM, G, "photon", origin)
    assert clamped == sf.shape[0] * sf.shape[1]


@pytest.mark.gpu
def test_p1_gpu_matches_cpu():
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    import cupy as cp

    mats = [_mat(0, {"model": "band_gray", "mw": 0.9, "source": "s"}),
            _mat(1, {"model": "band_gray", "mw": 0.4, "source": "s"},
                 {"model": "lobe", "specular_fraction": 0.5, "lobe_width_deg": 10.0}),
            _mat(2, {"model": "nk", "lambda_um": [3.0, 5.0], "n": [1.5, 1.5], "k": [0.01, 0.01], "source": "s"})]
    sf, origin = _scene(n=20)
    rng = np.random.default_rng(4)
    mi = rng.integers(0, 3, sf.shape).astype(np.int16)
    t = rng.uniform(280.0, 340.0, sf.shape)
    v = rng.uniform(0.2, 1.0, sf.shape)
    e_sun = np.full(G.n, 1e9)
    a, ca = p1_sample_radiance(sf, mi, t, v, 320.0, mats, SUN, e_sun, ATM, G, "photon", origin)
    b, cb = p1_sample_radiance(sf, mi, t, v, 320.0, mats, SUN, e_sun, ATM, G, "photon", origin, xp=cp)
    assert ca == cb
    assert np.max(np.abs(b.l_band / a.l_band - 1.0)) <= 1e-12 and np.max(np.abs(b.l_det / a.l_det - 1.0)) <= 1e-12
