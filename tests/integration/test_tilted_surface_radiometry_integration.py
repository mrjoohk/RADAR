"""REQ-014 / UF-03-05..08, UF-08-12, UF-08-20, UF-09-05: tilted faces, back-facing faces, P0 regression."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p1_support import EVIDENCE, backend, metrics, product_sha, record, run, tilted_face  # noqa: E402

from radarsim.errors import SceneError  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import geom0_config, resolution_units  # noqa: E402


@pytest.mark.slow
def test_tilted_face_beta0_follows_projection(tmp_path):
    """Given σ⁰ = −10 dB faces (horizontal, +20° towards the radar, −20° away), density 40, noise off, X × GEOM0,
    When the faces are imaged and projected onto the grid (3 resolution units inside), Then each face's β⁰ mean
    is σ⁰/|n̂·n̂_sp| ± 0.5 dB and the single-look intensity fits an exponential (K-S p ≥ 0.05, ≥ 10⁴ cells).

    Density 40 (Q-22): a finite random-phasor sum has ENL ≈ 1/(1 + 1/N_eff), N_eff ≈ 3.2·density here, so
    density 10 gives ENL ≈ 0.97, which a K-S test on 10⁴ cells resolves; density 40 gives ≈ 0.99."""
    frac = 0.5
    slant, gr, az = resolution_units("X", frac)
    half_az = 60 * az
    faces = []
    for tid, deg, yc in (("flat", 0.0, 0.0), ("fore20", 20.0, -55.0), ("back20", -20.0, 55.0)):
        loc = np.radians(45.0 - deg)
        half_rg = 0.5 * 112 * gr * np.sin(np.radians(45.0)) / np.sin(loc)       # 112 ground units in the image
        faces.append(tilted_face(tid, deg, half_az, half_rg, center=(0.0, yc, 0.0), density=40))
    cfg = geom0_config("X", targets=faces, aperture_fraction=frac, grid_cells=(180 / gr * 1.0, 2 * half_az / az + 12),
                       products=("slc", "beta0_db"), extra={"run": {"backend": backend()}})
    res, ch = run(cfg, tmp_path / "run", {"metrics": ["face_radiometry"]})
    m = metrics(res)
    record("tilted_surface", "beta0_per_face", {"faces": m["faces"], "skipped": m["skipped"]})
    assert set(m["faces"]) == {"flat", "fore20", "back20"}, m["skipped"]
    for tid, f in m["faces"].items():
        assert f["n_cells"] >= 10_000, (tid, f)
        assert abs(f["beta0_mean_db"] - f["predicted_beta0_db"]) <= 0.5, (tid, f)
        assert f["ks_p"] >= 0.05, (tid, f)
    # the predictions themselves follow the local incidence: +20° is brighter, −20° darker than flat
    p = {k: v["predicted_beta0_db"] for k, v in m["faces"].items()}
    assert p["fore20"] - p["flat"] == pytest.approx(10 * np.log10(np.sin(np.radians(45)) / np.sin(np.radians(25))),
                                                    abs=0.1)
    assert p["back20"] < p["flat"]


def test_backfacing_face_leaves_raw_bit_identical(tmp_path):
    """Given a face whose normal points away from the radar for every pulse, last in the target list and inside
    the other targets' range and azimuth extent (P1-D3), When raw and SLC are formed, Then they are bit-identical
    to the scene without that face."""
    base = [{"id": "s", "kind": "surface", "polygon_m": [[-20.0, -20.0], [20.0, -20.0], [20.0, 20.0], [-20.0, 20.0]],
             "sigma0_db": -10.0, "density": 10},
            {"id": "p", "kind": "point", "position_m": [3.0, -4.0, 0.0], "sigma_m2": 5.0}]
    back = tilted_face("back", -60.0, 5.0, 5.0)                    # normal (0, −sin 60°, cos 60°): n·LOS < 0
    cfgs = [geom0_config("X", targets=base, grid_cells=(130, 24), products=("raw", "slc"), seed=4),
            geom0_config("X", targets=base + [back], grid_cells=(130, 24), products=("raw", "slc"), seed=4)]
    from radarsim.config import validate_config
    d0, d1 = (validate_config(c).derived for c in cfgs)
    assert (d0.n_pulses, d0.n_fast, d0.t_win_s) == (d1.n_pulses, d1.n_fast, d1.t_win_s)
    sha = [product_sha(run_scenario(c, output_dir=tmp_path / f"r{i}", options={"backend": "cpu"}))
           for i, c in enumerate(cfgs)]
    record("tilted_surface", "backfacing_face_bit_identity", {"without": sha[0], "with": sha[1]})
    assert sha[0]["raw"] == sha[1]["raw"] and sha[0]["slc"] == sha[1]["slc"]


def test_p0_configs_match_recorded_hashes(tmp_path):
    """Given the P0 reference configs (no P1 keys), When run_scenario runs, Then raw/slc/beta0/sigma0 sha256 equal
    the hashes recorded before any P1-3 change (evidence_pack/p1_speckle/p0_regression_hashes_20261205.json)."""
    sys.path.insert(0, str(EVIDENCE))
    from record_p0_regression_hashes import P0_REGRESSION_CONFIGS
    ref = json.loads((EVIDENCE / "p0_regression_hashes_20261205.json").read_text(encoding="utf-8"))
    now = {name: product_sha(run_scenario(make(), output_dir=tmp_path / name, options={"backend": "cpu"}))
           for name, make in P0_REGRESSION_CONFIGS.items()}
    record("tilted_surface", "p0_regression_hashes_rerun", now)
    assert now == ref


def test_non_planar_face_rejected_without_products(tmp_path):
    """Given a polygon with one vertex more than 1 mm off the plane, When the scene is built, Then
    SceneError("non-planar polygon") is raised and no product is written."""
    face = tilted_face("w", 20.0, 5.0, 5.0)
    face["polygon_m"][0][2] += 0.004
    out = tmp_path / "run"
    with pytest.raises(SceneError) as ei:
        run_scenario(geom0_config("X", targets=[face], grid_cells=(40, 10)), output_dir=out,
                     options={"backend": "cpu"})
    assert ei.value.detail == "non-planar polygon"
    assert not out.exists() or not any(out.iterdir())
