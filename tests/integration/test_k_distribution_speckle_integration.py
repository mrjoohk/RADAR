"""REQ-016 / UF-03-09, UF-08-12, UF-08-21: gamma texture on sub-scatterer σ gives K-distributed intensity."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p1_support import backend, metrics, record, rect, run  # noqa: E402

from radarsim.scenarios import geom0_config, resolution_units  # noqa: E402

N_PATCH = (70, 72)          # azimuth x range patches per face: ~5000 (> 2000 minimum per scene)


SEEDS = (3, 4, 5, 6)        # ν̂ pools these scenes (Q-23); K-S and β⁰ use the first


def _pooled_nu_hat(tex: list) -> tuple:
    """ν̂ = 1/(M2/(2·M1²) − 1) from per-scene ⟨I⟩, ⟨I²⟩ pooled as Σn·m / Σn."""
    n = sum(t["n_patches"] for t in tex)
    m1 = sum(t["n_patches"] * t["mean_intensity"] for t in tex) / n
    m2 = sum(t["n_patches"] * t["mean_intensity_sq"] for t in tex) / n
    return 1.0 / (m2 / (2.0 * m1 * m1) - 1.0), n


@pytest.mark.slow
def test_textured_surface_intensity_is_k_distributed(tmp_path):
    """Given σ⁰ = −10 dB flat faces with gamma texture ν ∈ {1, 4}, patch_m ≥ 4·ρ_az, density 40 (Q-22), noise off,
    When one single-look intensity per patch centre is collected (≥ 2000 patches per scene), Then the K(ν,
    σ⁰-equivalent mean) fit of scene seed 3 has K-S p ≥ 0.05, ν̂ = 1/(⟨I²⟩/(2⟨I⟩²) − 1) pooled over the patches of
    four independent scenes (seeds 3–6, ~2·10⁴ patches, Q-23) is within ±25 % of ν and the seed-3 face β⁰ mean is the
    untextured prediction ± 0.5 dB.

    Pooling: with ~4900 patches the ν̂ sampling sd at ν = 4 is ~0.5, so the ±25 % band missed in ~5–10 % of seeds
    with no chain defect (F-1, evidence_pack/p1_speckle/texture/README.md); four scenes halve the sd.

    Windows: REQ-016 leaves them open; Hamming in range and azimuth keeps the PSF sidelobes of bright neighbour
    patches out of a dark patch centre (with uniform windows ~5 % of the PSF energy lies beyond ±2.25 resolution
    units and fills the lower tail at ν = 1; evidence_pack/p1_speckle/texture/README.md)."""
    _s, gr, az = resolution_units("X", 1.0)
    L = 4.5 * az
    wx, wy = N_PATCH[0] * L, N_PATCH[1] * L
    out = {}
    for nu in (1, 4):       # one face per scene: at density 40 each face holds ~9.2e6 of the 10⁷ scene limit
        out[nu] = {"texture": [], "face": None, "skipped": []}
        for seed in SEEDS:
            tg = [rect(f"nu{nu}", -wx / 2, wx / 2, -wy / 2, wy / 2, density=40,
                       texture={"model": "gamma", "nu": float(nu), "patch_m": L})]
            cfg = geom0_config("X", targets=tg, aperture_fraction=1.0, grid_cells=((wy + 20) / gr, wx / az + 12),
                               products=("slc", "beta0_db"), seed=seed, range_window="hamming",
                               az_window="hamming", extra={"run": {"backend": backend()}})
            res, _ch = run(cfg, tmp_path / f"nu{nu}_s{seed}", {"metrics": ["texture", "face_radiometry"]})
            m = metrics(res)
            out[nu]["texture"].append(dict(m["texture"][f"nu{nu}"], seed=seed))
            out[nu]["skipped"] += m["skipped"]
            if out[nu]["face"] is None:
                out[nu]["face"] = m["faces"][f"nu{nu}"]
        out[nu]["nu_hat_pooled"], out[nu]["n_pooled"] = _pooled_nu_hat(out[nu]["texture"])
    record("texture", "k_distribution_fit", {"patch_m": L, "density": 40, "seeds": list(SEEDS),
                                             "texture": {f"nu{k}": v["texture"] for k, v in out.items()},
                                             "nu_hat_pooled": {f"nu{k}": v["nu_hat_pooled"] for k, v in out.items()},
                                             "n_pooled": {f"nu{k}": v["n_pooled"] for k, v in out.items()},
                                             "faces": {f"nu{k}": v["face"] for k, v in out.items()},
                                             "skipped": {f"nu{k}": v["skipped"] for k, v in out.items()}})
    for nu in (1, 4):
        tex = out[nu]["texture"]
        f = out[nu]["face"]
        assert all(t["n_patches"] >= 2000 for t in tex), tex
        assert tex[0]["ks_p"] >= 0.05, (nu, tex[0])
        assert abs(out[nu]["nu_hat_pooled"] - nu) <= 0.25 * nu, (nu, out[nu]["nu_hat_pooled"], tex)
        assert abs(f["beta0_mean_db"] - f["predicted_beta0_db"]) <= 0.5, (nu, f)
