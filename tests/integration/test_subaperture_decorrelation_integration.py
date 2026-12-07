"""REQ-015 / UF-05-10, UF-05-11, UF-08-13, UF-08-16: aspect decorrelation of sub-aperture looks."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p1_support import backend, metrics, product_sha, record, rect, run  # noqa: E402

from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import BAND_RADAR, geom0_config, resolution_units  # noqa: E402
from radarsim.constants import C0  # noqa: E402

OVERLAPS = (0.0, 0.25, 0.5, 0.75)


def _subs_deg(width_frac: float = 0.4):
    """Sub-aperture A at the aft edge of the full 3 dB beam and B_f overlapping it by f (equal widths)."""
    f_c, _B, _fs, L_a, _H = BAND_RADAR["X"]
    beam = 0.886 * (C0 / f_c) / L_a
    w = width_frac * beam
    a = -beam / 2 + w / 2
    subs = [(a, w)] + [(a + (1 - f) * w, w) for f in OVERLAPS]
    return [{"center_deg": math.degrees(c), "width_deg": math.degrees(ww)} for c, ww in subs], w


@pytest.mark.slow
def test_subaperture_coherence_follows_spectral_overlap(tmp_path):
    """Given a σ⁰ = −10 dB flat surface, density 10, noise off, two equal-width sub-apertures in the 3 dB beam
    overlapping by {0, 0.25, 0.5, 0.75}, When |γ| is estimated on ≥ 10⁴ independent cells, Then each |γ| is the
    weighted spectral-overlap prediction ± 0.05 (overlap 0: |γ| ≤ 0.05)."""
    subs, w = _subs_deg()
    _s, gr, az = resolution_units("X", 1.0)
    az_sub = C0 / BAND_RADAR["X"][0] / (2 * w)
    half_x, half_y = (110 * az_sub) / 2, (106 * gr) / 2
    cfg = geom0_config("X", targets=[rect("s", -half_x, half_x, -half_y, half_y)], aperture_fraction=1.0,
                       grid_cells=(2 * half_y / gr + 10, 2 * half_x / az + 10), products=("slc", "slc_subaperture"),
                       extra={"run": {"backend": backend()}, "processing": {"subaperture": subs}})
    res, _ch = run(cfg, tmp_path / "run", {"metrics": ["speckle"], "subaperture_pairs": [(0, l) for l in range(1, 5)],
                                           "multilook": [0, 1]})
    m = metrics(res)
    sc = m["speckle"]["subaperture_coherence"]
    record("aspect_decorrelation", "subaperture_overlap", {"overlaps": OVERLAPS, "coherence": sc})
    assert [p["pair"] for p in sc] == [[0, 1], [0, 2], [0, 3], [0, 4]]
    for f, p in zip(OVERLAPS, sc):
        assert p["n_cells"] >= 10_000, p
        assert abs(p["abs_gamma"] - p["predicted"]) <= 0.05, (f, p)
        if f == 0.0:
            assert p["abs_gamma"] <= 0.05 and p["predicted"] <= 1e-9
    assert sc[1]["predicted"] < sc[2]["predicted"] < sc[3]["predicted"]


def test_full_aperture_slc_unchanged_with_subapertures(tmp_path):
    """Given the same scene with and without processing.subaperture, When run_scenario forms the SLC, Then raw and
    slc bytes are identical and slc_subaperture has shape [L, Ny, Nx]."""
    tg = [rect("s", -15.0, 15.0, -10.0, 10.0), {"id": "p", "kind": "point", "position_m": [2.0, 3.0, 0.0],
                                                "sigma_m2": 4.0}]
    base = geom0_config("X", targets=tg, grid_cells=(60, 16), noise=True, seed=8, az_window="hamming",
                        products=("raw", "slc"))
    sub = geom0_config("X", targets=tg, grid_cells=(60, 16), noise=True, seed=8, az_window="hamming",
                       products=("raw", "slc", "slc_subaperture"),
                       extra={"processing": {"subaperture": [{"center_deg": -0.08, "width_deg": 0.2},
                                                             {"center_deg": 0.08, "width_deg": 0.2}]}})
    ra = run_scenario(base, output_dir=tmp_path / "a", options={"backend": "cpu"})
    rb = run_scenario(sub, output_dir=tmp_path / "b", options={"backend": "cpu"})
    sa, sb = product_sha(ra), product_sha(rb)
    record("aspect_decorrelation", "full_aperture_unchanged", {"without": sa, "with": sb})
    assert sa["raw"] == sb["raw"] and sa["slc"] == sb["slc"]
    shp = rb.bundle.file("slc_subaperture").shape
    assert shp == (2,) + tuple(rb.bundle.file("slc").shape)
