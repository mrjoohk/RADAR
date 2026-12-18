"""REQ-036 sun glint off glass: a mirror-lobe pane whose reflectance follows Fresnel, through the rendered chain."""
from __future__ import annotations

import math

import numpy as np
import yaml
from scipy import integrate

from irsim.evaluation.metrics import planck_band_reference
from irsim.runner.run import run_ir_scenario
from irsim.scenarios import geom_ir0_config
from irsim.scene.materials import slab_angular

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_brdf_radiometry_integration import AU, R_SUN, T_SUN, _geometry  # noqa: E402

EPS0, TAU0, N_SW = 0.239, 0.698, 1.51
SIGMA = math.radians(0.5)
T_PANE, T_GROUND = 300.0, 300.0
PANE = {"model": "band_gray", "sw": EPS0, "mw": 0.906, "lw": 0.83, "transmittance": {"sw": TAU0, "mw": 0.06},
        "refractive_index": {"sw": N_SW, "mw": 1.456}, "source": "test glass"}


def _run(tmp_path, name, normal, brdf):
    """SW0 view of a 6 m pane centred on the aim point (z 6) with the given unit normal, over black ground."""
    u = np.cross([0.0, 1.0, 0.0], normal)
    u /= np.linalg.norm(u)
    v = np.cross(normal, u)
    centre = np.array([0.0, 0.0, 6.0])
    corners = [centre + 3 * (a * u + b * v) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    obj = tmp_path / f"{name}.obj"
    obj.write_text("\n".join(["v {:.12f} {:.12f} {:.12f}".format(*c) for c in corners] + ["usemtl p", "f 1 2 3 4"])
                   + "\n", encoding="utf-8")
    db = tmp_path / f"{name}.yaml"
    db.write_text(yaml.safe_dump({"materials": [
        {"id": "glass", "infrared": {**PANE, **({"brdf": brdf} if brdf else {})}},
        {"id": "ground", "infrared": {"model": "band_gray", "sw": 1.0, "source": "test"}}]}), encoding="utf-8")
    cfg = geom_ir0_config("SW0", background_material="ground", background_temperature_k=T_GROUND,
                          materials_db=[str(db)], objects=[{"id": "pane", "mesh_path": str(obj), "axes": "z_up",
                                                            "parts": {"p": {"material": "glass", "temperature_k": T_PANE}}}])
    cfg["sensor"]["fpa"] = {"nx": 64, "ny": 64}
    cfg["sensor"]["aim_point_m"] = centre.tolist()
    r = run_ir_scenario(cfg, tmp_path / name, backend="cpu")
    out = r.bundle.output_dir
    assert np.load(out / "truth_object_id.npy")[0][32, 32] == 0
    return float(np.load(out / "radiance_ap.npy")[0][32, 32])


def _expected(normal, sun, cam, d_au, lobe):
    """Independent band radiance: mirror-lobe (or lambert) sun reflection with ρ(θ_i) = 1 − ε − τ of the slab,
    the pane's emission ε(θ_v)·B̄(300) and the black 300 K ground seen through it, τ(θ_v)·B̄(300)."""
    ci, cv = float(normal @ sun), float(normal @ cam)
    e_i, t_i = slab_angular(N_SW, EPS0, TAU0, np.array([ci]))
    e_v, t_v = slab_angular(N_SW, EPS0, TAU0, np.array([cv]))
    rho = 1.0 - e_i[0] - t_i[0]
    if lobe:
        th = math.acos(ci)
        mirror = 2 * ci * normal - sun
        psi = math.acos(min(1.0, float(mirror @ cam)))

        def f(b, p):
            return (math.exp(-p * p / (2 * SIGMA ** 2)) * math.sin(p)
                    * max(0.0, math.cos(p) * math.cos(th) + math.sin(p) * math.sin(th) * math.cos(b)))
        norm, _ = integrate.dblquad(f, 0, 8 * SIGMA, 0, 2 * math.pi, epsrel=1e-9)
        fr = rho * math.exp(-psi ** 2 / (2 * SIGMA ** 2)) / norm
    else:
        fr = rho / math.pi
    e_sun = math.pi * planck_band_reference(0.9e-6, 1.7e-6, None, T_SUN) * (R_SUN / AU) ** 2 / d_au ** 2
    b300 = planck_band_reference(0.9e-6, 1.7e-6, None, 300.0)
    return fr * e_sun * ci + e_v[0] * b300 + t_v[0] * b300


def test_glass_glints_at_the_mirror_geometry(tmp_path):
    """REQ-036: Given a glass pane (SW ε0 0.239, τ0 0.698, n 1.51) with a mirror lobe (specular fraction 1, 0.5°)
    whose normal bisects the sun and the camera, and the same pane tilted 3° off it, When rendered in SW at noon,
    Then each pixel equals the independent lobe + Fresnel-slab + transmitted-ground value within 0.1 %, the mirror
    pixel is over 100 × the lambert pane's, and the tilted one is darker than the lambert pane."""
    sun, cam, d_au = _geometry()
    half = (sun + cam) / np.linalg.norm(sun + cam)
    axis = np.cross(half, [0.0, 0.0, 1.0])
    axis /= np.linalg.norm(axis)
    a = math.radians(3.0)
    off = half * math.cos(a) + np.cross(axis, half) * math.sin(a)
    lobe = {"model": "lobe", "specular_fraction": 1.0, "lobe_width_deg": 0.5}
    got = {("on", True): _run(tmp_path, "on_lobe", half, lobe), ("on", False): _run(tmp_path, "on_lam", half, None),
           ("off", True): _run(tmp_path, "off_lobe", off, lobe), ("off", False): _run(tmp_path, "off_lam", off, None)}
    for (pose, is_lobe), value in got.items():
        n = half if pose == "on" else off
        exp = _expected(n, sun, cam, d_au, is_lobe)
        assert abs(value / exp - 1) <= 1e-3, (pose, is_lobe, value, exp)
    assert got["on", True] > 100 * got["on", False]
    assert got["off", True] < got["off", False]


def test_glass_window_carries_the_mirror_lobe():
    """REQ-036: Given the environment material DB, When glass_window is read, Then its infrared section has a lobe
    BRDF with specular fraction 1.0 and a 0.5° lobe, and a source naming the assumption."""
    from irsim.scenarios import REFERENCE_MATERIALS
    env = yaml.safe_load((REFERENCE_MATERIALS / "irsim_environment.yaml").read_text(encoding="utf-8"))
    ir = next(m for m in env["materials"] if m["id"] == "glass_window")["infrared"]
    assert ir["brdf"] == {"model": "lobe", "specular_fraction": 1.0, "lobe_width_deg": 0.5}
    assert "REQ-036" in ir["source"] and "assumed" in ir["source"]
