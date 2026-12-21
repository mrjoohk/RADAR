"""UF-04-12 synthesize_echo: IF-04 public entry point (truth raw via RawSynthesizer, or fast rc)."""
from __future__ import annotations

import numpy as np

from ..errors import RunLog, SignalError
from ..trace import current_trace, set_flag, traced
from ..types import (BackendHandle, EchoData, EchoStats, PlatformState, RadarParams, ReceiverFilterSpec,
                     Scatterers, SynthesisInfo, TimeAxis, ValidatedConfig)
from .. import windows as win
from .contributions import active_rows, make_pulse_contributions, resolve_chunk, resolve_workers
from .geometry import has_channel_pattern
from .fast import compute_range_gain, mf_fft_length, rc_axis, synthesize_ideal_rc
from .noise import ThermalNoise
from .registry import resolve_raw_synthesizer
from .request import SynthesisRequest
from .waveform import make_lfm_waveform


def radar_params(vc: ValidatedConfig) -> RadarParams:
    return RadarParams(vc["radar.pt_w"], vc["radar.antenna_length_m"], vc["radar.antenna_height_m"],
                       vc["radar.loss_db"], vc["radar.f_c_hz"], vc["radar.look_angle_rad"], vc["radar.look_side"])


def receiver_filter_spec(vc: ValidatedConfig) -> ReceiverFilterSpec:
    return ReceiverFilterSpec(vc["receiver.filter.kind"], vc["receiver.filter.rolloff"])


def waveform_from_config(vc: ValidatedConfig):
    return make_lfm_waveform(vc["radar.bandwidth_hz"], vc["radar.pulse_width_s"], vc["radar.f_s_hz"],
                             receiver_filter_spec(vc))


def _flags(echo, *args, **kwargs):
    return {"synthesis_method": echo.synthesis.method if echo.synthesis else "fast_ideal_rc",
            "synthesis_engine": (echo.synthesis.params.get("engine", "builtin") if echo.synthesis else "n/a"),
            "receiver_filter": echo.receiver_filter.as_dict() if echo.receiver_filter else None,
            "noise_enabled": echo.noise_enabled}


def _alloc(array_store, name, shape, dtype):
    if array_store is None:
        return np.zeros(shape, dtype)
    return array_store.allocate(name, shape, dtype)


@traced("IF-04.synthesize_echo", flags=_flags, assumptions=(
    "antenna_pattern: uniform rectangular aperture, one-way G0 sinc^2(L_a u/lambda) sinc^2(H_a v/lambda) (A5)",
    "antenna_pointing: antenna frame follows the platform velocity, no attitude/crab (A9)",
    "atmosphere: no propagation delay or attenuation beyond the constant loss L (A4)",
    "receiver: linear time-invariant band filter H_rx, ideal ADC (A10)",
))
def synthesize_echo(validated_config: ValidatedConfig, platform_state: PlatformState, scatterers: Scatterers,
                    rng_noise: np.random.Generator, backend: BackendHandle, array_store=None,
                    log: RunLog | None = None) -> EchoData:
    vc = validated_config
    log = log if log is not None else RunLog()
    d = vc.derived
    K = platform_state.n_pulses
    f_s = vc["radar.f_s_hz"]
    B = vc["radar.bandwidth_hz"]
    tp = vc["radar.pulse_width_s"]
    t_axis = TimeAxis(d.t_win_s, f_s, d.n_fast)
    rp = radar_params(vc)
    rf = receiver_filter_spec(vc)
    wf = waveform_from_config(vc)
    gate = vc["synthesis.gate_db"]
    workers, wanted = resolve_workers(vc["processing.workers"], active_rows(scatterers), vc["processing.memory_budget_gb"],
                                      has_channel_pattern(scatterers.patterns))
    if workers < wanted:
        log.warn("WORKERS_CAPPED", f"workers {wanted} -> {workers}: memory_budget_gb "
                 f"{vc['processing.memory_budget_gb']} with {scatterers.n} scatterers")
    atm = getattr(d, "atmosphere", None)                     # P2-2: troposphere on every pair (UF-04-14)
    if atm is not None:
        set_flag("atmosphere", {"refractivity": atm.refractivity is not None, "gases": atm.gases is not None,
                                "rain": atm.rain is not None})
    src = make_pulse_contributions(platform_state, scatterers, rp, t_axis, tp, gate, vc["processing.pulse_block"],
                                   resolve_chunk(vc["processing.scatterer_chunk"], workers), workers,
                                   atmosphere=atm, channel=d.polarization)
    if scatterers.n == 0 and not log.has("EMPTY_SCENE"):
        log.warn("EMPTY_SCENE", "scene has no scatterers")
    enable = bool(vc["noise.enable"])
    pb = vc["processing.pulse_block"]
    if vc["run.mode"] == "truth":
        synth, params = resolve_raw_synthesizer(vc["synthesis.method"], vc["synthesis.params"], backend)
        if scatterers.illumination is not None and "illumination" not in getattr(synth, "capabilities", ()):
            raise SignalError(f"{synth.name} {synth.version} does not support IF-10 illumination",
                              code="synthesizer_contract")
        tr = current_trace()
        if tr is not None:  # the selected synthesizer is an executed module with its own declared assumptions
            tr.record(f"synthesizer.{synth.name}", tuple(synth.declared_assumptions))
        out = _alloc(array_store, "raw", (K, d.n_fast), np.complex64)
        req = SynthesisRequest(platform_state, scatterers, wf, t_axis, rp, rf, gate, params, backend, src)
        try:
            report = synth.synthesize(req, out)
        except SignalError:
            raise
        except Exception as exc:
            raise SignalError(f"{synth.name} {synth.version} raised {exc.__class__.__name__}: {exc}",
                              code="synthesizer_contract") from exc
        for fld in ("n_outside_window", "n_gated_pairs", "pulse_peak_amp", "diagnostics"):
            if not hasattr(report, fld):
                raise SignalError(f"{synth.name} {synth.version}: report missing {fld}", code="synthesizer_contract")
        if np.asarray(report.pulse_peak_amp).shape != (K,):
            raise SignalError(f"{synth.name} {synth.version}: pulse_peak_amp shape", code="synthesizer_contract")
        if out.shape != (K, d.n_fast) or out.dtype != np.complex64:
            raise SignalError(f"{synth.name} {synth.version}: out shape/dtype", code="synthesizer_contract")
        for k0 in range(0, K, pb):
            if not np.all(np.isfinite(out[k0:k0 + pb])):
                raise SignalError(f"{synth.name} {synth.version}: non-finite samples", k0, code="synthesizer_contract")
        noise = ThermalNoise("raw", vc["radar.noise_figure_db"], f_s, rng_noise, enable)
        if enable:
            for k0 in range(0, K, pb):
                out[k0:k0 + pb] = noise.add(np.asarray(out[k0:k0 + pb]), k0)
        _window_policy(vc, scatterers, int(report.n_outside_window), K, log)
        info = SynthesisInfo(synth.name, synth.version, dict(params), gate, int(report.n_gated_pairs),
                             tuple(synth.declared_assumptions))
        stats = EchoStats(int(report.n_outside_window), int(report.n_gated_pairs),
                          np.asarray(report.pulse_peak_amp, np.float32))
        if isinstance(out, np.memmap):
            out.flush()
        return EchoData("raw", out, d.t_win_s, f_s, wf, info, rf, enable, noise.power_w, stats)
    # fast mode: ideal compressed signal, no raw
    n_rep = wf.n_rep
    n_fft = mf_fft_length(d.n_fast, n_rep)
    rax = rc_axis(d.t_win_s, f_s, d.n_fast, n_rep)
    from ..config import range_window_spec
    rw = range_window_spec(vc.values)
    S_rx = wf.spectrum(n_fft)
    W_f = win.band_window(rw, B, f_s, n_fft)
    blocks, gain = synthesize_ideal_rc(src, B, f_s, vc["radar.f_c_hz"], rw, rax, S_rx, W_f)
    out = _alloc(array_store, "rc", (K, rax[2]), np.complex64)
    noise = ThermalNoise("rc", vc["radar.noise_figure_db"], f_s, rng_noise, enable, np.conj(S_rx) * W_f)
    peak = np.zeros(K, np.float32)
    for k0, blk in blocks:
        blk = noise.add(blk, k0)
        out[k0:k0 + blk.shape[0]] = blk.astype(np.complex64)
        peak[k0:k0 + blk.shape[0]] = np.max(np.abs(blk), axis=1) if blk.shape[1] else 0.0
    _window_policy(vc, scatterers, int(src.n_outside_window), K, log)
    stats = EchoStats(int(src.n_outside_window), int(src.n_gated_pairs), peak)
    if isinstance(out, np.memmap):
        out.flush()
    return EchoData("rc", out, rax[0], f_s, wf, None, rf, enable, noise.power_w, stats, rc_gain=gain)


def _window_policy(vc, scatterers, n_outside: int, n_pulses: int, log: RunLog) -> None:
    """n_outside comes from the synthesizer's report (truth) or the contribution source (fast)."""
    if n_outside > 0:
        total = scatterers.n * n_pulses
        log.warn("SCATTERERS_OUTSIDE_WINDOW", f"{n_outside} of {total} scatterer-pulse pairs outside")
        if scatterers.n > 0 and n_outside >= total:
            if vc["processing.on_all_outside"] == "error":
                raise SignalError("all scatterers outside the receive window")
