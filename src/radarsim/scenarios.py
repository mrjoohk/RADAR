"""Reference scenario builders: BANDSET x GEOM0 (requirements.md).

GEOM0: altitude 5 km, look 45 deg, 100 m/s, straight level flight, heading 0 (towards +x/East),
right-looking, so the boresight hits the ENU origin from (0, +5000, 5000).
Antenna sizes per band are test choices (not part of GEOM0); the processed aperture defaults to
a quarter of the 3 dB beamwidth so the azimuth PSF is close to the windowed sinc.
"""
from __future__ import annotations

import copy
import math

from .constants import BANDSET, C0

BAND_RADAR = {
    #      f_c,     B,      f_s,     L_a,  H_a
    "L": (1.3e9, 80e6, 96e6, 3.0, 1.0),
    "C": (5.4e9, 300e6, 360e6, 1.5, 0.25),
    "X": (9.65e9, 600e6, 720e6, 1.0, 0.15),
}

GEOM0_ALT_M = 5000.0
GEOM0_LOOK_DEG = 45.0
GEOM0_SPEED = 100.0


def resolution_units(band: str, aperture_fraction: float = 0.25) -> tuple[float, float, float]:
    """(slant range unit c/2B, ground range unit, azimuth unit λ/(2Ψ)) for GEOM0."""
    f_c, B, _fs, L_a, _H = BAND_RADAR[band]
    lam = C0 / f_c
    psi = aperture_fraction * 0.886 * lam / L_a
    slant = C0 / (2 * B)
    return slant, slant / math.sin(math.radians(GEOM0_LOOK_DEG)), lam / (2 * psi)


def geom0_config(band: str = "X", *, pulse_width_s: float = 2e-6, prf_hz: float = 300.0,
                 targets: list | None = None, grid_cells: tuple = (40, 40), grid_oversample: float = 2.0,
                 grid_center: tuple = (0.0, 0.0), aperture_fraction: float = 0.25, pt_w: float = 1000.0,
                 noise: bool = False, mode: str = "truth", method: str = "impulse_fft",
                 range_window: str = "uniform", az_window: str = "uniform", seed: int = 1,
                 products: tuple = ("raw", "slc", "beta0_db", "sigma0_db"), extra: dict | None = None) -> dict:
    """GEOM0 config for one BANDSET band. grid_cells = (range cells, azimuth cells) spanned by the grid;
    grid spacing = resolution unit / grid_oversample."""
    f_c, B, f_s, L_a, H_a = BAND_RADAR[band]
    assert (f_c, B) == BANDSET[band]
    lam = C0 / f_c
    th_az = 0.886 * lam / L_a
    slant, ground, az = resolution_units(band, aperture_fraction)
    dx = az / grid_oversample
    dy = ground / grid_oversample
    nx = max(2, int(round(grid_cells[1] * grid_oversample)))
    ny = max(2, int(round(grid_cells[0] * grid_oversample)))
    gx0 = grid_center[0] - (nx - 1) * dx / 2
    gy0 = grid_center[1] - (ny - 1) * dy / 2
    if targets is None:
        targets = [{"id": "p0", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0}]
    cfg = {
        "run": {"mode": mode, "seed": seed, "backend": "cpu"},
        "radar": {"f_c_hz": f_c, "bandwidth_hz": B, "f_s_hz": f_s, "pulse_width_s": pulse_width_s,
                  "prf_hz": prf_hz, "pt_w": pt_w, "antenna_length_m": L_a, "antenna_height_m": H_a,
                  "loss_db": 0.0, "noise_figure_db": 3.0, "look_angle_deg": GEOM0_LOOK_DEG, "look_side": "right"},
        "platform": {"mode": "straight_line", "position_m": [0.0, GEOM0_ALT_M, GEOM0_ALT_M],
                     "speed_mps": GEOM0_SPEED, "heading_deg": 0.0},
        "scene": {"targets": copy.deepcopy(targets)},
        "grid": {"origin_m": [gx0, gy0], "spacing_m": [dx, dy], "size": [nx, ny], "z_m": 0.0},
        "processing": {"range_window": {"kind": range_window}, "az_window": {"kind": az_window},
                       "processed_aperture_deg": math.degrees(aperture_fraction * th_az)},
        "noise": {"enable": noise},
        "synthesis": {"method": method},
        "output": {"products": list(products)},
    }
    if extra:
        _deep_update(cfg, extra)
    return cfg


# Q-06 reference scene (REQ-024, decided 2026-12-02 after evidence_pack/q06_tradeoff_20261202/)
Q06_SIDE_M = 400.0
Q06_TIME_LIMIT_S = {"cpu": 1800.0, "gpu": 30.0}   # median full-chain wall time: CPU 8 workers / GPU


def q06_reference_config(backend: str = "cpu", *, workers: int = 8, seed: int = 7,
                         products: tuple = ("raw", "slc", "beta0_db", "sigma0_db")) -> dict:
    """REQ-024 reference scene (Q-06): X band GEOM0, sigma0 -10 dB 400 m x 400 m surface, processed aperture
    0.25 x azimuth 3 dB beamwidth (cell 0.35 x 2.26 m), 10 scatterers per cell (~2.0 M), 1350 pulses, noise on,
    truth impulse_fft; the grid covers the surface at half the resolution units."""
    _slant, ground, az = resolution_units("X", 0.25)
    h = Q06_SIDE_M / 2
    surface = [{"id": "q06_surface", "kind": "surface", "polygon_m": [[-h, -h], [h, -h], [h, h], [-h, h]],
                "sigma0_db": -10.0, "density": 10}]
    return geom0_config("X", targets=surface, aperture_fraction=0.25, noise=True, seed=seed, products=products,
                        grid_cells=(Q06_SIDE_M / ground, Q06_SIDE_M / az),
                        extra={"run": {"backend": backend}, "processing": {"workers": workers}})


def insar_pair_configs(base: dict, b_perp_m: float, *, scene_seed: int | None = None,
                       run_seed_b: int | None = None) -> tuple:
    """Two configs of one scene for a pass pair (P1-D6, REQ-017): same scene definition and scene.seed, the
    second track shifted by b_perp_m perpendicular to the line of sight at the grid centre (in the cross-track
    plane, upward component >= 0), different run.seed. Evaluate with evaluation.evaluate_pair."""
    import numpy as np
    a = copy.deepcopy(base)
    seed = int(a["run"].get("seed", 0))
    a.setdefault("scene", {})["seed"] = int(scene_seed if scene_seed is not None
                                            else a["scene"].get("seed", seed))
    b = copy.deepcopy(a)
    b["run"]["seed"] = int(run_seed_b if run_seed_b is not None else seed + 1)
    g = a["grid"]
    ctr = np.array([g["origin_m"][0] + (g["size"][0] - 1) * g["spacing_m"][0] / 2,
                    g["origin_m"][1] + (g["size"][1] - 1) * g["spacing_m"][1] / 2, g.get("z_m", 0.0)])
    p = np.asarray(a["platform"]["position_m"], float)
    h = math.radians(a["platform"].get("heading_deg", 0.0))
    ua = np.array([math.cos(h), math.sin(h), 0.0])
    los = (p - ctr) / np.linalg.norm(p - ctr)
    n = np.cross(ua, los)
    n /= np.linalg.norm(n)
    if n[2] < 0:
        n = -n
    b["platform"]["position_m"] = (p + b_perp_m * n).tolist()
    return a, b


def polarimetric_channel_configs(config: dict, channels=("HH", "HV", "VH", "VV")) -> list:
    """Configs of one scene that differ only in radar.polarization (P12-D7, REQ-028): run each with run_scenario
    and evaluate the set with evaluation.evaluate_polarimetric_set."""
    chans = list(channels)
    if len(set(chans)) != len(chans) or not set(chans) <= {"HH", "HV", "VH", "VV"}:
        raise ValueError(f"channels must be distinct members of HH, HV, VH, VV: {chans}")
    out = []
    for ch in chans:
        c = copy.deepcopy(config)
        c.setdefault("radar", {})["polarization"] = ch
        out.append(c)
    return out


def _deep_update(d: dict, u: dict) -> None:
    for k, v in u.items():
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            _deep_update(d[k], v)
        else:
            d[k] = copy.deepcopy(v)
