"""REQ-049 / UF-09-06, UF-04-15, UF-03-05: configs without P1-5 keys give the products recorded before P1-5; the
volume and wind-sea scenes give the same SLC on the CPU and the GPU."""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import gpu_or_skip  # noqa: E402
from p15_support import EVIDENCE, WATER0, forest0, look_config, record  # noqa: E402

from radarsim.runner import run_scenario  # noqa: E402

BEFORE = EVIDENCE / "regression" / "georeg0_hashes_before_p15.json"


@pytest.mark.slow
def test_configs_without_p15_keys_match_recorded_hashes(tmp_path):
    """Given the P1-4 GEOREG0 config (max_order 1, no land_cover), When it is run on the CPU with the P1-5 code, Then
    the SLC, sigma0 and five truth-map sha256 equal the record made with the code before P1-5 (e3e2a03). The P0, P1-2
    and P1-1 scenes are checked by evidence_pack/p1_scene/regression_check_p14.py (log in p1_volume/regression)."""
    if not BEFORE.exists():
        pytest.fail(f"missing record {BEFORE}")
    from p14_support import georeg0_config
    rec = json.loads(BEFORE.read_text(encoding="utf-8"))
    r = run_scenario(georeg0_config(max_order=1, products=("slc", "sigma0_db", "truth_maps")), output_dir=tmp_path,
                     options={"backend": "cpu"})
    now = {n: hashlib.sha256((Path(r.bundle.output_dir) / f"{n}.npy").read_bytes()).hexdigest()
           for n in rec["sha256_npy"]}
    diff = {k: (rec["sha256_npy"][k][:12], v[:12]) for k, v in now.items() if v != rec["sha256_npy"][k]}
    record("regression", "georeg0_hashes_after_p15", {"before_commit": rec["code_commit"], "equal": not diff,
                                                      "differences": diff})
    assert not diff, diff


@pytest.mark.slow
@pytest.mark.gpu
@pytest.mark.parametrize("name", ["forest0", "water0"])
def test_volume_and_water_scenes_cpu_gpu_equivalent(name, tmp_path):
    """Given FOREST0 (VV) and WATER0 (U10 10 m/s, VV), When run on the CPU and twice on the GPU (gpu_fallback forbid),
    Then ||SLC_gpu - SLC_cpu|| / ||SLC_cpu|| <= 1e-4 and the two GPU SLC sha256 are equal."""
    gpu_or_skip()
    tgt, half = (forest0(), 50.0) if name == "forest0" else (WATER0, 100.0)
    slc, sha = {}, {}
    for i, be in enumerate(("cpu", "gpu", "gpu")):
        cfg = look_config(45.0, [tgt], half, backend=be, products=("slc",))
        r = run_scenario(cfg, output_dir=tmp_path / f"{be}{i}", options={"backend": be, "gpu_fallback": "forbid"})
        assert r.backend_used == be
        p = Path(r.bundle.output_dir) / "slc.npy"
        slc[i], sha[i] = np.load(p), hashlib.sha256(p.read_bytes()).hexdigest()
    rel = float(np.linalg.norm(slc[1] - slc[0]) / np.linalg.norm(slc[0]))
    record("regression", f"{name}_cpu_gpu", {"slc_relative_error": rel, "gpu_repeat_identical": sha[1] == sha[2]})
    assert rel <= 1e-4 and sha[1] == sha[2]
