"""P2-1 acceptance scenes (rd/if_list.md "수락 장면 config 표") and helpers shared by the P2-1 tests."""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence_pack" / "p2_platform"
FRAME = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
START = {"position_m": [-1000.0, 5000.0], "h_m": 5000.0}
# Grid spacing: azimuth resolution unit / 2.5 (u_ref of a geodesic, crabbed or turbulent flight is not exactly +x,
# and the rotated spectral support must stay inside the UF-01-04 Nyquist limit); ground range 0.99 x unit / 2. The
# BP image carries a range carrier of 2 f_c sin(theta) / c cycles per metre; at unit / 2 it aliases to
# f_c / (2B) = 8.04 cycles per sample, i.e. next to zero, which the IF-08 chip interpolation (trig_line,
# fft_interpolate_2d) assumes. Other range spacings wrap the band and break the range PSF cut (pre-existing
# evaluation limitation, also on straight-line scenes; see the implementation report).
GRID_OVERSAMPLE = 2.5
RANGE_SPACING_FACTOR = 0.99


def point(tid: str, x: float, y: float, z: float = 0.0, sigma: float = 1.0) -> dict:
    return {"id": tid, "kind": "point", "position_m": [float(x), float(y), float(z)], "sigma_m2": float(sigma)}


def level_plan(duration: float = 60.0, start: dict | None = None, **extra) -> dict:
    p = {"start": copy.deepcopy(start or START), "course_deg": 90.0, "airspeed_mps": 100.0,
         "segments": [{"kind": "level", "duration_s": duration}]}
    p.update(extra)
    return p


def flight_config(plan: dict, targets: list | None = None, antenna: str = "body_fixed", products=("raw", "slc"),
                  half: float = 10.0, centre=(0.0, 0.0), af: float = 0.25, seed: int = 1,
                  extra: dict | None = None, mount_squint_deg: float | None = None) -> dict:
    """GEOM0 X-band radar with a flight-plan platform (the LEVEL0 family): processed aperture af * theta_az, grid
    +-half m around centre plus a 20-cell margin each way, spacing resolution unit / GRID_OVERSAMPLE."""
    from radarsim.scenarios import _deep_update, geom0_config, resolution_units
    targets = targets if targets is not None else [point("p0", 0.0, 0.0)]
    _s, gr, az = resolution_units("X", af)
    cfg = geom0_config("X", targets=targets, grid_center=tuple(centre), aperture_fraction=af, products=products,
                       seed=seed)
    dx, dy = az / GRID_OVERSAMPLE, gr / 2.0 * RANGE_SPACING_FACTOR
    nx, ny = int(round((2 * half + 40 * az) / dx)), int(round((2 * half + 40 * gr) / dy))
    cfg["grid"] = {"origin_m": [centre[0] - (nx - 1) * dx / 2, centre[1] - (ny - 1) * dy / 2], "spacing_m": [dx, dy],
                   "size": [nx, ny], "z_m": 0.0}
    cfg["platform"] = {"mode": "flight_plan", "flight_plan": copy.deepcopy(plan), "attitude": {"antenna": antenna}}
    cfg["frame"] = dict(FRAME)
    if mount_squint_deg is not None:
        cfg["radar"]["mount_squint_deg"] = mount_squint_deg
    if extra:
        _deep_update(cfg, extra)
    return cfg


def theta_az_deg() -> float:
    from radarsim.scenarios import BAND_RADAR
    from radarsim.constants import C0
    f_c, _B, _fs, L_a, _H = BAND_RADAR["X"]
    return math.degrees(0.886 * C0 / f_c / L_a)


def record(topic: str, name: str, obj) -> Path:
    d = EVIDENCE / topic
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.json"
    p.write_text(json.dumps(obj, indent=1, default=float, sort_keys=True) + "\n", encoding="utf-8")
    return p


# ---------------------------------------------------------------- acceptance scenes (rd/if_list.md P2-1 table)
WIND_CRAB = {"speed_mps": 5.234, "from_deg": 0.0}          # crab 3.0 deg, effective squint +2.1 deg
TURB = {"sigma_mps": [1.5, 1.5, 1.5], "response_tau_s": 1.0, "autopilot_tau_s": 10.0}
TURB_TARGETS = [point("c", 0, 0), point("e", 20, 0), point("w", -20, 0), point("n", 0, 20), point("s", 0, -20)]


def crab0_config(wind: bool = True, products=("raw", "slc", "sigma0_db", "platform_attitude"), extra=None,
                 targets=None, half: float = 6.0) -> dict:
    """CRAB0 (and its no-wind pair): LEVEL0 + wind, body_fixed, processed aperture 0.5 theta_az."""
    plan = level_plan(wind=dict(WIND_CRAB)) if wind else level_plan()
    return flight_config(plan, targets, products=products, af=0.5, half=half, extra=extra)


def crab0_subaperture_config(wind: bool = True) -> dict:
    psi = 0.5 * theta_az_deg()
    subs = [{"center_deg": -0.25 * psi, "width_deg": 0.5 * psi}, {"center_deg": 0.25 * psi, "width_deg": 0.5 * psi}]
    return crab0_config(wind, products=("raw", "slc", "slc_subaperture", "platform_attitude"),
                        extra={"processing": {"subaperture": subs}}, half=20.0)     # chips of the 2x coarser looks


def crab0d_config(wind: bool = True) -> dict:
    """CRAB0-D: 400 m x 400 m uniform rough surface (sigma0 -10 dB, density 10) centred on the origin."""
    surf = {"id": "s", "kind": "surface", "polygon_m": [[-200.0, -200.0], [200.0, -200.0], [200.0, 200.0],
                                                         [-200.0, 200.0]], "sigma0_db": -10.0, "density": 10}
    return crab0_config(wind, products=("raw", "slc", "sigma0_db", "platform_attitude"), targets=[surf], half=20.0)


def turb0_config(turbulence: bool = True, attitude: bool = False, seed: int = 1) -> dict:
    """TURB0 (LEVEL0-5 without turbulence, TURB0A with the attitude perturbation)."""
    tb = dict(TURB)
    if attitude:
        tb.update(attitude_sigma_deg=[1.0, 0.5, 0.3], attitude_tau_s=[2.0, 2.0, 2.0])
    plan = level_plan(turbulence=tb) if turbulence else level_plan()
    return flight_config(plan, [dict(t) for t in TURB_TARGETS], products=("raw", "slc", "platform_attitude"), af=0.5,
                         half=30.0, seed=seed)


def curv0_config(curvature: bool = True) -> dict:
    """CURV0: LEVEL0 started at (-1000, 13000), point target (0, 8000, 0), grid around it at z 0."""
    cfg = flight_config(level_plan(start={"position_m": [-1000.0, 13000.0], "h_m": 5000.0}),
                        [point("p0", 0.0, 8000.0)], centre=(0.0, 8000.0), half=6.0)
    if curvature:
        cfg["scene"]["earth_curvature"] = True
    return cfg


ATT_ROLL = lambda t: 3.0 + 2.0 * np.sin(2 * np.pi * 0.2 * t)            # noqa: E731
ATT_YAW = lambda t: 90.0 + 0.5 * np.sin(2 * np.pi * 0.1 * t)            # noqa: E731


def att0_npz(path: Path, rate_hz: float = 100.0) -> Path:
    """ATT0 source: the LEVEL0 trajectory as a geodetic npz (rate_hz) with attitude columns (roll 3 + 2 sin(2 pi
    0.2 t) deg, pitch 0.5 deg, yaw 90 + 0.5 sin(2 pi 0.1 t) deg) on the same samples. t = 0 is the beam-centre passage
    of the origin target (attitude at t = 0 is roll 3, pitch 0.5, yaw 90 deg)."""
    from radarsim.attitude import build_antenna_axes, r_e_from_ned
    from radarsim.calibration.geodesy import convert_enu_geodetic
    from radarsim.config.platform import normalize_flight_plan
    from radarsim.flight import generate_flight_plan
    from radarsim.types import EnuFrame
    fr = EnuFrame(**FRAME)
    sv, _s, _c = generate_flight_plan(normalize_flight_plan(level_plan(30.0, sample_rate_hz=rate_hz)), fr)
    att0 = np.radians(np.tile([3.0, 0.5, 90.0], (sv.t_s.size, 1)))
    ax = build_antenna_axes(sv.pos_m, att0, fr, math.radians(45.0), 0.0, "right", "body_fixed")
    d = -sv.pos_m / np.linalg.norm(sv.pos_m, axis=1, keepdims=True)
    u = np.einsum("ki,ki->k", d, ax[:, 0])
    k = int(np.argmax(np.sign(u[:-1]) != np.sign(u[1:])))
    tc = sv.t_s[k] + u[k] / (u[k] - u[k + 1]) * (sv.t_s[k + 1] - sv.t_s[k])
    t = sv.t_s - tc
    g = convert_enu_geodetic(sv.pos_m, fr, "to_geodetic")
    vn = np.einsum("kji,kj->ki", r_e_from_ned(sv.pos_m, fr), sv.vel_mps)
    np.savez(path, t_s=t, frame=np.array("geodetic"), lat_deg=g[:, 0], lon_deg=g[:, 1], h_m=g[:, 2],
             vel_ned_mps=vn, roll_deg=ATT_ROLL(t), pitch_deg=np.full_like(t, 0.5), yaw_deg=ATT_YAW(t))
    return path


def att0_config(npz: Path, antenna: str = "body_fixed") -> dict:
    """ATT0 / ATT0S: external geodetic npz with attitude, 900 pulses centred on t = 0 (legacy external rule)."""
    from radarsim.scenarios import geom0_config, resolution_units
    cfg = geom0_config("X", products=("raw", "slc", "platform_attitude"),
                       extra={"platform": {"mode": "external", "external": {"source": str(npz)},
                                           "position_m": [0.0, 5000.0, 4998.0], "speed_mps": 100.0,
                                           "heading_deg": 0.0, "n_pulses": 900, "attitude": {"antenna": antenna}},
                              "frame": dict(FRAME)})
    _s, gr, az = resolution_units("X", 0.25)
    dx, dy = az / GRID_OVERSAMPLE, gr / 2.0 * RANGE_SPACING_FACTOR       # same grid rule as flight_config
    nx, ny = int(round(30 * az / dx)), int(round(30 * gr / dy))
    cfg["grid"] = {"origin_m": [-(nx - 1) * dx / 2, -(ny - 1) * dy / 2], "spacing_m": [dx, dy], "size": [nx, ny],
                   "z_m": 0.0}
    return cfg
