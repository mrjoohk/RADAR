"""Helpers for tests and studies: run the chain stage by stage in memory (no products)."""
from __future__ import annotations

import numpy as np

from .config import validate_config
from .errors import RunLog
from .runner.core import make_epoch_rng, make_rng_streams
from .types import BackendHandle

CPU = BackendHandle("cpu", np)


def synthesis_setup(config: dict, gate_db=None):
    """(vc, ps, sc, waveform, t_axis, contributions) for driving a RawSynthesizer directly."""
    from .signal.contributions import make_pulse_contributions, resolve_chunk, resolve_workers
    from .signal.echo import radar_params, waveform_from_config
    from .types import TimeAxis
    ch = run_chain(config, "scene")
    vc = ch["vc"]
    d = vc.derived
    ta = TimeAxis(d.t_win_s, vc["radar.f_s_hz"], d.n_fast)
    wf = waveform_from_config(vc)
    workers, _ = resolve_workers(vc["processing.workers"], ch["sc"].n, vc["processing.memory_budget_gb"])
    src = make_pulse_contributions(ch["ps"], ch["sc"], radar_params(vc), ta, vc["radar.pulse_width_s"], gate_db,
                                   vc["processing.pulse_block"], resolve_chunk(vc["processing.scatterer_chunk"], workers),
                                   workers)
    return vc, ch["ps"], ch["sc"], wf, ta, src


def synthesize_with(method: str, params: dict, vc, ps, sc, wf, ta, src, gate_db=None) -> np.ndarray:
    """Run a registered synthesizer on an explicit request; returns raw complex64 [K, n_fast]."""
    from .signal import resolve_raw_synthesizer
    from .signal.echo import radar_params, receiver_filter_spec
    from .signal.request import SynthesisRequest
    synth, p = resolve_raw_synthesizer(method, params, CPU)
    out = np.zeros((ps.n_pulses, ta.n_fast), np.complex64)
    synth.synthesize(SynthesisRequest(ps, sc, wf, ta, radar_params(vc), receiver_filter_spec(vc), gate_db, p, CPU,
                                      src), out)
    return out


def closed_form_raw(vc, wf, ta, src, pulse: int = 0) -> np.ndarray:
    """Band-limited echo of one pulse from the closed-form LFM spectrum (incl. carrier Doppler)."""
    from .signal.contributions import split_by_pulse
    from .signal.frame import synthesis_frame
    fr = synthesis_frame(ta.t_win_s, ta.f_s_hz, ta.n_fast, wf.n_rep)
    f = np.fft.fftfreq(fr.n2, 1.0 / ta.f_s_hz)
    X = np.zeros(fr.n2, np.complex128)
    f_c = vc["radar.f_c_hz"]
    for pc in src.iter_blocks():
        for k, sl in split_by_pulse(pc):
            if k != pulse:
                continue
            for a, t0, tr, ph in zip(pc.amp_sqrt_w[sl], pc.tau0_s[sl], pc.tau_rate[sl], pc.phase0_rad[sl]):
                fd = -f_c * tr
                X += a * np.exp(1j * (ph - 2 * np.pi * f_c * t0)) * wf.continuous_spectrum(f - fd) \
                    * np.exp(-2j * np.pi * f * (t0 - fr.t_g_s))
    X *= wf.receiver_response(f)
    return (ta.f_s_hz * np.fft.ifft(X))[fr.pad:fr.pad + ta.n_fast]


def err_db(a, ref) -> float:
    a = np.asarray(a, np.complex128)
    ref = np.asarray(ref, np.complex128)
    return float(10 * np.log10(np.sum(np.abs(a - ref) ** 2) / np.sum(np.abs(ref) ** 2)))


def local_peak(slc: np.ndarray, x_m: np.ndarray, y_m: np.ndarray, pos, half_m, factor: int = 16):
    """Sub-pixel peak (x, y, |peak|^2) of the image near pos, from a small FFT-interpolated window.

    half_m: half window size in metres, scalar or (x, y)."""
    from .evaluation.metrics import fft_interpolate_2d, subpixel_peak
    dx, dy = float(x_m[1] - x_m[0]), float(y_m[1] - y_m[0])
    ci = int(round((pos[0] - x_m[0]) / dx))
    ri = int(round((pos[1] - y_m[0]) / dy))
    hxm, hym = (half_m, half_m) if np.ndim(half_m) == 0 else half_m
    hx, hy = int(np.ceil(hxm / dx)), int(np.ceil(hym / dy))
    a = np.asarray(slc)[ri - hy:ri + hy + 1, ci - hx:ci + hx + 1]
    if a.shape != (2 * hy + 1, 2 * hx + 1):
        raise ValueError("window exceeds the grid")
    # re-centre on the coarse maximum
    r0, c0 = np.unravel_index(np.argmax(np.abs(a)), a.shape)
    ri, ci = ri - hy + r0, ci - hx + c0
    a = np.asarray(slc, dtype=np.complex128)[ri - hy:ri + hy + 1, ci - hx:ci + hx + 1]
    chip = fft_interpolate_2d(a, factor)
    pr, pc, ir, ic = subpixel_peak(chip)
    return (x_m[ci - hx] + pc * dx / factor, y_m[ri - hy] + pr * dy / factor, float(np.abs(chip[ir, ic]) ** 2))


def run_chain(config: dict, upto: str = "cal", state_vectors=None, log: RunLog | None = None) -> dict:
    """IF-01 -> IF-02 -> IF-03 -> IF-04 [-> IF-05 [-> IF-06]] in memory; returns a dict of results."""
    from .trajectory import build_platform_state
    from .scene import build_scene
    from .signal import synthesize_echo
    from .imaging import form_slc
    from .calibration import calibrate_slc
    log = log if log is not None else RunLog()
    vc = validate_config(config)
    log.extend(vc.warnings)
    rs, rn = make_rng_streams(vc["run.seed"], vc.get("scene.seed"))
    epoch = vc.get("scene.epoch")
    ps = build_platform_state(vc, state_vectors)
    sc = build_scene(vc, rs, log, make_epoch_rng(epoch["seed"] if epoch is not None else None))
    out = {"vc": vc, "ps": ps, "sc": sc, "log": log}
    if upto == "scene":
        return out
    out["echo"] = synthesize_echo(vc, ps, sc, rn, CPU, None, log)
    if upto == "echo":
        return out
    out["slc"] = form_slc(out["echo"], ps, vc, CPU, None, log)
    if upto == "slc":
        return out
    out["cal"] = calibrate_slc(out["slc"], ps, vc, None, log)
    return out
