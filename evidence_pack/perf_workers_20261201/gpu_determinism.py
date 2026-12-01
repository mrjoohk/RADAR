"""GPU fixed-point (int64) spreading: run-to-run bit identity, precision vs float64 atomics, and timing.

Reference = the float64-atomicAdd GPU module of commit 8051f62 (loaded from git). Rows are compared in complex128
(the complex64 output check is bypassed for this measurement only), so the quantisation error is visible below
complex64 rounding. Usage: python gpu_determinism.py [REPS]
"""
import hashlib
import importlib.util
import statistics
import subprocess
import sys
import time
import types
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import cupy as cp  # noqa: E402

import bench_gpu as B  # noqa: E402
import radarsim.signal.synth_impulse_fft as S  # noqa: E402
import radarsim.signal.synth_impulse_fft_gpu as G_new  # noqa: E402

REPS = int(sys.argv[1]) if len(sys.argv) > 1 else 5
src_old = subprocess.run(["git", "-C", str(ROOT), "show", "8051f62:src/radarsim/signal/synth_impulse_fft_gpu.py"],
                         capture_output=True, text=True, encoding="utf-8").stdout
src_old = src_old.replace("rows.astype(cp.complex64)", "rows.astype(out.dtype)")
G_old = types.ModuleType("radarsim.signal._gpu_float_atomic")
G_old.__package__ = "radarsim.signal"
exec(compile(src_old, "gpu_float_atomic_8051f62.py", "exec"), G_old.__dict__)


def run(scene, module, dtype):
    S.check_out = lambda *a: None
    sys.modules["radarsim.signal.synth_impulse_fft_gpu"] = module
    try:
        vc = scene.validated_config
        d = vc.derived
        from radarsim.signal.contributions import make_pulse_contributions
        from radarsim.signal.echo import radar_params, receiver_filter_spec, waveform_from_config
        from radarsim.signal.registry import resolve_raw_synthesizer
        from radarsim.signal.request import SynthesisRequest
        from radarsim.types import TimeAxis
        ta = TimeAxis(d.t_win_s, vc["radar.f_s_hz"], d.n_fast)
        wf, rf, rp = waveform_from_config(vc), receiver_filter_spec(vc), radar_params(vc)
        src = make_pulse_contributions(scene.platform_state, scene.scatterers, rp, ta, vc["radar.pulse_width_s"], None)
        synth, p = resolve_raw_synthesizer("impulse_fft", {}, B.GPU)
        out = np.zeros((scene.platform_state.n_pulses, ta.n_fast), dtype)
        cp.cuda.Device().synchronize()
        t = time.perf_counter()
        synth.synthesize(SynthesisRequest(scene.platform_state, scene.scatterers, wf, ta, rp, rf, None, p, B.GPU, src),
                         out)
        cp.cuda.Device().synchronize()
        return out, time.perf_counter() - t
    finally:
        sys.modules["radarsim.signal.synth_impulse_fft_gpu"] = G_new


if __name__ == "__main__":
    print(f"# reps {REPS}; precision in complex128; timing = complex64 output, median, warmup excluded")
    run(B.scene("medium"), G_new, np.complex64)
    run(B.scene("medium"), G_old, np.complex64)
    print(f"{'scene':>7} {'det runs':>9} {'identical':>9} {'old runs identical':>18} {'rel det-vs-float64atomic':>24}"
          f" {'old s':>7} {'det s':>7} {'det/old':>7}")
    for name in B.SCENES:
        s = B.scene(name)
        det = [run(s, G_new, np.complex128)[0] for _ in range(REPS)]
        old = [run(s, G_old, np.complex128)[0] for _ in range(REPS)]
        h_det = {hashlib.sha256(x.tobytes()).hexdigest() for x in det}
        h_old = {hashlib.sha256(x.tobytes()).hexdigest() for x in old}
        rel = np.linalg.norm(det[0] - old[0]) / np.linalg.norm(old[0])
        t_old = statistics.median([run(s, G_old, np.complex64)[1] for _ in range(3)])
        t_det = statistics.median([run(s, G_new, np.complex64)[1] for _ in range(3)])
        print(f"{name:>7} {REPS:>9} {str(len(h_det) == 1):>9} {str(len(h_old) == 1):>18} {rel:>24.2e} "
              f"{t_old:>7.3f} {t_det:>7.3f} {t_det / t_old:>7.2f}")
