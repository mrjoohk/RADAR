"""Common synthesis frame shared by the built-in RawSynthesizers.

The band-limited raw is defined as the periodic band-limited signal on a padded frame
[t_win - pad/f_s, t_win + (n_fast + pad')/f_s) whose length N2 is 5-smooth; the receive window
is the slice [pad, pad + n_fast). Both direct and impulse_fft use the same frame so their
circular band-limiting is identical (differences are numerical only).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from scipy.fft import next_fast_len


@dataclass(frozen=True)
class SynthesisFrame:
    t_g_s: float      # frame start time relative to t_k
    f_s_hz: float
    n2: int           # frame length at f_s
    pad: int          # receive window starts at sample `pad`
    n_fast: int


def synthesis_frame(t_win_s: float, f_s_hz: float, n_fast: int, n_rep: int) -> SynthesisFrame:
    pad = int(n_rep) + 32
    n2 = next_fast_len(int(n_fast) + 2 * pad)
    if n2 % 2:
        n2 = next_fast_len(n2 + 1)
        while n2 % 2:
            n2 = next_fast_len(n2 + 1)
    return SynthesisFrame(t_win_s - pad / f_s_hz, f_s_hz, n2, pad, int(n_fast))


def check_out(out, K: int, n_fast: int) -> None:
    import numpy as np
    from ..errors import SignalError
    if not isinstance(out, np.ndarray) or out.shape != (K, n_fast) or out.dtype != np.complex64:
        raise SignalError(f"out must be complex64 [{K}, {n_fast}], got "
                          f"{getattr(out, 'dtype', None)} {getattr(out, 'shape', None)}", code="synthesizer_contract")


def to_complex64(row, k: int):
    import numpy as np
    from ..errors import SignalError
    lim = float(np.finfo(np.float32).max)
    if row.size and (np.max(np.abs(row.real)) >= lim or np.max(np.abs(row.imag)) >= lim):
        raise SignalError("raw overflow complex64", k)
    return row.astype(np.complex64)


_ = math
