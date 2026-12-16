"""UF-08-38 measure_truth_consistency and its UF-08-12 wiring (REQ-041)."""
import ast
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from radarsim.errors import EvaluationError  # noqa: E402
from radarsim.evaluation.metrics import Skipped  # noqa: E402
from radarsim.evaluation.truth_eval import measure_truth_consistency  # noqa: E402

NY, NX = 200, 40
X, Y = np.arange(NX) * 2.0, np.arange(NY) * 0.2          # 2 m azimuth, 0.2 m range pixels


def _maps():
    sh, lay = np.zeros((NY, NX), np.uint8), np.zeros((NY, NX), np.uint8)
    mat, bld = np.ones((NY, NX), np.uint8), np.zeros((NY, NX), np.int32)
    sh[60:120, 10:30] = 1                    # shadow block 12 m (range) x 40 m (azimuth)
    lay[140:160, 10:30] = 1
    mat[140:160, 10:30] = 2
    return sh, lay, mat, bld


def test_masks_are_eroded_by_resolution_cells_per_direction():
    """Two resolution cells are removed from each side, separately in range and azimuth."""
    sh, lay, mat, bld = _maps()
    b = np.full((NY, NX), -10.0, np.float32)
    out = measure_truth_consistency(b, sh, lay, mat, bld, X, Y, ground_res_m=0.4, az_res_m=4.0)
    # range: 2 x 0.4 m = 4 pixels each side; azimuth: 2 x 4 m = 4 pixels each side
    assert out["n_shadow_pixels"] == (60 - 8) * (20 - 8)



def test_erosion_follows_track_heading():
    """3-Gate 2026-12-16: the erosion widths follow the track direction in the grid. Heading 0 and 180 deg give the
    default (x = azimuth); a track along y swaps the range and azimuth widths."""
    sh, lay, mat, bld = _maps()
    b = np.full((NY, NX), -10.0, np.float32)
    base = measure_truth_consistency(b, sh, lay, mat, bld, X, Y, ground_res_m=0.4, az_res_m=1.0)
    for a in ((1.0, 0.0), (-1.0, 0.0)):
        assert measure_truth_consistency(b, sh, lay, mat, bld, X, Y, 0.4, 1.0, az_dir=a) == base
    swapped = measure_truth_consistency(b, sh, lay, mat, bld, X, Y, ground_res_m=1.0, az_res_m=0.4)
    assert measure_truth_consistency(b, sh, lay, mat, bld, X, Y, 0.4, 1.0, az_dir=(0.0, 1.0)) == swapped
    assert swapped["n_shadow_pixels"] != base["n_shadow_pixels"]

def test_depth_on_synthetic_maps():
    """A shadow 20 dB below the ground gives depth 20 dB; the -200 dB floor counts as 1e-20."""
    sh, lay, mat, bld = _maps()
    b = np.full((NY, NX), -10.0, np.float32)
    b[sh == 1] = -30.0
    out = measure_truth_consistency(b, sh, lay, mat, bld, X, Y, 0.4, 4.0)
    assert out["depth_db"] == pytest.approx(20.0, abs=1e-5) and out["ground_mean_db"] == pytest.approx(-10.0, abs=1e-5)
    b[sh == 1] = -200.0
    assert measure_truth_consistency(b, sh, lay, mat, bld, X, Y, 0.4, 4.0)["shadow_mean_db"] == pytest.approx(-200.0)


def test_skipped_without_pixels_and_shape_mismatch():
    """No shadow left after erosion: skipped; maps of another shape: EvaluationError."""
    sh, lay, mat, bld = _maps()
    b = np.zeros((NY, NX), np.float32)
    with pytest.raises(Skipped, match="no shadow"):
        measure_truth_consistency(b, sh, lay, mat, bld, X, Y, 4.0, 40.0)
    with pytest.raises(EvaluationError):
        measure_truth_consistency(b[:-1], sh, lay, mat, bld, X, Y, 0.4, 4.0)


def test_truth_consistency_imports_no_truth_map_module():
    """UF-08-38 reads products only: it does not import radarsim.truth."""
    import radarsim.evaluation.truth_eval as m
    names = {(("." * n.level) + (n.module or "")) for n in ast.walk(ast.parse(Path(m.__file__).read_text(encoding="utf-8")))
             if isinstance(n, ast.ImportFrom)}
    assert not any("truth" in n and n != "..errors" for n in names if not n.startswith(".metrics")), names


def test_evaluate_run_records_or_skips_truth_consistency(tmp_path):
    """With truth maps the metric is recorded; without the product it is skipped with a reason."""
    from p14_support import tiny_geo_run
    r = tiny_geo_run(tmp_path / "a", evaluate=True)
    m = json.loads(Path(r.metrics_path).read_text(encoding="utf-8"))
    assert m["truth_consistency"]["n_ground_pixels"] > 0 and m["truth_consistency"]["depth_db"] > 0
    r2 = tiny_geo_run(tmp_path / "b", products=("slc", "beta0_db"), evaluate=True)
    m2 = json.loads(Path(r2.metrics_path).read_text(encoding="utf-8"))
    assert {"metric": "truth_consistency", "reason": "truth_maps product required"} in m2["skipped"]


# ---------------------------------------------------------------- sidelobe guard (REQ-041 revision 2026-12-16)
UNI = {"kind": "uniform", "nbar": 5, "sll_db": -35.0}
TAY = {"kind": "taylor", "nbar": 5, "sll_db": -35.0}


def test_sidelobe_guard_predicts_a_point_targets_own_sidelobes():
    """The leakage of a point target's image (uniform window, two pixels per resolution cell) is its sidelobe envelope
    1/(pi u)^2 along azimuth within 1.5 dB; its own peak gets no main-lobe leakage (below 1 % of the peak)."""
    from radarsim.evaluation.truth_eval import _leakage
    ny, nx, dx, dy, ra, rg = 41, 81, 1.0, 0.5, 2.0, 1.0
    xa = (np.arange(nx) - nx // 2) * dx
    ya = (np.arange(ny) - ny // 2) * dy
    img = np.outer(np.sinc(ya / rg) ** 2, np.sinc(xa / ra) ** 2)
    leak = _leakage(img, dx, dy, np.array([1.0, 0.0]), rg, ra, (UNI, UNI))
    for c in (nx // 2 + 13, nx // 2 + 21, nx // 2 + 29):          # u = 6.5, 10.5, 14.5 resolution cells
        u = (c - nx // 2) * dx / ra
        assert abs(10 * np.log10(leak[ny // 2, c] * (np.pi * u) ** 2)) <= 1.5, u
    assert leak[ny // 2, nx // 2] < 0.01


def test_sidelobe_guard_leaves_out_shadow_at_the_range_of_a_bright_line():
    """A line 40 dB above the ground beside the shadow, on some of its range rows: those shadow pixels are left out and
    counted, the others are judged; without windows nothing is left out."""
    sh, lay, mat, bld = _maps()
    b = np.full((NY, NX), -10.0, np.float32)
    b[sh == 1] = -30.0
    b[88:92, 33:38] = 30.0                                  # bright line on rows 88..91, 6 pixels (12 m) beside the shadow
    base = measure_truth_consistency(b, sh, lay, mat, bld, X, Y, 0.4, 4.0)
    out = measure_truth_consistency(b, sh, lay, mat, bld, X, Y, 0.4, 4.0, windows=(TAY, TAY))
    assert base["n_shadow_sidelobe_excluded"] == 0
    assert out["n_shadow_sidelobe_excluded"] > 0
    assert out["n_shadow_pixels"] + out["n_shadow_sidelobe_excluded"] == base["n_shadow_pixels"]
    assert out["shadow_mean_db"] == pytest.approx(-30.0, abs=1e-5)


def test_sidelobe_guard_skips_when_every_shadow_pixel_is_covered():
    """Bright pixels beside the shadow on every range row: the metric is skipped with a reason."""
    sh, lay, mat, bld = _maps()
    b = np.full((NY, NX), -10.0, np.float32)
    b[sh == 1] = -30.0
    b[60:120, 32] = 40.0
    with pytest.raises(Skipped, match="sidelobes"):
        measure_truth_consistency(b, sh, lay, mat, bld, X, Y, 0.4, 4.0, windows=(UNI, UNI))


def test_sidelobe_guard_from_another_image_keeps_its_pixels():
    """leakage_beta0_db: a control image is judged on the pixels chosen with another run's image; another shape is an
    EvaluationError."""
    sh, lay, mat, bld = _maps()
    on = np.full((NY, NX), -10.0, np.float32)
    on[sh == 1] = -30.0
    on[88:92, 33:38] = 30.0
    off = np.full((NY, NX), -10.0, np.float32)
    a = measure_truth_consistency(on, sh, lay, mat, bld, X, Y, 0.4, 4.0, windows=(TAY, TAY))
    c = measure_truth_consistency(off, sh, lay, mat, bld, X, Y, 0.4, 4.0, windows=(TAY, TAY), leakage_beta0_db=on)
    assert c["n_shadow_pixels"] == a["n_shadow_pixels"] and c["depth_db"] == pytest.approx(0.0, abs=1e-5)
    with pytest.raises(EvaluationError):
        measure_truth_consistency(off, sh, lay, mat, bld, X, Y, 0.4, 4.0, windows=(TAY, TAY), leakage_beta0_db=on[:-1])
