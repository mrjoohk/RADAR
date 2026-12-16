"""IR:REQ-029 panes through the render and radiometry chain (UF-04-13, UF-07-08 chain verification).

Scene: a hot horizontal plate (16 m, z = 0.5) under a horizontal pane (8 m, z = 3) over soil.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from irsim.atmosphere.models import none_state
from irsim.config.validate import validate_ir_config
from irsim.geometry.frames import build_frame_set
from irsim.radiometry.band import band_coefficients
from irsim.radiometry.planck import planck_radiance
from irsim.radiometry.radiance import compute_radiometry
from irsim.render.view import render_view
from irsim.runner.run import run_ir_scenario
from irsim.scenarios import REFERENCE_MATERIALS, geom_ir0_config
from irsim.scene.assembly import assemble_scene

EPS_PANE = {"sw": 0.2, "mw": 0.25, "lw": 0.85}
TAU_PANE = {"sw": 0.7, "mw": 0.5}
EPS_HOT = 0.9
T_PANE, T_HOT = 300.0, 350.0
NIGHT = "2026-06-21T12:00:00Z"               # 21:00 local at 127° E: sun below the horizon


def _db(tmp_path: Path, tau=TAU_PANE, eps=None) -> Path:
    pane = {"model": "band_gray", **(eps or EPS_PANE), "source": "test pane"}
    if tau:
        pane["transmittance"] = tau
    doc = {"materials": [{"id": "pane_test", "infrared": pane},
                         {"id": "hot_test", "infrared": {"model": "band_gray", "sw": EPS_HOT, "mw": EPS_HOT,
                                                         "lw": EPS_HOT, "source": "test plate"}}]}
    path = tmp_path / "glass_test.yaml"
    path.write_text(json.dumps(doc), encoding="utf-8")                  # JSON is valid YAML
    return path


def _obj(tmp_path: Path) -> Path:
    def quad(h, z):
        return [(-h, -h, z), (h, -h, z), (h, h, z), (-h, h, z)]
    v = quad(8.0, 0.5) + quad(4.0, 3.0)
    lines = [f"v {x} {y} {z}" for x, y, z in v]
    lines += ["usemtl hot", "f 1 2 3 4", "usemtl pane", "f 5 6 7 8"]
    path = tmp_path / "glass_scene.obj"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _config(tmp_path, preset, time_utc=None, tau=TAU_PANE, n=64, eps=None):
    obj = {"id": "scene", "mesh_path": str(_obj(tmp_path)), "axes": "z_up",
           "parts": {"hot": {"material": "hot_test", "temperature_k": T_HOT},
                     "pane": {"material": "pane_test", "temperature_k": T_PANE}}}
    cfg = geom_ir0_config(preset, objects=[obj], materials_db=[str(REFERENCE_MATERIALS), str(_db(tmp_path, tau, eps))])
    cfg["sensor"]["fpa"] = {"nx": n, "ny": n}
    if time_utc:
        cfg["scene"]["time_utc"] = time_utc
    return cfg


def _setup(tmp_path, preset, time_utc=None, tau=TAU_PANE):
    v = validate_ir_config(_config(tmp_path, preset, time_utc, tau))
    fs = build_frame_set(v)
    mesh, ground, mats = assemble_scene(v)
    by_id = {m.id: m for m in mats}
    tau_face = np.array([mats[i].ir.tau for i in np.asarray(mesh.material_idx)])
    s, M = v.get("sensor.supersample"), v.derived.margin_px
    texel = min(v.derived.gsd_aim_m) / (2 * s)
    return v, fs, mesh, ground, mats, by_id, tau_face, s, M, texel


def _band(grid, temps_eps):
    c = band_coefficients(grid, "resp")
    return sum(e * float(planck_radiance(grid.lam_m, np.array([t]))[0] @ c) for t, e in temps_eps)


def test_night_pane_shows_what_is_behind(tmp_path):
    """Given a pane (ε 0.25, τ 0.5 in MW) at 300 K over a 350 K plate (ε 0.9), at night with no atmosphere, When
    the frame is rendered and its radiometry computed, Then a pixel inside the pane has L = ε_g·B̄(300) +
    τ·ε_b·B̄(350) to 1e-9, and its truth layers name the pane (material, object, 300 K)."""
    v, fs, mesh, ground, mats, by_id, tau_face, s, M, texel = _setup(tmp_path, "MW0", NIGHT)
    pose, sun = fs.poses[0], fs.suns[0]
    assert sun.below_horizon
    rr = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face)
    assert rr.glass is not None and rr.diag["glass_samples"] == int(rr.glass.mask.sum()) > 0
    grid = v.derived.spectral
    ny, nx = pose.ny, pose.nx
    fr = compute_radiometry(rr.sample, mesh, ground, mats, sun, np.zeros(grid.n), none_state(grid), grid,
                            v.get("sensor.detector.kind"), s, M, ny, nx, "p0", glass=rr.glass)
    c = (ny - 1) // 2
    o = M * s + s // 2
    expected = _band(grid, [(T_PANE, 0.25), (T_HOT, 0.5 * EPS_HOT)])
    assert fr.rad.l_band[o + c * s, o + c * s] == pytest.approx(expected, rel=1e-9)
    assert fr.radiance_ap[c, c] == pytest.approx(expected, rel=1e-6)     # float32 pixel average
    assert rr.truth.material_id[c, c] == by_id["pane_test"].index
    assert rr.truth.object_id[c, c] == 0 and fr.truth_temperature_k[c, c] == T_PANE
    # the plate behind the pane is the opaque layer of the same samples
    assert np.all(rr.sample.hit_kind[rr.glass.mask] == 0)
    assert set(mesh.material_idx[rr.sample.face_idx[rr.glass.mask]].tolist()) == {by_id["hot_test"].index}


def test_band_without_transmittance_keeps_pane_opaque(tmp_path):
    """Given the same scene in LW, where the pane has no transmittance, When it is rendered, Then there is no
    glass layer and the centre pixel is the pane's own emission ε_g·B̄(300)."""
    v, fs, mesh, ground, mats, by_id, tau_face, s, M, texel = _setup(tmp_path, "LW0", NIGHT)
    assert not tau_face.any()
    pose, sun = fs.poses[0], fs.suns[0]
    rr = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face)
    assert rr.glass is None
    grid = v.derived.spectral
    fr = compute_radiometry(rr.sample, mesh, ground, mats, sun, np.zeros(grid.n), none_state(grid), grid,
                            v.get("sensor.detector.kind"), s, M, pose.ny, pose.nx, "p0", glass=rr.glass)
    c = (pose.ny - 1) // 2
    o = M * s + s // 2
    assert fr.rad.l_band[o + c * s, o + c * s] == pytest.approx(_band(grid, [(T_PANE, 0.85)]), rel=1e-9)


def _crosses_pane(pts, sun_dir, half=4.0, z=3.0):
    t = (z - pts[:, 2]) / sun_dir[2]
    hit = pts[:, :2] + t[:, None] * sun_dir[None, :2]
    return (np.abs(hit[:, 0]) < half) & (np.abs(hit[:, 1]) < half)


def test_sun_passes_through_pane_with_tau(tmp_path):
    """Given the scene at local noon in SW, When it is rendered, Then the pane casts no opaque shadow, plate
    points whose sun ray crosses the pane get sun factor τ = 0.7 and the others 1 (≤ 2 % edge mismatches), and
    the centre pixel equals the analytic day composite with that factor (1e-9)."""
    v, fs, mesh, ground, mats, by_id, tau_face, s, M, texel = _setup(tmp_path, "SW0")
    pose, sun = fs.poses[0], fs.suns[0]
    assert not sun.below_horizon
    rr = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face)
    sf = rr.sample
    plate = sf.hit_kind == 0
    sd = np.asarray(sun.dir_enu)
    assert np.all(sf.sunlit[plate] == 1)                                 # glass is not an opaque occluder
    behind = _crosses_pane(sf.point_m[plate], sd)
    f = sf.sun_factor[plate]
    assert behind.sum() > 100 and (~behind).sum() > 100
    mismatch = np.mean(np.where(behind, f != 0.7, f != 1.0))
    assert mismatch <= 0.02
    assert set(np.unique(f).tolist()) <= {0.7, 1.0}
    g = rr.glass.sample
    assert np.all(g.sunlit == 1) and np.all(g.sun_factor == 1.0)        # nothing above the pane
    grid = v.derived.spectral
    e_sun = np.full(grid.n, 1.0e8)                                       # W/(m²·m), flat test spectrum
    fr = compute_radiometry(sf, mesh, ground, mats, sun, e_sun, none_state(grid), grid,
                            v.get("sensor.detector.kind"), s, M, pose.ny, pose.nx, "p0", glass=rr.glass)
    c = (pose.ny - 1) // 2
    cos_i = sd[2]                                                        # both surfaces face +z
    cb = band_coefficients(grid, "resp")
    sun_band = float(e_sun @ cb) * cos_i / math.pi
    o = M * s + s // 2
    centre_pt = sf.point_m[o + c * s, o + c * s]
    assert _crosses_pane(centre_pt[None], sd)[0]
    pane = _band(grid, [(T_PANE, 0.2)]) + (1.0 - 0.2 - 0.7) * sun_band
    hot = _band(grid, [(T_HOT, EPS_HOT)]) + (1.0 - EPS_HOT) * sun_band * 0.7
    assert fr.rad.l_band[o + c * s, o + c * s] == pytest.approx(pane + 0.7 * hot, rel=1e-9)


def test_run_scenario_sees_through_pane_in_swir(tmp_path):
    """Given the noon scene run end to end in SW (P0), When the pane transmits (ε 0.2, τ 0.7) versus an opaque
    pane with the same reflectance (ε 0.9, τ 0), Then the clear pane pixel is brighter by the light from the
    sunlit plate behind it (≈ 1.49× analytically), the material truth names the pane in both runs, and only the
    clear run's metadata counts glass samples."""
    out = {}
    for name, tau, eps in (("clear", TAU_PANE, None), ("opaque", None, {"sw": 0.9, "mw": 0.9, "lw": 0.9})):
        d = tmp_path / name
        d.mkdir()
        cfg = _config(d, "SW0", tau=tau, eps=eps)
        cfg["output"] = {"truth": ["object_id", "material_id"]}
        run_ir_scenario(cfg, d / "run", backend="cpu")
        out[name] = (np.load(d / "run" / "radiance_ap.npy")[0], np.load(d / "run" / "truth_material_id.npy")[0],
                     json.loads((d / "run" / "metadata.json").read_text(encoding="utf-8")))
    c = 31
    assert out["clear"][0][c, c] == pytest.approx(1.49 * out["opaque"][0][c, c], rel=0.01)
    assert out["clear"][1][c, c] == out["opaque"][1][c, c]               # truth: the pane in both runs
    assert out["clear"][2]["diagnostics"]["glass_samples"] > 0
    assert "glass_samples" not in out["opaque"][2]["diagnostics"]


@pytest.mark.gpu
def test_glass_layer_cpu_gpu_identical(tmp_path):
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    v, fs, mesh, ground, mats, by_id, tau_face, s, M, texel = _setup(tmp_path, "SW0")
    a = render_view(mesh, ground, fs.poses[0], fs.suns[0], s, M, texel, "builtin", "cpu", tau_face)
    b = render_view(mesh, ground, fs.poses[0], fs.suns[0], s, M, texel, "builtin", "gpu", tau_face)
    assert np.array_equal(a.glass.mask, b.glass.mask)
    assert np.array_equal(a.sample.face_idx, b.sample.face_idx)
    assert np.array_equal(a.sample.sun_factor, b.sample.sun_factor)
    assert np.array_equal(a.glass.sample.sun_factor, b.glass.sample.sun_factor)


def test_hollow_house_seen_through_glass_roof_warns(tmp_path):
    """Given a hollow 6 × 6 × 3 m concrete box whose roof is glass_window, run through P1 in SW at noon, When the
    camera looks through the roof, Then the run warns BACK_FACES_THROUGH_GLASS for that object (the interior
    shows the inner side of solved walls) and not FACES_SEEN_FROM_BEHIND, and the roof pixels' truth is glass."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from ir_support import CUBE_QUADS_CAPS, CUBE_QUADS_SIDE, p1_config

    v = [(x * 3.0, y * 3.0, (z + 1) * 1.5) for x, y, z in
         [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]]
    lines = [f"v {x} {y} {z}" for x, y, z in v] + ["usemtl wall"]
    lines += ["f " + " ".join(map(str, q)) for q in CUBE_QUADS_SIDE + CUBE_QUADS_CAPS[:1]]
    lines += ["usemtl roof", "f " + " ".join(map(str, CUBE_QUADS_CAPS[1]))]
    obj = tmp_path / "house.obj"
    obj.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cfg = p1_config(tmp_path, preset="SW0", objects=[{
        "id": "house", "mesh_path": str(obj), "axes": "z_up",
        "parts": {"wall": {"material": "concrete_wall"}, "roof": {"material": "glass_window"}}}],
        thermal_over={"max_facet_m": 1.0})
    cfg["output"] = {"truth": ["material_id", "object_id"]}
    out = tmp_path / "run"
    run_ir_scenario(cfg, out, backend="cpu")
    meta = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    codes = [w["code"] for w in meta["warnings"]]
    assert "BACK_FACES_THROUGH_GLASS" in codes and "FACES_SEEN_FROM_BEHIND" not in codes
    assert meta["diagnostics"]["glass_samples"] > 0
    mat = np.load(out / "truth_material_id.npy")[0]
    assert int(mat[31, 31]) == meta["material_sources"]["glass_window"]["index"]


@pytest.mark.gpu
@pytest.mark.parametrize("mode", ["p0", "p1"])
def test_glass_radiometry_cpu_gpu_agree(tmp_path, mode):
    """The pane composite gives the same band radiance on the CPU and the CuPy spectral path (REQ-018 tolerance)."""
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    import cupy as cp
    v, fs, mesh, ground, mats, by_id, tau_face, s, M, texel = _setup(tmp_path, "SW0")
    pose, sun = fs.poses[0], fs.suns[0]
    rr = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face)
    grid = v.derived.spectral
    e_sun = np.full(grid.n, 1.0e8)
    out = []
    for xp in (np, cp):
        fr = compute_radiometry(rr.sample, mesh, ground, mats, sun, e_sun, none_state(grid), grid,
                                v.get("sensor.detector.kind"), s, M, pose.ny, pose.nx, mode, xp=xp,
                                origin_m=pose.origin_m, glass=rr.glass)
        out.append(fr.rad.l_band)
    assert np.allclose(out[0], out[1], rtol=1e-9, atol=0)


def test_sun_through_glass_warms_the_floor_inside(tmp_path):
    """REQ-030: Given a 6 × 6 × 3 m glass box over a concrete slab, run through P1 at local noon, When the glass
    passes sunlight (solar transmittance 0.775) versus the same glass made opaque to it, Then the slab under the
    glass is at least 5 K warmer with transmission, and the glass itself is unchanged within 1 K."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from ir_support import p1_config

    import yaml
    env = yaml.safe_load((REFERENCE_MATERIALS / "irsim_environment.yaml").read_text(encoding="utf-8"))
    glass = next(m for m in env["materials"] if m["id"] == "glass_window")
    assert glass["thermal"]["solar_transmittance"] == 0.775
    opaque = json.loads(json.dumps(glass))
    opaque["id"] = "glass_no_sun_test"
    del opaque["thermal"]["solar_transmittance"]
    db = tmp_path / "opaque_glass.yaml"
    db.write_text(json.dumps({"materials": [opaque]}), encoding="utf-8")

    def quad(a, b, c, d):
        return [a, b, c, d]
    h, z = 3.0, 3.0
    corners = [(-h, -h), (h, -h), (h, h), (-h, h)]
    v = [(x, y, 0.0) for x, y in corners] + [(x, y, z) for x, y in corners] + \
        [(-2.0, -2.0, 0.05), (2.0, -2.0, 0.05), (2.0, 2.0, 0.05), (-2.0, 2.0, 0.05)]
    glass_faces = [(1, 2, 6, 5), (2, 3, 7, 6), (3, 4, 8, 7), (4, 1, 5, 8), (5, 6, 7, 8)]
    lines = [f"v {x} {y} {zz}" for x, y, zz in v] + ["usemtl glass"]
    lines += ["f " + " ".join(map(str, q)) for q in glass_faces] + ["usemtl slab", "f 9 10 11 12"]
    obj = tmp_path / "glasshouse.obj"
    obj.write_text("\n".join(lines) + "\n", encoding="utf-8")
    face = {}
    for name, mat in (("clear", "glass_window"), ("opaque", "glass_no_sun_test")):
        d = tmp_path / name
        d.mkdir()
        cfg = p1_config(d, preset="LW0", objects=[{
            "id": "house", "mesh_path": str(obj), "axes": "z_up",
            "parts": {"glass": {"material": mat}, "slab": {"material": "concrete_pavement"}}}],
            thermal_over={"max_facet_m": 1.0})
        cfg["scene"]["materials_db"] = [str(REFERENCE_MATERIALS), str(db)]
        cfg["output"] = {"truth": ["object_id"], "face_temperature": True}
        run_ir_scenario(cfg, d / "run", backend="cpu")
        face[name] = np.load(d / "run" / "face_temperature_k.npy")[0].astype(np.float64)
    slab = face["clear"][-1] - face["opaque"][-1]
    assert slab >= 5.0, slab
    assert np.all(np.abs(face["clear"][8:10] - face["opaque"][8:10]) <= 1.0)  # the roof pane (two triangles)
