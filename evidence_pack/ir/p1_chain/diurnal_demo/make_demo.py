"""Diurnal IR demo: one target model × material/temperature variants × 8 local times × 3 bands.

Usage: python make_demo.py <work_dir> [SW0 MW0 LW0]
Materials: data/materials/irsim_reference.yaml. Weather (NASA POWER, a clear day at 36N 127E) and extinction:
evidence_pack/ir/atmosphere_sources/. The OBJ and raw products go to <work_dir>.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))

TIMES = [(datetime(2026, 6, 11, 15, tzinfo=timezone.utc) + timedelta(hours=3 * k)).strftime("%Y-%m-%dT%H:%M:%SZ")
         for k in range(8)]                                     # 00, 03, … 21 h KST on 2026-06-12
VEHICLES = {                                                    # id → (material, engine on, x, y)
    "painted": ("armor_olive", False, -6.5, 1.0),
    "engine_on": ("armor_olive", True, 5.0, 1.0),
    "low_emissivity": ("armor_lowe", False, -6.5, -6.0),
    "covered": ("armor_cover", False, 5.0, -6.0),
}
SENSOR = {                                                      # ≈ 0.06 m GSD across the line of sight at 806 m
    "SW0": {},
    "MW0": {},
    "LW0": {"optics": {"focal_mm": 160.0, "f_number": 1.2}},
}
ATMOSPHERE = REPO / "evidence_pack" / "ir" / "atmosphere_sources"
WEATHER_CSV = ATMOSPHERE / "weather_20260604_20260614.csv"
_EXT = json.loads((ATMOSPHERE / "extinction_20260612.json").read_text(encoding="utf-8"))
EXTINCTION = _EXT["extinction_per_km"]
WATER = _EXT["water_extinction_per_km_per_gm3"]                 # REQ-042: β follows each frame's humidity
REF_HUMIDITY = _EXT["absolute_humidity_gm3"]
MIXED = _EXT["mixed_extinction_per_km"]                           # REQ-043: LW CO2 over its own 8 km scale height
MIXED_H_M = 1000.0 * _EXT["mixed_scale_height_km"]


def mixed(band):
    """atmosphere.homogeneous keys of the band's well-mixed gas (none for SW0, MW0: their CO2 stays in EXTINCTION)."""
    return {"mixed_extinction_per_km": MIXED[band], "mixed_scale_height_m": MIXED_H_M} if band in MIXED else {}
SPINUP_H = 168.0                                                 # dry soil: start value still moves it 0.28 K
MATERIALS_DB = REPO / "data" / "materials" / "irsim_reference.yaml"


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
                  "materials_db": [str(MATERIALS_DB)], "objects": objects,
                  "ground": {"regions": [{"polygon_m": [[-40, 5.5], [40, 5.5], [40, 10.5], [-40, 10.5]],
                                          "material": "asphalt"}], "background": {"material": "soil_dry"}}},
        "platform": {"start_position_m": [0.0, -570.0, 570.0], "speed_mps": 100.0, "heading_deg": 90.0},
        "sensor": {"preset": band, "aim_point_m": [0.0, 0.0, 0.0], "fpa": {"nx": 448, "ny": 320},
                   "frame": {"times_utc": TIMES, "geometry": "fixed"}, **SENSOR[band]},
        "atmosphere": {"model": "homogeneous",
                       "homogeneous": {"extinction_per_km": EXTINCTION[band], "t_air_source": "weather",
                                       "diffuse_sun": "weather",                       # REQ-041
                                       "humidity_source": "weather", "water_extinction_per_km": WATER[band],
                                       "reference_humidity_gm3": REF_HUMIDITY,        # REQ-042
                                       **mixed(band)}},                               # REQ-043
        "thermal": {"weather_path": str(WEATHER_CSV), "dt_s": 60.0, "spinup_h": SPINUP_H, "ground_cell_m": 0.25,
                    "ground_extent_m": [-20.0, 20.0, -14.0, 14.0], "max_facet_m": 0.3},
    }


def main():
    from irsim.runner.run import run_ir_scenario
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    tank(work / "tank.obj")
    for band in sys.argv[2:] or list(SENSOR):
        cfg = config(band, work)
        r = run_ir_scenario(cfg, work / band)
        meta = json.loads((work / band / "metadata.json").read_text(encoding="utf-8"))
        print(band, r.backend_used, {k: round(v, 1) for k, v in meta["timing_s"].items()})
        for w in r.warnings:
            print("   warning:", w)


if __name__ == "__main__":
    main()
