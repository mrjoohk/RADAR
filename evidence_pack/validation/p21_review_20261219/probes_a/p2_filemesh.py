import sys, numpy as np
from pathlib import Path
from p21_support import FRAME, point
from radarsim.scenarios import geom0_config
from radarsim.config.validate import normalize_config
from radarsim.config.platform import curvature_view, frame_of
from radarsim.config import mesh
from radarsim.curvature import move_points, check_reference_distance
d = Path(sys.argv[1]); obj = d / "tri8km.obj"
obj.write_text("v 0 8000 0\nv 10 8000 0\nv 0 8010 0\nf 1 2 3\n")
far = d / "tri60km.obj"; far.write_text("v 0 60000 0\nv 10 60000 0\nv 0 60010 0\nf 1 2 3\n")
from p11_support import GROUPS_ROUGH as grp
tg = [{"id": "m", "kind": "mesh", "file": str(obj), "units_m": 1.0, "groups": grp}, point("p", 0.0, 8000.0)]
cfg = geom0_config("X", targets=tg, extra={"frame": FRAME}); cfg["scene"]["earth_curvature"] = True
n = normalize_config(cfg)
print("normalized file mesh transform:", n["scene.targets"].value[0].get("transform"))
fr = frame_of(n); W = curvature_view(n, fr)
ms, _ = mesh.load_mesh_sources(W["scene.targets"].value)
print("file-mesh vertex z after curvature move:", ms["m"].vertices_m[:, 2])
print("point target at (0,8000) z after move  :", W["scene.targets"].value[1]["position_m"][2])
print("point rule at (0,8000,0)               :", move_points(np.array([[0.0, 8000.0, 0.0]]), fr)[0, 2])
n2 = normalize_config({**cfg, "scene": {**cfg["scene"], "targets": [{"id": "m", "kind": "mesh", "file": str(far), "units_m": 1.0, "groups": grp}]}})
try:
    check_reference_distance(list(n2["scene.targets"].value)); print("file mesh 60 km from origin: 50 km rule PASSED (not rejected)")
except Exception as e: print("rejected", e)
