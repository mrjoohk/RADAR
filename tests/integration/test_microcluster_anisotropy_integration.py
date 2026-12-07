"""REQ-019 / UF-03-10, UF-08-12, UF-08-19, UF-08-23, UF-08-24: micro-cluster scatterers."""
import copy
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p1_support import backend, metrics, pair, record, rect, run  # noqa: E402

from radarsim.scenarios import geom0_config, insar_pair_configs, resolution_units  # noqa: E402

FRAC = 0.5


def _half_looks(width_frac=0.5, overlap=0.0, frac=FRAC):
    """Two equal sub-apertures inside the processed aperture Ψ: width width_frac·Ψ, centre spacing
    (1 − overlap)·width, symmetric about broadside."""
    from radarsim.config import validate_config
    psi = validate_config(geom0_config("X", aperture_fraction=frac)).derived.processed_aperture_rad
    w = width_frac * psi
    d = (1 - overlap) * w
    return [{"center_deg": math.degrees(-d / 2), "width_deg": math.degrees(w)},
            {"center_deg": math.degrees(d / 2), "width_deg": math.degrees(w)}]


def _cluster_scene(size_m, n_az=16, n_rg=64, sp_az=16, sp_rg=10, frac=FRAC):
    cfg = geom0_config("X", aperture_fraction=frac, grid_cells=(n_rg * sp_rg + 12, n_az * sp_az + 12),
                       products=("slc", "slc_subaperture"),
                       extra={"run": {"backend": backend()}, "processing": {"subaperture": _half_looks(frac=frac)}})
    g = cfg["grid"]
    ox, oy = g["origin_m"]
    dx, dy = g["spacing_m"]
    nx, ny = g["size"]
    i0, j0 = (nx - 1 - (n_az - 1) * 2 * sp_az) // 2, (ny - 1 - (n_rg - 1) * 2 * sp_rg) // 2
    tg = [{"id": f"c{i}_{j}", "kind": "point", "sigma_m2": 1.0,
           "position_m": [ox + (i0 + 2 * sp_az * i) * dx, oy + (j0 + 2 * sp_rg * j) * dy, 0.0],
           "microstructure": {"m": 16, "size_m": list(size_m)}}
          for i in range(n_az) for j in range(n_rg)]
    cfg["scene"]["targets"] = tg
    return cfg


@pytest.mark.slow
def test_isolated_cluster_aspect_coherence(tmp_path):
    """Given ≥ 1000 isolated micro-cluster targets (m = 16, azimuth size D = 1 m, other axes 0, ≥ 8 resolution
    units apart), noise off, When the peak values of two adjacent sub-apertures (centre spacing = width) are
    correlated, Then |γ| is the box characteristic-function prediction (≈ 0.7) ± 0.05; with D = 0, |γ| ≥ 0.99."""
    out = {}
    # aperture fraction 0.5: ρ_az ≈ 1.13 m, so D = 1 m is inside the point limit max(ρ_r, ρ_az) (P1-D2, Q-22)
    for name, size in (("D1m", (1.0, 0.0, 0.0)), ("D0", (0.0, 0.0, 0.0))):
        res, ch = run(_cluster_scene(size), tmp_path / name,
                      {"metrics": ["target_aspect"], "aspect_pair": (0, 1)})
        out[name] = metrics(res)["target_aspect"]
    record("microcluster", "isolated_cluster_aspect", out)
    t = out["D1m"]
    assert t["n_targets"] >= 1000
    assert 0.65 <= t["predicted"] <= 0.8
    assert abs(t["abs_gamma"] - t["predicted"]) <= 0.05, t
    assert out["D0"]["abs_gamma"] >= 0.99 and out["D0"]["predicted"] == pytest.approx(1.0)


def _flat_scene(az_cells=142, **target_extra):
    _s, gr, az = resolution_units("X", FRAC)
    hx, hy = az_cells * az / 2, 142 * gr / 2
    return geom0_config("X", targets=[rect("s", -hx, hx, -hy, hy, **target_extra)], aperture_fraction=FRAC,
                        grid_cells=(146, az_cells + 4), grid_oversample=2.2, products=("slc",),
                        extra={"run": {"backend": backend()}, "scene": {"seed": 7}})


@pytest.mark.slow
def test_height_spread_volume_decorrelation(tmp_path):
    """Given a flat surface of micro-clusters with height spread D_n = 0.3 m, B⊥ = 110 m, noise off, When |γ| of
    the two passes is estimated, Then |γ| is γ_geo·|sinc(k_z D_n/2)| (≈ 0.75 × 0.73 = 0.55) ± 0.05."""
    base = _flat_scene(microstructure={"m": 4, "size_m": [0.0, 0.0, 0.3]})
    a, b = insar_pair_configs(base, 110.0, scene_seed=7)
    r = pair(a, b, tmp_path, ["s"])["regions"]["s"]
    record("microcluster", "height_spread_volume", r)
    assert r["n_cells"] >= 10_000
    assert r["predicted"]["total"] == pytest.approx(0.75 * 0.728, abs=0.01)
    assert abs(r["abs_gamma"] - r["predicted"]["total"]) <= 0.05, r


@pytest.mark.slow
def test_flat_microcluster_keeps_second_order_statistics(tmp_path):
    """Given the same flat surface with and without height-free micro-clusters (same density), When the |γ| of two
    sub-aperture looks (overlap 0.5) and the mean β⁰ are compared, Then |γ| differs by ≤ 0.03 and β⁰ by ≤ 0.2 dB."""
    looks = _half_looks(width_frac=0.6, overlap=0.5)
    out = {}
    for name, extra in (("plain", {}), ("cluster", {"microstructure": {"m": 4, "size_m": [0.1, 0.1, 0.0]}})):
        cfg = _flat_scene(az_cells=200, **extra)        # sub-look cells are 1/0.6 coarser in azimuth
        cfg["processing"]["subaperture"] = looks
        cfg["output"]["products"] = ["slc", "slc_subaperture", "beta0_db"]
        res, _ch = run(cfg, tmp_path / name, {"metrics": ["speckle", "face_radiometry"], "subaperture_pairs": [(0, 1)],
                                              "multilook": [0, 1], "autocov_lags_res": [(0, 0)]})
        m = metrics(res)
        out[name] = {"coherence": m["speckle"]["subaperture_coherence"][0], "face": m["faces"]["s"]}
    record("microcluster", "flat_cluster_second_order", out)
    g = [out[k]["coherence"]["abs_gamma"] for k in ("plain", "cluster")]
    b = [out[k]["face"]["beta0_mean_db"] for k in ("plain", "cluster")]
    assert out["plain"]["coherence"]["n_cells"] >= 10_000
    assert abs(g[0] - g[1]) <= 0.03, out
    assert abs(b[0] - b[1]) <= 0.2, out
