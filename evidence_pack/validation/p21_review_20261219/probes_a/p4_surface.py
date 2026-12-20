import numpy as np
from p21_support import FRAME
from radarsim.scenarios import geom0_config
from radarsim.config import validate_config
from radarsim.scene import build_scene_and_mesh
from radarsim.trajectory import build_platform_state
from radarsim.curvature import move_targets
from radarsim.types import EnuFrame
surf = {"id": "s", "kind": "surface", "polygon_m": [[-3.0, -3.0], [3.0, -3.0], [3.0, 3.0], [-3.0, 3.0]], "sigma0_db": -10.0, "density": 10}
out = move_targets([surf], EnuFrame(**FRAME))[0]
print("moved dict keys:", sorted(out), "polygon row0:", out["polygon_m"][0])
res = {}
for curv in (False, True):
    cfg = geom0_config("X", targets=[surf], extra={"frame": FRAME})
    cfg["scene"]["earth_curvature"] = curv
    vc = validate_config(cfg)
    ps = build_platform_state(vc)
    sc = build_scene_and_mesh(vc, np.random.default_rng(5))[0]
    res[curv] = sc
    print("curv", curv, "N =", sc.pos_m.shape[0], "warnings:", [w[0] for w in vc.warnings], "patterns:", [getattr(p, "name", p) for p in sc.patterns][:3])
a, b = res[False], res[True]
if a.pos_m.shape == b.pos_m.shape:
    print("max |dpos| (surface centred on frame origin):", float(np.max(np.abs(a.pos_m - b.pos_m))), " sigma equal:", np.array_equal(a.sigma_m2, b.sigma_m2) if hasattr(a, "sigma_m2") else "?")
