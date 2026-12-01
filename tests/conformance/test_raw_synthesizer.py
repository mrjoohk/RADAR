"""UF-04-16 RawSynthesizer conformance vs direct (REQ-003), parametrised over registered methods."""
import json
from pathlib import Path

import pytest

from radarsim.signal.conformance import check_synthesizer_conformance, default_scene_set, req003_acceptances
from radarsim.signal.registry import registered_methods

REPORTS = Path(__file__).resolve().parents[2] / "reports" / "raw_echo"


@pytest.fixture(scope="module")
def scenes():
    return default_scene_set()


@pytest.mark.slow
@pytest.mark.parametrize("method", [m for m in registered_methods() if m != "direct" and not m.startswith("test_")])
def test_registered_synthesizer_conforms_to_direct(method, scenes):
    from radarsim.runner import probe_gpu
    rep = check_synthesizer_conformance(method, {}, scenes, gpu_available=probe_gpu())
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / f"conformance_{method}.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    assert rep["verdict"] == "PASS", json.dumps(rep, indent=1, default=str)
    for s in rep["scenes"]:
        assert s["raw_error_db"] <= -60 and s["inband_error_db"] <= -70
        if isinstance(s["gpu"], dict):  # GPU device present and the method declares the GPU backend
            assert s["gpu"]["backend_used"] == "gpu" and s["gpu"]["rel_err"] <= 1e-4
    # the reference itself satisfies the REQ-003 acceptances too
    ref = req003_acceptances("direct", {"os_factor": 16})
    assert ref["pass"], ref
    assert check_synthesizer_conformance("direct")["verdict"] == "reference"


@pytest.mark.slow
def test_wide_azimuth_scene_discriminates_intrapulse_doppler_order():
    """The wide-azimuth scene must fail a method that ignores intra-pulse Doppler (taylor_order 0)."""
    import numpy as np
    from radarsim.signal.conformance import _compress, _err_db, _synth, wide_azimuth_scene
    sc = wide_azimuth_scene(np.random.default_rng(20261128))
    ref, wf, _ = _synth("direct", {"os_factor": 16}, sc)
    rr, _, _ = _compress(ref, wf, sc.validated_config)
    res = {}
    for order in (0, 1):
        a, _, _ = _synth("impulse_fft", {"taylor_order": order}, sc)
        ra, _, _ = _compress(a, wf, sc.validated_config)
        res[order] = (_err_db(a, ref), _err_db(ra, rr))
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "wide_azimuth_taylor_order.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    assert res[0][1] > -70.0  # zeroth order fails the in-band criterion here
    assert res[1][0] <= -60.0 and res[1][1] <= -70.0
