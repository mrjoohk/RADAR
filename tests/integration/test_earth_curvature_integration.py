"""REQ-054 / UF-03-05, UF-03-28, UF-05-04, UF-08-49: CURV0 through the chain and the tangent-plane control."""
import dataclasses
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import curv0_config, record  # noqa: E402

from radarsim.imaging import form_slc  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.testing import backend_handle, preferred_backend, run_chain  # noqa: E402


def _peak_xy(slc, grid):
    from radarsim.evaluation.metrics import extract_point_chip, subpixel_peak
    a = np.abs(slc)
    r, c = np.unravel_index(np.argmax(a), a.shape)
    pos = (grid.x_m[c], grid.y_m[r])
    units = (0.353, 2.258)
    chip, (cx, cy), _raw, _off = extract_point_chip(slc, grid.x_m, grid.y_m, (pos[0], pos[1], 0.0), units, 8)
    pr, pc, _, _ = subpixel_peak(chip)
    return np.array([cx[0] + pc * (cx[1] - cx[0]), cy[0] + pr * (cy[1] - cy[0])])


@pytest.mark.slow
def test_curv0_peak_on_true_position_and_tangent_control(tmp_path):
    """Given CURV0 (point at E (0, 8000, 0) read as ellipsoid height 0, grid at z 0 on the ellipsoid), When imaged,
    Then the peak is within 0.1 pixel of the true E position computed by the independent geodesy (UF-08-47) from the
    recorded geodetic coordinates; imaging the same raw on the z = 0 tangent plane moves the peak by at least 4 m in
    ground range (predicted ~5.0 m)."""
    be = preferred_backend()
    r = run_scenario(curv0_config(), output_dir=tmp_path / "r",
                     options={"backend": be, "evaluate": True,
                              "eval_spec": {"metrics": ["p21"], "p21": {"items": ["curvature"]}}})
    m = json.loads(r.metrics_path.read_text(encoding="utf-8"))["p21"]["curvature"][0]
    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    assert md["platform"]["earth_curvature"]["targets"][0]["h_m"] == pytest.approx(0.0, abs=1e-6)
    assert -5.2 < m["true_position_m"][2] < -4.8
    ch = run_chain(curv0_config(), "echo", backend=be)
    vc, ps = ch["vc"], ch["ps"]
    curved = form_slc(ch["echo"], ps, vc, backend_handle(be))
    flat_vc = dataclasses.replace(vc, derived=dataclasses.replace(vc.derived, earth_curvature=False))
    flat = form_slc(ch["echo"], ps, flat_vc, backend_handle(be))
    pc, pf = _peak_xy(curved.slc, curved.grid), _peak_xy(flat.slc, flat.grid)
    shift = float(pf[1] - pc[1])
    rec = {"offset_px": m["offset_px"], "true_position_m": m["true_position_m"], "tangent_shift_m": shift}
    record("curvature", "curv0", rec)
    assert abs(m["offset_px"]["range"]) <= 0.1 and abs(m["offset_px"]["azimuth"]) <= 0.1, rec
    assert abs(shift) >= 4.0, rec
