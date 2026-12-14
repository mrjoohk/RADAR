"""UF-10-10 trace_scene guard-rails (REQ-032 ~ REQ-034)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import canonical_config, traced_of  # noqa: E402

from radarsim.errors import RaytracingError  # noqa: E402
from radarsim.raytracing import trace_scene  # noqa: E402
from radarsim.scenarios import box0_building, box_building, ground0, mesh_config, rough_sigma0, rough_spm  # noqa: E402
from radarsim.testing import CPU  # noqa: E402


def _small(order, pol="HH", **rt):
    s = rough_spm({"name": "concrete"})
    return mesh_config([ground0((12.0, 24.0)), box_building("b", (0.0, 0.0), (6.0, 4.0), 4.0, s, rough_sigma0(-15.0),
                                                            rough_sigma0(-20.0))],
                       {"max_order": order, "ray_spacing_lambda": 2.0, **rt}, polarization=pol, grid_cells=(60, 10))


def test_base_rows_unchanged_and_rows_sorted():
    """The IF-03 rows are byte-identical, equivalent rows are finite, sorted by start block and inside [0, B]."""
    vc, ps, sc, mesh, tr, _w = traced_of(_small(2))
    out, n = tr.scatterers, sc.n
    assert out.n_base == n and out.n == n + tr.equivalents.n > n
    for f in ("pos_m", "sigma_m2", "phase0_rad", "pattern_id", "pol_phase_rad", "tri_id"):
        assert np.array_equal(getattr(out, f)[:n], getattr(sc, f)), f
    rb = out.illumination.row_blocks
    assert np.all(rb[:n] == -1) and np.all(np.diff(rb[n:, 0]) >= 0) and rb[n:].min() >= 0 and rb[n:].max() <= tr.blocks.n_blocks
    assert np.all(out.pattern_id[n:] == -1) and np.all(out.phase0_rad[n:] < 2 * np.pi)
    again = trace_scene(vc, ps, sc, mesh, CPU)[0].scatterers
    assert np.array_equal(again.pos_m, out.pos_m) and np.array_equal(again.sigma_m2, out.sigma_m2)
    d = tr.summary.as_dict()
    assert d["equivalents_by_order"] == {"2": tr.equivalents.n} and d["n_blocks"] == len(d["block_center_pulses"])


def test_no_polarization_gives_shadow_only():
    """Without a channel only the visibility is added."""
    _vc, _ps, sc, _m, tr, _w = traced_of(mesh_config([ground0((40.0, 40.0), sigma0_db=-15.0), box0_building()], {"max_order": 1}))
    assert tr.equivalents.n == 0 and tr.scatterers.n == sc.n and tr.scatterers.illumination is not None
    assert tr.summary.rays_by_order == {}


def test_missing_mesh_raises():
    """No mesh, or multi-bounce without a channel, is an internal error."""
    vc, ps, sc, mesh, _t, _w = traced_of(mesh_config([box0_building()], {"max_order": 1}))
    with pytest.raises(RaytracingError, match="no mesh"):
        trace_scene(vc, ps, sc, None, CPU)


def test_smooth_only_scene_has_no_base_rows():
    """A scene of smooth meshes has no sub-scatterers, only equivalent ones."""
    _vc, _ps, sc, _m, tr, _w = traced_of(canonical_config(1, "HH", shapes=("plate",)))
    assert sc.n == 0 and tr.scatterers.n == tr.equivalents.n > 0


def test_error_inside_a_block_names_the_block(monkeypatch):
    """A RaytracingError raised while a block is traced carries that block's index (UF-10-06 ~ UF-10-08)."""
    import radarsim.raytracing.tubes as tubes
    vc, ps, sc, mesh, _t, _w = traced_of(_small(2))
    monkeypatch.setattr(tubes, "MAX_TUBES", 1)
    with pytest.raises(RaytracingError, match="too many ray tubes") as e:
        trace_scene(vc, ps, sc, mesh, CPU)
    assert e.value.block_index == 0
