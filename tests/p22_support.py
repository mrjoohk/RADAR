"""P2-2 acceptance scenes (rd/if_list.md, 2026-12-20 수락 장면 config 표): ATM0, ATM0F, ATM1, ATM1S, TURN0.

GEOM0 flies along +x at y = 5000 m and looks right (toward -y), so ground range grows toward -y."""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

from radarsim.scenarios import geom0_config, resolution_units

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence_pack" / "p2_atmosphere"


def record(topic: str, name: str, obj) -> Path:
    d = EVIDENCE / topic
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.json"
    p.write_text(json.dumps(obj, indent=1, default=float, sort_keys=True) + "\n", encoding="utf-8")
    return p


def fast_backend() -> str:
    """GPU when a device is present (the long P2-2 scenes), else CPU; the evidence records which one ran."""
    from radarsim.runner import probe_gpu
    return "gpu" if probe_gpu() else "cpu"

FRAME = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
ATM_DEFAULT = {"refractivity": {}, "gases": {}}
ATM_RAIN = {"gases": {}, "rain": {"rate_mm_h": 10.0, "height_m": 3000.0}}
SMAT = [[[1.0, 0.0], [0.5, 0.0]], [[0.5, 0.0], [1.0, 0.0]]]      # HH 1, HV = VH 0.5, VV 1


def _point(tid, x, y, z=0.0, sigma=1.0, **extra):
    return {"id": tid, "kind": "point", "position_m": [x, y, z], "sigma_m2": sigma, **extra}


def _grid(cfg, x_half, y_lo, y_hi, band="X", incidence_deg: float | None = None):
    slant, ground, az = resolution_units(band, 0.25)
    if incidence_deg is not None:                    # far-range scenes: ground unit at their own incidence
        ground = slant / math.sin(math.radians(incidence_deg))
    dx, dy = az / 2.0, ground / 2.0
    nx = int(math.ceil(2 * x_half / dx)) + 1
    ny = int(math.ceil((y_hi - y_lo) / dy)) + 1
    cfg["grid"] = {"origin_m": [-(nx - 1) * dx / 2, y_lo], "spacing_m": [dx, dy], "size": [nx, ny], "z_m": 0.0}
    return cfg


def with_atmosphere(cfg: dict, atm: dict | None, compensation: bool | None = None) -> dict:
    cfg = copy.deepcopy(cfg)
    if atm is not None:
        cfg["scene"]["atmosphere"] = copy.deepcopy(atm)
        if compensation is not None:
            cfg.setdefault("processing", {})["atmosphere_compensation"] = compensation
    return cfg


def atm0_config(compensation: bool | None = True, atmosphere: bool = True, products=("raw", "slc")) -> dict:
    """ATM0: GEOM0, refractivity + gases, three point targets at ground range -400, 0, +400 m (y = +400, 0, -400)."""
    tg = [_point("near", 0.0, 400.0), _point("centre", 0.0, 0.0), _point("far", 0.0, -400.0)]
    cfg = geom0_config("X", targets=tg, products=products, extra={"frame": dict(FRAME)})
    _grid(cfg, 45.0, -410.0, 410.0)              # +-16 azimuth cells (2.26 m) of chip around each target
    return with_atmosphere(cfg, ATM_DEFAULT if atmosphere else None, compensation)


def atm0f_config(compensation: bool | None = True, atmosphere: bool = True, products=("raw", "slc")) -> dict:
    """ATM0F: altitude 12 km, look 75 deg, earth_curvature, one target 44.8 km away on the ellipsoid; the grid covers
    the true position and the uncompensated image (about 7.4 m farther, toward -y) with +-16 cell margins
    (+-45 m in azimuth for the +-16 azimuth-cell chip)."""
    cfg = geom0_config("X", targets=[_point("p0", 0.0, 0.0)], products=products,
                       extra={"frame": dict(FRAME),
                              "radar": {"look_angle_deg": 75.0},
                              "platform": {"position_m": [0.0, 44800.0, 12000.0]},
                              "scene": {"earth_curvature": True}})
    _grid(cfg, 45.0, -14.0, 6.0, incidence_deg=76.0)      # incidence about 75.4 deg on the ellipsoid
    return with_atmosphere(cfg, ATM_DEFAULT if atmosphere else None, compensation)


def atm1_config(polarization: str, compensation: bool | None = False, atmosphere: bool = True,
                products=("raw", "slc")) -> dict:
    """ATM1: gases + rain 10 mm/h below 3 km, origin point target with the HH 1 / HV 0.5 / VV 1 matrix."""
    tg = [_point("p0", 0.0, 0.0, scattering_matrix=copy.deepcopy(SMAT))]
    cfg = geom0_config("X", targets=tg, products=products,
                       extra={"frame": dict(FRAME), "radar": {"polarization": polarization}})
    return with_atmosphere(cfg, ATM_RAIN if atmosphere else None, compensation)


def atm1s_config(polarization: str, compensation: bool | None = True, atmosphere: bool = True,
                 products=("slc", "sigma0_db"), side_m: float = 400.0) -> dict:
    """ATM1S: the ATM1 atmosphere over a uniform rough surface (sigma0 -10 dB, density 10) centred at the origin."""
    _s, ground, az = resolution_units("X", 0.25)
    h = side_m / 2.0
    surf = [{"id": "s", "kind": "surface", "polygon_m": [[-h, -h], [h, -h], [h, h], [-h, h]], "sigma0_db": -10.0,
             "density": 10}]
    cfg = geom0_config("X", targets=surf, products=products, grid_cells=(side_m / ground, side_m / az),
                       extra={"frame": dict(FRAME), "radar": {"polarization": polarization}})
    return with_atmosphere(cfg, ATM_RAIN if atmosphere else None, compensation)


def turn0_config() -> dict:
    """TURN0: LEVEL0 start, course and airspeed with [level 10 s, turn 10 s (bank 30, right, 10 deg/s), level 10 s],
    stabilized antenna, aperture centre at t = 15 s (budget only, REQ-060)."""
    import p21_support as s
    plan = s.level_plan(10.0)
    plan["segments"] = [{"kind": "level", "duration_s": 10.0},
                        {"kind": "turn", "duration_s": 10.0, "bank_deg": 30.0, "roll_rate_deg_s": 10.0},
                        {"kind": "level", "duration_s": 10.0}]
    cfg = s.flight_config(plan, [s.point("p0", 0.0, 0.0)], antenna="stabilized", products=("raw", "slc"))
    return cfg
