"""IF design check (2026-12-17, audit carry-over U-A03): how many SLC pixels of GEOREG0 remain for the REQ-048
vegetation check after the edge margins. Tree pixels of the land-cover clip are rasterised on a 1 m ENU grid,
eroded by (max h_v cot theta + 2 ground-range cells) in range (y) and 2 azimuth cells in azimuth (x), then counted
in SLC pixels of the P1-4 GEOREG0 grid (2.82 m azimuth x 0.177 m ground range, P14-D5)."""
import sys
import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion
from radarsim.types import EnuFrame
from radarsim.calibration.geodesy import convert_enu_geodetic

LAT0, LON0, H0 = 37.60795474, 127.13075599, 38.145
frame = EnuFrame(LAT0, LON0, H0)
im = Image.open(sys.argv[1]); t = im.tag_v2; lc = np.array(im); ch = np.array(Image.open(sys.argv[2]))
s, lon0, lat0 = t[33550][0], t[33922][3], t[33922][4]
x = np.arange(-250, 250) + 0.5; X, Y = np.meshgrid(x, x)
g = convert_enu_geodetic(np.column_stack([X.ravel(), Y.ravel(), np.zeros(X.size)]), frame, "to_geodetic")
r = np.floor((lat0 - g[:, 0]) / s).astype(int); c = np.floor((g[:, 1] - lon0) / s).astype(int)
cls = lc[r, c].reshape(X.shape); hv = ch[r, c].reshape(X.shape)
tree = cls == 10
print("tree area in GEOREG0 (1 m grid): %d m2" % tree.sum())
for name, cls_set in (("tree", (10,)), ("all volume classes (10, 30, 40)", (10, 30, 40))):
    veg = np.isin(cls, cls_set)
    for hmax, label in ((24.0, "max data h_v 24 m"), (15.0, "h_v 15 m")):
        mr = int(np.ceil(hmax * 1.0 + 2 * 0.354)); ma = int(np.ceil(2 * 5.64))   # look 45 deg: cot = 1
        er = binary_erosion(veg, np.ones((2 * mr + 1, 2 * ma + 1), bool))
        area = er.sum()
        print(f"{name}, {label}: margin range {mr} m, azimuth {ma} m -> {area} m2 = {area / (2.82 * 0.177):.0f} SLC pixels")
print("canopy height of tree pixels (1 m grid, valid): median %.1f m" % np.median(hv[tree & (hv != 255)]))
