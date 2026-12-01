"""UF-04-16 check_synthesizer_conformance: a registered RawSynthesizer vs the reference "direct".

Scenes: BANDSET x GEOM0 x {point target + 400 random scatterers}, plus one X-band wide-azimuth scene
(64 pulses, scatterers over ±8 deg azimuth incl. far sidelobes) for intra-pulse Doppler; gate None,
noise off, fixed seed.
Criteria (REQ-003): raw error energy <= -60 dB, in-band (after matched filter) <= -70 dB, point-target
compressed peak phase difference <= 0.01 rad and time difference <= 0.01 sample, bit-identical repeat,
no global RNG use, the REQ-003 timing/phase/power, R/2R and 3 dB half-width acceptances with the method.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..constants import C0
from ..types import BackendHandle, PlatformState, Scatterers, ValidatedConfig

CPU = BackendHandle("cpu", np)


@dataclass(frozen=True)
class ConformanceScene:
    validated_config: ValidatedConfig
    platform_state: PlatformState
    scatterers: Scatterers
    band: str = ""


def default_scene_set(seed: int = 20261128, n_pulses: int = 6, wide: bool = True) -> list:
    from ..scenarios import geom0_config, resolution_units
    from ..testing import run_chain
    scenes = []
    rng = np.random.default_rng(seed)
    for band in ("L", "C", "X"):
        _, gr, az = resolution_units(band)
        tg = [{"id": "p0", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0}]
        for i in range(400):
            tg.append({"id": f"d{i}", "kind": "point",
                       "position_m": [float(rng.uniform(-8, 8) * az), float(rng.uniform(-8, 8) * gr), 0.0],
                       "sigma_m2": float(rng.exponential(0.05))})
        cfg = geom0_config(band, targets=tg, grid_cells=(20, 20), extra={"platform": {"n_pulses": n_pulses}})
        ch = run_chain(cfg, "scene")
        scenes.append(ConformanceScene(ch["vc"], ch["ps"], ch["sc"], band))
    if wide:
        scenes.append(wide_azimuth_scene(rng))
    return scenes


def wide_azimuth_scene(rng: np.random.Generator, n_pulses: int = 64, n_scat: int = 200,
                       squint_deg: float = 8.0, pulse_width_s: float = 4e-6) -> ConformanceScene:
    """X band, 64 pulses, scatterers spread over ±8 deg of azimuth (main beam and far sidelobes).

    Exercises the intra-pulse Doppler handling (f_d up to ~0.9 kHz) that the narrow scenes barely see."""
    from ..scenarios import geom0_config, resolution_units
    from ..testing import run_chain
    _, gr, _ = resolution_units("X")
    R = 5000.0 * math.sqrt(2.0)
    half = R * math.tan(math.radians(squint_deg))
    tg = [{"id": "p0", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0}]
    for i in range(n_scat):
        tg.append({"id": f"w{i}", "kind": "point",
                   "position_m": [float(rng.uniform(-half, half)), float(rng.uniform(-8, 8) * gr), 0.0],
                   "sigma_m2": float(rng.exponential(1.0))})
    cfg = geom0_config("X", targets=tg, grid_cells=(20, 20), pulse_width_s=pulse_width_s,
                       extra={"platform": {"n_pulses": n_pulses}})
    ch = run_chain(cfg, "scene")
    return ConformanceScene(ch["vc"], ch["ps"], ch["sc"], "X-wide")


def _synth(name: str, params: dict, scene: ConformanceScene, scat: Scatterers | None = None,
           ps: PlatformState | None = None, backend: BackendHandle | None = None):
    from .contributions import make_pulse_contributions
    from .echo import radar_params, receiver_filter_spec, waveform_from_config
    from .registry import resolve_raw_synthesizer
    from .request import SynthesisRequest
    from ..types import TimeAxis
    vc = scene.validated_config
    ps = ps or scene.platform_state
    sc = scat if scat is not None else scene.scatterers
    d = vc.derived
    ta = TimeAxis(d.t_win_s, vc["radar.f_s_hz"], d.n_fast)
    wf = waveform_from_config(vc)
    src = make_pulse_contributions(ps, sc, radar_params(vc), ta, vc["radar.pulse_width_s"], None)
    be = backend or CPU
    synth, p = resolve_raw_synthesizer(name, params, be)
    out = np.zeros((ps.n_pulses, ta.n_fast), np.complex64)
    synth.synthesize(SynthesisRequest(ps, sc, wf, ta, radar_params(vc), receiver_filter_spec(vc), None, p, be, src), out)
    return out, wf, src


def _compress(raw, wf, vc):
    from ..imaging.compression import compress_range, make_range_window
    from .fast import mf_fft_length
    from ..types import WindowSpec
    n_fft = mf_fft_length(raw.shape[1], wf.n_rep)
    S = wf.spectrum(n_fft)
    W, *_ = make_range_window(WindowSpec("uniform"), vc["radar.bandwidth_hz"], vc["radar.f_s_hz"], n_fft)
    rc, ax, g = compress_range(raw, S, wf.n_rep, W, vc.derived.t_win_s, vc["radar.f_s_hz"], WindowSpec("uniform"),
                               vc["radar.bandwidth_hz"])
    return rc, ax, g


def _peak(rc_row, ax, up=64):
    """Sub-sample peak (time, complex value) by FFT upsampling around the maximum."""
    from ..imaging.interp import upsample_rc
    i = int(np.argmax(np.abs(rc_row)))
    lo = max(0, i - 16)
    seg = rc_row[lo:lo + 33]
    u, _ = upsample_rc(seg[None, :], (0.0, ax[1], seg.size), up)
    a = np.abs(u[0])
    j = int(np.argmax(a))
    den = a[j - 1] - 2 * a[j] + a[j + 1]
    frac = 0.0 if den == 0 else 0.5 * (a[j - 1] - a[j + 1]) / den
    t = ax[0] + (lo + (j + frac) / up) / ax[1]
    return t, u[0, j]


def _err_db(a, b):
    return float(10 * np.log10(np.sum(np.abs(a.astype(np.complex128) - b) ** 2) / np.sum(np.abs(b.astype(np.complex128)) ** 2)))


def req003_acceptances(name: str, params: dict, band: str = "X") -> dict:
    """Timing/phase/power, R vs 2R (-12.04 dB) and 3 dB half-width (-6.0 dB) with one method."""
    from ..scenarios import geom0_config
    from ..testing import run_chain
    from .geometry import antenna_frame, antenna_gain, pulse_scatterer_geometry, radar_equation_amplitude
    out = {}
    one = [{"id": "p0", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0}]
    # (a) timing / phase / power at the broadside pulse (t = 0)
    cfg = geom0_config(band, targets=one, method=name, extra={"platform": {"n_pulses": 2, "t0_s": 0.0},
                                                                "synthesis": {"params": params}})
    ch = run_chain(cfg, "scene")
    sc0 = ConformanceScene(ch["vc"], ch["ps"], ch["sc"], band)
    raw, wf, src = _synth(name, params, sc0)
    vc, ps = sc0.validated_config, sc0.platform_state
    rc, ax, g = _compress(raw, wf, vc)
    t, v = _peak(rc[0], ax)
    R = float(np.linalg.norm(ps.pos_m[0]))
    lam = C0 / vc["radar.f_c_hz"]
    fr = antenna_frame(ps.vel_mps[:1], "right", vc["radar.look_angle_rad"])
    Rm, _, dc, fwd = pulse_scatterer_geometry(ps.pos_m[:1], fr, np.zeros((1, 3)))
    G, _ = antenna_gain(dc, fwd, vc["radar.antenna_length_m"], vc["radar.antenna_height_m"], lam)
    A = radar_equation_amplitude(vc["radar.pt_w"], vc["radar.loss_db"], lam, G, np.ones((1, 1)), Rm)[0, 0]
    out["timing_err_samples"] = abs(t - 2 * R / C0) * vc["radar.f_s_hz"]
    ph = np.angle(v * np.exp(1j * 4 * math.pi * vc["radar.f_c_hz"] * R / C0))
    out["phase_err_rad"] = abs(float(ph))
    out["power_err_db"] = float(20 * np.log10(abs(v) / (A * g.peak_gain)))
    out["peak_gain_convention"] = g.convention
    # (b) R vs 2R on the boresight (altitude doubled at the same look angle)
    cfg2 = geom0_config(band, targets=[{"id": "p0", "kind": "point", "position_m": [0.0, -5000.0, 0.0],
                                        "sigma_m2": 1.0}], method=name, grid_center=(0.0, -5000.0),
                        extra={"platform": {"n_pulses": 2, "t0_s": 0.0, "position_m": [0.0, 5000.0, 10000.0]},
                               "synthesis": {"params": params}, "radar": {"prf_hz": 300.0}})
    ch2 = run_chain(cfg2, "scene")
    raw2, wf2, _ = _synth(name, params, ConformanceScene(ch2["vc"], ch2["ps"], ch2["sc"], band))
    rc2, ax2, _ = _compress(raw2, wf2, ch2["vc"])
    _, v2 = _peak(rc2[0], ax2)
    out["r_2r_ratio_db"] = float(20 * np.log10(abs(v2) / abs(v)))
    # (c) target at azimuth θ_az/2 from boresight vs boresight
    th = vc.derived.theta_az_3db_rad
    t_sq = -R * math.tan(th / 2) / vc["platform.speed_mps"]
    cfg3 = geom0_config(band, targets=one, method=name, extra={"platform": {"n_pulses": 2, "t0_s": t_sq},
                                                                 "synthesis": {"params": params}})
    ch3 = run_chain(cfg3, "scene")
    raw3, wf3, _ = _synth(name, params, ConformanceScene(ch3["vc"], ch3["ps"], ch3["sc"], band))
    rc3, ax3, _ = _compress(raw3, wf3, ch3["vc"])
    _, v3 = _peak(rc3[0], ax3)
    r3 = float(np.linalg.norm(ch3["ps"].pos_m[0]))
    out["half_beam_two_way_db"] = float(20 * np.log10(abs(v3) / abs(v)) + 40 * np.log10(r3 / R))
    out["pass"] = bool(out["timing_err_samples"] <= 0.01 and out["phase_err_rad"] <= 0.01
                       and abs(out["power_err_db"]) <= 0.1 and abs(out["r_2r_ratio_db"] + 12.04) <= 0.05
                       and abs(out["half_beam_two_way_db"] + 6.0) <= 0.1)
    return out


def _gpu_check(name: str, params: dict, scene: ConformanceScene, cpu_raw: np.ndarray):
    """GPU raw vs CPU raw (REQ-023 ‖Δ‖/‖ref‖ ≤ 1e-4) when the method declares the GPU backend."""
    from .registry import lookup_synthesizer
    if "gpu" not in lookup_synthesizer(name).supported_backends:
        return "not supported by method"
    import cupy
    g, _, _ = _synth(name, params, scene, backend=BackendHandle("gpu", cupy))
    rel = float(np.linalg.norm(g.astype(np.complex128) - cpu_raw) / np.linalg.norm(cpu_raw))
    return {"backend_used": "gpu", "rel_err": rel}


def check_synthesizer_conformance(name: str, params: dict | None = None, scene_set: list | None = None,
                                  gpu_available: bool = False) -> dict:
    params = dict(params or {})
    report = {"method": name, "params": params, "scenes": []}
    if name == "direct":
        report["verdict"] = "reference"
        return report
    scenes = scene_set if scene_set is not None else default_scene_set()
    ok = True
    try:
        for sc in scenes:
            vc = sc.validated_config
            state = np.random.get_state()[1].copy()
            a, wf, src = _synth(name, params, sc)
            a2, _, _ = _synth(name, params, sc)
            rng_ok = bool(np.array_equal(state, np.random.get_state()[1]))
            ref, _, _ = _synth("direct", {"os_factor": 16}, sc)
            raw_db = _err_db(a, ref)
            ra, ax, _ = _compress(a, wf, vc)
            rr, _, _ = _compress(ref, wf, vc)
            inband_db = _err_db(ra, rr)
            # point target alone (scatterer 0), same pulses
            p0 = Scatterers(sc.scatterers.pos_m[:1], sc.scatterers.sigma_m2[:1], sc.scatterers.phase0_rad[:1],
                            sc.scatterers.pattern_id[:1])
            pa, _, _ = _synth(name, params, sc, p0)
            pr, _, _ = _synth("direct", {"os_factor": 16}, sc, p0)
            ca, _, _ = _compress(pa, wf, vc)
            cr, _, _ = _compress(pr, wf, vc)
            k = sc.platform_state.n_pulses // 2
            ta_, va = _peak(ca[k], ax)
            tr_, vr = _peak(cr[k], ax)
            rec = {"band": sc.band, "raw_error_db": raw_db, "inband_error_db": inband_db,
                   "peak_phase_diff_rad": abs(float(np.angle(va / vr))),
                   "peak_time_diff_samples": abs(ta_ - tr_) * vc["radar.f_s_hz"],
                   "bit_identical_repeat": a.tobytes() == a2.tobytes(), "no_global_rng_use": rng_ok,
                   "gpu": _gpu_check(name, params, sc, a) if gpu_available else "skip (no GPU)"}
            gpu_ok = not isinstance(rec["gpu"], dict) or rec["gpu"]["rel_err"] <= 1e-4
            rec["pass"] = bool(raw_db <= -60 and inband_db <= -70 and rec["peak_phase_diff_rad"] <= 0.01
                               and rec["peak_time_diff_samples"] <= 0.01 and rec["bit_identical_repeat"] and rng_ok
                               and gpu_ok)
            ok &= rec["pass"]
            report["scenes"].append(rec)
        acc = req003_acceptances(name, params)
        report["req003_acceptances"] = acc
        ok &= acc["pass"]
    except Exception as exc:  # a method that raises fails conformance
        report["exception"] = f"{exc.__class__.__name__}: {exc}"
        ok = False
    report["verdict"] = "PASS" if ok else "FAIL"
    return report
