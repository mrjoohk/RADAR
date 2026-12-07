"""UF-03-05 scene identity across trajectories and run.seed (REQ-017 acceptance 1, P1-D1)."""
import copy

import numpy as np

from radarsim.config import validate_config
from radarsim.runner import make_rng_streams
from radarsim.scenarios import geom0_config
from radarsim.scene import build_scene


def _scene_for(cfg):
    vc = validate_config(cfg)
    rs, _ = make_rng_streams(vc["run.seed"], vc.get("scene.seed"))
    return build_scene(vc, rs)


def test_scene_identical_across_trajectories_and_run_seed():
    tg = [{"id": "s", "kind": "surface", "polygon_m": [[-20.0, -15.0], [20.0, -15.0], [20.0, 15.0], [-20.0, 15.0]],
           "sigma0_db": -10.0, "density": 10},
          {"id": "f", "kind": "surface", "sigma0_db": -8.0, "density": 10,
           "polygon_m": [[-10.0, 20.0, 0.0], [10.0, 20.0, 0.0], [10.0, 30.0, 2.0], [-10.0, 30.0, 2.0]],
           "texture": {"model": "gamma", "nu": 2.0, "patch_m": 5.0}},
          {"id": "p", "kind": "point", "position_m": [5.0, -30.0, 0.0], "sigma_m2": 2.0,
           "microstructure": {"m": 8, "size_m": [1.0, 0.0, 0.0]}}]
    a = geom0_config("X", targets=tg, seed=1, grid_oversample=2.5, extra={"scene": {"seed": 77}})
    b = copy.deepcopy(a)
    b["run"]["seed"] = 2
    b["platform"]["position_m"] = [0.0, 5000.0 + 110.0 / 2 ** 0.5, 5000.0 - 110.0 / 2 ** 0.5]   # parallel track
    sa, sb = _scene_for(a), _scene_for(b)
    assert validate_config(a).derived.n_pulses != 0
    for name in ("pos_m", "sigma_m2", "phase0_rad", "pattern_id"):
        assert np.array_equal(getattr(sa, name), getattr(sb, name)), name
    assert [r.summary() for r in sa.targets] == [r.summary() for r in sb.targets]
    assert sa.targets[0].density_rule == "slant_cell"
    # without scene.seed a P0 surface follows run.seed (P0 behaviour)
    c = geom0_config("X", targets=tg[:1], seed=1)
    d = geom0_config("X", targets=tg[:1], seed=2)
    assert not np.array_equal(_scene_for(c).pos_m, _scene_for(d).pos_m)
