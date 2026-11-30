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


def _deep_update(d: dict, u: dict) -> None:
    for k, v in u.items():
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            _deep_update(d[k], v)
        else:
            d[k] = copy.deepcopy(v)
