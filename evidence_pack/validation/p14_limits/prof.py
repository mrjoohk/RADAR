import sys, math
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from guard import irf1
D = Path(sys.argv[1])
for tag, kind in (("o2", "uniform"), ("o2t", "taylor")):
    z, z1 = np.load(D / f"{tag}.npz"), np.load(D / f"{tag.replace('2','1')}.npz")
    x0, y0 = z["origin"]; dx, dy = z["spacing"]; rg, ra = z["res"]
    xs = x0 + np.arange(z["slc"].shape[1]) * dx; ys = y0 + np.arange(z["slc"].shape[0]) * dy
    rows = np.abs(ys + 10.0) < 0.3
    d = np.abs(z["slc"].astype(np.complex128) - z1["slc"]) ** 2
    p = d[rows].sum(0)
    # model: uniform line on x in [-5, 5] imaged by the IRF (incoherent sum of IRF over the segment)
    seg = np.linspace(-5, 5, 400)
    model = np.array([irf1((x - seg) / ra, kind).sum() for x in xs])
    ref = p[np.abs(xs) < 3].mean(); mref = model[np.abs(xs) < 3].mean()
    print(tag, "row y=-10, higher-order part re line centre [dB]: x: measured / IRF model of the 10 m line")
    print("  " + " ".join(f"{x:.0f}:{10*math.log10(v/ref):.0f}/{10*math.log10(m/mref+1e-30):.0f}" for x, v, m in zip(xs, p, model) if -40 <= x <= 12))
