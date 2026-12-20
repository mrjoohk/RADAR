"""REQ-056 / UF-09-05, UF-09-08, UF-04-15, UF-05-07: configs without P2-1 keys give the products recorded before
P2-1; the attitude, turbulence and curvature scenes give the same SLC on the CPU and the GPU; the performance record.

The 16 P1-5 regression scenes (P0 5, P1-2 6, P1-1 5) are checked by evidence_pack/p1_scene/regression_check_p14.py
(log in evidence_pack/p2_platform/regression). This test reruns the five scenes added for P2-1 (GEOREG0, FOREST0,
WATER0, the REQ-013 curved external trajectory and the REQ-015 sub-aperture scene) against the record made on the
code before P2-1 (commit c547e2d) by evidence_pack/p2_platform/regression/record_p21_baseline.py."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import gpu_or_skip  # noqa: E402
from p21_support import (EVIDENCE, ROOT, att0_config, att0_npz, crab0_config, curv0_config, record,  # noqa: E402
                         turb0_config)

from radarsim.runner import run_scenario  # noqa: E402

BEFORE = EVIDENCE / "regression" / "p21_baseline_before_cpu.json"
SCRIPT = EVIDENCE / "regression" / "record_p21_baseline.py"


@pytest.mark.slow
def test_regression_hashes_unchanged(tmp_path):
    """Given the five P2-1 regression scenes without P2-1 keys, When rerun on the CPU with the P2-1 code, Then every
    product sha256 (raw, slc, sigma0, GEOREG0 truth maps) equals the record made before P2-1."""
    if not BEFORE.exists():
        pytest.fail(f"missing record {BEFORE}")
    out = EVIDENCE / "regression" / "p21_baseline_after_cpu.json"
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), str(ROOT), str(out), "--compare", str(BEFORE)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    assert p.returncode == 0, p.stdout + p.stderr
    rec = json.loads(out.read_text(encoding="utf-8"))
    assert rec["equal"] is True


def _scenes(tmp: Path) -> dict:
    return {"ATT0": att0_config(att0_npz(tmp / "att0.npz")), "CRAB0": crab0_config(products=("raw", "slc")),
            "TURB0A": turb0_config(attitude=True), "CURV0": curv0_config()}


@pytest.mark.slow
@pytest.mark.gpu
@pytest.mark.parametrize("name", ["ATT0", "CRAB0", "TURB0A", "CURV0"])
def test_gpu_cpu_equivalence_p21_scenes(name, tmp_path):
    """Given ATT0, CRAB0, TURB0A and CURV0, When run on the CPU and twice on the GPU (gpu_fallback forbid), Then
    ||SLC_gpu - SLC_cpu|| / ||SLC_cpu|| <= 1e-4, the two GPU SLC sha256 are equal and the platform state (pulse times,
    positions, velocities) is bit identical on both backends."""
    gpu_or_skip()
    cfg = _scenes(tmp_path)[name]
    slc, sha, pst = {}, {}, {}
    for i, be in enumerate(("cpu", "gpu", "gpu")):
        r = run_scenario(cfg, output_dir=tmp_path / f"{be}{i}", options={"backend": be, "gpu_fallback": "forbid"})
        assert r.backend_used == be
        p = r.bundle.file("slc").path
        slc[i], sha[i] = np.load(p), hashlib.sha256(Path(p).read_bytes()).hexdigest()
        pst[i] = hashlib.sha256(Path(r.bundle.file("platform_state").path).read_bytes()).hexdigest()
    rel = float(np.linalg.norm(slc[1].astype(complex) - slc[0]) / np.linalg.norm(slc[0].astype(complex)))
    rec = {"slc_relative_error": rel, "gpu_repeat_identical": sha[1] == sha[2],
           "platform_state_identical": pst[0] == pst[1] == pst[2]}
    record("regression", f"{name.lower()}_cpu_gpu", rec)
    assert rel <= 1e-4 and sha[1] == sha[2] and pst[0] == pst[1] == pst[2], rec


@pytest.mark.slow
def test_performance_record_fields(tmp_path):
    """Given ATT0, CRAB0, TURB0A and CURV0, When each runs per backend in its own process, Then
    reports/performance/p2_platform.json holds, per scene and backend, the measurement environment, the stage times
    (flight generation, trajectory, attitude, scene, raw, bp), the peak host and GPU memory, with the host memory
    <= 8 GB; a missing GPU is recorded as skipped."""
    from radarsim.runner.raytracing_benchmark import PLATFORM_STAGES, run_platform_benchmark
    path = run_platform_benchmark(_scenes(tmp_path), ROOT / "reports" / "performance", ("cpu", "gpu"),
                                  tmp_path / "work")
    data = json.loads(path.read_text(encoding="utf-8"))
    for name in ("ATT0", "CRAB0", "TURB0A", "CURV0"):
        for be, e in data["scenes"][name].items():
            if "skipped" in e:
                assert be == "gpu"
                continue
            assert e["backend_used"] == be and "hardware" in e and "code_version" in e
            assert set(PLATFORM_STAGES) <= set(e["stage_s"]) and e["peak_host_mem_b"] <= 8 * 2 ** 30
            for st in ("trajectory", "scene", "raw", "bp"):
                assert e["stage_s"][st] is not None, (name, be, st)
            if name != "ATT0":
                assert e["stage_s"]["flight_generation"] is not None
            if name != "CURV0":
                assert e["stage_s"]["attitude"] is not None
