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
from .geometry import (antenna_frame, antenna_gain, aspect_sigma, illumination_gate,
                       pulse_scatterer_geometry, radar_equation_amplitude, two_way_delay)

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
        R, los, dc, fwd = pulse_scatterer_geometry(pos, frame, x)
        tau0, rate = two_way_delay(pos, vel, x, "exact")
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
                pk = np.concatenate([p[0] for p in parts]).astype(np.int64)
                sn = np.concatenate([p[1] for p in parts]).astype(np.int64)
                order = np.lexsort((sn, pk))
                pk, sn = pk[order], sn[order]
                a = np.concatenate([p[2] for p in parts])[order]
                t0 = np.concatenate([p[3] for p in parts])[order]
                rt = np.concatenate([p[4] for p in parts])[order]
                ph = np.asarray(self.scatterers.phase0_rad, dtype=np.float64)[sn]
            else:
                pk = sn = np.zeros(0, np.int64)
                a = t0 = rt = ph = np.zeros(0)
            yield PulseContributions(ks, sn, pk, a, t0, rt, ph)
        self.n_outside_window = n_out_total
        self.n_gated_pairs = n_gated_total
        self._complete = True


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
