"""REQ-008 E2E: rotating scene and flight direction together leaves peak power and position unchanged."""
import json
import math
from pathlib import Path

import numpy as np
import pytest

from radarsim.constants import C0
from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config
from radarsim.testing import local_peak, preferred_backend

REPORTS = Path(__file__).resolve().parents[2] / "reports" / "scatterer_geometry"


def _rot(v, phi):
    c, s = math.cos(phi), math.sin(phi)
    return [c * v[0] - s * v[1], s * v[0] + c * v[1]]


@pytest.mark.slow
def test_scene_and_heading_rotation_invariance(tmp_path):
    band = "X"
    lam = C0 / 9.65e9
    th = 0.886 * lam / 1.0
    ra = lam / (2 * th)                          # azimuth resolution unit (full 3 dB aperture)
    rr = C0 / (2 * 600e6) / math.sin(math.pi / 4)  # ground range resolution unit
    s = 1.0 / (2 * (math.sqrt(0.5) / ra + math.sqrt(0.5) / rr)) * 0.999  # isotropic spacing valid for 45 deg
    pts = [(i * 8.0, j * 8.0) for i in (-1, 0, 1) for j in (-1, 0, 1)]
    half = 16.0  # rotated corner targets reach |x|, |y| = 11.3 m
    n = int(2 * half / s) + 1
    results = {}
    for deg in (0, 45, 90, 180):
        phi = math.radians(deg)
        tg = [{"id": f"t{k}", "kind": "point", "position_m": _rot(p, phi) + [0.0], "sigma_m2": 1.0}
              for k, p in enumerate(pts)]
        cfg = geom0_config(band, targets=tg, aperture_fraction=1.0, products=("slc",),
                           extra={"platform": {"heading_deg": float(deg), "position_m": _rot([0.0, 5000.0], phi) + [5000.0]},
                                  "grid": {"origin_m": [-half, -half], "spacing_m": [s, s], "size": [n, n]}})
        res = run_scenario(cfg, output_dir=tmp_path / f"r{deg}", options={"backend": preferred_backend()})
        slc = np.load(tmp_path / f"r{deg}" / "slc.npy")
        ax = -half + np.arange(n) * s
        out = []
        for p in pts:
            q = _rot(p, phi)
            xp, yp, pw = local_peak(slc, ax, ax, q, 2.5)
            back = _rot([xp, yp], -phi)
            out.append((back[0], back[1], pw))
        results[deg] = out
    ref = results[0]
    report = {}
    for deg, out in results.items():
        dp = [10 * math.log10(o[2] / r[2]) for o, r in zip(out, ref)]
        dpos = [math.hypot(o[0] - r[0], o[1] - r[1]) / s for o, r in zip(out, ref)]
        report[deg] = {"max_power_diff_db": max(map(abs, dp)), "max_position_diff_px": max(dpos)}
        assert max(map(abs, dp)) <= 0.1, (deg, dp)
        assert max(dpos) <= 0.1, (deg, dpos)
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "rotation_invariance.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
