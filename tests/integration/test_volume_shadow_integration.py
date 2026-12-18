"""REQ-047 / UF-10-04, UF-10-09, UF-03-05, UF-08-43: vegetation in a building's shadow is dark at the heights the box
hides, and a canopy changes no multi-bounce path (Q-54)."""
import copy
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import traced_of  # noqa: E402
from p12_support import metrics  # noqa: E402
from p15_support import backend, record, volume_target  # noqa: E402

from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import ROUGH_SPM, SOIL0, box1_building, grid_cells_for, mesh_config  # noqa: E402

GROUND = {"surface": "rough", "density": 10, "scattering": copy.deepcopy(ROUGH_SPM), "material": copy.deepcopy(SOIL0)}
BEHIND = [[-40.0, -5.0], [40.0, -5.0], [40.0, -65.0], [-40.0, -65.0]]
FRONT_STRIP = [[-80.0, -5.0], [80.0, -5.0], [80.0, 40.0], [-80.0, 40.0]]


def _ground(tid, poly):
    return {"id": tid, "kind": "surface", "polygon_m": poly, "z_m": 0.0, "density": 10,
            "scattering": copy.deepcopy(ROUGH_SPM), "material": copy.deepcopy(SOIL0)}


def _shadow_config(shadow: bool) -> dict:
    forest = volume_target("forest", vertices=BEHIND, h_v=5.0, ke_db=0.5, g0_db=-10.0, ground=GROUND)
    return mesh_config([_ground("ground", FRONT_STRIP), box1_building(), forest], {"max_order": 1, "shadow": shadow},
                       polarization="HH", aperture_fraction=0.5, grid_cells=grid_cells_for(52.0, 45.0, 0.5),
                       grid_center=(0.0, -18.0), grid_oversample=2.1, products=("slc", "beta0_db"), extra={"run": {"backend": backend()}})


@pytest.mark.slow
def test_vegetation_behind_building_is_dark(tmp_path):
    """Given BOX1 with a canopy behind it (look 45 deg, HH, max_order 1), When the fully shadowed zone d in [2 cells,
    5 m - 2 cells] and the open zone d >= 25 m are compared, Then the shadowed zone is >= 10 dB darker with >= 100
    pixels each; with shadow = false the two zones are within 3 dB."""
    spec = {"metrics": ["volume_shadow"], "volume_shadow": [{"target": "forest", "back_y_m": -5.0,
                                                             "x_range_m": [-30.0, 30.0], "height_m": 15.0,
                                                             "volume_far_y_m": -65.0}]}
    out = {}
    for shadow in (True, False):
        cfg = _shadow_config(shadow)
        r = run_scenario(cfg, output_dir=tmp_path / f"s{int(shadow)}",
                         options={"backend": cfg["run"]["backend"], "evaluate": True, "eval_spec": spec})
        m = metrics(r)
        assert "volume_shadow" in m, m["skipped"]
        out[shadow] = m["volume_shadow"][0]
    record("shadow", "box1_canopy_shadow", {str(k): v for k, v in out.items()})
    on, off = out[True], out[False]
    assert on["n_dark"] >= 100 and on["n_open"] >= 100, on
    assert on["open_mean_db"] - on["dark_mean_db"] >= 10.0, on
    assert abs(off["open_mean_db"] - off["dark_mean_db"]) <= 3.0, off


@pytest.mark.slow
def test_canopy_in_front_of_wall_leaves_paths_bit_identical():
    """Given BOX1 with a canopy on the ground in front of its front wall (max_order 2) and the same config with the
    canopy replaced by the polygon surface of the same id, vertices and ground, Then the equivalent-scatterer arrays
    (positions, path lengths through the positions, amplitudes) are bit-identical."""
    front = [[-30.0, 5.0], [30.0, 5.0], [30.0, 25.0], [-30.0, 25.0]]
    forest = volume_target("front", vertices=front, h_v=5.0, ke_db=0.5, g0_db=-10.0, ground=GROUND)
    plain = _ground("front", front)
    kw = dict(polarization="HH", aperture_fraction=0.5, grid_cells=grid_cells_for(40.0, 45.0, 0.5))
    eq = [traced_of(mesh_config([box1_building(), t], {"max_order": 2, "shadow": True}, **kw))[4].equivalents
          for t in (forest, plain)]
    record("shadow", "box1_front_canopy_paths", {"n_equivalents": int(eq[0].n)})
    assert eq[0].n > 0
    for a in ("pos_m", "amp_m", "order", "kind", "block_range", "path_tri", "scat_index"):
        assert np.array_equal(getattr(eq[0], a), getattr(eq[1], a)), a
