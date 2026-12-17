"""Clip a tiled, deflate-compressed, uint8 EPSG:4326 GeoTIFF to a lon/lat box on its own grid (no resampling).
usage: clip_cog.py SRC DST lon0 lon1 lat0 lat1"""
import struct, sys, zlib
import numpy as np
from PIL import Image, TiffImagePlugin
Image.MAX_IMAGE_PIXELS = None

src, dst = sys.argv[1], sys.argv[2]
lon0, lon1, lat0, lat1 = map(float, sys.argv[3:7])
im = Image.open(src)
t = im.tag_v2
W, H = t[256], t[257]
assert t[258] == (8,) and t[277] == 1 and t[284] == 1, "need one uint8 band"
comp, pred = t[259], t.get(317, 1)
tw, th = t[322], t[323]
offs, cnts = t[324], t[325]
sx, sy = t[33550][0], t[33550][1]
tie = t[33922]
assert tie[0] == 0 and tie[1] == 0
X0, Y0 = tie[3], tie[4]
c0 = int(np.floor((lon0 - X0) / sx)); c1 = int(np.ceil((lon1 - X0) / sx))
r0 = int(np.floor((Y0 - lat1) / sy)); r1 = int(np.ceil((Y0 - lat0) / sy))
assert 0 <= c0 < c1 <= W and 0 <= r0 < r1 <= H
ntx = (W + tw - 1) // tw
out = np.zeros((r1 - r0, c1 - c0), np.uint8)
if not (comp in (1, 8) and pred == 1):   # e.g. LZW + predictor: let Pillow decode
    out[:] = np.array(im.crop((c0, r0, c1, r1)))
else:
  with open(src, "rb") as f:
    for ty in range(r0 // th, (r1 - 1) // th + 1):
        for tx in range(c0 // tw, (c1 - 1) // tw + 1):
            k = ty * ntx + tx
            f.seek(offs[k]); raw = f.read(cnts[k])
            a = np.frombuffer(zlib.decompress(raw) if comp == 8 else raw, np.uint8).reshape(th, tw)
            ya, yb = max(r0, ty * th), min(r1, (ty + 1) * th)
            xa, xb = max(c0, tx * tw), min(c1, (tx + 1) * tw)
            out[ya - r0:yb - r0, xa - c0:xb - c0] = a[ya - ty * th:yb - ty * th, xa - tx * tw:xb - tx * tw]
info = TiffImagePlugin.ImageFileDirectory_v2()
info[33550] = (sx, sy, 0.0); info.tagtype[33550] = 12
info[33922] = (0.0, 0.0, 0.0, X0 + c0 * sx, Y0 - r0 * sy, 0.0); info.tagtype[33922] = 12
info[34735] = tuple(t[34735]); info.tagtype[34735] = 3
if 34736 in t: info[34736] = tuple(t[34736]); info.tagtype[34736] = 12
if 34737 in t: info[34737] = t[34737]; info.tagtype[34737] = 2
if 42113 in t: info[42113] = t[42113]; info.tagtype[42113] = 2
Image.fromarray(out, "L").save(dst, tiffinfo=info, compression="tiff_deflate")
print("window rows", r0, r1, "cols", c0, c1, "shape", out.shape, "origin lon", X0 + c0 * sx, "lat", Y0 - r0 * sy)
v, n = np.unique(out, return_counts=True)
print("values:", {int(a): int(b) for a, b in zip(v, n)})
