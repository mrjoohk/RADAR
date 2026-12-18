"""UF-10-09 trace_mixed_paths (REQ-034)."""
import dataclasses
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import canonical_mesh, scene_of  # noqa: E402

from radarsim.raytracing import Intersector, compute_visibility  # noqa: E402
from radarsim.raytracing.mixed import trace_mixed_paths  # noqa: E402
from radarsim.scenarios import box_building, ground0, mesh_config, rough_sigma0, rough_spm  # noqa: E402
from radarsim.testing import CPU  # noqa: E402
from radarsim.types import BlockPlan  # noqa: E402

LAM = 299792458.0 / 9.65e9
K = 2 * np.pi / LAM
R0 = np.array([0.0, 5000.0, 5000.0])
CONC = rough_spm({"name": "concrete"})


def _plan(radar=(R0,), update="block", angle=None):
    r = np.asarray(radar, float)
    n = len(r)
    return BlockPlan(update, None, np.arange(n, dtype=np.int32), np.arange(n, dtype=np.int32), r, np.zeros(3),
                     np.zeros(n) if angle is None else np.asarray(angle))


def _targets(front=CONC, ground=None, extra=()):
    b = box_building("b", (0.0, 0.0), (10.0, 4.0), 6.0, front, rough_sigma0(-15.0), rough_sigma0(-20.0))
    return [ground0((14.0, 30.0), sigma0_db=ground), b, *extra]


def _run(targets, order=2, channel="HH", plan=None, pol="HH"):
    sc, mesh = scene_of(mesh_config(targets, {"max_order": order}, polarization=pol))
    plan = plan or _plan()
    ix = Intersector(mesh, CPU)
    fp = compute_visibility(sc, mesh, ix, plan, True)[3]
    eq, fam = trace_mixed_paths(sc, sc.n, mesh, ix, plan, fp, order, K, channel)
    return sc, mesh, eq, fam


def test_ground_wall_double_bounce_position_is_wall_base():
    """Ground-reflected paths to the front wall appear at the wall base, at the x of the wall point."""
    sc, _m, eq, fam = _run(_targets())
    assert set(fam) >= {"ground→b:wall:0", "b:wall:0→ground"}
    wall = next(f for f in sc.targets[1].faces if f.id == "b:wall:0").index
    q = (eq.scat_index >= wall.start) & (eq.scat_index < wall.stop)
    assert q.sum() > 100 and np.all(eq.order == 2) and np.all(eq.kind == 1)
    np.testing.assert_allclose(eq.pos_m[q, 1], 2.0, atol=0.02)
    np.testing.assert_allclose(eq.pos_m[q, 2], 0.0, atol=0.02)
    np.testing.assert_allclose(eq.pos_m[q, 0], sc.pos_m[eq.scat_index[q], 0], atol=0.02)


def test_second_order_amplitude_is_twice_one_way():
    """The order-2 amplitude equals 2 sqrt(sigma_i) |Gamma| |F| of one leg (co-pol), from an independent evaluation."""
    from radarsim.evaluation.raytracing_pred import _reflection, reference_bistatic_spm
    from radarsim.evaluation.pol_eval import reference_eps
    sc, mesh, eq, _f = _run(_targets())
    wall = next(f for f in sc.targets[1].faces if f.id == "b:wall:0").index
    i = int(np.flatnonzero((eq.scat_index >= wall.start) & (eq.scat_index < wall.stop)
                           & (np.abs(sc.pos_m[eq.scat_index, 0]) < 0.5))[0])
    s = sc.pos_m[eq.scat_index[i]]
    Rm = R0 * [1, 1, -1]
    pr = s + s[2] / (s[2] - Rm[2]) * (Rm - s)
    k2 = (s - pr) / np.linalg.norm(s - pr)
    u = (R0 - s) / np.linalg.norm(R0 - s)
    ground, conc = (reference_eps(m, 9.65e9)[0] for m in (sc.targets[0].material.summary() and
                    {"name": "soil", "soil": {"mv": 0.2, "sand_pct": 40.0, "clay_pct": 20.0}}, {"name": "concrete"}))
    th = np.arccos((R0 - pr)[2] / np.linalg.norm(R0 - pr))
    gh, _ = _reflection(ground, 1e-3, K, th)
    f, _b = reference_bistatic_spm(sc.targets[1].faces[0].scattering, conc, K, np.array([0, 1.0, 0]), k2[None], u[None])
    # near x = 0 the horizontal channel is the v component of the vertical wall's local basis
    amp = 2 * np.sqrt(sc.sigma_m2[eq.scat_index[i]]) * abs(gh) * abs(f[0, 0, 0])
    alt = 2 * np.sqrt(sc.sigma_m2[eq.scat_index[i]]) * abs(gh) * abs(f[0, 1, 1])
    assert min(abs(abs(eq.amp_m[i]) / amp - 1), abs(abs(eq.amp_m[i]) / alt - 1)) < 1e-2


def test_third_order_path_geometry():
    """Order-3 paths (reflector - scatterer - reflector) sit at the mirror depth: range = |R - p_r| + |s - p_r|."""
    sc, _m, eq, fam = _run(_targets(), order=3)
    q = eq.order == 3
    assert q.any() and any(v["order"] == 3 for v in fam.values())
    s = sc.pos_m[eq.scat_index[q]]
    wall = s[:, 2] > 1e-6
    img = np.linalg.norm(R0 * [1, 1, -1] - s[wall], axis=1)
    np.testing.assert_allclose(np.linalg.norm(eq.pos_m[q][wall] - R0, axis=1), img, atol=1e-6)


def test_reflector_eligibility():
    """sigma0 ground: only the wall-reflected family is left; sigma0 ground and wall: nothing."""
    _s, _m, _e, fam = _run(_targets(ground=-15.0))
    assert list(fam) == ["b:wall:0→ground"]
    _s, _m, eq, fam = _run(_targets(front=rough_sigma0(-15.0), ground=-15.0))
    assert eq.n == 0 and fam == {}


def test_blocked_leg_removes_path():
    """A building in front that shadows the ground strip removes the ground-reflected paths."""
    wall = box_building("w", (0.0, 8.0), (14.0, 1.0), 30.0, rough_sigma0(-15.0), rough_sigma0(-15.0), rough_sigma0(-20.0))
    free = _run(_targets())[3]["ground→b:wall:0"]["n_paths"]
    fam = _run(_targets(extra=[wall]))[3]
    assert fam.get("ground→b:wall:0", {"n_paths": 0})["n_paths"] < 0.05 * free


def test_family_sums():
    """families holds the sum of |amp|^2 over (path, block) pairs."""
    _s, _m, eq, fam = _run(_targets())
    total = sum(v["sum_abs2_m2"] for v in fam.values())
    assert abs(total / np.sum(np.abs(eq.amp_m) ** 2) - 1) < 1e-12
    assert sum(v["n_paths"] for v in fam.values()) == eq.n
    two = _run(_targets(), plan=_plan((R0, R0)))[3]
    assert abs(sum(v["sum_abs2_m2"] for v in two.values()) / total - 2) < 1e-12


def test_pulse_update_merges_amplitude_groups():
    """Pulse update: pulses within 0.1 deg share one row per path; validity is still per pulse."""
    n = 6
    radar = [R0 + [i, 0, 0] for i in range(n)]
    angle = np.radians([0.0, 0.02, 0.04, 0.06, 0.11, 0.12])
    sc, _m, eq, _f = _run(_targets(), plan=_plan(radar, "pulse", angle))
    one = _run(_targets())[2].n
    starts = np.unique(eq.block_range[:, 0])
    assert {0, 4} <= set(starts.tolist()) and eq.block_range.max() == n
    full = np.all(eq.block_range == [0, 4], axis=1).sum()
    assert full > 0.95 * one and eq.n < 2.2 * one


def test_cross_pol_symmetrised():
    """HV and VH give the same amplitudes (reciprocal pair), and zero-sigma scatterers give no rows."""
    a = _run(_targets(), channel="HV", pol="HV")[2]
    b = _run(_targets(), channel="VH", pol="VH")[2]
    assert a.n == b.n
    np.testing.assert_allclose(a.amp_m, b.amp_m, atol=1e-15)
    sc = _run(_targets(), channel="HV", pol="HV")[0]
    side = [f.index for f in sc.targets[1].faces if f.sigma0_db is not None]
    assert not any(np.any((a.scat_index >= s.start) & (a.scat_index < s.stop)) for s in side)


def test_point_targets_are_not_subscatterers():
    """Point targets never take part in mixed paths."""
    pt = {"id": "p", "kind": "point", "position_m": [0.0, 6.0, 0.5], "sigma_m2": 10.0}
    sc, _m, eq, _f = _run(_targets(extra=[pt]))
    i = sc.targets[-1].index.start
    assert not np.any(eq.scat_index == i)


def test_smooth_reflector_also_reflects():
    """A smooth metal plate on the ground reflects towards a rough wall like any material face."""
    assert dataclasses.is_dataclass(BlockPlan)
    plate = canonical_mesh("plate", "q", (0.0, 5.0, 0.0))
    plate["vertices_m"] = [[-4.0, 2.5, 0.001], [4.0, 2.5, 0.001], [4.0, 8.0, 0.001], [-4.0, 8.0, 0.001]]
    plate["triangles"] = [[0, 1, 2], [0, 2, 3]]
    fam = _run(_targets(ground=-15.0, extra=[plate]))[3]
    assert "q:default→b:wall:0" in fam


def test_coplanar_reflectors_keep_their_own_material_and_name():
    """Two buildings with front walls in one plane: each wall reflects with its own material and has its own family."""
    metal = rough_spm({"name": "metal"})

    def run(a, b, plan=None):
        box = [box_building(i, (x, 0.0), (4.0, 4.0), 4.0, s, rough_sigma0(-15.0), rough_sigma0(-20.0))
               for i, x, s in (("a", -3.0, a), ("b", 3.0, b))]
        return _run([ground0((14.0, 20.0)), *box], plan=plan)[3]
    keys = ("a:wall:0→ground", "b:wall:0→ground")
    mixed, conc, met = run(CONC, metal), run(CONC, CONC), run(metal, metal)
    assert set(keys) <= set(mixed)
    for key, same in zip(keys, (conc, met)):
        assert mixed[key]["n_paths"] == same[key]["n_paths"] > 100
        assert abs(mixed[key]["sum_abs2_m2"] / same[key]["sum_abs2_m2"] - 1) < 1e-9, key
    assert met[keys[0]]["sum_abs2_m2"] > 2.0 * conc[keys[0]]["sum_abs2_m2"]


def test_too_many_mixed_paths_is_refused(monkeypatch):
    """UF-10-09: more rows than the limit stops the run instead of dropping paths."""
    import pytest
    import radarsim.raytracing.mixed as mixed
    from radarsim.errors import RaytracingError
    monkeypatch.setattr(mixed, "MAX_ROWS", 100)
    with pytest.raises(RaytracingError, match="too many mixed paths"):
        _run(_targets())


# ---------------------------------------------------------------- P1-5 (2026-12-17)
def test_mixed_paths_ignore_volume_rows():
    """UF-10-09 P1-5 (Q-54): a canopy in front of the wall leaves the multi-bounce equivalents bit-identical to the same
    polygon surface without canopy (volume rows are no mixed-path candidates, no attenuation on paths)."""
    import copy
    from p11_support import traced_of
    from p15_support import volume_target
    from radarsim.scenarios import ROUGH_SPM, box_building, mesh_config, rough_sigma0, rough_spm
    soil = {"surface": "rough", "density": 10, "scattering": copy.deepcopy(ROUGH_SPM),
            "material": {"name": "soil", "soil": {"mv": 0.2, "sand_pct": 40.0, "clay_pct": 20.0}}}
    box = box_building("b", (0.0, 0.0), (20.0, 10.0), 10.0, rough_spm({"name": "concrete"}), rough_sigma0(-15.0),
                       rough_sigma0(-20.0))
    verts = [[-10.0, 5.0], [10.0, 5.0], [10.0, 15.0], [-10.0, 15.0]]
    forest = volume_target("front", vertices=verts, h_v=4.0, ground=soil)
    plain = {"id": "front", "kind": "surface", "polygon_m": verts, "z_m": 0.0, "density": 10,
             "scattering": copy.deepcopy(ROUGH_SPM), "material": copy.deepcopy(soil["material"])}
    kw = dict(polarization="HH", aperture_fraction=0.25, grid_cells=(60, 30))
    eq = [traced_of(mesh_config([box, t], {"max_order": 2}, **kw))[4].equivalents for t in (forest, plain)]
    assert eq[0].n > 0 and eq[0].n == eq[1].n
    for a in ("pos_m", "amp_m", "order", "kind", "block_range", "path_tri", "scat_index"):
        assert np.array_equal(getattr(eq[0], a), getattr(eq[1], a)), a
