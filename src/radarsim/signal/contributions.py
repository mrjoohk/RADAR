"""UF-04-14 make_pulse_contributions: per pulse block x scatterer chunk stream of
(exact delay, radar-equation amplitude) pairs after gate and receive-window tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Iterator, TypeVar

import numpy as np

from ..constants import C0
from ..errors import SignalError
from ..types import PlatformState, PulseContributions, RadarParams, Scatterers, TimeAxis
from .geometry import (_exact_delay_from_offsets, _geometry_from_offsets, _pair_offsets, antenna_frame,
                       antenna_gain, aspect_sigma, aspect_sigma_phase, has_channel_pattern, illumination_factor,
                       illumination_gate, radar_equation_amplitude, row_segments)

MAX_PAIRS_PER_BLOCK = 1 << 23
TASK_PULSES = 8  # pulses per parallel task (fixed: task boundaries never depend on the worker count)
T = TypeVar("T")
DEFAULT_MAX_WORKERS = 8           # reference hardware: 8 CPU cores (Q-05)
WORKER_BYTES_PER_SCATTERER = 800  # measured ~660 B per extra worker and scatterer (N 400k, K 64), +20% margin
WORKER_BYTES_FIXED = 64 << 20
# P1-2: extra ChannelPattern temporaries per scatterer of a task. Measured 2026-12-09 (tracemalloc, one 8-pulse task,
# N 113 487, chunk 16384): 721 B without and 822 B with a ChannelPattern, i.e. ~101 B; +20% margin (UF-04-14)
WORKER_BYTES_PER_SCATTERER_POL = 128
BASE_RESERVE_BYTES = 1 << 30      # process, scene and raw buffer outside the per-worker share
# Scatterer chunk default (processing.scatterer_chunk = None). One worker: 4096 keeps the per-chunk arrays in cache.
# Several workers: [TASK_PULSES, 4096] float64 temporaries (256 KB) fragment the Windows process heap when 8 threads
# allocate and free them, and every later run in the same process got slower (200 m scene: 71 -> 89 -> 104 s);
# 1 MiB arrays bypass the heap (direct virtual allocation) and stayed flat (51 s). The output never depends on it.
CHUNK_ONE_WORKER = 4096
CHUNK_MULTI_WORKER = 16384


def resolve_chunk(requested: int | None, workers: int) -> int:
    """Scatterer chunk: the requested value, or CHUNK_ONE_WORKER / CHUNK_MULTI_WORKER by worker count."""
    if requested is not None:
        return int(requested)
    return CHUNK_ONE_WORKER if workers <= 1 else CHUNK_MULTI_WORKER


@dataclass
class PulseContributionSource:
    platform_state: PlatformState
    scatterers: Scatterers
    radar: RadarParams
    t_axis: TimeAxis
    pulse_width_s: float
    gate_db: float | None = None
    pulse_block: int = 64
    chunk: int = 4096
    n_outside_window: int = 0
    n_gated_pairs: int = 0
    workers: int = 1
    # P2-2 (2026-12-21, UF-04-25): troposphere delay and attenuation per pair; None keeps the P2-1 path
    atmosphere: object | None = None
    channel: str | None = None
    _complete: bool = field(default=False, repr=False)

    def __post_init__(self) -> None:
        if self.pulse_block < 1:
            raise SignalError("pulse_block must be >= 1")
        if self.chunk > (1 << 20) or self.chunk < 1:
            raise SignalError("chunk must be in [1, 2^20]")
        if self.workers < 1:
            raise SignalError("workers must be >= 1")
        self._channel = has_channel_pattern(self.scatterers.patterns)
        self._atm = None
        if self.atmosphere is not None:                      # heights once per run (UF-04-22)
            from ..atmosphere import point_heights
            hx, ux = point_heights(self.scatterers.pos_m, self.atmosphere)
            hk, uk = point_heights(self.platform_state.pos_m, self.atmosphere)
            self._atm = (hx, ux, hk, uk)

    @property
    def n_pulses(self) -> int:
        return self.platform_state.n_pulses

    def _chunk_pairs(self, ks: slice, lo: int, hi: int):
        ps = self.platform_state
        sc = self.scatterers
        rp = self.radar
        lam = C0 / rp.f_c_hz
        pos = ps.pos_m[ks]
        vel = ps.vel_mps[ks]
        x = sc.pos_m[lo:hi]
        frame = antenna_frame(vel, rp.look_side, rp.look_angle_rad,
                              None if ps.antenna_axes is None else ps.antenna_axes[ks])    # P2-1 (UF-04-14)
        # same results as pulse_scatterer_geometry + two_way_delay(..., "exact"); p - x and |p - x| computed once
        delta, R = _pair_offsets(pos, x)
        R, los, dc, fwd = _geometry_from_offsets(delta, R, frame)
        tau0, rate = _exact_delay_from_offsets(delta, R, np.atleast_2d(np.asarray(vel, dtype=np.float64)))
        del delta
        G, g0 = antenna_gain(dc, fwd, rp.L_a_m, rp.H_a_m, lam)
        keep, n_gated = illumination_gate(G, g0, self.gate_db)
        if self._channel:
            pp = sc.pol_phase_rad[lo:hi] if sc.pol_phase_rad is not None else None
            du = _rows_or_none(sc.dipole_u, lo, hi)
            sig, phase = aspect_sigma_phase(sc.sigma_m2[lo:hi], sc.pattern_id[lo:hi], sc.patterns, los,
                                            sc.phase0_rad[lo:hi], pp, du)
        else:
            sig, phase = aspect_sigma(sc.sigma_m2[lo:hi], sc.pattern_id[lo:hi], sc.patterns, los), None
        if sc.canopy is not None:                            # P1-5 (UF-04-17): single-bounce rows only
            sig = sig * _canopy_factor(sc, lo, hi, los)
        if sc.illumination is not None:                      # P1-1: visibility bits and block gating (IF-10)
            sig = sig * illumination_factor(sc, ks, lo, hi)
        amp = radar_equation_amplitude(rp.Pt_w, rp.loss_db, lam, G, sig, R)
        if self._atm is not None:                            # P2-2 (UF-04-14 via UF-04-25): exact legs
            from ..atmosphere import pair_atmosphere
            hx, ux, hk, uk = self._atm
            legs = pair_atmosphere(pos, vel, x, tau0, self.atmosphere, self.channel, "exact", R_tx_m=R,
                                   h_x=hx[lo:hi], up_x=ux[lo:hi], h_k=hk[ks], up_k=uk[ks])
            tau0 = tau0 + legs.delta_tau_s
            amp = amp * legs.amp_factor
        ta = self.t_axis
        t_end = ta.t_win_s + ta.n_fast / ta.f_s_hz
        half = self.pulse_width_s / 2.0
        inside = (tau0 + half >= ta.t_win_s) & (tau0 - half <= t_end)
        n_out = int(np.count_nonzero(~inside))
        sel = keep & inside & (amp > 0.0)
        kk, nn = np.nonzero(sel)
        extra = (phase[kk, nn],) if phase is not None else ()
        return (kk, nn, amp[kk, nn], tau0[kk, nn], rate[kk, nn]) + extra, n_out, n_gated

    def _block(self, k0: int, k1: int, ch: int):
        """Contributions of pulses [k0, k1): (PulseContributions, n_outside_window, n_gated_pairs)."""
        ks = slice(k0, k1)
        nk = k1 - k0
        eff = max(1, min(ch, MAX_PAIRS_PER_BLOCK // max(nk, 1) // 8))
        parts = []
        n_out_total = n_gated_total = 0
        for seg_lo, seg_hi in row_segments(self.scatterers, k0, k1):
            for lo in range(seg_lo, seg_hi, eff):
                hi = min(seg_hi, lo + eff)
                arrs, n_out, n_g = self._chunk_pairs(ks, lo, hi)
                n_out_total += n_out
                n_gated_total += n_g
                phase_col = arrs[5:]
                if self._channel and not phase_col:          # a chunk without ChannelPattern rows: scatterer phase0
                    phase_col = (np.asarray(self.scatterers.phase0_rad, np.float64)[arrs[1] + lo],)
                parts.append((arrs[0] + k0, arrs[1] + lo) + tuple(arrs[2:5]) + tuple(phase_col))
        if parts:
            merged = _merge_by_pulse(parts, k0, nk)
            pk, sn, a, t0, rt = merged[:5]
            # P1-2: the per-pair phase of ChannelPattern runs; otherwise the scatterer phase0 as before
            ph = merged[5] if self._channel else np.asarray(self.scatterers.phase0_rad, dtype=np.float64)[sn]
        else:
            pk = sn = np.zeros(0, np.int64)
            a = t0 = rt = ph = np.zeros(0)
        return PulseContributions(ks, sn, pk, a, t0, rt, ph), n_out_total, n_gated_total

    def iter_blocks(self, pulse_block: int | None = None, chunk: int | None = None) -> Iterator[PulseContributions]:
        """Yield PulseContributions in pulse-block -> chunk ascending order (deterministic, re-iterable).

        Pairs inside one yielded item are ordered by (pulse, scatterer index)."""
        pb = pulse_block or self.pulse_block
        ch = chunk or self.chunk
        K = self.n_pulses
        n_out_total = 0
        n_gated_total = 0
        for k0 in range(0, K, pb):
            pc, n_out, n_g = self._block(k0, min(K, k0 + pb), ch)
            n_out_total += n_out
            n_gated_total += n_g
            yield pc
        self.n_outside_window = n_out_total
        self.n_gated_pairs = n_gated_total
        self._complete = True

    def map_blocks(self, fn: Callable[[PulseContributions], T], workers: int | None = None) -> list[T]:
        """Apply fn to the contributions of fixed TASK_PULSES-pulse tasks, up to `workers` tasks at once.

        Task boundaries depend only on the pulse count, never on `workers`, and fn must only write state
        that belongs to its own pulses, so the result is bit-identical for any worker count. Results and
        the n_outside_window / n_gated_pairs totals are combined in ascending pulse order."""
        w = self.workers if workers is None else workers
        if w < 1:
            raise SignalError("workers must be >= 1")
        K = self.n_pulses
        bounds = [(k0, min(K, k0 + TASK_PULSES)) for k0 in range(0, K, TASK_PULSES)]

        def task(b):
            pc, n_out, n_g = self._block(b[0], b[1], self.chunk)
            return fn(pc), n_out, n_g

        if w == 1 or len(bounds) <= 1:
            res = [task(b) for b in bounds]
        else:
            with ThreadPoolExecutor(max_workers=min(w, len(bounds))) as ex:
                res = list(ex.map(task, bounds))
        self.n_outside_window = sum(r[1] for r in res)
        self.n_gated_pairs = sum(r[2] for r in res)
        self._complete = True
        return [r[0] for r in res]


def _merge_by_pulse(parts, k0: int, nk: int):
    """Concatenate chunk results into (pulse, scatterer) order without sorting.

    Each chunk's pairs come from np.nonzero on [k, n], so they are already ordered by (pulse, local
    scatterer); chunks cover ascending scatterer ranges. Placing chunk c's pairs of pulse k after the
    same pulse's pairs of chunks 0..c-1 (counting sort) gives the lexsort((sn, pk)) order exactly."""
    if len(parts) == 1:
        kk, nn = parts[0][:2]
        return (kk.astype(np.int64), nn.astype(np.int64)) + tuple(parts[0][2:])
    counts = np.stack([np.bincount(p[0] - k0, minlength=nk) for p in parts])  # [chunk, pulse]
    m = int(counts.sum())
    pulse_start = np.concatenate([[0], np.cumsum(counts.sum(axis=0))[:-1]])
    before = np.cumsum(counts, axis=0) - counts  # pairs of the same pulse in earlier chunks
    out = [np.empty(m, np.int64), np.empty(m, np.int64)] + [np.empty(m, x.dtype) for x in parts[0][2:]]
    for c, arrs in enumerate(parts):
        kk = arrs[0]
        if kk.size == 0:
            continue
        local_start = np.concatenate([[0], np.cumsum(counts[c])[:-1]])
        dest = (pulse_start + before[c] - local_start)[kk - k0] + np.arange(kk.size)
        for o, x in zip(out, arrs):
            o[dest] = x
    return tuple(out)


def _rows_or_none(arr, lo: int, hi: int):
    """Rows lo:hi of an optional per-row array that covers only the IF-03 rows (zeros past its end)."""
    if arr is None:
        return None
    n = arr.shape[0]
    if hi <= n:
        return arr[lo:hi]
    out = np.zeros((hi - lo,) + arr.shape[1:])
    if lo < n:
        out[:n - lo] = arr[lo:n]
    return out


def _canopy_factor(sc, lo: int, hi: int, los: np.ndarray) -> np.ndarray:
    """UF-04-17 factor [k, hi - lo] of the rows lo:hi; rows past the canopy arrays (IF-10 equivalents) get 1."""
    from .canopy import canopy_attenuation
    cp = sc.canopy
    n = cp.depth_m.shape[0]
    f = np.ones(los.shape[:2])
    b = min(hi, n)
    if b > lo:
        f[:, :b - lo] = canopy_attenuation(cp.depth_m[lo:b], cp.layer_normal[lo:b], cp.kappa_np_per_m[lo:b],
                                           los[:, :b - lo, :])
    return f


def make_pulse_contributions(platform_state: PlatformState, scatterers: Scatterers, radar: RadarParams,
                             t_axis: TimeAxis, pulse_width_s: float, gate_db: float | None,
                             pulse_block: int = 64, chunk: int = 4096, workers: int = 1, atmosphere=None,
                             channel: str | None = None) -> PulseContributionSource:
    return PulseContributionSource(platform_state, scatterers, radar, t_axis, pulse_width_s, gate_db,
                                   pulse_block, chunk, workers=workers, atmosphere=atmosphere, channel=channel)


def active_rows(scatterers: Scatterers) -> int:
    """Largest number of rows one contribution task evaluates (all rows without IF-10 illumination)."""
    if scatterers.illumination is None:
        return scatterers.n
    K = scatterers.illumination.block_of_pulse.shape[0]
    return max(sum(b - a for a, b in row_segments(scatterers, k0, min(K, k0 + TASK_PULSES)))
               for k0 in range(0, K, TASK_PULSES))


def worker_memory_bytes(n_scatterers: int, polarimetric: bool = False) -> int:
    """Estimated peak memory one worker adds (contributions of a TASK_PULSES-pulse task + per-pulse synthesis)."""
    per = WORKER_BYTES_PER_SCATTERER + (WORKER_BYTES_PER_SCATTERER_POL if polarimetric else 0)
    return WORKER_BYTES_FIXED + per * int(n_scatterers)


def resolve_workers(requested: int | None, n_scatterers: int, memory_budget_gb: float,
                    polarimetric: bool = False) -> tuple[int, int]:
    """(workers used, workers wanted). None asks for min(os.cpu_count(), DEFAULT_MAX_WORKERS); the count is
    lowered so that BASE_RESERVE_BYTES + workers x worker_memory_bytes stays within the budget (at least 1).
    The output does not depend on the result, only the wall-clock and peak memory do."""
    want = min(os.cpu_count() or 1, DEFAULT_MAX_WORKERS) if requested is None else int(requested)
    if want < 1:
        raise SignalError("workers must be >= 1")
    room = memory_budget_gb * (1 << 30) - BASE_RESERVE_BYTES
    cap = max(1, int(room // worker_memory_bytes(n_scatterers, polarimetric)))
    return min(want, cap), want


def for_each_block(source, fn: Callable[[PulseContributions], T]) -> list[T]:
    """fn over every contribution block of `source`: parallel map_blocks when the source offers it,
    otherwise a sequential pass over iter_blocks (plain iterable sources such as test doubles)."""
    if hasattr(source, "map_blocks"):
        return source.map_blocks(fn)
    return [fn(pc) for pc in source.iter_blocks()]


def split_by_pulse(pc: PulseContributions):
    """Yield (k, slice into pc arrays) for each pulse of the block (pairs sorted by pulse)."""
    if pc.m == 0:
        for k in range(pc.k.start, pc.k.stop):
            yield k, slice(0, 0)
        return
    bounds = np.searchsorted(pc.pulse_index, np.arange(pc.k.start, pc.k.stop + 1))
    for i, k in enumerate(range(pc.k.start, pc.k.stop)):
        yield k, slice(int(bounds[i]), int(bounds[i + 1]))
