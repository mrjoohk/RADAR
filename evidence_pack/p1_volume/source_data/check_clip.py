import sys
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
src, clip, r0, c0 = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
b = np.array(Image.open(clip)); t = Image.open(clip).tag_v2
full = Image.open(src).crop((c0, r0, c0 + b.shape[1], r0 + b.shape[0]))
a = np.array(full)
print("clip == Pillow crop of the source:", np.array_equal(a, b), b.shape, "tie", t[33922], "scale", t[33550], "nodata", t.get(42113))
lat0, lon0, sx = t[33922][4], t[33922][3], t[33550][0]
for name, la, lo, hl, hw in [("GEOREG0", 37.60796, 127.13076, 0.00225, 0.00284)]:
    rr = slice(int((lat0 - (la + hl)) / sx), int((lat0 - (la - hl)) / sx)); cc = slice(int((lo - hw - lon0) / sx), int((lo + hw - lon0) / sx))
    v, n = np.unique(b[rr, cc], return_counts=True); print(name, {int(x): round(int(y) / n.sum() * 100, 1) for x, y in zip(v, n)}, "% of", n.sum())
