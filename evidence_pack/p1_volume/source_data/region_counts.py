"""Integer class counts of the land-cover clip inside GEOREG0 (REQ-043): a pixel is inside when its centre, taken to
the frame's ENU at the frame height, lies inside the 500 m x 500 m region square. Uses the P1-4 geo helpers."""
import sys
import numpy as np
from PIL import Image
from radarsim.types import EnuFrame
from radarsim.geo.terrain import region_enu
from radarsim.calibration.geodesy import convert_enu_geodetic

lc_path, ch_path = sys.argv[1], sys.argv[2]
LAT0, LON0, H0 = 37.60795474, 127.13075599, 38.145
frame = EnuFrame(LAT0, LON0, H0)
_, half, sq = region_enu({"center_lat_deg": LAT0, "center_lon_deg": LON0, "size_m": [500.0, 500.0]}, frame)
im = Image.open(lc_path); t = im.tag_v2
lc = np.array(im); ch = np.array(Image.open(ch_path))
s, lon0, lat0 = t[33550][0], t[33922][3], t[33922][4]
r, c = np.mgrid[0:lc.shape[0], 0:lc.shape[1]]
lat = lat0 - (r + 0.5) * s; lon = lon0 + (c + 0.5) * s
enu = convert_enu_geodetic(np.column_stack([lat.ravel(), lon.ravel(), np.full(lat.size, H0)]), frame, "to_enu")
inside = ((enu[:, 0] >= sq[0, 0]) & (enu[:, 0] <= sq[1, 0]) & (enu[:, 1] >= sq[0, 1]) & (enu[:, 1] <= sq[2, 1])).reshape(lc.shape)
v, n = np.unique(lc[inside], return_counts=True)
print("GEOREG0 (pixel centre inside the region square):", int(inside.sum()), "pixels")
print("  class counts:", {int(a): int(b) for a, b in zip(v, n)})
tree = inside & (lc == 10)
hv = ch[tree]
print("  tree pixels:", int(tree.sum()), "canopy nodata(255):", int((hv == 255).sum()),
      "height m (valid): median", float(np.median(hv[hv != 255])), "p95", float(np.percentile(hv[hv != 255], 95)),
      "max", int(hv[hv != 255].max()))
print("  pixel size at the centre: %.3f m (E) x %.3f m (N)" % (s * np.pi / 180 * 6378137 * np.cos(np.radians(LAT0)), s * np.pi / 180 * 6356752))
