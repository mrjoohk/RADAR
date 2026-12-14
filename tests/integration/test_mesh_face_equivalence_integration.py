"""REQ-031: a rough building run equals the run of the same polygons given as P1-3 3D faces (shadow off)."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import record, scene_of  # noqa: E402

from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import box0_building, geom0_config, mesh_config  # noqa: E402


def _faces():
    """The BOX0 polygons in building order: walls by footprint edge, then the roof."""
    fp = box0_building()["footprint_m"]
    lo, hi = [p + [0.0] for p in fp], [p + [10.0] for p in fp]
    poly = [[lo[i], lo[(i + 1) % 4], hi[(i + 1) % 4], hi[i]] for i in range(4)] + [hi]
    return [{"id": f"f{k}", "kind": "surface", "polygon_m": p, "sigma0_db": -10.0, "density": 10} for k, p in enumerate(poly)]


def test_building_run_equals_p13_faces_run(tmp_path):
    """REQ-031: positions, phases, sigma and SLC are bit-identical; every sub-scatterer lies in its triangle."""
    kw = dict(aperture_fraction=0.25, grid_cells=(90, 20))
    a, b = mesh_config([box0_building()], {"max_order": 1, "shadow": False}, **kw), geom0_config("X", targets=_faces(), **kw)
    sa, mesh = scene_of(a)
    sb, _none = scene_of(b)
    for f in ("pos_m", "sigma_m2", "phase0_rad"):
        assert np.array_equal(getattr(sa, f), getattr(sb, f)), f
    sha = [json.loads(run_scenario(c, output_dir=tmp_path / n, options={"backend": "cpu"}).bundle.metadata_path.read_text(
        encoding="utf-8"))["products"]["slc"]["sha256"] for n, c in (("mesh", a), ("faces", b))]
    assert sha[0] == sha[1]
    v = mesh.vertices_m[mesh.triangles[sa.tri_id]]
    e1, e2, q = v[:, 1] - v[:, 0], v[:, 2] - v[:, 0], sa.pos_m - v[:, 0]
    n = np.cross(e1, e2)
    n2 = np.einsum("ij,ij->i", n, n)
    plane = np.abs(np.einsum("ij,ij->i", q, n)) / np.sqrt(n2)
    w1 = np.einsum("ij,ij->i", np.cross(q, e2), n) / n2
    w2 = np.einsum("ij,ij->i", np.cross(e1, q), n) / n2
    bary = np.stack([1 - w1 - w2, w1, w2])
    assert plane.max() <= 1e-9 and bary.min() >= -1e-12 and bary.max() <= 1 + 1e-12
    assert np.unique(sa.tri_id).size == 10
    record("mesh_input", "building_vs_faces", {"n_scatterers": sa.n, "slc_sha256": sha, "plane_max_m": plane.max(),
                                               "bary_min": bary.min(), "bary_max": bary.max()})
