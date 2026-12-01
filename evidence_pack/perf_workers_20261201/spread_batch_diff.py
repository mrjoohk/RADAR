"""Raw difference of the cache-blocked _spread (SPREAD_BATCH) against the unbatched spread of commit 9a863a8.

Usage: python spread_batch_diff.py   (prints max |d|, relative L2 in dB and conformance-style in-band error)
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))
import radarsim.signal.synth_impulse_fft as S  # noqa: E402
from radarsim.kernels import kernel_weights  # noqa: E402

BATCHED = S._spread


def unbatched(pos, weights, M, taps, beta):  # verbatim from 9a863a8
    idx, kr = kernel_weights(pos, taps, beta)
    ok = (idx >= 0) & (idx < M)
    ii = np.where(ok, idx, 0).ravel()
    kr = np.where(ok, kr, 0.0)
    out = []
    for w in weights:
        v = (kr * w[:, None]).ravel()
        out.append(np.bincount(ii, weights=v.real, minlength=M) + 1j * np.bincount(ii, weights=v.imag, minlength=M))
    return out


def raw(scene, spread):
    import bench_workers as BW
    S._spread = spread
    captured = {}
    real_zeros = np.zeros

    def grab(shape, dtype=float, *a, **k):  # keep the raw buffer bench_workers.case allocates
        arr = real_zeros(shape, dtype, *a, **k)
        if dtype == np.complex64 and len(shape) == 2:
            captured["out"] = arr
        return arr
    np.zeros = grab
    try:
        r = BW.case(scene, 1, 1)
    finally:
        np.zeros = real_zeros
    return captured["out"], r["raw_sha256"]


if __name__ == "__main__":
    for scene in ("medium", "wide"):
        a, sa = raw(scene, BATCHED)
        b, sb = raw(scene, unbatched)
        d = a.astype(np.complex128) - b
        rel = np.linalg.norm(d) / np.linalg.norm(b)
        print(f"{scene}: batched {sa[:12]} unbatched {sb[:12]} identical {sa == sb}; "
              f"max|d| {np.max(np.abs(d)):.3e} (max|raw| {np.max(np.abs(b)):.3e}), rel L2 "
              f"{20 * np.log10(rel) if rel else -np.inf:.1f} dB, differing samples {np.count_nonzero(d)} / {d.size}")
