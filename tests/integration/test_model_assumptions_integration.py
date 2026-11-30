"""model_assumptions generated from the executed path (UF-07-02, REQ-011)."""
import itertools
import json

from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config


def test_assumptions_match_settings_matrix(tmp_path):
    for i, (noise, window, mode) in enumerate(itertools.product((True, False), ("uniform", "hamming"),
                                                                 ("truth", "fast"))):
        prods = ("raw", "slc") if mode == "truth" else ("rc", "slc")
        cfg = geom0_config("C", noise=noise, range_window=window, mode=mode, products=prods, grid_cells=(6, 6),
                           extra={"platform": {"n_pulses": 150}})
        res = run_scenario(cfg, output_dir=tmp_path / f"r{i}")
        md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
        a = md["model_assumptions"]
        assert a["noise"].startswith("thermal noise") == noise and (a["noise"] == "noise disabled") == (not noise)
        assert a["range_window"] == window
        assert a["range_compression"].startswith("matched filter") == (mode == "truth")
        assert a["receiver_filter"].startswith("ideal_nyquist")
        assert a["synthesis_method"] == ("impulse_fft" if mode == "truth" else "fast_ideal_rc")
        assert a["processing_delay_model"] == md["imaging"]["processing_delay_model"]
        assert a["mode"].startswith(mode)
        assert ("raw_delay" in a) == (mode == "truth")  # synthesizer assumptions only when it ran
