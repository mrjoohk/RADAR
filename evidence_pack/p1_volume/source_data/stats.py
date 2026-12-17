import sys
import numpy as np
from PIL import Image
lc = np.array(Image.open(sys.argv[1])); h = np.array(Image.open(sys.argv[2]))
print("canopy nodata(255) px:", int((h == 255).sum()), "of", h.size)
for c in np.unique(lc):
    v = h[(lc == c) & (h != 255)].astype(float)
    if v.size: print(f"class {c:3d}: n {v.size:6d}  height m: p5 {np.percentile(v,5):5.1f} median {np.median(v):5.1f} p95 {np.percentile(v,95):5.1f} max {v.max():5.1f}")
t = Image.open(sys.argv[1]).tag_v2; lat0, lon0, s = t[33922][4], t[33922][3], t[33550][0]
la, lo, hl, hw = 37.60796, 127.13076, 0.00225, 0.00284
rr = slice(int((lat0 - (la + hl)) / s), int((lat0 - (la - hl)) / s)); cc = slice(int((lo - hw - lon0) / s), int((lo + hw - lon0) / s))
w = h[rr, cc][lc[rr, cc] == 10]; v = w[w != 255].astype(float); print("GEOREG0 tree px", w.size, "nodata", int((w == 255).sum()), "median height", np.median(v), "p95", np.percentile(v, 95))
