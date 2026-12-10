"""Shared IR test helpers (OBJ fixtures)."""
from __future__ import annotations

from pathlib import Path

CUBE_VERTS = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
              (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
# outward counter-clockwise quads (1-based)
CUBE_QUADS_SIDE = [(1, 2, 6, 5), (2, 3, 7, 6), (3, 4, 8, 7), (4, 1, 5, 8)]
CUBE_QUADS_CAPS = [(1, 4, 3, 2), (5, 6, 7, 8)]


def write_cube_obj(path: Path, half: float = 1.0, negative_caps: bool = True) -> Path:
    """2·half cube centred at the origin, z-up in OBJ terms; sides 'paint', caps 'metal'."""
    lines = ["# cube", "o cube", "mtllib none.mtl"]
    lines += [f"v {x * half} {y * half} {z * half}" for x, y, z in CUBE_VERTS]
    lines += ["vn 0 0 1", "vt 0 0", "usemtl paint", "s off"]
    lines += [f"f {a}/1/1 {b}/1/1 {c}/1/1 {d}/1/1" for a, b, c, d in CUBE_QUADS_SIDE]
    lines.append("usemtl metal")
    for quad in CUBE_QUADS_CAPS:
        idx = [i - 9 for i in quad] if negative_caps else list(quad)      # −8 … −1 refer to the 8 vertices
        lines.append("f " + " ".join(f"{i}//1" for i in idx))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def flat_sample_field(hs: int, ws: int, *, view_zenith_rad: float = 0.0, hit_kind: int = 2, sunlit: int = 1,
                      normal=(0.0, 0.0, 1.0), face_idx: int = -1, region_idx: int = -1):
    """Uniform synthetic SampleField (every sample sees the same surface)."""
    import numpy as np

    from irsim.types import SampleField

    full = lambda v, dt: np.full((hs, ws), v, dtype=dt)  # noqa: E731
    n = np.broadcast_to(np.asarray(normal, dtype=np.float64), (hs, ws, 3)).copy()
    return SampleField(hit_kind=full(hit_kind, np.int8), face_idx=full(face_idx, np.int32),
                       region_idx=full(region_idx, np.int16), point_m=np.zeros((hs, ws, 3)),
                       range_m=full(1000.0, np.float64), normal_eff=n,
                       cos_view=full(np.cos(view_zenith_rad), np.float64),
                       view_zenith_rad=full(view_zenith_rad, np.float64), sunlit=full(sunlit, np.uint8),
                       offaxis_cos=full(1.0, np.float64))


def write_atm_table(path, *, lam_um=(3.0, 4.0, 5.0), view_deg=(0.0, 30.0, 60.0), sun_deg=(0.0, 45.0, 85.0, 95.0),
                    sensor_alt_m=3000.0, seed=0):
    """Random but valid atmosphere .npz table."""
    import numpy as np

    rng = np.random.default_rng(seed)
    L, V, Z = len(lam_um), len(view_deg), len(sun_deg)
    np.savez(path, lambda_um=np.array(lam_um, float), view_zenith_deg=np.array(view_deg, float),
             sun_zenith_deg=np.array(sun_deg, float), tau_view=rng.uniform(0.5, 1.0, (V, L)),
             path_radiance=rng.uniform(0.0, 2.0, (Z, V, L)), tau_sun=rng.uniform(0.3, 1.0, (Z, L)),
             sky_irradiance=rng.uniform(0.0, 5.0, (Z, L)), sensor_alt_m=np.array(sensor_alt_m),
             ground_alt_m=np.array(0.0), source=np.array("synthetic test table"))
    return path


def write_box_obj(path, sx: float, sy: float, sz: float, z0: float = 0.0, material: str = "box"):
    """Axis-aligned z-up box centred on x = y = 0 from z0 to z0 + sz; outward CCW faces."""
    hx, hy = sx / 2.0, sy / 2.0
    v = [(-hx, -hy, z0), (hx, -hy, z0), (hx, hy, z0), (-hx, hy, z0),
         (-hx, -hy, z0 + sz), (hx, -hy, z0 + sz), (hx, hy, z0 + sz), (-hx, hy, z0 + sz)]
    quads = CUBE_QUADS_SIDE + CUBE_QUADS_CAPS
    lines = [f"v {x} {y} {z}" for x, y, z in v] + [f"usemtl {material}"]
    lines += ["f " + " ".join(str(i) for i in q) for q in quads]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_plate_obj(path, size: float, z: float, material: str = "plate"):
    """Horizontal square plate of side `size` at height z, normal +z."""
    h = size / 2.0
    lines = [f"v {-h} {-h} {z}", f"v {h} {-h} {z}", f"v {h} {h} {z}", f"v {-h} {h} {z}",
             f"usemtl {material}", "f 1 2 3 4"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def small_run_config(tmp_path, preset: str = "MW0", n_frames: int = 3, nx: int = 64, ny: int = 48, seed: int = 0,
                     temperature_k: float = 330.0, material: str = "paint_black_metal", **kw):
    """GEOM-IR0 run config with one 4 m box at the aim point and a reduced FPA (fast end-to-end runs)."""
    from irsim.scenarios import geom_ir0_config

    box = write_box_obj(tmp_path / "box.obj", 4, 4, 4)
    cfg = geom_ir0_config(preset, n_frames=n_frames, seed=seed,
                          objects=[{"id": "box", "mesh_path": str(box), "axes": "z_up",
                                    "parts": {"box": {"material": material, "temperature_k": temperature_k}}}], **kw)
    cfg["sensor"]["fpa"] = {"nx": nx, "ny": ny}
    return cfg


def write_weather_csv(path, start_utc: str, hours: float, step_min: float = 10.0, t_mean: float = 293.0,
                      t_amp: float = 6.0, wind: float = 2.0, dni_peak: float = 800.0, dlw: float | None = 320.0):
    """Synthetic diurnal weather: sinusoidal air temperature (max 15 h local ≈ 06 UTC at 127°E) and a
    clear-sky-like DNI/DHI from the solar elevation at 36°N 127°E."""
    import math
    from datetime import datetime, timedelta, timezone

    from irsim.geometry.solar import solar_position

    t0 = datetime.fromisoformat(start_utc.replace("Z", "+00:00"))
    lines = ["time_utc,t_air_k,wind_mps,dni_wm2,dhi_wm2" + (",dlw_wm2" if dlw is not None else "")]
    n = int(hours * 60 / step_min) + 1
    for i in range(n):
        t = t0 + timedelta(minutes=i * step_min)
        hour_local = (t.hour + t.minute / 60 + 8.47) % 24
        ta = t_mean + t_amp * math.cos(2 * math.pi * (hour_local - 15.0) / 24.0)
        sun = solar_position(t, math.radians(36.0), math.radians(127.0))
        el = max(0.0, 90.0 - math.degrees(sun.zenith_rad))
        s_el = math.sin(math.radians(el))
        dni = dni_peak * s_el ** 0.3 if el > 0 else 0.0
        dhi = 100.0 * s_el
        row = f"{t.isoformat().replace('+00:00', 'Z')},{ta:.4f},{wind},{dni:.4f},{dhi:.4f}"
        lines.append(row + (f",{dlw}" if dlw is not None else ""))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def p1_config(tmp_path, preset: str = "LW0", times=("2026-06-21T03:30:00Z",), n: int = 64, objects=None,
              background=None, weather_hours: float = 60.0, dlw: float | None = 320.0, thermal_over=None):
    """P1 GEOM-IR0 config (fixed geometry) with a synthetic weather table and a small ground grid."""
    from irsim.scenarios import geom_ir0_config

    cfg = geom_ir0_config(preset, objects=objects or [])
    cfg["scene"]["time_utc"] = times[0]
    cfg["scene"]["ground"]["background"] = background or {"material": "soil_dry"}
    cfg["sensor"]["fpa"] = {"nx": n, "ny": n}
    cfg["sensor"]["frame"] = {"times_utc": list(times), "geometry": "fixed"}
    start = "2026-06-19T00:00:00Z"
    w = write_weather_csv(tmp_path / "weather.csv", start, weather_hours + 24.0, dlw=dlw)
    th = {"weather_path": str(w), "dt_s": 300.0, "spinup_h": 24.0, "ground_cell_m": 1.0,
          "ground_extent_m": [-12.0, 12.0, -12.0, 12.0], "svf_directions": 64}
    th.update(thermal_over or {})
    cfg["thermal"] = th
    return cfg
