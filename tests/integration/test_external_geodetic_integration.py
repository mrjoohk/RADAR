"""REQ-050 / UF-02-06, UF-02-07: one trajectory given as ENU, ECEF and geodetic npz gives the same platform state
and SLC."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import FRAME, record  # noqa: E402

from radarsim.attitude import r_e_from_ned  # noqa: E402
from radarsim.calibration.geodesy import convert_enu_geodetic, geodetic_to_ecef  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import geom0_config  # noqa: E402
from radarsim.testing import preferred_backend  # noqa: E402
from radarsim.types import EnuFrame  # noqa: E402

FR = EnuFrame(FRAME["lat0_deg"], FRAME["lon0_deg"], FRAME["h0_m"])


def _track():
    """Gently curved ENU track around the GEOM0 aperture (100 Hz, +-4 s)."""
    t = np.arange(-4.0, 4.0 + 1e-9, 0.01)
    pos = np.column_stack([100.0 * t, 5000.0 + 0.8 * np.sin(0.3 * t), 5000.0 + 0.2 * np.cos(0.2 * t)])
    vel = np.column_stack([np.full_like(t, 100.0), 0.24 * np.cos(0.3 * t), -0.04 * np.sin(0.2 * t)])
    return t, pos, vel


def _files(d: Path):
    t, pos, vel = _track()
    R = np.array([[-np.sin(np.radians(127.0)), np.cos(np.radians(127.0)), 0.0],
                  [-np.sin(np.radians(37.5)) * np.cos(np.radians(127.0)),
                   -np.sin(np.radians(37.5)) * np.sin(np.radians(127.0)), np.cos(np.radians(37.5))],
                  [np.cos(np.radians(37.5)) * np.cos(np.radians(127.0)),
                   np.cos(np.radians(37.5)) * np.sin(np.radians(127.0)), np.sin(np.radians(37.5))]])
    o = geodetic_to_ecef(37.5, 127.0, 0.0)
    np.savez(d / "enu.npz", t_s=t, pos_m=pos, vel_mps=vel)
    np.savez(d / "ecef.npz", t_s=t, frame=np.array("ecef"), pos_m=o + pos @ R, vel_mps=vel @ R)
    g = convert_enu_geodetic(pos, FR, "to_geodetic")
    vn = np.einsum("kji,kj->ki", r_e_from_ned(pos, FR), vel)
    np.savez(d / "geo.npz", t_s=t, frame=np.array("geodetic"), lat_deg=g[:, 0], lon_deg=g[:, 1], h_m=g[:, 2],
             vel_ned_mps=vn)
    return {k: d / f"{k}.npz" for k in ("enu", "ecef", "geo")}


@pytest.mark.slow
def test_three_frames_give_same_platform_state_and_slc(tmp_path):
    """Given the same track as ENU, ECEF and geodetic files, When run (external, velocity pointing), Then the pulse
    positions agree to 1e-8 m, velocities to 1e-6 m/s and the SLC relative difference is <= 1e-5; metadata records
    the input frame."""
    files = _files(tmp_path)
    out = {}
    for k, f in files.items():
        cfg = geom0_config("X", grid_cells=(40.5, 40.5), products=("raw", "slc"),
                           extra={"platform": {"mode": "external", "external": {"source": str(f)}},
                                  "frame": dict(FRAME)})
        r = run_scenario(cfg, output_dir=tmp_path / k, options={"backend": preferred_backend()})
        md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
        out[k] = (np.load(r.bundle.file("platform_state").path), np.load(r.bundle.file("slc").path), md)
    ps0, s0, md0 = out["enu"]
    rec = {}
    for k in ("ecef", "geo"):
        ps, s, md = out[k]
        dp = float(np.max(np.abs(ps[:, 1:4] - ps0[:, 1:4])))
        dv = float(np.max(np.abs(ps[:, 4:7] - ps0[:, 4:7])))
        ds = float(np.linalg.norm(s.astype(complex) - s0) / np.linalg.norm(s0.astype(complex)))
        rec[k] = {"pos_m": dp, "vel_mps": dv, "slc_rel": ds, "frame_in": md["platform"].get("frame_in")}
        assert md["platform"]["frame_in"] == ("ecef" if k == "ecef" else "geodetic")
    record("external_frames", "three_frames", rec)
    for k, v in rec.items():
        assert v["pos_m"] <= 1e-8 and v["vel_mps"] <= 1e-6 and v["slc_rel"] <= 1e-5, rec
    assert "frame_in" not in md0["platform"]                # the ENU file without frame keeps the P1-5 metadata
