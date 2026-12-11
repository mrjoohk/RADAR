"""Diurnal IR demo: one target model × material/temperature variants × 8 local times × 3 bands.

Usage: python make_demo.py <work_dir> [SW0 MW0 LW0]
Inputs (OBJ, weather, material DB, config) and raw products go to <work_dir>; no values are validated.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))

TIMES = [(datetime(2026, 6, 21, 15, tzinfo=timezone.utc) + timedelta(hours=3 * k)).strftime("%Y-%m-%dT%H:%M:%SZ")
         for k in range(8)]                                     # 00, 03, … 21 h KST on 2026-06-22
VEHICLES = {                                                    # id → (material, engine on, x, y)
    "painted": ("armor_paint", False, -6.5, 1.0),
    "engine_on": ("armor_paint", True, 5.0, 1.0),
    "low_emissivity": ("armor_lowe", False, -6.5, -6.0),
    "covered": ("armor_cover", False, 5.0, -6.0),
}
SENSOR = {                                                      # ≈ 0.06 m GSD across the line of sight at 806 m
    "SW0": {},
    "MW0": {},
    "LW0": {"optics": {"focal_mm": 160.0, "f_number": 1.2}},
}
EXTINCTION = {"SW0": 0.08, "MW0": 0.15, "LW0": 0.15}            # per km, representative only

STEEL = {"k_wmk": 45.0, "rho_kgm3": 7850.0, "cp_jkgk": 470.0}
SRC = "demo placeholder (representative, not measured)"


def material(mid, ir, alpha, eps, layers):
    return {"id": mid, "infrared": {"model": "band_gray", **ir, "source": SRC},
            "thermal": {"solar_absorptivity": alpha, "emissivity_lw": eps, "layers": layers,
                        "back": {"type": "adiabatic"}, "source": SRC}}


MATERIALS = [
    material("armor_paint", {"sw": 0.60, "mw": 0.90, "lw": 0.94}, 0.80, 0.94, [{"thickness_m": 0.02, **STEEL}]),
    # same plate and solar absorptivity; only the emissivity differs
    material("armor_lowe", {"sw": 0.60, "mw": 0.40, "lw": 0.40}, 0.80, 0.40, [{"thickness_m": 0.02, **STEEL}]),
    # thin fabric over insulation over the same plate
    material("armor_cover", {"sw": 0.60, "mw": 0.90, "lw": 0.94}, 0.80, 0.94,
             [{"thickness_m": 0.002, "k_wmk": 0.2, "rho_kgm3": 1000.0, "cp_jkgk": 1500.0},
              {"thickness_m": 0.02, "k_wmk": 0.04, "rho_kgm3": 40.0, "cp_jkgk": 1400.0},
              {"thickness_m": 0.02, **STEEL}]),
    material("track", {"sw": 0.85, "mw": 0.90, "lw": 0.92}, 0.85, 0.92, [{"thickness_m": 0.05, **STEEL}]),
    material("soil", {"sw": 0.70, "mw": 0.85, "lw": 0.93}, 0.75, 0.93,
             [{"thickness_m": 0.6, "k_wmk": 0.6, "rho_kgm3": 1500.0, "cp_jkgk": 1000.0}]),
    material("asphalt", {"sw": 0.90, "mw": 0.93, "lw": 0.95}, 0.90, 0.95,
             [{"thickness_m": 0.1, "k_wmk": 0.75, "rho_kgm3": 2300.0, "cp_jkgk": 920.0},
              {"thickness_m": 0.5, "k_wmk": 0.6, "rho_kgm3": 1500.0, "cp_jkgk": 1000.0}]),
]


class Obj:
    def __init__(self):
        self.v, self.f = [], []

    def poly(self, mat, pts):
        base = len(self.v)
        self.v += pts
        self.f.append((mat, [base + i + 1 for i in range(len(pts))]))

    def prism(self, mat, profile, y0, y1):
        """Extrude a CCW (x, z) profile (seen from −y) along y; convex profiles only."""
        n = len(profile)
        self.poly(mat, [(x, y0, z) for x, z in profile])
        self.poly(mat, [(x, y1, z) for x, z in reversed(profile)])
        for i in range(n):
            (ax, az), (bx, bz) = profile[i], profile[(i + 1) % n]
            self.poly(mat, [(ax, y0, az), (ax, y1, az), (bx, y1, bz), (bx, y0, bz)])

    def frustum(self, mat, x0, x1, y0, y1, z0, z1, inset=0.0):
        a = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        b = [(x0 + inset, y0 + inset), (x1 - inset, y0 + inset), (x1 - inset, y1 - inset), (x0 + inset, y1 - inset)]
        self.poly(mat, [(x, y, z0) for x, y in reversed(a)])
        self.poly(mat, [(x, y, z1) for x, y in b])
        for i in range(4):
            j = (i + 1) % 4
            self.poly(mat, [(*a[i], z0), (*a[j], z0), (*b[j], z1), (*b[i], z1)])

    def tube(self, mat, x0, x1, z, r, n=12):
        ring = [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]
        for i in range(n):
            (y0, z0), (y1, z1) = ring[i], ring[(i + 1) % n]
            self.poly(mat, [(x0, y0, z + z0), (x0, y1, z + z1), (x1, y1, z + z1), (x1, y0, z + z0)])
        self.poly(mat, [(x1, y, z + dz) for y, dz in ring])

    def write(self, path):
        lines = [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in self.v]
        for mat, idx in self.f:
            lines += [f"usemtl {mat}", "f " + " ".join(map(str, idx))]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def tank(path):
    """Simplified tank facing +x, 6.6 m long hull, z from 0.02 m."""
    o = Obj()
    o.prism("body", [(-3.3, 0.6), (2.6, 0.6), (3.3, 0.95), (2.0, 1.5), (-3.3, 1.5)], -1.05, 1.05)      # hull
    for y0, y1 in ((-1.7, -1.1), (1.1, 1.7)):                                                          # tracks
        o.prism("track", [(-2.6, 0.02), (2.2, 0.02), (3.1, 0.5), (3.0, 0.95), (-3.3, 0.95), (-3.3, 0.5)], y0, y1)
        o.frustum("body", -3.3, 2.6, y0, y1, 0.97, 1.45)                                               # side skirts
    o.frustum("deck", -3.2, -1.4, -0.95, 0.95, 1.5, 1.58)                                              # engine deck
    o.frustum("exhaust", -3.55, -3.3, -0.7, -0.3, 1.1, 1.35)
    o.frustum("body", -1.2, 1.5, -1.15, 1.15, 1.5, 2.3, 0.3)                                           # turret
    o.tube("body", 1.2, 5.2, 1.95, 0.09)                                                               # barrel
    o.write(path)


def weather(path):
    """Synthetic clear summer day, the same every day (solar elevation at 36°N 127°E)."""
    from irsim.geometry.solar import solar_position
    t0 = datetime(2026, 6, 19, 0, tzinfo=timezone.utc)
    rows = ["time_utc,t_air_k,wind_mps,dni_wm2,dhi_wm2,dlw_wm2"]
    for i in range(6 * 24 * 4 + 1):
        t = t0 + timedelta(minutes=10 * i)
        h = (t.hour + t.minute / 60 + 8.47) % 24                                    # local solar hour
        ta = 296.0 + 6.0 * math.cos(2 * math.pi * (h - 15.0) / 24)
        el = max(0.0, 90.0 - math.degrees(solar_position(t, math.radians(36), math.radians(127)).zenith_rad))
        s = math.sin(math.radians(el))
        rows.append(f"{t:%Y-%m-%dT%H:%M:%SZ},{ta:.4f},2.0,{850 * s ** 0.3 if el > 0 else 0:.4f},{100 * s:.4f},"
                    f"{0.80 * 5.670374419e-8 * ta ** 4:.4f}")
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


def config(band, work):
    objects = []
    for vid, (mat, engine, x, y) in VEHICLES.items():
        hot = (lambda t: {"temperature_k": t}) if engine else (lambda t: {})
        objects.append({"id": vid, "mesh_path": str(work / "tank.obj"), "axes": "z_up", "position_m": [x, y, 0.0],
                        "parts": {"body": {"material": mat}, "track": {"material": "track"},
                                  "deck": {"material": mat, **hot(335.0)},
                                  "exhaust": {"material": "track", **hot(420.0)}}})
    return {
        "run": {"seed": 0, "backend": "auto"},
        "scene": {"origin": {"lat_deg": 36.0, "lon_deg": 127.0, "h_m": 0.0}, "time_utc": TIMES[0],
                  "materials_db": [str(work / "materials.yaml")], "objects": objects,
                  "ground": {"regions": [{"polygon_m": [[-40, 5.5], [40, 5.5], [40, 10.5], [-40, 10.5]],
                                          "material": "asphalt"}], "background": {"material": "soil"}}},
        "platform": {"start_position_m": [0.0, -570.0, 570.0], "speed_mps": 100.0, "heading_deg": 90.0},
        "sensor": {"preset": band, "aim_point_m": [0.0, 0.0, 0.0], "fpa": {"nx": 448, "ny": 320},
                   "frame": {"times_utc": TIMES, "geometry": "fixed"}, **SENSOR[band]},
        "atmosphere": {"model": "homogeneous",
                       "homogeneous": {"extinction_per_km": EXTINCTION[band], "t_air_k": 293.0}},
        "thermal": {"weather_path": str(work / "weather.csv"), "dt_s": 60.0, "spinup_h": 48.0, "ground_cell_m": 0.25,
                    "ground_extent_m": [-20.0, 20.0, -14.0, 14.0], "max_facet_m": 0.3},
    }


def main():
    from irsim.runner.run import run_ir_scenario
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    tank(work / "tank.obj")
    weather(work / "weather.csv")
    (work / "materials.yaml").write_text(yaml.safe_dump({"materials": MATERIALS}, sort_keys=False), encoding="utf-8")
    for band in sys.argv[2:] or list(SENSOR):
        cfg = config(band, work)
        r = run_ir_scenario(cfg, work / band)
        meta = json.loads((work / band / "metadata.json").read_text(encoding="utf-8"))
        print(band, r.backend_used, {k: round(v, 1) for k, v in meta["timing_s"].items()})
        for w in r.warnings:
            print("   warning:", w)


if __name__ == "__main__":
    main()
