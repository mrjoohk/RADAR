"""P21-D8 check (2026-12-19): -3 dB width of a separable sinc^2 PSF cut along a line rotated from the azimuth axis."""
import numpy as np

RA, RR = 1.129, 0.353  # azimuth and ground-range resolution, m (GEOM0 X band)


def irw(th):
    x = np.linspace(0, 2, 400001)
    p = np.sinc(0.886 * x * np.cos(th) / RA) ** 2 * np.sinc(0.886 * x * np.sin(th) / RR) ** 2
    return 2 * x[np.argmax(p <= 0.5)]


w0 = irw(0.0)
print("P21-D8 check (2026-12-19): separable sinc^2 PSF, azimuth res 1.129 m, ground-range res 0.353 m")
for d in (1.0, 2.12, 3.0):
    w = irw(np.radians(d))
    print(f"cut rotated {d:4.2f} deg from azimuth axis: -3 dB width {w:.5f} m vs {w0:.5f} m, change {100 * (w / w0 - 1):+.2f} %")
