"""P2-1 requirement numbers (2026-12-18): independent WGS84 and pattern arithmetic, numpy only."""
import math
import numpy as np

A, F = 6378137.0, 1 / 298.257223563
E2 = F * (2 - F)


def geo2ecef(lat, lon, h):
    la, lo = math.radians(lat), math.radians(lon)
    n = A / math.sqrt(1 - E2 * math.sin(la) ** 2)
    return np.array([(n + h) * math.cos(la) * math.cos(lo), (n + h) * math.cos(la) * math.sin(lo), (n * (1 - E2) + h) * math.sin(la)])


def ecef2geo(x):
    lon = math.atan2(x[1], x[0]); p = math.hypot(x[0], x[1]); lat = math.atan2(x[2], p * (1 - E2))
    for _ in range(10):
        n = A / math.sqrt(1 - E2 * math.sin(lat) ** 2); h = p / math.cos(lat) - n
        lat = math.atan2(x[2], p * (1 - E2 * n / (n + h)))
    return math.degrees(lat), math.degrees(lon), h


def rot(lat, lon):
    la, lo = math.radians(lat), math.radians(lon)
    return np.array([[-math.sin(lo), math.cos(lo), 0], [-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)],
                     [math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)]])


LAT0, LON0, H0 = 37.5, 127.0, 0.0
X0, R = geo2ecef(LAT0, LON0, H0), rot(LAT0, LON0)
enu2ecef = lambda e: X0 + R.T @ np.asarray(e, float)
ecef2enu = lambda x: R @ (np.asarray(x, float) - X0)


def height_of_enu(e):
    return ecef2geo(enu2ecef(e))[2]


def z_for_height(x, y, h):
    z = 0.0
    for _ in range(5):
        z += h - height_of_enu([x, y, z])
    return z


print("ENU z of h=5000 above E(-1000,5000):", round(z_for_height(-1000, 5000, 5000.0), 3))
print("ellipsoid drop at E(0,8000):", round(-z_for_height(0, 8000, 0.0), 3), "m")
print("ENU z of h=5000 above E(-1000,13000):", round(z_for_height(-1000, 13000, 5000.0), 3))
# tangent-line rise after 2 km eastwards at h 5000 from the start point
lat, lon, _ = ecef2geo(enu2ecef([-1000, 5000, 0]))
la = math.radians(lat)
rn = A / math.sqrt(1 - E2 * math.sin(la) ** 2)
print("2 km tangent rise (east, prime-vertical radius + h):", round(2000 ** 2 / (2 * (rn + 5000)), 4), "m")
print("crab asin(5.234/100):", round(math.degrees(math.asin(5.234 / 100)), 4), "deg")
print("turn radius V^2/(g tan20):", round(100 ** 2 / (9.80665 * math.tan(math.radians(20))), 1), "m")
# X band pattern numbers
lam = 299792458.0 / 9.65e9
print("X beamwidths az/el deg:", round(math.degrees(0.886 * lam / 1.0), 3), round(math.degrees(0.886 * lam / 0.15), 2))
for r in (1, 3, 5):
    x = 0.15 * math.sin(math.radians(r)) / lam
    print(f"elevation offset {r} deg: one-way {10*math.log10(np.sinc(x)**2):.2f} dB, two-way {20*math.log10(np.sinc(x)**2):.2f} dB")
# body-fixed antenna yawed by the crab beta: along-track boresight component sin(beta) sin(L) (audit A-07)
sl = math.sin(math.radians(45))
print("effective squint of a 3 deg crab at look 45:", round(math.degrees(math.asin(math.sin(math.radians(3)) * sl)), 3), "deg")
x = 1.0 * math.sin(math.radians(3)) * sl / lam
print(f"azimuth gain at broadside with 3 deg crab: one-way {10*math.log10(np.sinc(x)**2):.1f} dB")
vg = 100 * math.cos(math.asin(5.234 / 100))
print("Doppler centroid at 3 deg crab, look 45:", round(2 * vg * math.sin(math.radians(3)) * sl / lam, 1), "Hz (PRF 300)")
# ECEF round-off and SLC tolerance (audit A-01, B-02)
ulp = np.spacing(np.linalg.norm(X0))
print(f"ECEF ulp {ulp:.2e} m; round-trip phase of 1e-8 m at X: {4 * math.pi * 1e-8 / lam:.1e} rad")
# SLERP bound A (2 pi f dt)^2 / 8 at 50 Hz
for name, a, f in (("roll", 5, 0.5), ("pitch", 3, 0.3), ("yaw", 4, 0.4)):
    print(f"SLERP bound {name}: {math.radians(a) * (2 * math.pi * f / 50) ** 2 / 8:.2e} rad")
