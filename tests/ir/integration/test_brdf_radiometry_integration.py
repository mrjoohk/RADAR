"""Sun glint through the rendered chain (IR:REQ-013, REQ-016; UF-07-07 chain verification)."""
from __future__ import annotations

import math

import numpy as np
import yaml
from scipy import integrate

from irsim.config.validate import validate_ir_config
from irsim.evaluation.metrics import planck_band_reference
from irsim.geometry.frames import build_frame_set
from irsim.runner.run import run_ir_scenario
from irsim.scenarios import geom_ir0_config

EPS, SF, SIGMA = 0.3, 0.6, math.radians(5.0)
R_SUN, AU, T_SUN = 6.957e8, 1.495978707e11, 5772.0


def _run(tmp_path, name, normal, brdf):
    """SW0 view of a 6 m plate centred on the aim point with the given unit normal."""
    u = np.cross([0.0, 1.0, 0.0], normal)
    u /= np.linalg.norm(u)
    v = np.cross(normal, u)
    centre = np.array([0.0, 0.0, 6.0])
    corners = [centre + 3 * (a * u + b * v) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    obj = tmp_path / f"{name}.obj"
    lines = ["v {:.12f} {:.12f} {:.12f}".format(*c) for c in corners] + ["usemtl p", "f 1 2 3 4"]
    obj.write_text(chr(10).join(lines) + chr(10), encoding="utf-8")
    db = tmp_path / f"{name}.yaml"
    ir = {"model": "band_gray", "sw": EPS, "source": "test"}
    db.write_text(yaml.safe_dump({"materials": [
        {"id": "mirror", "infrared": {**ir, **({"brdf": brdf} if brdf else {})}},
        {"id": "ground", "infrared": {"model": "band_gray", "sw": 1.0, "source": "test"}}]}), encoding="utf-8")
    cfg = geom_ir0_config("SW0", background_material="ground", materials_db=[str(db)], objects=[
        {"id": "plate", "mesh_path": str(obj), "axes": "z_up", "parts": {"p": {"material": "mirror",
                                                                                "temperature_k": 300.0}}}])
    cfg["sensor"]["fpa"] = {"nx": 64, "ny": 64}
    cfg["sensor"]["aim_point_m"] = centre.tolist()
    r = run_ir_scenario(cfg, tmp_path / name, backend="cpu")
    out = r.bundle.output_dir
    assert np.load(out / "truth_object_id.npy")[0][32, 32] == 0 and np.load(out / "truth_sunlit.npy")[0][32, 32] == 1
    return float(np.load(out / "radiance_ap.npy")[0][32, 32])


def _geometry():
    cfg = geom_ir0_config("SW0")
    cfg["sensor"]["aim_point_m"] = [0.0, 0.0, 6.0]
    fs = build_frame_set(validate_ir_config(cfg))
    to_cam = fs.pos_m[0] - np.array([0.0, 0.0, 6.0])
    return np.asarray(fs.suns[0].dir_enu), to_cam / np.linalg.norm(to_cam), fs.suns[0].earth_sun_au


def _expected(theta_i, psi, d_au, lobe):
    """Independent band radiance: normalized lobe (or lambert) sun reflection plus emission, no atmosphere."""
    if lobe:
        def f(b, p):
            return (math.exp(-p * p / (2 * SIGMA ** 2)) * math.sin(p)
                    * max(0.0, math.cos(p) * math.cos(theta_i) + math.sin(p) * math.sin(theta_i) * math.cos(b)))
        norm, _ = integrate.dblquad(f, 0, 8 * SIGMA, 0, 2 * math.pi, epsrel=1e-8)
        fr = (1 - EPS) * ((1 - SF) / math.pi + SF * math.exp(-psi ** 2 / (2 * SIGMA ** 2)) / norm)
    else:
        fr = (1 - EPS) / math.pi
    e_sun = math.pi * planck_band_reference(0.9e-6, 1.7e-6, None, T_SUN) * (R_SUN / AU) ** 2 / d_au ** 2
    return fr * e_sun * math.cos(theta_i) + EPS * planck_band_reference(0.9e-6, 1.7e-6, None, 300.0)


def test_glint_appears_at_mirror_geometry(tmp_path):
    sun, cam, d_au = _geometry()
    half = (sun + cam) / np.linalg.norm(sun + cam)                 # mirror geometry: normal bisects sun and camera
    axis = np.cross(half, [0.0, 0.0, 1.0])
    axis /= np.linalg.norm(axis)
    a = math.radians(12.0)                                          # tilted 12° → the mirror ray misses by 24°
    off = half * math.cos(a) + np.cross(axis, half) * math.sin(a)
    lobe = {"model": "lobe", "specular_fraction": SF, "lobe_width_deg": 5.0}
    got = {("on", True): _run(tmp_path, "on_lobe", half, lobe), ("on", False): _run(tmp_path, "on_lam", half, None),
           ("off", True): _run(tmp_path, "off_lobe", off, lobe), ("off", False): _run(tmp_path, "off_lam", off, None)}
    for (pose, is_lobe), value in got.items():
        n = half if pose == "on" else off
        mirror = 2 * (n @ sun) * n - sun
        exp = _expected(math.acos(n @ sun), math.acos(min(1.0, float(mirror @ cam))), d_au, is_lobe)
        assert abs(value / exp - 1) <= 1e-3, (pose, is_lobe, value, exp)
    assert got["on", True] > 10 * got["on", False]                  # glint
    assert got["off", True] < got["off", False]                     # away from the mirror the lobe is darker
