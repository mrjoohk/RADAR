"""REQ-032 panes behind panes: depth-peeled glass layers along the view and toward the sun.

Scene: a hot plate (16 m, z 0.5, 350 K) under pane A (14 m, z 3, 300 K) and pane B (8 m centred at x −4, z 5,
310 K), seen from GEOM-IR0 (45° from the west), so the centre ray crosses B, then A, then meets the plate.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from irsim.atmosphere.models import none_state
from irsim.config.validate import validate_ir_config
from irsim.errors import ConfigError, RenderError
from irsim.geometry.frames import build_frame_set
from irsim.radiometry.band import band_coefficients
from irsim.radiometry.planck import planck_radiance
from irsim.radiometry.radiance import compute_radiometry
from irsim.render.view import render_view
from irsim.runner.run import run_ir_scenario
from irsim.scenarios import REFERENCE_MATERIALS, geom_ir0_config
from irsim.scene.assembly import assemble_scene

EPS_A, TAU_A = {"sw": 0.2, "mw": 0.25, "lw": 0.85}, {"sw": 0.7, "mw": 0.5}
EPS_B, TAU_B = {"sw": 0.1, "mw": 0.3, "lw": 0.85}, {"sw": 0.6, "mw": 0.4}
EPS_HOT = 0.9
T_A, T_B, T_HOT = 300.0, 310.0, 350.0
NIGHT = "2026-06-21T12:00:00Z"
B_X, B_HALF, B_Z, A_HALF, A_Z = -4.0, 4.0, 5.0, 7.0, 3.0


def _db(tmp_path: Path, same: bool) -> Path:
    def pane(eps, tau):
        return {"model": "band_gray", **eps, "transmittance": tau, "source": "test pane"}
    mats = [{"id": "pane_a", "infrared": pane(EPS_A, TAU_A)},
            {"id": "pane_b", "infrared": pane(EPS_A, TAU_A) if same else pane(EPS_B, TAU_B)},
            {"id": "hot_test", "infrared": {"model": "band_gray", "sw": EPS_HOT, "mw": EPS_HOT, "lw": EPS_HOT,
                                            "source": "test plate"}}]
    path = tmp_path / "panes.yaml"
    path.write_text(json.dumps({"materials": mats}), encoding="utf-8")
    return path


def _config(tmp_path: Path, preset: str, time_utc=None, same=False, max_layers=None):
    def quad(cx, h, z):
        return [(cx - h, -h, z), (cx + h, -h, z), (cx + h, h, z), (cx - h, h, z)]
    v = quad(0.0, 8.0, 0.5) + quad(0.0, A_HALF, A_Z) + quad(B_X, B_HALF, B_Z)
    lines = [f"v {x} {y} {z}" for x, y, z in v]
    lines += ["usemtl hot", "f 1 2 3 4", "usemtl a", "f 5 6 7 8", "usemtl b", "f 9 10 11 12"]
    obj = tmp_path / "panes.obj"
    obj.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cfg = geom_ir0_config(preset, objects=[{"id": "scene", "mesh_path": str(obj), "axes": "z_up", "parts": {
        "hot": {"material": "hot_test", "temperature_k": T_HOT}, "a": {"material": "pane_a", "temperature_k": T_A},
        "b": {"material": "pane_b", "temperature_k": T_B}}}],
        materials_db=[str(REFERENCE_MATERIALS), str(_db(tmp_path, same))])
    cfg["sensor"]["fpa"] = {"nx": 64, "ny": 64}
    if time_utc:
        cfg["scene"]["time_utc"] = time_utc
    if max_layers is not None:
        cfg["render"] = {"max_glass_layers": max_layers}
    return cfg


def _setup(tmp_path, preset, time_utc=None, same=False):
    v = validate_ir_config(_config(tmp_path, preset, time_utc, same))
    fs = build_frame_set(v)
    mesh, ground, mats = assemble_scene(v)
    tau_face = np.array([mats[i].ir.tau for i in np.asarray(mesh.material_idx)])
    s, M = v.get("sensor.supersample"), v.derived.margin_px
    texel = min(v.derived.gsd_aim_m) / (2 * s)
    return v, fs, mesh, ground, mats, tau_face, s, M, texel


def _band(grid, temps_eps):
    c = band_coefficients(grid, "resp")
    return sum(e * float(planck_radiance(grid.lam_m, np.array([t]))[0] @ c) for t, e in temps_eps)


def _at(layer, flat_index):
    """Index of a full-grid sample inside a layer's 1-D sample."""
    where = np.full(layer.mask.size, -1, dtype=np.int64)
    where[layer.mask.reshape(-1)] = np.arange(int(layer.mask.sum()))
    return int(where[flat_index])


def test_night_two_panes_composite_back_to_front(tmp_path):
    """Given panes B (ε 0.3, τ 0.4) over A (ε 0.25, τ 0.5) over the 350 K plate at night in MW with no atmosphere,
    When rendered and composited, Then the centre sample is ε_B·B̄(310) + τ_B·(ε_A·B̄(300) + τ_A·ε·B̄(350)) to
    1e-9, the layers are B then A then none, ranges grow along the ray, and the truth names pane B; with
    max_glass_layers = 1 pane A is left out (ε_B·B̄(310) + τ_B·ε·B̄(350)) and the truncation is counted."""
    v, fs, mesh, ground, mats, tau_face, s, M, texel = _setup(tmp_path, "MW0", NIGHT)
    pose, sun = fs.poses[0], fs.suns[0]
    rr = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face)
    grid = v.derived.spectral
    by_id = {m.id: m for m in mats}
    c = (pose.ny - 1) // 2
    o = M * s + s // 2
    flat = (o + c * s) * rr.glass.mask.shape[1] + (o + c * s)
    first, second = rr.glass, rr.glass.behind
    assert second is not None and second.behind is None
    assert np.all(second.mask <= first.mask) and rr.diag["glass_deeper_samples"] == int(second.mask.sum()) > 0
    i1, i2 = _at(first, flat), _at(second, flat)
    assert i1 >= 0 and i2 >= 0
    mat_of = np.asarray(mesh.material_idx)
    assert mat_of[first.sample.face_idx[i1]] == by_id["pane_b"].index
    assert mat_of[second.sample.face_idx[i2]] == by_id["pane_a"].index
    assert first.sample.range_m[i1] < second.sample.range_m[i2] < rr.sample.range_m.reshape(-1)[flat]
    fr = compute_radiometry(rr.sample, mesh, ground, mats, sun, np.zeros(grid.n), none_state(grid), grid,
                            v.get("sensor.detector.kind"), s, M, pose.ny, pose.nx, "p0", glass=rr.glass)
    hot = _band(grid, [(T_HOT, EPS_HOT)])
    expected = _band(grid, [(T_B, 0.3)]) + 0.4 * (_band(grid, [(T_A, 0.25)]) + 0.5 * hot)
    assert fr.rad.l_band[o + c * s, o + c * s] == pytest.approx(expected, rel=1e-9)
    assert rr.truth.material_id[c, c] == by_id["pane_b"].index and fr.truth_temperature_k[c, c] == T_B
    one = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face, max_glass_layers=1)
    assert one.glass.behind is None and one.diag["glass_layers_truncated"] > 0
    fr1 = compute_radiometry(one.sample, mesh, ground, mats, sun, np.zeros(grid.n), none_state(grid), grid,
                             v.get("sensor.detector.kind"), s, M, pose.ny, pose.nx, "p0", glass=one.glass)
    assert fr1.rad.l_band[o + c * s, o + c * s] == pytest.approx(_band(grid, [(T_B, 0.3)]) + 0.4 * hot, rel=1e-9)
    with pytest.raises(RenderError, match="bad_max_glass_layers"):
        render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face, max_glass_layers=0)


def _crosses(pts, sun_dir, cx, half, z):
    t = (z - pts[:, 2]) / sun_dir[2]
    hit = pts[:, :2] + t[:, None] * sun_dir[None, :2]
    return (np.abs(hit[:, 0] - cx) < half) & (np.abs(hit[:, 1]) < half) & (t > 0)


def test_sun_through_two_panes_of_one_material(tmp_path):
    """Given both panes of one material (τ_sw 0.7) at local noon in SW, When rendered, Then plate points whose sun
    ray crosses both panes get factor 0.49, one pane 0.7 and none 1 (≤ 2 % edge mismatches), so the second pane
    of the same τ is no longer skipped, and pane-A samples under pane B get 0.7."""
    v, fs, mesh, ground, mats, tau_face, s, M, texel = _setup(tmp_path, "SW0", same=True)
    pose, sun = fs.poses[0], fs.suns[0]
    assert not sun.below_horizon
    sd = np.asarray(sun.dir_enu)
    rr = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face)
    plate = rr.sample.hit_kind.reshape(-1) == 0
    pts = rr.sample.point_m.reshape(-1, 3)[plate]
    n = _crosses(pts, sd, 0.0, A_HALF, A_Z).astype(int) + _crosses(pts, sd, B_X, B_HALF, B_Z).astype(int)
    expect = np.array([1.0, 0.7, 0.49])[n]
    f = rr.sample.sun_factor.reshape(-1)[plate]
    assert (n == 2).sum() > 100 and (n == 1).sum() > 100 and (n == 0).sum() > 100
    assert np.mean(~np.isclose(f, expect, rtol=0, atol=1e-12)) <= 0.02
    layers = [rr.glass, rr.glass.behind]
    a_samples = [(g.sample.point_m, g.sample.sun_factor) for g in layers if g is not None]
    pa = np.concatenate([p for p, _ in a_samples])
    fa = np.concatenate([q for _, q in a_samples])
    on_a = np.isclose(pa[:, 2], A_Z)
    under_b = _crosses(pa[on_a], sd, B_X, B_HALF, B_Z)
    assert under_b.sum() > 20
    assert np.mean(~np.isclose(fa[on_a], np.where(under_b, 0.7, 1.0), rtol=0, atol=1e-12)) <= 0.02


def test_day_two_panes_match_analytic(tmp_path):
    """Given panes B (τ_sw 0.6) over A (τ_sw 0.7) at noon in SW with a flat 1e8 W/(m²·m) sun and no atmosphere,
    When a sample sees B, then A, then the plate, and the sun ray of A's point and of the plate's point crosses
    both panes above them, Then its radiance is the back-to-front composite with sun factors 0.6 on A and 0.42
    on the plate (1e-9)."""
    v, fs, mesh, ground, mats, tau_face, s, M, texel = _setup(tmp_path, "SW0")
    pose, sun = fs.poses[0], fs.suns[0]
    sd = np.asarray(sun.dir_enu)
    rr = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face)
    grid = v.derived.spectral
    e_sun = np.full(grid.n, 1.0e8)
    fr = compute_radiometry(rr.sample, mesh, ground, mats, sun, e_sun, none_state(grid), grid,
                            v.get("sensor.detector.kind"), s, M, pose.ny, pose.nx, "p0", glass=rr.glass)
    second = rr.glass.behind
    flats = np.flatnonzero(second.mask.reshape(-1))
    p_plate = rr.sample.point_m.reshape(-1, 3)[flats]
    p_a = second.sample.point_m[[_at(second, f) for f in flats]]
    ok = (_crosses(p_plate, sd, 0.0, A_HALF - 0.5, A_Z) & _crosses(p_plate, sd, B_X, B_HALF - 0.5, B_Z)
          & _crosses(p_a, sd, B_X, B_HALF - 0.5, B_Z) & (rr.sample.hit_kind.reshape(-1)[flats] == 0))
    assert ok.sum() > 10
    flat = int(flats[np.argmax(ok)])
    i2 = _at(second, flat)
    assert rr.sample.sun_factor.reshape(-1)[flat] == pytest.approx(0.42, abs=1e-12)
    assert second.sample.sun_factor[i2] == pytest.approx(0.6, abs=1e-12)
    assert rr.glass.sample.sun_factor[_at(rr.glass, flat)] == 1.0
    sun_band = float(e_sun @ band_coefficients(grid, "resp")) * sd[2] / math.pi
    pane_b = _band(grid, [(T_B, 0.1)]) + (1.0 - 0.1 - 0.6) * sun_band
    pane_a = _band(grid, [(T_A, 0.2)]) + (1.0 - 0.2 - 0.7) * sun_band * 0.6
    hot = _band(grid, [(T_HOT, EPS_HOT)]) + (1.0 - EPS_HOT) * sun_band * 0.42
    assert fr.rad.l_band.reshape(-1)[flat] == pytest.approx(pane_b + 0.6 * (pane_a + 0.7 * hot), rel=1e-9)


@pytest.mark.gpu
def test_glass_layers_cpu_gpu_identical(tmp_path):
    """Given the two-pane noon scene, When rendered on the CPU and the GPU backend, Then every layer's mask, faces
    and sun factors are identical."""
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    v, fs, mesh, ground, mats, tau_face, s, M, texel = _setup(tmp_path, "SW0", same=True)
    a = render_view(mesh, ground, fs.poses[0], fs.suns[0], s, M, texel, "builtin", "cpu", tau_face)
    b = render_view(mesh, ground, fs.poses[0], fs.suns[0], s, M, texel, "builtin", "gpu", tau_face)
    assert np.array_equal(a.sample.sun_factor, b.sample.sun_factor)
    ga, gb = a.glass, b.glass
    depth = 0
    while ga is not None or gb is not None:
        assert ga is not None and gb is not None
        assert np.array_equal(ga.mask, gb.mask) and np.array_equal(ga.sample.face_idx, gb.sample.face_idx)
        assert np.array_equal(ga.sample.sun_factor, gb.sample.sun_factor)
        ga, gb, depth = ga.behind, gb.behind, depth + 1
    assert depth == 2


def test_run_warns_when_panes_are_truncated(tmp_path):
    """Given the two-pane scene run end to end with render.max_glass_layers = 1, When it finishes, Then it warns
    GLASS_LAYERS_TRUNCATED; with the default (4) it does not, and 0 or 17 is a ConfigError (out_of_range)."""
    codes = {}
    for name, m in (("one", 1), ("default", None)):
        d = tmp_path / name
        d.mkdir()
        run_ir_scenario(_config(d, "MW0", NIGHT, max_layers=m), d / "run", backend="cpu")
        meta = json.loads((d / "run" / "metadata.json").read_text(encoding="utf-8"))
        codes[name] = {w["code"] for w in meta["warnings"]}
    assert "GLASS_LAYERS_TRUNCATED" in codes["one"] and "GLASS_LAYERS_TRUNCATED" not in codes["default"]
    for bad in (0, 17):
        with pytest.raises(ConfigError, match="out_of_range"):
            validate_ir_config(_config(tmp_path, "MW0", NIGHT, max_layers=bad))


def test_double_glazing_dims_the_sun_in_the_thermal_model(tmp_path):
    """REQ-033: Given a concrete slab under a single glass_window roof (z 3) versus a double one (z 3 and 3.1, solar
    transmittance 0.775 each), run through P1 at local noon, When the face temperatures are compared, Then the
    slab under the double roof is at least 1.5 K cooler (it gets 0.775² instead of 0.775 of the sun) and the
    slab in the open, outside both roofs, agrees within 0.05 K."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from ir_support import p1_config

    face = {}
    for name, roofs in (("single", (3.0,)), ("double", (3.0, 3.1))):
        d = tmp_path / name
        d.mkdir()
        lines = ["v -2 -2 0.05", "v 2 -2 0.05", "v 2 2 0.05", "v -2 2 0.05",
                 "v 8 -2 0.05", "v 12 -2 0.05", "v 12 2 0.05", "v 8 2 0.05"]
        for z in roofs:
            lines += [f"v -4 -4 {z}", f"v 4 -4 {z}", f"v 4 4 {z}", f"v -4 4 {z}"]
        lines += ["usemtl slab", "f 1 2 3 4", "f 5 6 7 8", "usemtl glass"]
        lines += [f"f {9 + 4 * i} {10 + 4 * i} {11 + 4 * i} {12 + 4 * i}" for i in range(len(roofs))]
        obj = d / "scene.obj"
        obj.write_text("\n".join(lines) + "\n", encoding="utf-8")
        cfg = p1_config(d, objects=[{"id": "scene", "mesh_path": str(obj), "axes": "z_up", "parts": {
            "slab": {"material": "concrete_pavement"}, "glass": {"material": "glass_window"}}}],
            thermal_over={"max_facet_m": 1.0})
        cfg["output"] = {"truth": ["object_id"], "face_temperature": True}
        run_ir_scenario(cfg, d / "run", backend="cpu")
        face[name] = np.load(d / "run" / "face_temperature_k.npy")[0].astype(np.float64)
    under = face["single"][0:2].mean() - face["double"][0:2].mean()
    assert under >= 1.5, under
    assert abs(face["single"][2:4].mean() - face["double"][2:4].mean()) <= 0.05


def test_panes_a_centimetre_apart_peel_in_view_and_sun(tmp_path):
    """D1-I-01: Given two panes of one material (τ_sw 0.7) 12 mm apart (z 3 and 3.012) over the plate, seen from
    4.2 km at noon in SW, When rendered, Then the centre sample has two glass layers (the view peels at 1 mm or
    2⁻²⁰ of the range, here 4 mm) and plate points under both panes get sun factor 0.49, so view and sun agree."""
    global B_X, B_HALF, B_Z
    saved = (B_X, B_HALF, B_Z)
    B_X, B_HALF, B_Z = 0.0, A_HALF, A_Z + 0.012
    try:
        v, fs, mesh, ground, mats, tau_face, s, M, texel = _setup(tmp_path, "SW0", same=True)
    finally:
        B_X, B_HALF, B_Z = saved
    pose, sun = fs.poses[0], fs.suns[0]
    rr = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face)
    c = (pose.ny - 1) // 2
    o = M * s + s // 2
    flat = (o + c * s) * rr.glass.mask.shape[1] + (o + c * s)
    assert rr.glass.behind is not None and _at(rr.glass.behind, flat) >= 0
    first = rr.glass.sample.point_m[_at(rr.glass, flat), 2]
    second = rr.glass.behind.sample.point_m[_at(rr.glass.behind, flat), 2]
    assert first == pytest.approx(A_Z + 0.012) and second == pytest.approx(A_Z)
    assert rr.sample.sun_factor.reshape(-1)[flat] == pytest.approx(0.49, abs=1e-12)


def test_sun_layers_beyond_the_limit_are_counted(tmp_path):
    """D1-I-02: Given both panes of one material at noon, When rendered with max_glass_layers = 1, Then the plate
    points the second pane would dim toward the sun are counted in glass_sun_layers_truncated (> 100) and keep
    0.7; with the default 4 the count is 0."""
    v, fs, mesh, ground, mats, tau_face, s, M, texel = _setup(tmp_path, "SW0", same=True)
    pose, sun = fs.poses[0], fs.suns[0]
    one = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face, max_glass_layers=1)
    four = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face)
    assert one.diag["glass_sun_layers_truncated"] > 100 and four.diag["glass_sun_layers_truncated"] == 0
    assert np.min(one.sample.sun_factor) == pytest.approx(0.7) and np.min(four.sample.sun_factor) == pytest.approx(0.49)


def test_points_facing_away_from_the_sun_keep_factor_one():
    """D1-I-04: Given one pane (τ 0.7) at z 3 and points under it facing up and facing down, When the sun factor is
    taken for a zenith sun, Then the up-facing points get 0.7 and the down-facing ones 1."""
    from irsim.render.view import _sun_through_glass
    from irsim.types import SceneMesh
    v = np.array([(-2.0, -2.0, 3.0), (2.0, -2.0, 3.0), (2.0, 2.0, 3.0), (-2.0, 2.0, 3.0)])
    f = np.array([[0, 1, 2], [0, 2, 3]], np.int32)
    k = np.zeros(2, np.int16)
    mesh = SceneMesh(v, f, np.tile([0.0, 0.0, 1.0], (2, 1)), np.full(2, 8.0), k, k, k, np.full(2, 300.0), ("p",))
    pts = np.array([[0.1, 0.2, 0.0], [0.3, -0.4, 0.0]])
    nrm = np.array([[0.0, 0.0, 1.0], [0.0, 0.0, -1.0]])
    corners = np.array([[x, y, z] for x in (-3, 3) for y in (-3, 3) for z in (0, 4)], dtype=float)
    (fac,), trunc = _sun_through_glass(mesh, np.full(2, 0.7), [0.0, 0.0, 1.0], corners, 0.05, "cpu", 4, [(pts, nrm)])
    assert fac.tolist() == [0.7, 1.0] and trunc == 0


class _FakeTexture:
    """Material map stand-in: the listed faces sample the given material (the map lookup is the boundary)."""

    def __init__(self, face_to_mat):
        self.m = face_to_mat

    def sample_material(self, face, point, vertices, faces, base):
        out = np.asarray(base, dtype=np.int16).reshape(-1).copy()
        f = np.asarray(face).reshape(-1)
        for k, mi in self.m.items():
            out[f == k] = mi
        return out


def test_mapped_glass_on_an_opaque_face_is_drawn_opaque(tmp_path):
    """D1-I-03: Given pane A's faces given the opaque plate material while a material map paints them pane_a
    (ε_sw 0.2, τ 0.7), at noon in SW with a flat sun, When rendered and composited, Then A is not a glass layer,
    an A sample seen directly has L = 0.2·B̄(300) + (1 − 0.2)·E·cos/π·f_sun (no τ hole in the reflectance) to
    1e-9, and the frame counts those samples in mapped_glass."""
    import dataclasses
    v, fs, mesh, ground, mats, tau_face, s, M, texel = _setup(tmp_path, "SW0")
    by = {m.id: m for m in mats}
    a_faces = np.flatnonzero(np.asarray(mesh.material_idx) == by["pane_a"].index)
    mat = np.asarray(mesh.material_idx).copy()
    mat[a_faces] = by["hot_test"].index
    mapped = dataclasses.replace(mesh, material_idx=mat.astype(np.int16),
                                 texture=_FakeTexture({int(f): by["pane_a"].index for f in a_faces}))
    tau_m = np.array([mats[i].ir.tau for i in np.asarray(mapped.material_idx)])
    pose, sun = fs.poses[0], fs.suns[0]
    rr = render_view(mapped, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_m)
    grid = v.derived.spectral
    e_sun = np.full(grid.n, 1.0e8)
    fr = compute_radiometry(rr.sample, mapped, ground, mats, sun, e_sun, none_state(grid), grid,
                            v.get("sensor.detector.kind"), s, M, pose.ny, pose.nx, "p0", glass=rr.glass)
    face = rr.sample.face_idx.reshape(-1)
    seen_a = (np.isin(face, a_faces) & (rr.sample.hit_kind.reshape(-1) == 0)
              & ~(rr.glass.mask.reshape(-1) if rr.glass is not None else False))
    assert seen_a.sum() > 50 and fr.mapped_glass >= seen_a.sum()
    i = int(np.flatnonzero(seen_a)[0])
    sd = np.asarray(sun.dir_enu)
    sun_band = float(e_sun @ band_coefficients(grid, "resp")) * sd[2] / math.pi
    f_sun = rr.sample.sun_factor.reshape(-1)[i]
    expected = _band(grid, [(T_A, 0.2)]) + 0.8 * sun_band * f_sun
    assert fr.rad.l_band.reshape(-1)[i] == pytest.approx(expected, rel=1e-9)


def test_inner_pane_of_close_double_glazing_gets_the_outer_tau():
    """Review D1-I-N01: Given one pane (τ 0.7, z 3, 4 × 4 m) and points on its own plane, 6 mm below it and
    0.5 m below it, with a 4 cm texel and a 15° sun (slope bias would be ~1.6 cm), When the sun factor is taken,
    Then points on the pane's plane keep 1 (their own or a flush surface) and both points below get 0.7."""
    from irsim.render.view import _sun_through_glass
    from irsim.types import SceneMesh
    v = np.array([(-2.0, -2.0, 3.0), (2.0, -2.0, 3.0), (2.0, 2.0, 3.0), (-2.0, 2.0, 3.0)])
    f = np.array([[0, 1, 2], [0, 2, 3]], np.int32)
    k = np.zeros(2, np.int16)
    mesh = SceneMesh(v, f, np.tile([0.0, 0.0, 1.0], (2, 1)), np.full(2, 8.0), k, k, k, np.full(2, 300.0), ("p",))
    w = np.array([np.sin(np.radians(15.0)), 0.0, np.cos(np.radians(15.0))])
    rng = np.random.default_rng(5)
    xy = rng.uniform(-1.2, 1.2, (200, 2))
    pts = np.concatenate([np.column_stack([xy, np.full(200, z)]) for z in (3.0, 2.994, 2.5)])
    nrm = np.tile([0.0, 0.0, 1.0], (600, 1))
    corners = np.array([[x, y, z] for x in (-3, 3) for y in (-3, 3) for z in (0, 4)], dtype=float)
    (fac,), _ = _sun_through_glass(mesh, np.full(2, 0.7), w, corners, 0.04, "cpu", 4, [(pts, nrm)])
    assert np.all(fac[:200] == 1.0)
    assert np.all(fac[200:] == 0.7)


# ------------------------------------------------------------------ REQ-034 angle-dependent panes
def _angular_setup(tmp_path, preset, time_utc=None):
    """Hot plate (16 m, z 0.5, 350 K, ε 0.9) under one pane A (14 m, z 3, 300 K) with refractive index 1.51/1.46."""
    pane = {"model": "band_gray", **EPS_A, "transmittance": TAU_A, "refractive_index": {"sw": 1.51, "mw": 1.46},
            "source": "test pane"}
    db = tmp_path / "angular.yaml"
    db.write_text(json.dumps({"materials": [{"id": "pane_a", "infrared": pane}, {"id": "hot_test", "infrared": {
        "model": "band_gray", "sw": EPS_HOT, "mw": EPS_HOT, "lw": EPS_HOT, "source": "test plate"}}]}),
        encoding="utf-8")
    obj = tmp_path / "angular.obj"
    v = [(-8, -8, 0.5), (8, -8, 0.5), (8, 8, 0.5), (-8, 8, 0.5), (-7, -7, 3), (7, -7, 3), (7, 7, 3), (-7, 7, 3)]
    obj.write_text("\n".join([f"v {x} {y} {z}" for x, y, z in v] + ["usemtl hot", "f 1 2 3 4", "usemtl a",
                                                                     "f 5 6 7 8"]) + "\n", encoding="utf-8")
    cfg = geom_ir0_config(preset, objects=[{"id": "scene", "mesh_path": str(obj), "axes": "z_up", "parts": {
        "hot": {"material": "hot_test", "temperature_k": T_HOT}, "a": {"material": "pane_a", "temperature_k": T_A}}}],
        materials_db=[str(REFERENCE_MATERIALS), str(db)])
    cfg["sensor"]["fpa"] = {"nx": 64, "ny": 64}
    if time_utc:
        cfg["scene"]["time_utc"] = time_utc
    v = validate_ir_config(cfg)
    fs = build_frame_set(v)
    mesh, ground, mats = assemble_scene(v)
    tau_face = np.array([mats[i].ir.tau for i in np.asarray(mesh.material_idx)])
    s, M = v.get("sensor.supersample"), v.derived.margin_px
    return v, fs, mesh, ground, mats, tau_face, s, M, min(v.derived.gsd_aim_m) / (2 * s)


def test_angle_dependent_pane_composite_at_night(tmp_path):
    """REQ-034: Given pane A (MW ε0 0.25, τ0 0.5, n 1.46) over the 350 K plate at night with no atmosphere, seen at
    about 45°, When rendered and composited (P1, the pane is not gray-isotropic), Then the centre sample is
    ε(θ)·B̄(300) + τ(θ)·0.9·B̄(350) with θ the pane sample's view angle (1e-9), and τ(θ) is below τ0."""
    v, fs, mesh, ground, mats, tau_face, s, M, texel = _angular_setup(tmp_path, "MW0", NIGHT)
    pane = {m.id: m for m in mats}["pane_a"]
    assert not pane.ir.emis.is_gray_isotropic
    pose, sun = fs.poses[0], fs.suns[0]
    rr = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face)
    grid = v.derived.spectral
    fr = compute_radiometry(rr.sample, mesh, ground, mats, sun, np.zeros(grid.n), none_state(grid), grid,
                            v.get("sensor.detector.kind"), s, M, pose.ny, pose.nx, "p1", origin_m=pose.origin_m,
                            glass=rr.glass)
    c = (pose.ny - 1) // 2
    o = M * s + s // 2
    flat = (o + c * s) * rr.glass.mask.shape[1] + (o + c * s)
    cv = np.array([rr.glass.sample.cos_view[_at(rr.glass, flat)]])
    eps_t, tau_t = pane.ir.emissivity(cv)[0, 0], pane.ir.transmittance(cv)[0]
    assert tau_t < 0.5 - 0.01
    expected = _band(grid, [(T_A, eps_t)]) + tau_t * _band(grid, [(T_HOT, EPS_HOT)])
    assert fr.rad.l_band.reshape(-1)[flat] == pytest.approx(expected, rel=1e-9)


def test_sun_through_an_angle_dependent_pane(tmp_path):
    """REQ-034: Given pane A (SW τ0 0.7, n 1.51) at local noon, When rendered with the runner's per-face τ(θ_i),
    Then plate points under the pane get τ(cos θ_i = sun_z) (1e-12; edge texels ≤ 2 %) instead of 0.7."""
    from types import SimpleNamespace

    from irsim.runner.run import pane_tau_at
    v, fs, mesh, ground, mats, tau_face, s, M, texel = _angular_setup(tmp_path, "SW0")
    pose, sun = fs.poses[0], fs.suns[0]
    at = pane_tau_at(SimpleNamespace(materials=mats, mesh=mesh))
    rr = render_view(mesh, ground, pose, sun, s, M, texel, "builtin", "cpu", tau_face, pane_tau_at=at)
    sd = np.asarray(sun.dir_enu)
    want = {m.id: m for m in mats}["pane_a"].ir.transmittance(np.array([sd[2]]))[0]
    assert want < 0.7
    plate = rr.sample.hit_kind.reshape(-1) == 0
    pts = rr.sample.point_m.reshape(-1, 3)[plate]
    under = _crosses(pts, sd, 0.0, A_HALF - 0.2, A_Z)
    f = rr.sample.sun_factor.reshape(-1)[plate]
    assert under.sum() > 100 and np.mean(~np.isclose(f[under], want, rtol=0, atol=1e-12)) <= 0.02
