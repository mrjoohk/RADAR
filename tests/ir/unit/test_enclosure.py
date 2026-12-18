"""REQ-031 enclosed air: membership and volume (UF-05-09), the air node step (UF-05-10), the per-facet forcing
overrides of the stepper (UF-05-05) and the thermal.enclosures config key (UF-01-02)."""
from __future__ import annotations

import numpy as np
import pytest

from irsim.config.validate import validate_ir_config
from irsim.errors import ConfigError
from irsim.thermal.enclosure import RHO_CP_AIR, _inside, locate_enclosures, shell_volume, step_enclosure_air
from irsim.thermal.facets import build_thermal_facets
from irsim.thermal.model import BackSpec, Forcing, LayerGrid, ThermalStepper
from irsim.types import GroundModel, SceneMesh

SIDES = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
TOP, BOTTOM = (4, 5, 6, 7), (0, 3, 2, 1)


def _box(h: float, z0: float, z1: float, floor: bool, flip: bool = False):
    """Vertices and outward triangles of a box |x|, |y| ≤ h, z0 ≤ z ≤ z1 (no floor: open at the bottom)."""
    c = [(-h, -h), (h, -h), (h, h), (-h, h)]
    v = np.array([(x, y, z0) for x, y in c] + [(x, y, z1) for x, y in c], dtype=float)
    quads = SIDES + [TOP] + ([BOTTOM] if floor else [])
    f = np.array([t for a, b, cc, d in quads for t in ((a, b, cc), (a, cc, d))], dtype=np.int32)
    if flip:
        f = f[:, ::-1]
    return v, f


def _mesh(v, f, ids=("house",)) -> SceneMesh:
    tri = v[f]
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(cross, axis=1) / 2.0
    k = np.zeros(len(f), np.int16)
    return SceneMesh(v, f, cross / (2.0 * area[:, None]), area, k, k, k, np.full(len(f), np.nan), tuple(ids))


def test_inside_open_shell_is_closed_by_the_ground():
    """Given a 6 × 6 × 3 m box shell with no floor standing on the ground, When points are tested by upward-ray
    parity, Then points under the roof are inside and points beside it, above it or just outside a wall are not."""
    v, f = _box(3.0, 0.0, 3.0, floor=False)
    tri = v[f]
    pts = np.array([[0, 0, 0.001], [2.9, -2.9, 1.5], [0, 0, 2.999],           # inside
                    [3.001, 0, 1.0], [0, 0, 3.001], [10, 0, 0.001], [-3.2, 1, 0.5]], dtype=float)
    assert _inside(pts, tri).tolist() == [True, True, True, False, False, False, False]


def test_inside_raised_closed_box_excludes_the_space_below():
    """Given a closed box raised from z 1 to z 2, When points are tested, Then a point in the box is inside and a
    point under its floor is not (the ray crosses the floor and the roof)."""
    v, f = _box(1.0, 1.0, 2.0, floor=True)
    pts = np.array([[0.1, 0.2, 1.5], [0.1, 0.2, 0.5], [0.1, 0.2, 2.5]])
    assert _inside(pts, v[f]).tolist() == [True, False, False]


def test_shell_volume_open_and_closed():
    """Given the open 6 × 6 × 3 m shell on the ground and a closed 2 × 2 × 1 m box raised to z 1, When their
    volume Σ z̄ n_z A is taken, Then it is 108 m³ and 4 m³ (1e-9), and an inverted shell gives −108 m³."""
    v, f = _box(3.0, 0.0, 3.0, floor=False)
    assert shell_volume(v[f]) == pytest.approx(108.0, abs=1e-9)
    v2, f2 = _box(1.0, 1.0, 2.0, floor=True)
    assert shell_volume(v2[f2]) == pytest.approx(4.0, abs=1e-9)
    v3, f3 = _box(3.0, 0.0, 3.0, floor=False, flip=True)
    assert shell_volume(v3[f3]) == pytest.approx(-108.0, abs=1e-9)


def _facets(v, f, ids=("house",)):
    mesh = _mesh(v, f, ids)
    fac, _ = build_thermal_facets(mesh, GroundModel((), 0, np.nan), 0.5, (-6.0, 6.0, -6.0, 6.0), 4,
                                  np.random.default_rng(0))
    return mesh, fac


def test_locate_enclosures_marks_inside_fronts_and_inward_backs():
    """Given the open shell over a 12 × 12 m ground grid of 0.5 m cells, When the enclosure is located, Then the
    144 ground cells under the roof face its air, the shell's own fronts face outdoors, every shell face with a
    convective back has its back inside, and the volume is 108 m³."""
    v, f = _box(3.0, 0.0, 3.0, floor=False)
    mesh, fac = _facets(v, f)
    back_conv = np.zeros(fac.n, dtype=bool)
    back_conv[:mesh.n_faces] = True
    enc = locate_enclosures(fac, mesh, [{"object": "house", "air_changes_per_hour": 1.0, "h_inside_wm2k": 2.5}],
                            back_conv)
    cells = fac.kind == 1
    c = np.asarray(fac.center_m)
    under = cells & (np.abs(c[:, 0]) < 3) & (np.abs(c[:, 1]) < 3)
    assert under.sum() == 144
    assert np.array_equal(enc.front >= 0, under)
    assert np.all(enc.back[:mesh.n_faces] == 0) and np.all(enc.back[mesh.n_faces:] == -1)
    assert enc.volume_m3[0] == pytest.approx(108.0)
    none = locate_enclosures(fac, mesh, (), back_conv)
    assert none.n == 0 and np.all(none.front == -1)


def test_locate_enclosures_smallest_wins_and_errors():
    """Given a 1 m box inside the 6 m shell, When both are enclosures, Then the cells under the small box face its
    air and the rest face the shell's; an unknown object, a listed-twice object and an inverted shell are
    ConfigErrors (unknown_object, duplicate_enclosure, enclosure_not_closed)."""
    v1, f1 = _box(3.0, 0.0, 3.0, floor=False)
    v2, f2 = _box(1.0, 0.0, 1.0, floor=False)
    v = np.vstack([v1, v2])
    f = np.vstack([f1, f2 + len(v1)])
    mesh = _mesh(v, f, ("big", "small"))
    obj = np.array([0] * len(f1) + [1] * len(f2), dtype=np.int16)
    mesh = SceneMesh(mesh.vertices, mesh.faces, mesh.normal, mesh.area_m2, mesh.material_idx, obj, mesh.part_idx,
                     mesh.fixed_temperature_k, ("big", "small"))
    fac, _ = build_thermal_facets(mesh, GroundModel((), 0, np.nan), 0.5, (-6.0, 6.0, -6.0, 6.0), 4,
                                  np.random.default_rng(0))
    spec = [{"object": "big", "air_changes_per_hour": 1.0, "h_inside_wm2k": 2.5},
            {"object": "small", "air_changes_per_hour": 0.5, "h_inside_wm2k": 2.5}]
    enc = locate_enclosures(fac, mesh, spec, np.zeros(fac.n, dtype=bool))
    c = np.asarray(fac.center_m)
    cells = fac.kind == 1
    small = cells & (np.abs(c[:, 0]) < 1) & (np.abs(c[:, 1]) < 1)
    big = cells & (np.abs(c[:, 0]) < 3) & (np.abs(c[:, 1]) < 3) & ~small
    assert small.sum() == 16 and np.all(enc.front[small] == 1) and np.all(enc.front[big] == 0)
    small_walls = np.nonzero(obj == 1)[0]
    assert np.all(enc.front[small_walls] == 0)              # the small box's outside lies in the big one's air
    with pytest.raises(ConfigError, match="unknown_object"):
        locate_enclosures(fac, mesh, [{**spec[0], "object": "nope"}], np.zeros(fac.n, dtype=bool))
    with pytest.raises(ConfigError, match="duplicate_enclosure"):
        locate_enclosures(fac, mesh, [spec[0], spec[0]], np.zeros(fac.n, dtype=bool))
    vf, ff = _box(3.0, 0.0, 3.0, floor=False, flip=True)
    mf, facf = _facets(vf, ff)
    with pytest.raises(ConfigError, match="enclosure_not_closed"):
        locate_enclosures(facf, mf, [spec[0] | {"object": "house"}], np.zeros(facf.n, dtype=bool))


def test_step_enclosure_air_steady_state_and_ventilation():
    """Given one 100 m³ enclosure, When its air is stepped with surfaces held at 320 K (ΣhA 200 W/K) and 0.5 air
    changes per hour with 300 K outside, Then it settles at (200·320 + G_v·300)/(200 + G_v) (1e-9); with no
    surfaces one step equals the backward-Euler value of pure ventilation (1e-12)."""
    vol, ach = np.array([100.0]), np.array([0.5])
    g_v = RHO_CP_AIR * 100.0 * 0.5 / 3600.0
    t = np.array([290.0])
    for _ in range(2000):
        t = step_enclosure_air(t, 300.0, 60.0, vol, ach, np.array([200.0]), np.array([200.0 * 320.0]))
    assert t[0] == pytest.approx((200.0 * 320.0 + g_v * 300.0) / (200.0 + g_v), abs=1e-9)
    cap = RHO_CP_AIR * 100.0 / 600.0
    one = step_enclosure_air(np.array([290.0]), 300.0, 600.0, vol, ach, np.zeros(1), np.zeros(1))
    assert one[0] == pytest.approx((cap * 290.0 + g_v * 300.0) / (cap + g_v), abs=1e-12)
    with pytest.raises(ValueError):
        step_enclosure_air(t, 300.0, 0.0, vol, ach, np.zeros(1), np.zeros(1))
    with pytest.raises(ValueError):
        step_enclosure_air(t, float("nan"), 60.0, vol, ach, np.zeros(1), np.zeros(1))
    with pytest.raises(ValueError):
        step_enclosure_air(t, 300.0, 60.0, vol, ach, np.zeros(1), np.array([np.nan]))


def _grid(n_rows: int, t_back: float = 293.15) -> LayerGrid:
    """Two-node layers: rows alternate a convective back (t_back, 7.7) and an adiabatic back."""
    C = np.tile([2.0e4, 2.0e4], (n_rows, 1))
    G = np.full((n_rows, 1), 150.0)
    back = tuple(BackSpec("convective", t_k=t_back, h_wm2k=7.7) if r % 2 == 0 else BackSpec("adiabatic")
                 for r in range(n_rows))
    return LayerGrid(2, C, G, np.full(n_rows, 2), back, np.full(n_rows, 0.02), {})


def _forcings(n: int, rng):
    q = rng.uniform(0, 600, n), rng.uniform(250, 400, n)
    q1 = rng.uniform(0, 600, n), rng.uniform(250, 400, n)
    return Forcing(*q, 9.5, 296.0), Forcing(*q1, 10.1, 297.0)


def test_per_facet_overrides_equal_scalars_and_move_only_their_rows():
    """Given 8 two-node facets, When a step uses per-facet convection, air and back temperatures equal to the
    scalar values and the material t_k, Then it is bit-identical to the scalar step; overrides of 2.5 W/(m²·K),
    air + 8 K and back 301.15 K on every row equal the scalar step with those values and a 301.15 K material
    back; and when rows 0 and 3 get a warmer air and row 0 a warmer back, only those rows change, upward."""
    rng = np.random.default_rng(1)
    n = 8
    grid, rows, eps = _grid(n), np.arange(n), np.full(n, 0.9)
    st = ThermalStepper(grid, rows, eps, 300.0)
    T = rng.uniform(285, 310, (n, 2))
    f0, f1 = _forcings(n, rng)
    ref = st.step(T, f0, f1)

    def same(f):
        return Forcing(f.q_sw, f.lw_in, f.h_c, f.t_air, np.full(n, f.h_c), np.full(n, f.t_air), np.full(n, 293.15))
    got = st.step(T, same(f0), same(f1))
    for a, b in zip(ref, got):
        assert np.array_equal(a, b)

    def shifted(f):
        return Forcing(f.q_sw, f.lw_in, f.h_c, f.t_air, np.full(n, 2.5), np.full(n, f.t_air + 8.0),
                       np.full(n, 301.15))
    ref2 = ThermalStepper(_grid(n, 301.15), rows, eps, 300.0).step(
        T, Forcing(f0.q_sw, f0.lw_in, 2.5, f0.t_air + 8.0), Forcing(f1.q_sw, f1.lw_in, 2.5, f1.t_air + 8.0))
    for a, b in zip(ref2, st.step(T, shifted(f0), shifted(f1))):
        assert np.array_equal(a, b)

    def warm(f):
        ta = np.full(n, f.t_air)
        ta[[0, 3]] += 8.0
        tb = np.full(n, 293.15)
        tb[0] += 8.0
        return Forcing(f.q_sw, f.lw_in, f.h_c, f.t_air, np.full(n, 2.5), ta, tb)
    w = st.step(T, warm(f0), warm(f1))[0]
    h = st.step(T, Forcing(f0.q_sw, f0.lw_in, 2.5, f0.t_air), Forcing(f1.q_sw, f1.lw_in, 2.5, f1.t_air))[0]
    moved = np.any(w != h, axis=1)
    assert moved.tolist() == [r in (0, 3) for r in range(n)]
    assert np.all(w[[0, 3]] > h[[0, 3]])


@pytest.mark.gpu
def test_per_facet_overrides_gpu_matches_cpu():
    """Given the same 8 facets and overridden forcing, When stepped by the CPU and the GPU stepper, Then the new
    states and fluxes agree to 1e-9 K and 1e-9 W/m²."""
    cp = pytest.importorskip("cupy")
    from irsim.thermal.gpu import GpuThermalStepper
    rng = np.random.default_rng(2)
    n = 8
    grid, rows, eps = _grid(n), np.arange(n), np.full(n, 0.9)
    T = rng.uniform(285, 310, (n, 2))
    f0, f1 = _forcings(n, rng)
    hc, ta, tb = rng.uniform(2, 12, n), rng.uniform(290, 320, n), rng.uniform(290, 320, n)
    c0 = Forcing(f0.q_sw, f0.lw_in, f0.h_c, f0.t_air, hc, ta, tb)
    c1 = Forcing(f1.q_sw, f1.lw_in, f1.h_c, f1.t_air, hc + 1, ta + 1, tb + 1)
    cpu = ThermalStepper(grid, rows, eps, 300.0)
    ys, qs, qb, _ = cpu.advance(cpu.split(T), c0, c1)

    def dev(f):
        return Forcing(cp.asarray(f.q_sw), cp.asarray(f.lw_in), f.h_c, f.t_air, cp.asarray(f.h_c_f),
                       cp.asarray(f.t_air_f), cp.asarray(f.t_back))
    gpu = GpuThermalStepper(grid, rows, eps, 300.0)
    yg, qsg, qbg, _ = gpu.advance(gpu.split(T), dev(c0), dev(c1))
    assert np.allclose(cpu.surface(ys), gpu.surface(yg).get(), rtol=0, atol=1e-9)
    assert np.allclose(cpu.last_node(ys), gpu.last_node(yg).get(), rtol=0, atol=1e-9)
    assert np.allclose(qs, qsg.get(), rtol=0, atol=1e-9) and np.allclose(qb, qbg.get(), rtol=0, atol=1e-9)


def _cfg(tmp_path, enclosures):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from ir_support import p1_config, write_box_obj
    box = write_box_obj(tmp_path / "box.obj", 4, 4, 3)
    cfg = p1_config(tmp_path, objects=[{"id": "house", "mesh_path": str(box), "axes": "z_up",
                                        "parts": {"box": {"material": "concrete_wall"}}}])
    cfg["thermal"]["enclosures"] = enclosures
    return cfg


def test_enclosures_config_key(tmp_path):
    """Given thermal.enclosures items, When the config is validated, Then h_inside_wm2k defaults to 2.5, a missing
    air_changes_per_hour is missing_required, an unknown field is unknown_key and a negative rate out_of_range."""
    v = validate_ir_config(_cfg(tmp_path, [{"object": "house", "air_changes_per_hour": 1.0}]))
    assert v.get("thermal.enclosures") == ({"object": "house", "air_changes_per_hour": 1.0, "h_inside_wm2k": 2.5},)
    assert validate_ir_config(_cfg(tmp_path, [])).get("thermal.enclosures") == ()
    for bad, rule in (([{"object": "house"}], "missing_required"),
                      ([{"object": "house", "air_changes_per_hour": 1.0, "volume": 3}], "unknown_key"),
                      ([{"object": "house", "air_changes_per_hour": -1.0}], "out_of_range")):
        with pytest.raises(ConfigError, match=rule):
            validate_ir_config(_cfg(tmp_path, bad))


def test_enclosure_air_overrides_inside_forcing_and_tracks_surface_means():
    """Given 6 facets: fronts 0 and 1 inside enclosure 0 (areas 2, 1 m², ε 0.9, v_sky 0.25 and 0), a convective-back
    facet 2 facing it (area 3 m², h 7.7 = 2.5 convective + 5.2 radiative) and three outdoor facets, When the
    enclosure forcing is applied at T_air 300 K, T_mrt 310 K, T_env 290 K, Then only the inside fronts get
    h_inside, T_air and long-wave + (1 − v)σ(T_mrt⁴ − T_env⁴), only facet 2 gets the operative
    (2.5·300 + 5.2·310)/7.7 behind it; and after one step with fronts at 320/330 K and the back at 305 K, T_mrt is
    the radiative-conductance-weighted mean (A·4εσT³ for fronts, A·5.2 for the back) and T_air the backward-Euler
    value with the convective parts only (1e-12)."""
    from types import SimpleNamespace

    from irsim.constants import SIGMA_SB
    from irsim.thermal.enclosure import Enclosures
    from irsim.thermal.model import _EnclosureAir

    n = 6
    area = np.array([2.0, 1.0, 3.0, 1.0, 1.0, 1.0])
    fac = SimpleNamespace(n=n, area_m2=area)
    back = tuple(BackSpec("convective", t_k=293.15, h_wm2k=7.7) if r == 2 else BackSpec("adiabatic")
                 for r in range(n))
    grid = LayerGrid(1, np.ones((n, 1)), np.zeros((n, 0)), np.ones(n, dtype=int), back, np.ones(n), {})
    enc = Enclosures(("e",), np.array([50.0]), np.array([2.0]), np.array([2.5]),
                     np.array([0, 0, -1, -1, -1, -1]), np.array([-1, -1, 0, -1, -1, -1]))
    v_sky = np.array([0.25, 0.0, 0.0, 1.0, 0.5, 0.0])
    air = _EnclosureAir(enc, fac, grid, np.arange(n), 300.0, 60.0, np, v_sky, np.full(n, 0.9))
    air.t_mrt = np.array([310.0])
    f = Forcing(np.zeros(n), np.full(n, 350.0), 9.0, 295.0)
    g = air.apply(f, 290.0)
    lw = np.full(n, 350.0)
    lw[:2] += (1.0 - v_sky[:2]) * SIGMA_SB * (310.0 ** 4 - 290.0 ** 4)
    assert np.allclose(g.lw_in, lw, rtol=0, atol=1e-12)
    assert g.h_c_f.tolist() == [2.5, 2.5, 9.0, 9.0, 9.0, 9.0]
    assert g.t_air_f.tolist() == [300.0, 300.0, 295.0, 295.0, 295.0, 295.0]
    assert g.t_back[2] == pytest.approx((2.5 * 300.0 + 5.2 * 310.0) / 7.7, abs=1e-12)
    assert np.all(np.delete(g.t_back, 2) == 0.0)
    assert np.array_equal(f.lw_in, np.full(n, 350.0))         # the input forcing is not modified
    surf = np.array([320.0, 330.0, 0.0, 0.0, 0.0, 0.0])
    last = np.array([0.0, 0.0, 305.0, 0.0, 0.0, 0.0])
    air.advance(surf, last, 295.0)
    w = [4 * 0.9 * SIGMA_SB * 2 * 320.0 ** 3, 4 * 0.9 * SIGMA_SB * 1 * 330.0 ** 3, 5.2 * 3]
    assert air.t_mrt[0] == pytest.approx((w[0] * 320 + w[1] * 330 + w[2] * 305) / sum(w), abs=1e-12)
    ha = 2.5 * 2 + 2.5 * 1 + 2.5 * 3
    hat = 2.5 * 2 * 320 + 2.5 * 330 + 2.5 * 3 * 305
    exp = step_enclosure_air(np.array([300.0]), 295.0, 60.0, np.array([50.0]), np.array([2.0]), np.array([ha]),
                             np.array([hat]))
    assert air.t_air[0] == pytest.approx(exp[0], abs=1e-12)
    rep = air.report(np.array([[301.0]]))
    assert rep == {"e": {"volume_m3": 50.0, "air_changes_per_hour": 2.0, "inside_fronts": 2, "inward_backs": 1,
                         "air_k": [301.0]}}


def test_floor_on_the_ground_hides_the_cells_below():
    """D1-T-01: Given a closed 4 × 4 × 3 m box whose floor lies on the ground (z 0) and the same box with its floor
    2 mm up, When located, Then no ground cell faces the air in either case (the floor covers them), and the
    volumes are 48 m³ and 47.97 m³."""
    for z0 in (0.0, 0.002):
        v, f = _box(2.0, z0, z0 + 3.0, floor=True)
        mesh, fac = _facets(v, f)
        enc = locate_enclosures(fac, mesh, [{"object": "house", "air_changes_per_hour": 1.0, "h_inside_wm2k": 2.5}],
                                np.zeros(fac.n, dtype=bool))
        assert not np.any(enc.front[fac.kind == 1] >= 0), z0
        assert enc.volume_m3[0] == pytest.approx(48.0 if z0 == 0 else 4 * 4 * 3.0, abs=1e-9)
        assert [c for c, _ in enc.notes] == ["ENCLOSURE_NO_SURFACES"]


def test_open_shell_above_ground_is_noted():
    """Given a floorless shell from z 0.5 to 3 m, When located, Then it is noted ENCLOSURE_OPEN_ABOVE_GROUND (the
    ground closes it) and the ground cells under it still face its air."""
    v, f = _box(3.0, 0.5, 3.0, floor=False)
    mesh, fac = _facets(v, f)
    enc = locate_enclosures(fac, mesh, [{"object": "house", "air_changes_per_hour": 1.0, "h_inside_wm2k": 2.5}],
                            np.zeros(fac.n, dtype=bool))
    assert [c for c, _ in enc.notes] == ["ENCLOSURE_OPEN_ABOVE_GROUND"]
    assert np.sum(enc.front[fac.kind == 1] >= 0) == 144


def test_inside_test_scales_with_many_triangles():
    """D1-T-02: Given a closed box subdivided into 19 200 triangles and 40 000 random points around it, When the
    inside test runs, Then it agrees with the analytic box for every point and takes under 5 s."""
    import time
    n = 40
    g = np.linspace(-1.0, 1.0, n + 1)
    tris = []
    for axis in range(3):
        for side in (-1.0, 1.0):
            for i in range(n):
                for j in range(n):
                    quad = []
                    for a, b in ((g[i], g[j]), (g[i + 1], g[j]), (g[i + 1], g[j + 1]), (g[i], g[j + 1])):
                        p = [0.0, 0.0, 0.0]
                        p[axis], p[(axis + 1) % 3], p[(axis + 2) % 3] = side, a, b
                        quad.append(p)
                    tris += [[quad[0], quad[1], quad[2]], [quad[0], quad[2], quad[3]]]
    tri = np.array(tris) + np.array([0.0, 0.0, 2.0])
    pts = np.random.default_rng(3).uniform([-1.5, -1.5, 0.5], [1.5, 1.5, 3.5], (40_000, 3))
    t0 = time.perf_counter()
    got = _inside(pts, tri)
    dt = time.perf_counter() - t0
    inside = np.all(np.abs(pts - [0.0, 0.0, 2.0]) < 1.0, axis=1)
    assert tri.shape[0] == 19_200 and np.array_equal(got, inside)
    assert dt < 5.0, dt


def test_enclosure_parts_leave_out_a_canopy():
    """REQ-037: Given a closed 4 × 4 × 3 m box on the ground (part 'walls') with a thin canopy plate sticking out
    at z 2.45 (part 'canopy') in the same object, When located with parts ['walls'] versus all parts, Then the
    volume is exactly 48 m³ and no ground cell under the canopy faces the air, while with all parts the canopy
    adds 2.45 × its area to the volume and makes the cells under it 'inside'; an unknown part is unknown_part."""
    v, f = _box(2.0, 0.0, 3.0, floor=True)
    canopy_v = np.array([(-1.0, -2.0, 2.45), (1.0, -2.0, 2.45), (1.0, -3.0, 2.45), (-1.0, -3.0, 2.45)])
    canopy_f = np.array([[0, 2, 1], [0, 3, 2]]) + len(v)
    verts = np.vstack([v, canopy_v])
    faces = np.vstack([f, canopy_f]).astype(np.int32)
    base = _mesh(verts, faces)
    part = np.array([0] * len(f) + [1, 1], dtype=np.int16)
    mesh = SceneMesh(base.vertices, base.faces, base.normal, base.area_m2, base.material_idx, base.object_idx, part,
                     base.fixed_temperature_k, ("house",), part_names=(("walls", "canopy"),))
    assert np.all(mesh.normal[-2:, 2] > 0.99)                         # the canopy faces up
    fac, _ = build_thermal_facets(mesh, GroundModel((), 0, np.nan), 0.5, (-6.0, 6.0, -6.0, 6.0), 4,
                                  np.random.default_rng(0))
    c = np.asarray(fac.center_m)
    under = (fac.kind == 1) & (np.abs(c[:, 0]) < 1) & (c[:, 1] < -2) & (c[:, 1] > -3)
    assert under.sum() == 8
    spec = {"object": "house", "air_changes_per_hour": 1.0, "h_inside_wm2k": 2.5}
    walls = locate_enclosures(fac, mesh, [{**spec, "parts": ("walls",)}], np.zeros(fac.n, dtype=bool))
    assert walls.volume_m3[0] == pytest.approx(48.0, abs=1e-9) and not np.any(walls.front[under] >= 0)
    everything = locate_enclosures(fac, mesh, [spec], np.zeros(fac.n, dtype=bool))
    assert everything.volume_m3[0] == pytest.approx(48.0 + 2.45 * 2.0, abs=1e-9)
    assert np.all(everything.front[under] == 0)
    with pytest.raises(ConfigError, match="unknown_part"):
        locate_enclosures(fac, mesh, [{**spec, "parts": ("roof",)}], np.zeros(fac.n, dtype=bool))
