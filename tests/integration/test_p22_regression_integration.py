"""REQ-061 / UF-09-05, UF-09-08, UF-04-15, UF-05-07, UF-06-02, UF-05-09: configs without P2-2 keys give the products
recorded before P2-2; the delay model chosen by UF-05-09 is unchanged by the F-284 fix; the atmosphere scenes give
the same SLC on the CPU and the GPU; the performance record.

Pre-P2-2 records: src/radarsim was unchanged between the P2-1 implementation and the start of P2-2 (57797ea), so
the P1-5 regression set (16 scenes, evidence_pack/p1_scene/regression_check_p14.py) and the five P2-1 additions
(evidence_pack/p2_platform/regression/p21_baseline_before_cpu.json) are the pre-P2-2 hashes; ATT0, CRAB0, TURB0A
and CURV0 were recorded on 57797ea by evidence_pack/p2_atmosphere/regression/record_p22_baseline.py."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import p22_support as s  # noqa: E402
from p11_support import gpu_or_skip  # noqa: E402

from radarsim.runner import run_scenario  # noqa: E402

REG = s.EVIDENCE / "regression"
SCRIPT = REG / "record_p22_baseline.py"
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}


def _run_script(args: list) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-P", *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=ENV, cwd=str(s.ROOT))


@pytest.mark.slow
def test_regression_hashes_unchanged_without_p22_keys():
    """Given the REQ-056 regression scenes and ATT0, CRAB0, TURB0A, CURV0 (no P2-2 keys), When rerun on the CPU with
    the P2-2 code, Then every raw / SLC / sigma0 sha256 and the GEOREG0 truth maps equal the pre-P2-2 records."""
    logs = {}
    p = _run_script([str(s.ROOT / "evidence_pack" / "p1_scene" / "regression_check_p14.py")])
    logs["p15_16"] = p.stdout
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
    p21 = s.ROOT / "evidence_pack" / "p2_platform" / "regression"
    p = _run_script([str(p21 / "record_p21_baseline.py"), str(s.ROOT), str(REG / "p21_scenes_after_p22_cpu.json"),
                     "--compare", str(p21 / "p21_baseline_before_cpu.json")])
    logs["p21_5"] = p.stdout
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
    p = _run_script([str(SCRIPT), "--hashes", str(REG / "p22_baseline_after_cpu.json"), "--compare",
                     str(REG / "p22_baseline_before_cpu.json")])
    logs["p21_scenes_4"] = p.stdout
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
    (REG / "p22_regression_cpu.log").write_text("\n".join(f"== {k}\n{v}" for k, v in logs.items()), encoding="utf-8")


def test_delay_model_selection_compared_with_recorded_choice():
    """F-284 (P22-D9): the ground-projected pixel conversion of UF-05-09 leaves the delay model of every regression
    scene as recorded before P2-2 (a changed choice would change that scene's SLC)."""
    p = _run_script([str(SCRIPT), "--choices", str(REG / "p22_delay_choices_after_cpu.json"), "--compare",
                     str(REG / "p22_delay_choices_before_cpu.json")])
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
    rec = json.loads((REG / "p22_delay_choices_after_cpu.json").read_text(encoding="utf-8"))
    assert rec["equal"] is True and len(rec["scenes"]) == 25


def _equivalence_scenes() -> dict:
    return {"ATM0_comp": s.atm0_config(True), "ATM0_nocomp": s.atm0_config(False),
            "ATM1_HH": s.atm1_config("HH"), "ATM1_HV": s.atm1_config("HV"),
            "ATM1S_VV_comp": s.atm1s_config("VV", True, products=("raw", "slc", "sigma0_db"))}


@pytest.mark.slow
@pytest.mark.gpu
@pytest.mark.parametrize("name", list(_equivalence_scenes()))
def test_atmosphere_cpu_gpu_equivalence(name, tmp_path):
    """Given each equivalence config, When run on the CPU and twice on the GPU (gpu_fallback forbid), Then
    ||SLC_gpu - SLC_cpu|| / ||SLC_cpu|| <= 1e-4, the two GPU raw and SLC sha256 are equal, and for ATM1S the face
    mean sigma0 differs by <= 0.01 dB between the backends."""
    gpu_or_skip()
    cfg = _equivalence_scenes()[name]
    slc, sha, sig = {}, {}, {}
    for i, be in enumerate(("cpu", "gpu", "gpu")):
        r = run_scenario(cfg, None, tmp_path / f"{be}{i}", {"backend": be, "gpu_fallback": "forbid"})
        assert r.backend_used == be
        slc[i] = np.load(r.bundle.file("slc").path)
        sha[i] = tuple(hashlib.sha256(Path(r.bundle.file(k).path).read_bytes()).hexdigest() for k in ("raw", "slc"))
        if name.startswith("ATM1S"):
            v = 10 ** (np.load(r.bundle.file("sigma0_db").path).astype(float) / 10)
            ny, nx = v.shape
            sig[i] = 10 * np.log10(v[ny // 8: -ny // 8, nx // 8: -nx // 8].mean())
    rel = float(np.linalg.norm(slc[1].astype(complex) - slc[0]) / np.linalg.norm(slc[0].astype(complex)))
    rec = {"slc_relative_error": rel, "gpu_repeat_identical": sha[1] == sha[2]}
    if sig:
        rec["sigma0_face_mean_diff_db"] = float(abs(sig[1] - sig[0]))
    s.record("regression", f"{name.lower()}_cpu_gpu", rec)
    assert rel <= 1e-4 and sha[1] == sha[2], rec
    if sig:
        assert rec["sigma0_face_mean_diff_db"] <= 0.01, rec


@pytest.mark.slow
def test_performance_record_fields(tmp_path):
    """Given the equivalence configs, When each runs per backend in its own process, Then
    reports/performance/p2_atmosphere.json holds, per scene and backend, the measurement environment, the stage times
    (config, atmosphere, raw, bp, calibration) and the peak host and GPU memory, with the host memory <= 8 GB; a
    missing GPU is recorded as skipped."""
    from radarsim.runner.raytracing_benchmark import (ATMOSPHERE_RESULT_NAME, ATMOSPHERE_STAGES,
                                                      run_platform_benchmark)
    path = run_platform_benchmark(_equivalence_scenes(), s.ROOT / "reports" / "performance", ("cpu", "gpu"),
                                  tmp_path / "work", record_name=ATMOSPHERE_RESULT_NAME, stages=ATMOSPHERE_STAGES)
    data = json.loads(path.read_text(encoding="utf-8"))
    for name in _equivalence_scenes():
        for be, e in data["scenes"][name].items():
            if "skipped" in e:
                assert be == "gpu"
                continue
            assert e["backend_used"] == be and "hardware" in e and "code_version" in e
            assert set(ATMOSPHERE_STAGES) <= set(e["stage_s"]) and e["peak_host_mem_b"] <= 8 * 2 ** 30
            for st in ("config", "atmosphere", "raw", "bp"):
                assert e["stage_s"][st] is not None, (name, be, st)
            if name.startswith("ATM1S"):
                assert e["stage_s"]["calibration"] is not None
