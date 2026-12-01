"""UF-04-14 make_pulse_contributions: per pulse block x scatterer chunk stream of
(exact delay, radar-equation amplitude) pairs after gate and receive-window tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator

import numpy as np

from ..constants import C0
from ..errors import SignalError
from ..types import PlatformState, PulseContributions, RadarParams, Scatterers, TimeAxis
from .geometry import (_exact_delay_from_offsets, _geometry_from_offsets, _pair_offsets, antenna_frame,
                       antenna_gain, aspect_sigma, illumination_gate, radar_equation_amplitude)

MAX_PAIRS_PER_BLOCK = 1 << 23


@dataclass
class PulseContributionSource:
    platform_state: PlatformState
    scatterers: Scatterers
    radar: RadarParams
    t_axis: TimeAxis
    pulse_width_s: float
    gate_db: float | None = None
    pulse_block: int = 64
    chunk: int = 65536
    n_outside_window: int = 0
    n_gated_pairs: int = 0
    _complete: bool = field(default=False, repr=False)

    def __post_init__(self) -> None:
        if self.pulse_block < 1:
            raise SignalError("pulse_block must be >= 1")
        if self.chunk > (1 << 20) or self.chunk < 1:
            raise SignalError("chunk must be in [1, 2^20]")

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
        frame = antenna_frame(vel, rp.look_side, rp.look_angle_rad)
        # same results as pulse_scatterer_geometry + two_way_delay(..., "exact"); p - x and |p - x| computed once
        delta, R = _pair_offsets(pos, x)
        R, los, dc, fwd = _geometry_from_offsets(delta, R, frame)
        tau0, rate = _exact_delay_from_offsets(delta, R, np.atleast_2d(np.asarray(vel, dtype=np.float64)))
        del delta
        G, g0 = antenna_gain(dc, fwd, rp.L_a_m, rp.H_a_m, lam)
        keep, n_gated = illumination_gate(G, g0, self.gate_db)
        sig = aspect_sigma(sc.sigma_m2[lo:hi], sc.pattern_id[lo:hi], sc.patterns, los)
        amp = radar_equation_amplitude(rp.Pt_w, rp.loss_db, lam, G, sig, R)
        ta = self.t_axis
        t_end = ta.t_win_s + ta.n_fast / ta.f_s_hz
        half = self.pulse_width_s / 2.0
        inside = (tau0 + half >= ta.t_win_s) & (tau0 - half <= t_end)
        n_out = int(np.count_nonzero(~inside))
        sel = keep & inside & (amp > 0.0)
        kk, nn = np.nonzero(sel)
        return kk, nn, amp[kk, nn], tau0[kk, nn], rate[kk, nn], n_out, n_gated

    def iter_blocks(self, pulse_block: int | None = None, chunk: int | None = None) -> Iterator[PulseContributions]:
        """Yield PulseContributions in pulse-block -> chunk ascending order (deterministic, re-iterable).

        Pairs inside one yielded item are ordered by (pulse, scatterer index)."""
        pb = pulse_block or self.pulse_block
        ch = chunk or self.chunk
        K = self.n_pulses
        N = self.scatterers.n
        n_out_total = 0
        n_gated_total = 0
        for k0 in range(0, K, pb):
            ks = slice(k0, min(K, k0 + pb))
            nk = ks.stop - ks.start
            eff = max(1, min(ch, MAX_PAIRS_PER_BLOCK // max(nk, 1) // 8))
            parts = []
            for lo in range(0, N, eff):
                hi = min(N, lo + eff)
                kk, nn, a, t0, rt, n_out, n_g = self._chunk_pairs(ks, lo, hi)
                n_out_total += n_out
                n_gated_total += n_g
                parts.append((kk + k0, nn + lo, a, t0, rt))
            if parts:
                pk, sn, a, t0, rt = _merge_by_pulse(parts, k0, nk)
                ph = np.asarray(self.scatterers.phase0_rad, dtype=np.float64)[sn]
            else:
                pk = sn = np.zeros(0, np.int64)
                a = t0 = rt = ph = np.zeros(0)
            yield PulseContributions(ks, sn, pk, a, t0, rt, ph)
        self.n_outside_window = n_out_total
        self.n_gated_pairs = n_gated_total
        self._complete = True


def _merge_by_pulse(parts, k0: int, nk: int):
    """Concatenate chunk results into (pulse, scatterer) order without sorting.

    Each chunk's pairs come from np.nonzero on [k, n], so they are already ordered by (pulse, local
    scatterer); chunks cover ascending scatterer ranges. Placing chunk c's pairs of pulse k after the
    same pulse's pairs of chunks 0..c-1 (counting sort) gives the lexsort((sn, pk)) order exactly."""
    if len(parts) == 1:
        kk, nn, a, t0, rt = parts[0]
        return kk.astype(np.int64), nn.astype(np.int64), a, t0, rt
    counts = np.stack([np.bincount(p[0] - k0, minlength=nk) for p in parts])  # [chunk, pulse]
    m = int(counts.sum())
    pulse_start = np.concatenate([[0], np.cumsum(counts.sum(axis=0))[:-1]])
    before = np.cumsum(counts, axis=0) - counts  # pairs of the same pulse in earlier chunks
    pk = np.empty(m, np.int64)
    sn = np.empty(m, np.int64)
    a = np.empty(m, parts[0][2].dtype)
    t0 = np.empty(m, parts[0][3].dtype)
    rt = np.empty(m, parts[0][4].dtype)
    for c, (kk, nn, ac, tc, rc) in enumerate(parts):
        if kk.size == 0:
            continue
        local_start = np.concatenate([[0], np.cumsum(counts[c])[:-1]])
        dest = (pulse_start + before[c] - local_start)[kk - k0] + np.arange(kk.size)
        pk[dest] = kk
        sn[dest] = nn
        a[dest] = ac
        t0[dest] = tc
        rt[dest] = rc
    return pk, sn, a, t0, rt


def make_pulse_contributions(platform_state: PlatformState, scatterers: Scatterers, radar: RadarParams,
                             t_axis: TimeAxis, pulse_width_s: float, gate_db: float | None,
                             pulse_block: int = 64, chunk: int = 65536) -> PulseContributionSource:
    return PulseContributionSource(platform_state, scatterers, radar, t_axis, pulse_width_s, gate_db,
                                   pulse_block, chunk)


def split_by_pulse(pc: PulseContributions):
    """Yield (k, slice into pc arrays) for each pulse of the block (pairs sorted by pulse)."""
    if pc.m == 0:
        for k in range(pc.k.start, pc.k.stop):
            yield k, slice(0, 0)
        return
    bounds = np.searchsorted(pc.pulse_index, np.arange(pc.k.start, pc.k.stop + 1))
    for i, k in enumerate(range(pc.k.start, pc.k.stop)):
        yield k, slice(int(bounds[i]), int(bounds[i + 1]))
