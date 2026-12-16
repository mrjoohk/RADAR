"""UF-10-05 equivalent_position and UF-10-11 CellAccumulator (P1-A20, P11-D12, P11-D13)."""
from __future__ import annotations

import numpy as np

from ..errors import RaytracingError

CELL_OFFSET = (0.37, 0.41, 0.43)          # fractions of a cell: wall base lines do not fall on cell borders
KEY_BIAS = 1 << 18
FIXED_SCALE = 2.0 ** 40
AMP_LIMIT = 2.0 ** 20


def equivalent_position(p_first, p_last, d_int, radar_pos_m, xp=np):
    """Point whose two-way distance to the radar equals the traced path length.

    p_eq = R + (L / 2) unit((p_first + p_last)/2 - R), L = |R - p_first| + d_int + |p_last - R|."""
    p1 = xp.asarray(p_first, dtype=xp.float64)
    pm = xp.asarray(p_last, dtype=xp.float64)
    di = xp.asarray(d_int, dtype=xp.float64)
    R = xp.asarray(radar_pos_m, dtype=xp.float64)
    if p1.shape[0] == 0:
        return p1
    L = xp.linalg.norm(p1 - R, axis=1) + di + xp.linalg.norm(pm - R, axis=1)
    v = 0.5 * (p1 + pm) - R
    m = xp.linalg.norm(v, axis=1)
    if not (bool(xp.all(xp.isfinite(L))) and float(di.min()) >= 0.0 and float(m.min()) >= 1.0):
        raise RaytracingError("invalid equivalent position input")
    return R + v / m[:, None] * (0.5 * L)[:, None]


class CellAccumulator:
    """Coherent sum of ray-tube returns per (order, cell) of one block; the sum is referenced to the block-centre radar.

    Batches may be added in any split: the per-cell sums do not depend on it (GPU: int64 fixed point, order-free)."""

    def __init__(self, radar_pos_m, k_rad_per_m: float, cell_m: float, center_m, xp=np):
        self.R = np.asarray(radar_pos_m, np.float64)
        self.k = float(k_rad_per_m)
        self.cell = float(cell_m)
        self.origin = np.asarray(center_m, np.float64) + self.cell * np.asarray(CELL_OFFSET)
        self.xp = xp
        self._parts: list = []

    def add(self, order: int, pos_m, amp_m, path_tri) -> None:
        xp = self.xp
        n = pos_m.shape[0]
        if n == 0:
            return
        o = xp.asarray(self.origin)
        R = xp.asarray(self.R)
        ijk = xp.floor((pos_m - o) / self.cell)
        if not bool(xp.all(xp.abs(ijk) < KEY_BIAS)) or not bool(xp.all(xp.isfinite(amp_m))):
            raise RaytracingError("non-finite or out-of-range equivalent scatterer")
        c = o + (ijk + 0.5) * self.cell
        i = ijk.astype(xp.int64) + KEY_BIAS
        key = (xp.int64(order) << 57) | (i[:, 0] << 38) | (i[:, 1] << 19) | i[:, 2]
        a = amp_m * xp.exp(-2j * self.k * (xp.linalg.norm(pos_m - R, axis=1) - xp.linalg.norm(c - R, axis=1)))
        w = xp.abs(amp_m)
        cols = xp.stack([a.real, a.imag, w, *(w[:, None] * (pos_m - c)).T])
        uniq, first, inv = xp.unique(key, return_index=True, return_inverse=True)
        inv = inv.reshape(-1)
        m = uniq.shape[0]
        if xp is np:
            sums = np.stack([np.bincount(inv, weights=x, minlength=m) for x in cols])
            self._parts.append((uniq, sums, np.asarray(path_tri)[first]))
            return
        if float(xp.max(xp.sum(xp.abs(cols), axis=1))) >= AMP_LIMIT:
            raise RaytracingError("amplitude overflow")
        sums = xp.zeros((cols.shape[0], m), xp.uint64)
        q = xp.rint(cols * FIXED_SCALE).astype(xp.int64).view(xp.uint64)        # two's complement: integer addition
        for r in range(cols.shape[0]):
            xp.add.at(sums[r], inv, q[r])           # integer sums: order-independent, bit-identical
        self._parts.append((xp.asnumpy(uniq), xp.asnumpy(sums.view(xp.int64).astype(xp.float64)) / FIXED_SCALE,
                            xp.asnumpy(path_tri[first])))

    def finish(self):
        """(pos_m [M, 3], amp_m [M], order int8 [M], path_tri int32 [M, 3]) sorted by (order, cell)."""
        if not self._parts:
            return np.zeros((0, 3)), np.zeros(0, np.complex128), np.zeros(0, np.int8), np.zeros((0, 3), np.int32)
        key = np.concatenate([p[0] for p in self._parts])
        sums = np.concatenate([p[1] for p in self._parts], axis=1)
        path = np.concatenate([p[2] for p in self._parts])
        uniq, first, inv = np.unique(key, return_index=True, return_inverse=True)
        s = np.stack([np.bincount(inv.reshape(-1), weights=x, minlength=uniq.size) for x in sums])
        ijk = np.stack([(uniq >> 38) & 0x7FFFF, (uniq >> 19) & 0x7FFFF, uniq & 0x7FFFF], axis=1) - KEY_BIAS
        c = self.origin + (ijk + 0.5) * self.cell
        keep = s[2] > 0.0
        s, c, uniq, first = s[:, keep], c[keep], uniq[keep], first[keep]
        pos = c + (s[3:] / s[2]).T
        amp = (s[0] + 1j * s[1]) * np.exp(-2j * self.k * (np.linalg.norm(c - self.R, axis=1)
                                                          - np.linalg.norm(pos - self.R, axis=1)))
        nz = np.abs(amp) > 0.0
        return pos[nz], amp[nz], (uniq[nz] >> 57).astype(np.int8), path[first[nz]].astype(np.int32)
