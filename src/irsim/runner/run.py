"""IF-11 run orchestration (public API).

UF-11-01 make_rng_streams    UF-11-02 select_ir_backend   UF-11-03 input_hash_and_version
UF-11-04 run_frame           UF-11-05 run_ir_scenario     UF-11-06 run_benchmark
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np

import irsim
from radarsim import errors as _rs
from radarsim.runner import probe_gpu
from radarsim.runner.core import select_backend
from radarsim.trace import trace_context, traced
from radarsim.types import StateVectors

from ..atmosphere.models import AtmosphereModel, build_atmosphere_model
from ..config.validate import validate_ir_config
from ..errors import BackendError, ConfigError, IrRunLog, IrSimError, RenderError, translate_radarsim_error
from ..geometry.frames import build_frame_set
from ..geometry.solar import SolarSpectrum, build_solar_spectrum
from ..products.writer import (UNITS, array_specs, build_metadata, finalize_products, init_partial_output,
                               write_dead, write_face_temperature, write_frame)
from ..interop.mapping import aggregate_face_temperature
from ..radiometry.band import BrightnessInverter
from ..radiometry.radiance import compute_radiometry
from ..render.view import render_view
from ..scene.assembly import assemble_scene
from ..sensor.detector import bolometer_reference, make_fpn_maps, run_sensor, sensor_params
from ..sensor.optics import build_system_mtf, weight_spectrum
from ..types import FrameProducts, FrameSet, GroundModel, IrRunResult, SceneMesh, SpectralGrid, ValidatedIrConfig

STAGES = ("render", "radiometry", "sensor", "write")
BACK_FACE_FRACTION = 1e-3      # of an object's samples, above which FACES_SEEN_FROM_BEHIND is logged


# ------------------------------------------------------------------ UF-11-01
@traced("irsim.runner.make_rng_streams", assumptions=())
def make_rng_streams(seed, n_frames: int, sample_seed: int = 0):
    """(noise generators per frame, fpn generator, facet generator), all PCG64 (UF-11-01).

    Frame k's generator is the k-th spawn child of the noise root, so it does not depend on K.
    """
    for key, v in (("run.seed", seed), ("thermal.sample_seed", sample_seed)):
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)):
            raise ConfigError(key, "type_mismatch", f"{v!r}", v)
        if v < 0:
            raise ConfigError(key, "out_of_range", f"{v}", v)
    noise_root, fpn_ss = np.random.SeedSequence(int(seed)).spawn(2)
    noise = tuple(np.random.Generator(np.random.PCG64(c)) for c in noise_root.spawn(n_frames))
    fpn = np.random.Generator(np.random.PCG64(fpn_ss))
    facet = np.random.Generator(np.random.PCG64(np.random.SeedSequence(int(sample_seed), spawn_key=(7,))))
    return noise, fpn, facet


# ------------------------------------------------------------------ UF-11-02
@traced("irsim.runner.select_ir_backend")
def select_ir_backend(requested: str, gpu_fallback: str = "allow", device_probe: Callable[[], bool] = probe_gpu,
                      log: IrRunLog | None = None):
    """radarsim select_backend with irsim errors; GPU_FALLBACK when a reason is returned (UF-11-02)."""
    try:
        handle, used, reason = select_backend(requested, gpu_fallback, device_probe)
    except _rs.RadarSimError as exc:
        raise translate_radarsim_error(exc) from exc
    if reason is not None and log is not None:
        log.warn("GPU_FALLBACK", reason)
    return handle, used, reason


# ------------------------------------------------------------------ UF-11-03
def _git_sha() -> str | None:
    try:
        root = Path(__file__).resolve().parents[3]
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True,
                           text=True, timeout=10)
        return r.stdout.strip() or None if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


@traced("irsim.runner.input_hash_and_version")
def input_hash_and_version(config_hash: str, state_vectors: StateVectors | None) -> tuple[str, str]:
    if not isinstance(config_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", config_hash):
        raise IrSimError("bad_hash", None, f"{config_hash!r}")
    if state_vectors is None:
        ih = config_hash
    else:
        ih = hashlib.sha256(config_hash.encode("ascii") + state_vectors.to_bytes()).hexdigest()
    sha = _git_sha()
    return ih, f"irsim {irsim.__version__}" + (f"+g{sha}" if sha else "")


def _count_back_faces(sample, mesh, acc: dict, back_of=None, only=None) -> None:
    """Add this frame's object samples whose face is seen from behind and has a solved temperature.

    Rendering is two-sided but the thermal model heats the counter-clockwise side only, so such a
    face shows the temperature of its other side (usually a reversed vertex order in the OBJ).
    only (bool [Hs,Ws]) restricts the count to those samples.
    """
    hit = sample.hit_kind == 0
    if only is not None:
        hit &= only
    face = sample.face_idx[hit]
    behind = np.einsum("ij,ij->i", sample.normal_eff[hit], mesh.normal[face]) < 0.0
    behind &= np.isnan(mesh.fixed_temperature_k[face])
    if back_of is not None:                                        # exposed faces have a solved back side
        behind &= back_of[face] < 0
    for i in np.unique(mesh.object_idx[face]):
        of = mesh.object_idx[face] == i
        tot = acc.setdefault(mesh.object_ids[i], [0, 0])
        tot[0] += int(np.count_nonzero(behind & of))
        tot[1] += int(np.count_nonzero(of))


# ------------------------------------------------------------------ UF-11-04
@dataclass(frozen=True)
class RunContext:
    validated: ValidatedIrConfig
    frames: FrameSet
    mesh: SceneMesh
    ground: GroundModel
    materials: tuple
    solar: SolarSpectrum
    atm: AtmosphereModel
    grid: SpectralGrid
    mode: str
    sensor: dict
    mtf: Any
    fpn: Any
    dead: np.ndarray
    ref: Any
    inverter: BrightnessInverter
    texel_m: float
    s: int
    margin: int
    thermal: Any = None
    facets: Any = None


def pane_transmittance(ctx: "RunContext") -> np.ndarray | None:
    """Band transmittance of each face's material, or None when no material transmits (IR:REQ-029)."""
    tau = {m.index: m.ir.tau for m in ctx.materials}
    if not any(v > 0 for v in tau.values()) or not ctx.mesh.n_faces:
        return None
    lut = np.array([tau.get(i, 0.0) for i in range(max(tau) + 1)])
    return lut[np.asarray(ctx.mesh.material_idx, dtype=np.int64)]


def pane_tau_at(ctx: "RunContext"):
    """(faces, cos_i) → band τ at that incidence for each pane face, or None when no pane is angle-dependent (REQ-034)."""
    angular = {m.index: m for m in ctx.materials if getattr(m.ir.emis, "slab_n", None) is not None}
    if not angular:
        return None
    mat_of = np.asarray(ctx.mesh.material_idx, dtype=np.int64)
    tau0 = {m.index: m.ir.tau for m in ctx.materials}

    def at(faces, cos_i):
        faces = np.asarray(faces, dtype=np.int64)
        cos_i = np.asarray(cos_i, dtype=np.float64)
        m = mat_of[faces]
        out = np.array([tau0.get(int(x), 0.0) for x in m], dtype=np.float64)
        for idx, rec in angular.items():
            sel = m == idx
            if np.any(sel):
                out[sel] = rec.ir.transmittance(cos_i[sel])
        return out
    return at


@traced("irsim.runner.run_frame")
def run_frame(k: int, ctx: RunContext, backend_kind: str, rng: np.random.Generator, log: IrRunLog,
              timing: dict | None = None, diag: dict | None = None) -> FrameProducts:
    """Render → atmosphere state → radiometry → sensor for frame k (UF-11-04). ctx is not modified."""
    t0 = time.perf_counter()
    pose, sun = ctx.frames.poses[k], ctx.frames.suns[k]
    rr = render_view(ctx.mesh, ctx.ground, pose, sun, ctx.s, ctx.margin, ctx.texel_m,
                     ctx.validated.get("render.engine", "builtin"), backend_kind, pane_transmittance(ctx),
                     int(ctx.validated.get("render.max_glass_layers", 4)), pane_tau_at(ctx))
    t1 = time.perf_counter()
    xp = np
    if backend_kind == "gpu":                                   # pragma: no cover - device dependent
        import cupy as xp
    state = ctx.atm.frame_state(sun, float(pose.origin_m[2]), k)
    e_sun = ctx.solar.e_sun(sun.earth_sun_au)
    fr = compute_radiometry(rr.sample, ctx.mesh, ctx.ground, ctx.materials, sun, e_sun, state, ctx.grid,
                            ctx.sensor["kind"], ctx.s, ctx.margin, ctx.sensor["ny"], ctx.sensor["nx"], ctx.mode,
                            ctx.inverter, ctx.thermal, ctx.facets, k, xp=xp, origin_m=pose.origin_m, glass=rr.glass)
    t2 = time.perf_counter()
    focal, det = run_sensor(fr.rad, rr.sample.offaxis_cos, ctx.sensor, ctx.grid, ctx.s, ctx.margin, ctx.mtf,
                            ctx.fpn, ctx.dead, ctx.ref, rng, log, xp)
    t3 = time.perf_counter()
    if timing is not None:
        for name, dt in (("render", t1 - t0), ("radiometry", t2 - t1), ("sensor", t3 - t2)):
            timing[name] = timing.get(name, 0.0) + dt
    if diag is not None:
        if ctx.thermal is not None:
            through = None if rr.glass is None else rr.glass.mask
            _count_back_faces(rr.sample, ctx.mesh, diag.setdefault("back_face_samples", {}), ctx.facets.back_of,
                              None if through is None else ~through)
            if through is not None:
                _count_back_faces(rr.sample, ctx.mesh, diag.setdefault("glass_back_face_samples", {}),
                                  ctx.facets.back_of, through)
        if fr.clamped:
            diag["emissivity_angle_clamped"] = diag.get("emissivity_angle_clamped", 0) + fr.clamped
        if fr.mapped_glass:
            diag["mapped_glass_opaque"] = diag.get("mapped_glass_opaque", 0) + fr.mapped_glass
        for key, val in {**rr.diag, **det.diag}.items():
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                diag[key] = diag.get(key, 0) + val
    truth = {"material_id": rr.truth.material_id, "object_id": rr.truth.object_id,
             "temperature_k": fr.truth_temperature_k, "range_m": rr.truth.range_m, "sunlit": rr.truth.sunlit,
             "view_zenith_deg": rr.truth.view_zenith_deg}
    if fr.truth_v_sky is not None:
        truth["v_sky"] = fr.truth_v_sky
    return FrameProducts(det.dn, det.signal_ideal, det.saturated, fr.radiance_ap, fr.brightness_temp_k, truth)


# ------------------------------------------------------------------ UF-11-05
def _thermal(validated: ValidatedIrConfig, frames: FrameSet, mesh, ground, mats, log: IrRunLog,
             backend_kind: str):
    """P1: facets → layer grid → weather → sky view → time integration (IF-05 with IF-04 queries)."""
    import dataclasses as _dc
    from datetime import timedelta

    from ..geometry.solar import solar_position
    from ..render.thermal_geometry import FacetVisibility, PaneVisibility, lit_fraction, sky_view_factors
    from ..thermal.facets import add_back_facets, build_thermal_facets
    from ..thermal.model import build_layer_grid, load_weather, run_thermal

    g = validated.get
    _, _, facet_rng = make_rng_streams(g("run.seed", 0), frames.k, g("thermal.sample_seed", 0))
    facets, points = build_thermal_facets(mesh, ground, g("thermal.ground_cell_m"), g("thermal.ground_extent_m"),
                                          g("thermal.sun_samples_per_facet"), facet_rng)
    by_index = {m.index: m for m in mats}
    exposed_mat = np.array([by_index[i].thermal is not None and by_index[i].thermal.back.type == "exposed"
                            for i in range(len(mats))], dtype=bool)
    if exposed_mat.any() and mesh.n_faces:
        exposed = exposed_mat[np.asarray(mesh.material_idx, dtype=np.int64)] & np.isnan(mesh.fixed_temperature_k)
        facets, points = add_back_facets(facets, points, exposed)
    grid = build_layer_grid(facets, mats, frames.k, log)
    spin = g("thermal.spinup_h")                     # seconds after suffix conversion
    t0 = frames.t_utc[0] - timedelta(seconds=spin)
    weather = load_weather(g("thermal.weather_path"), t0, frames.t_utc[-1])
    visibility = FacetVisibility(facets, points, mesh, backend_kind)
    v_sky = sky_view_factors(facets, points, mesh, g("thermal.svf_directions"), visibility)
    tau_s = np.array([by_index[i].thermal.tau_s if by_index[i].thermal is not None else 0.0
                      for i in range(len(mats))])
    v_sky_sw, sun_vis = None, visibility
    if mesh.n_faces and np.any(tau_s > 0):                   # REQ-030: panes pass sunlight to what is behind them
        sun_vis = PaneVisibility(facets, points, mesh, tau_s[np.asarray(mesh.material_idx, dtype=np.int64)],
                                 backend_kind, full=visibility, tau_at=_solar_tau_at(mats, mesh))
        v_sky_sw = sky_view_factors(facets, points, mesh, g("thermal.svf_directions"), sun_vis)
    lat, lon = g("scene.origin.lat_deg"), g("scene.origin.lon_deg")
    p_hpa, t_c, enabled = g("solar.pressure_hpa"), g("solar.temp_c"), bool(g("solar.enabled", True))

    def sun_at(t):
        sun = solar_position(t, lat, lon, p_hpa, t_c)
        return sun if enabled else _dc.replace(sun, below_horizon=True)

    def lit_at(sun):
        return lit_fraction(facets, points, mesh, sun, sun_vis)

    enclosures = None
    if g("thermal.enclosures", ()):                            # REQ-031: closed objects hold their own air
        from ..thermal.enclosure import locate_enclosures
        back_conv = np.array([k == 0 and n > 0 and b.type == "convective"
                              for k, n, b in zip(facets.kind, grid.n_nodes, grid.back)], dtype=bool)
        enclosures = locate_enclosures(facets, mesh, g("thermal.enclosures"), back_conv)
        for code, detail in enclosures.notes:
            log.warn(code, detail)
    result = run_thermal(facets, points, grid, mats, weather, sun_at, lit_at, v_sky, frames.t_utc,
                         g("thermal.dt_s"), spin / 3600.0, (g("thermal.convection.a"), g("thermal.convection.b")),
                         g("thermal.t_env_mode"), log, backend_kind, v_sky_sw, enclosures,
                         _facet_labels(facets, mesh), bool(g("thermal.mean_reset", True)))
    return facets, result


def _facet_labels(facets, mesh) -> np.ndarray:
    """Name of each thermal facet for the convergence report (REQ-038): "<object>/<part>" for object faces and
    the backs of exposed faces (a back shares its face's layer column), "ground" and "far ground" for the rest."""
    kinds = np.array(["", "ground", "far ground", ""], dtype=object)
    out = kinds[np.asarray(facets.kind, dtype=np.int64)]
    n = facets.n_object
    if n:
        obj = np.asarray(mesh.object_idx[:n], dtype=np.int64)
        part = np.asarray(mesh.part_idx[:n], dtype=np.int64)
        for o, p in set(zip(obj.tolist(), part.tolist())):
            names = mesh.part_names[o] if o < len(mesh.part_names) else ()
            label = f"{mesh.object_ids[o]}/{names[p]}" if 0 <= p < len(names) else mesh.object_ids[o]
            out[:n][(obj == o) & (part == p)] = label
        if facets.back_of is not None:
            back = np.asarray(facets.back_of[:n], dtype=np.int64)
            has = back >= 0
            out[back[has]] = out[:n][has]
    return out


def _solar_tau_at(mats, mesh):
    """(faces, cos θ_i) → τ_s(θ_i) of each pane face, or None when no pane's thermal section has a refractive index
    (REQ-035; the same slab model as the band optics, with α_s and τ_s at normal incidence)."""
    from ..scene.materials import slab_angular
    by_index = {m.index: m for m in mats}
    angular = {i: m.thermal for i, m in by_index.items() if m.thermal is not None and m.thermal.n_s is not None}
    if not angular:
        return None
    mat_of = np.asarray(mesh.material_idx, dtype=np.int64)

    def at(faces, cos_i):
        faces = np.asarray(faces, dtype=np.int64)
        cos_i = np.asarray(cos_i, dtype=np.float64)
        m = mat_of[faces]
        out = np.array([by_index[int(x)].thermal.tau_s if by_index[int(x)].thermal is not None else 0.0 for x in m])
        for idx, th in angular.items():
            sel = m == idx
            if np.any(sel):
                out[sel] = slab_angular(th.n_s, th.alpha_s, th.tau_s, cos_i[sel])[1]
        return out
    return at


def _frame_air_temperature(validated: ValidatedIrConfig, frames: FrameSet):
    """Weather air temperature at each frame when the atmosphere follows the weather, else None."""
    if validated.get("atmosphere.homogeneous.t_air_source") != "weather":
        return None
    from ..thermal.model import load_weather

    weather = load_weather(validated.get("thermal.weather_path"), frames.t_utc[0], frames.t_utc[-1])
    return tuple(weather.at((t - weather.t0).total_seconds())["t_air_k"] for t in frames.t_utc)


def _frame_dhi(validated: ValidatedIrConfig, frames: FrameSet):
    """Weather diffuse horizontal irradiance at each frame when the sky takes it (REQ-041), else None."""
    if validated.get("atmosphere.homogeneous.diffuse_sun", "none") != "weather":
        return None
    from ..thermal.model import load_weather

    weather = load_weather(validated.get("thermal.weather_path"), frames.t_utc[0], frames.t_utc[-1])
    return tuple(weather.at((t - weather.t0).total_seconds())["dhi_wm2"] for t in frames.t_utc)


def _frame_humidity(validated: ValidatedIrConfig, frames: FrameSet):
    """Weather water vapour density (g/m³) at each frame when β follows the humidity (REQ-042), else None."""
    if validated.get("atmosphere.homogeneous.humidity_source") != "weather":
        return None
    from ..atmosphere.models import absolute_humidity_gm3
    from ..thermal.model import load_weather

    weather = load_weather(validated.get("thermal.weather_path"), frames.t_utc[0], frames.t_utc[-1])
    for c in ("q_gkg", "p_kpa"):
        if c not in weather.cols:
            raise ConfigError("thermal.weather_path", "missing_required", f"column {c!r} (humidity_source = weather)")
    out = []
    for t in frames.t_utc:
        w = weather.at((t - weather.t0).total_seconds())
        out.append(absolute_humidity_gm3(w["t_air_k"], w["q_gkg"], w["p_kpa"]))
    return tuple(out)


def _frame_cloud(validated: ValidatedIrConfig, frames: FrameSet):
    """Weather cloud fraction (0-1) at each frame when the sky takes the clouds (REQ-044), else None."""
    if validated.get("atmosphere.homogeneous.clouds") != "weather":
        return None
    from ..thermal.model import load_weather

    weather = load_weather(validated.get("thermal.weather_path"), frames.t_utc[0], frames.t_utc[-1])
    if "cloud_pct" not in weather.cols:
        raise ConfigError("thermal.weather_path", "missing_required", "column 'cloud_pct' (clouds = weather)")
    return tuple(weather.at((t - weather.t0).total_seconds())["cloud_pct"] / 100.0 for t in frames.t_utc)


def _prepare(validated: ValidatedIrConfig, state_vectors, log: IrRunLog, backend_kind: str = "cpu") -> RunContext:
    g = validated.get
    frames = build_frame_set(validated, state_vectors)
    mesh, ground, mats = assemble_scene(validated, log)
    gray = all(m.ir.emis.is_gray_isotropic and m.ir.brdf_kind == "lambert" for m in mats)
    mode = "p0" if gray and validated.phase == "P0" else "p1"
    grid = validated.derived.spectral
    solar = build_solar_spectrum(g("solar.spectrum.model", "blackbody"), g("solar.spectrum.table_path"), grid)
    atm = build_atmosphere_model(validated.values, grid, float(frames.pos_m[:, 2].mean()),
                                 validated.derived.view_zenith_range_rad, frames.suns, log,
                                 _frame_air_temperature(validated, frames), _frame_dhi(validated, frames),
                                 _frame_humidity(validated, frames), cloud_frames=_frame_cloud(validated, frames))
    sp = sensor_params(validated.values)
    w = weight_spectrum(grid, validated.derived.band, sp["kind"], sp["weight_t_ref_k"])
    mtf = build_system_mtf(sp["f_number"], sp["focal_m"], sp["aberration_sigma_m"], sp["jitter_rad"], sp["pitch_m"],
                           sp["fill_factor"], grid, w)
    _, fpn_rng, _ = make_rng_streams(g("run.seed", 0), frames.k, g("thermal.sample_seed", 0))
    fpn, dead = make_fpn_maps(sp["fpn_gain"], sp["fpn_offset"], sp["dead_fraction"], sp["ny"], sp["nx"], fpn_rng)
    ref = None
    if sp["kind"] == "bolometer":
        ref = bolometer_reference(sp["f_number"], sp["tau"], sp["optics_emission"], sp["t_optics_k"], sp["pitch_m"],
                                  sp["fill_factor"], grid, sp["netd_ref_k"], sp["dn_per_k"])
    s = g("sensor.supersample")
    texel = g("render.shadow_texel_m") or min(validated.derived.gsd_aim_m) / (2 * s)
    facets = thermal = None
    if validated.phase == "P1":
        facets, thermal = _thermal(validated, frames, mesh, ground, mats, log, backend_kind)
    return RunContext(validated, frames, mesh, ground, mats, solar, atm, grid, mode, sp, mtf, fpn, dead, ref,
                      BrightnessInverter(grid), float(texel), s, validated.derived.margin_px, thermal, facets)


def _sensor_effective(ctx: RunContext) -> dict:
    out = {k: v for k, v in ctx.sensor.items()}
    out.update({"band": ctx.validated.derived.band, "preset": ctx.validated.get("sensor.preset"),
                "lambda_min_m": float(ctx.grid.lam_m[0]), "lambda_max_m": float(ctx.grid.lam_m[-1]),
                "n_lambda": ctx.grid.n, "ifov_rad": ctx.validated.derived.ifov_rad,
                "gsd_aim_m": list(ctx.validated.derived.gsd_aim_m), "mtf": ctx.mtf.params,
                "shadow_texel_m": ctx.texel_m})
    g = ctx.validated.get
    # response definitions for independent evaluation (IF-10 must not import the chain)
    out["spectral_response"] = g("sensor.spectral.response")
    name = "qe" if ctx.sensor["kind"] == "photon" else "absorptance"
    out["detector_response"] = {"scalar": g(f"sensor.detector.{name}"), "table": g(f"sensor.detector.{name}_table")}
    if ctx.ref is not None:
        out["bolometer_ref"] = {"p_ref_w": ctx.ref.p_ref_w, "dpdt_w_per_k": ctx.ref.dpdt_w_per_k,
                                "r_dn_per_w": ctx.ref.r_dn_per_w}
    return out


def _run_once(validated: ValidatedIrConfig, output_dir: Path, state_vectors, backend_kind: str, backend_used: str,
              log: IrRunLog, trace) -> IrRunResult:
    timing: dict = {}
    t_start = time.perf_counter()
    ctx = _prepare(validated, state_vectors, log, backend_kind)
    timing["prepare"] = time.perf_counter() - t_start
    g = validated.get
    noise, _, _ = make_rng_streams(g("run.seed", 0), ctx.frames.k, g("thermal.sample_seed", 0))
    truth_sel = tuple(g("output.truth"))
    face_out = bool(g("output.face_temperature", False)) and ctx.thermal is not None
    specs = array_specs(ctx.frames.k, ctx.sensor["ny"], ctx.sensor["nx"], truth_sel, validated.phase,
                        int(sum(ctx.mesh.n_src)) if face_out else None)
    partial = init_partial_output(output_dir, specs)
    diag: dict = {}
    sat = 0
    try:
        for k in range(ctx.frames.k):
            frame_log = IrRunLog()
            fp = run_frame(k, ctx, backend_kind, noise[k], frame_log, timing, diag)
            for code, detail in frame_log.entries:
                if code != "PIXELS_SATURATED" and code not in log.codes():
                    log.warn(code, detail)
            sat += int(fp.saturated.sum())
            tw = time.perf_counter()
            write_frame(partial, k, fp, truth_sel)
            timing["write"] = timing.get("write", 0.0) + time.perf_counter() - tw
        write_dead(partial, ctx.dead)
        if face_out:
            write_face_temperature(partial, aggregate_face_temperature(ctx.thermal.t_frames_k, ctx.mesh,
                                                                       ctx.mesh.n_src))
        if diag.get("emissivity_angle_clamped"):
            log.warn("EMISSIVITY_ANGLE_CLAMPED", f"{diag['emissivity_angle_clamped']} samples beyond θ_max")
        for obj_id, (behind, seen) in diag.get("back_face_samples", {}).items():
            # a few silhouette ties always occur; a reversed part covers more than one pixel
            if behind > ctx.s ** 2 * ctx.frames.k and behind > BACK_FACE_FRACTION * seen:
                log.warn("FACES_SEEN_FROM_BEHIND", f"object {obj_id!r}: {behind / seen:.2%} of its samples see the back "
                         "of a solved face; the temperature there is that of the other side (check OBJ vertex order)")
        for obj_id, (behind, seen) in diag.get("glass_back_face_samples", {}).items():
            if behind > ctx.s ** 2 * ctx.frames.k:
                log.warn("BACK_FACES_THROUGH_GLASS", f"object {obj_id!r}: {behind} samples seen through glass show "
                         "the inner side of a solved face, which takes the outer side's temperature (no interior "
                         "surfaces modelled)")
        if diag.get("glass_layers_truncated") or diag.get("glass_sun_layers_truncated"):
            log.warn("GLASS_LAYERS_TRUNCATED", f"more than render.max_glass_layers = {g('render.max_glass_layers', 4)} "
                     f"panes: {diag.get('glass_layers_truncated', 0)} samples along the view and "
                     f"{diag.get('glass_sun_layers_truncated', 0)} toward the sun; the deeper panes are left out")
        if diag.get("mapped_glass_opaque"):
            log.warn("MAPPED_GLASS_OPAQUE", f"{diag['mapped_glass_opaque']} samples show a transmissive material from a "
                     "material map on a face whose own material is opaque; they are drawn opaque (reflectance 1 − ε)")
        if sat:
            total = ctx.frames.k * ctx.sensor["ny"] * ctx.sensor["nx"]
            log.warn("PIXELS_SATURATED", f"{sat} pixel-frames ({sat / total:.3%})")
        ih, ver = input_hash_and_version(validated.config_hash, state_vectors)
        timing["total"] = time.perf_counter() - t_start
        proj = {"aim_point_m": list(g("sensor.aim_point_m")), "focal_m": ctx.sensor["focal_m"],
                "pitch_m": ctx.sensor["pitch_m"], "nx": ctx.sensor["nx"], "ny": ctx.sensor["ny"],
                "supersample": ctx.s, "margin_px": ctx.margin, "up_ref": ctx.frames.up_ref}
        run_info = {"code_version": ver, "config_hash": validated.config_hash, "input_hash": ih,
                    "backend_used": backend_used, "seed": g("run.seed", 0), "phase": validated.phase,
                    "mode": ctx.mode, "timing": timing, "solar_enabled": g("solar.enabled", True), "diagnostics": diag,
                    "scene_models": ctx.mesh.models}
        thermal_report = None
        if ctx.thermal is not None:
            thermal_report = {**ctx.thermal.report, "n_facets": ctx.facets.n, "n_object_facets": ctx.facets.n_object,
                              "ground_grid": list(ctx.facets.ground_grid), "t_env_k": ctx.thermal.t_env_k,
                              "v_sky_min": float(ctx.thermal.v_sky.min()), "v_sky_max": float(ctx.thermal.v_sky.max())}
        meta = build_metadata(run_info, ctx.frames, proj, _sensor_effective(ctx), ctx.materials, ctx.atm.source,
                              ctx.solar.source, thermal_report, trace, log)
        units = {**UNITS, "signal_ideal": "e-" if ctx.sensor["kind"] == "photon" else "DN"}
        bundle = finalize_products(partial, meta, g("output.format", "npy"), units)
    except BaseException:
        partial.discard()
        raise
    return IrRunResult(bundle, validated.config_hash, ih, backend_used, list(log.entries))


def _is_gpu_failure(exc: Exception) -> bool:
    """Device failures only: an input or physics error would fail on the CPU as well."""
    return (isinstance(exc, BackendError) or (isinstance(exc, RenderError) and exc.code == "gpu_oom")
            or type(exc).__module__.split(".")[0] in ("cupy", "cupy_backends"))


@traced("irsim.runner.run_ir_scenario")
def _run_scenario_traced(config, output_dir, state_vectors, backend, device_probe, trace) -> IrRunResult:
    log = IrRunLog()
    validated = validate_ir_config(config, state_vectors)
    requested = backend or validated.get("run.backend", "auto")
    fallback = validated.get("run.gpu_fallback", "allow")
    handle, used, _ = select_ir_backend(requested, fallback, device_probe, log)
    out = Path(output_dir)
    warned, traced_state = list(log.entries), copy.deepcopy(vars(trace))
    try:
        return _run_once(validated, out, state_vectors, handle.kind, used, log, trace)
    except Exception as exc:
        if used != "gpu" or fallback != "allow" or not _is_gpu_failure(exc):
            raise
        # forget the abandoned attempt: its warnings and traced modules did not produce the outputs
        log.entries[:] = warned
        vars(trace).update(traced_state)
        log.warn("GPU_FALLBACK", f"GPU run failed ({type(exc).__name__}: {exc}); rerun on CPU")
        return _run_once(validated, out, state_vectors, "cpu", "cpu", log, trace)


def run_ir_scenario(config: dict | Path | str, output_dir: Path | str, state_vectors: StateVectors | None = None,
                    backend: str | None = None, benchmark: bool = False,
                    device_probe: Callable[[], bool] = probe_gpu) -> IrRunResult:
    """Public API: validate → scene and geometry → atmosphere → sensor constants → frames → products (UF-11-05)."""
    with trace_context() as tr:
        result = _run_scenario_traced(config, output_dir, state_vectors, backend, device_probe, tr)
    if benchmark:
        bpath = Path(output_dir) / "benchmark.json"
        meta = json.loads(result.bundle.metadata_path.read_text(encoding="utf-8"))
        bpath.write_text(json.dumps({"stages": meta["timing_s"], "limits": None, "pass": None}, indent=1),
                         encoding="utf-8")
        result = IrRunResult(result.bundle, result.config_hash, result.input_hash, result.backend_used,
                             result.warnings, bpath)
    return result


# ------------------------------------------------------------------ UF-11-06
def _hardware(device_probe: Callable[[], bool]) -> dict:
    """CPU name, logical CPUs, RAM and (if probed) the GPU name and memory, for benchmark.json (REQ-019)."""
    import os
    import platform

    cpu = platform.processor()
    ram = 0
    if sys.platform == "win32":
        import ctypes
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                cpu = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass

        class _Mem(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + \
                       [(n, ctypes.c_ulonglong) for n in ("total", "avail", "tp", "ap", "tv", "av", "ext")]
        m = _Mem()
        m.length = ctypes.sizeof(_Mem)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            ram = int(m.total)
    elif hasattr(os, "sysconf"):
        try:
            ram = int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
        except (ValueError, OSError):
            ram = 0
    hw = {"cpu": cpu or "unknown", "logical_cpus": os.cpu_count() or 0, "ram_bytes": ram, "gpu": bool(device_probe())}
    if hw["gpu"]:
        import cupy as cp
        p = cp.cuda.runtime.getDeviceProperties(0)
        name = p["name"]
        hw.update(gpu_name=name.decode() if isinstance(name, bytes) else str(name), gpu_memory_bytes=int(p["totalGlobalMem"]))
    return hw


def judge_benchmark(stages: dict, peak_rss_bytes: int | None, limits: dict | None) -> bool | None:
    """REQ-019 verdict: every limited stage median (s) and peak_rss_bytes within its limit; None without limits.

    limits maps stage names (prepare, render, …, total) to seconds and may hold peak_rss_bytes. A limited value
    that was not measured fails.
    """
    if not limits:
        return None
    measured = dict(stages, peak_rss_bytes=peak_rss_bytes)
    return all(measured.get(k) is not None and measured[k] <= v for k, v in limits.items())


def run_benchmark(config: dict | Path | str, output_dir: Path | str, n_warmup: int = 1, n_repeat: int = 5,
                  limits: dict | None = None, device_probe: Callable[[], bool] = probe_gpu) -> Path:
    """Median stage times and peak RSS over repeated runs → benchmark.json (UF-11-06; limits pend Q-06)."""
    from radarsim.runner.core import _peak_rss

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    samples: dict[str, list] = {}
    hw = _hardware(device_probe)
    pool_peak = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(n_warmup + n_repeat):
            r = run_ir_scenario(config, Path(tmp) / f"run{i}", device_probe=device_probe)
            if hw["gpu"] and r.backend_used == "gpu":
                import cupy as cp
                pool_peak = max(pool_peak, int(cp.get_default_memory_pool().total_bytes()))
            if i >= n_warmup:
                t = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))["timing_s"]
                for k, v in t.items():
                    samples.setdefault(k, []).append(v)
    stages = {k: statistics.median(v) for k, v in samples.items()}
    rss = _peak_rss()
    verdict = judge_benchmark(stages, rss or None, limits)
    doc = {"stages": stages, "total_s": stages.get("total"), "peak_rss_bytes": rss or None,
           "gpu_pool_bytes": pool_peak or None, "hardware": hw, "limits": limits, "pass": verdict,
           "n_warmup": n_warmup, "n_repeat": n_repeat, "backend_used": r.backend_used}
    path = out / "benchmark.json"
    path.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    return path
