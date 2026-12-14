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


# ------------------------------------------------------------------ P1-1 reference scenes (REQ-031 ~ REQ-036)
SOIL0 = {"name": "soil", "soil": {"mv": 0.20, "sand_pct": 40.0, "clay_pct": 20.0}}
ROUGH_SPM = {"model": "spm", "rms_height_m": 1e-3, "corr_length_m": 10e-3, "correlation": "gaussian"}


def rough_sigma0(sigma0_db: float, density: int = 10) -> dict:
    return {"surface": "rough", "sigma0_db": float(sigma0_db), "density": int(density)}


def rough_spm(material: dict, density: int = 10) -> dict:
    return {"surface": "rough", "scattering": copy.deepcopy(ROUGH_SPM), "material": copy.deepcopy(material),
            "density": int(density)}


def box_building(tid: str, center: tuple, size: tuple, height: float, front: dict, other: dict, roof: dict,
                 base_z: float = 0.0) -> dict:
    """Box building of size (x, y) m. The footprint starts at the front edge, so wall 0 is the front (+y) wall that
    faces the GEOM0 radar; walls 1 to 3 (and their surface `other`) follow counter-clockwise."""
    (cx, cy), (sx, sy) = center, size
    x0, x1, y0, y1 = cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2
    return {"id": tid, "kind": "building", "footprint_m": [[x1, y1], [x0, y1], [x0, y0], [x1, y0]], "base_z_m": base_z,
            "height_m": float(height), "walls": [copy.deepcopy(front)] + [copy.deepcopy(other) for _ in range(3)],
            "roof": copy.deepcopy(roof)}


def box0_building(tid: str = "box0", sigma0_db: float = -10.0) -> dict:
    """BOX0 (REQ-031, REQ-032): 20 m x 10 m x 10 m at the origin, every face rough sigma0."""
    s = rough_sigma0(sigma0_db)
    return box_building(tid, (0.0, 0.0), (20.0, 10.0), 10.0, s, s, s)


def box0_shadow_building(tid: str = "box0") -> dict:
    """BOX0 of the REQ-032 shadow test (Q-37): the side and back walls are rough concrete, which the grazing rule turns
    off above 70 deg, so that they do not leak into the shadow. Needs radar.polarization."""
    s = rough_sigma0(-10.0)
    return box_building(tid, (0.0, 0.0), (20.0, 10.0), 10.0, s, rough_spm({"name": "concrete"}), s)


def box1_building(tid: str = "box1", front: dict | None = None) -> dict:
    """BOX1 (REQ-034): 60 m x 10 m x 15 m, front wall rough concrete SPM, other walls -15 dB, roof -20 dB."""
    return box_building(tid, (0.0, 0.0), (60.0, 10.0), 15.0, rough_spm({"name": "concrete"}) if front is None else front,
                        rough_sigma0(-15.0), rough_sigma0(-20.0))


def ground0(size: tuple, tid: str = "ground", sigma0_db: float | None = None) -> dict:
    """GROUND0: horizontal SOIL0 SPM rectangle (or a sigma0 face) of size (x, y) m centred on the origin, z = 0."""
    hx, hy = size[0] / 2, size[1] / 2
    t = {"id": tid, "kind": "surface", "polygon_m": [[-hx, -hy], [hx, -hy], [hx, hy], [-hx, hy]], "density": 10}
    if sigma0_db is not None:
        return {**t, "sigma0_db": float(sigma0_db)}
    return {**t, "scattering": copy.deepcopy(ROUGH_SPM), "material": copy.deepcopy(SOIL0)}


def mesh_config(targets: list, raytracing: dict, *, polarization: str | None = None, **kw) -> dict:
    """geom0_config with mesh targets: adds the raytracing keys and the channel."""
    extra = kw.pop("extra", {}) or {}
    cfg = geom0_config("X", targets=targets, **kw)
    _deep_update(cfg, extra)
    cfg["raytracing"] = dict(raytracing)
    if polarization is not None:
        cfg.setdefault("radar", {})["polarization"] = polarization
    return cfg


def grid_cells_for(half_range_m: float, half_azimuth_m: float, aperture_fraction: float, margin: int = 16) -> tuple:
    """(ground range, azimuth) resolution units that cover +-half sizes plus a margin (geom0_config grid_cells)."""
    _s, gr, az = resolution_units("X", aperture_fraction)
    return 2 * half_range_m / gr + margin, 2 * half_azimuth_m / az + margin


def box1_config(max_order: int = 2, polarization: str = "HH", aperture_fraction: float = 0.5, ground_sigma0_db=None,
                front: dict | None = None, raytracing: dict | None = None, **kw) -> dict:
    """REQ-034 / REQ-035 scene: GROUND0 160 m x 80 m (listed first) and BOX1, Taylor windows."""
    rt = {"max_order": max_order, "shadow": True, **(raytracing or {})}
    kw.setdefault("range_window", "taylor")
    kw.setdefault("az_window", "taylor")
    kw.setdefault("products", ("slc", "beta0_db", "sigma0_db"))
    return mesh_config([ground0((160.0, 80.0), sigma0_db=ground_sigma0_db), box1_building(front=front)], rt,
                       polarization=polarization, aperture_fraction=aperture_fraction,
                       grid_cells=grid_cells_for(40.0, 45.0, aperture_fraction), **kw)


def urban0_config(polarization: str = "HH", raytracing: dict | None = None, **kw) -> dict:
    """URBAN0 (REQ-036): nine 20 m x 20 m buildings on a 40 m pitch, 10 to 30 m high, on GROUND0 200 m x 200 m."""
    targets = [ground0((200.0, 200.0))]
    for j in (-1, 0, 1):
        for i in (-1, 0, 1):
            roof = {"surface": "smooth", "material": {"name": "metal"}} if i == j == 0 else rough_sigma0(-20.0)
            targets.append(box_building(f"b{i + 1}{j + 1}", (40.0 * i, 40.0 * j), (20.0, 20.0),
                                        10.0 + 10.0 * ((i + j + 2) % 3), rough_spm({"name": "concrete"}),
                                        rough_sigma0(-15.0), roof))
    kw.setdefault("products", ("slc", "beta0_db", "sigma0_db"))
    return mesh_config(targets, {"max_order": 3, **(raytracing or {})}, polarization=polarization, aperture_fraction=1.0,
                       grid_cells=grid_cells_for(100.0, 100.0, 1.0), **kw)


def _deep_update(d: dict, u: dict) -> None:
    for k, v in u.items():
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            _deep_update(d[k], v)
        else:
            d[k] = copy.deepcopy(v)
