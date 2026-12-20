import sys, numpy as np, subprocess
from pathlib import Path
from radarsim.trajectory import _load_npz
p = Path(sys.argv[1]) / "legacy_with_meta.npz"
t = np.arange(0, 10, 0.01) - 5
np.savez(p, t_s=t, pos_m=np.column_stack([100 * t, 0 * t + 5000, 0 * t + 5000]), vel_mps=np.tile([100.0, 0, 0], (t.size, 1)),
         meta=np.array({"note": "recorder info"}, dtype=object))
try:
    sv = _load_npz(str(p)); print("current: loaded", sv.t_s.shape)
except Exception as e:
    print("current:", type(e).__name__, getattr(e, "violated_rule", ""), str(e)[:120])
with np.load(p) as z:        # the 83ff9ad code path: reads only the three fields
    print("83ff9ad-style read OK:", z["t_s"].shape, z["pos_m"].shape)
