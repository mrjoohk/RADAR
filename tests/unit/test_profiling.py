"""UF-09-04 profile_stage."""
import numpy as np
import pytest

from radarsim.runner import profile_stage
from radarsim.types import BackendHandle

CPU = BackendHandle("cpu", np)


def test_stage_record_fields_filled():
    recs = []
    out, rec = profile_stage("bp", lambda: np.ones(2_000_000).sum(), CPU, True, recs)
    assert out == 2_000_000.0 and recs == [rec]
    assert rec.stage == "bp" and rec.wall_s >= 0 and rec.peak_host_mem_b >= 16_000_000
    assert rec.peak_device_mem_b is None and rec.backend_used == "cpu" and rec.status == "ok"
    out2, rec2 = profile_stage("bp", lambda: 5, CPU, False)
    assert out2 == 5 and rec2 is None


def test_stage_record_on_exception():
    recs = []

    def bad():
        raise RuntimeError("stage failed")
    with pytest.raises(RuntimeError):
        profile_stage("raw", bad, CPU, True, recs)
    assert len(recs) == 1 and recs[0].status == "error" and recs[0].stage == "raw"


def test_peak_process_memory_is_measured():
    """REQ-024: the process peak working set is a real measurement (it was 0 on Windows before the fix)."""
    from radarsim.runner.core import _peak_rss
    a = np.ones(8_000_000)  # 64 MB held while measuring
    peak = _peak_rss()
    assert a.sum() == 8_000_000.0
    assert peak >= a.nbytes


def test_raytracing_stage_recorded_only_with_mesh(tmp_path):
    """P1-1 (UF-09-04): a run with a mesh target has a raytracing stage, a run without has none."""
    from radarsim.runner import run_scenario
    from radarsim.scenarios import box_building, geom0_config, mesh_config, rough_sigma0
    s = rough_sigma0(-10.0)
    small = mesh_config([box_building("b", (0.0, 0.0), (4.0, 3.0), 3.0, s, s, s)], {"max_order": 1}, products=("raw",))
    a = run_scenario(small, output_dir=tmp_path / "a", options={"backend": "cpu", "profile": True})
    b = run_scenario(geom0_config("X", products=("raw",)), output_dir=tmp_path / "b", options={"backend": "cpu", "profile": True})
    assert "raytracing" in {r.stage for r in a.stage_records} and "raytracing" not in {r.stage for r in b.stage_records}


def test_input_hash_includes_geo_files(tmp_path):
    """input_hash = SHA-256(config_hash || DEM sha256 || buildings sha256) for a geo run (no state vectors)."""
    import json
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p14_support import tiny_geo_run
    from radarsim.runner.core import input_hash
    r = tiny_geo_run(tmp_path, products=("slc", "truth_maps"))
    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    src = md["scene_geo"]["source"]
    assert r.input_hash == input_hash(md["config_hash"], None, (src["dem"]["sha256"], src["buildings"]["sha256"]))
    assert r.input_hash != md["config_hash"]
    assert "truth_maps" in {s.stage for s in r.stage_records}


def test_truth_maps_stage_only_when_requested(tmp_path):
    """A geo run without the truth_maps product has no truth_maps stage and no truth_maps metadata."""
    import json
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p14_support import tiny_geo_run
    r = tiny_geo_run(tmp_path, products=("slc",))
    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    assert "truth_maps" not in {s.stage for s in r.stage_records} and "truth_maps" not in md and "scene_geo" in md


def test_cleanup_removes_truth_and_subaperture_arrays(tmp_path):
    """3-Gate 2026-12-16: a failed run removes every array product it wrote, the five truth maps and slc_subaperture
    included, so a retry into the same folder is not refused."""
    import numpy as np
    from radarsim.products.metadata import ARRAY_NAMES
    from radarsim.runner.core import _cleanup_outputs
    for pre in (False, True):
        out = tmp_path / f"run_{pre}"
        out.mkdir()
        for n in ARRAY_NAMES:
            np.save(out / f"{n}.npy", np.zeros(2))
        (out / "metadata.json").write_text("{}", encoding="utf-8")
        _cleanup_outputs(out, None, pre)
        left = sorted(p.name for p in out.iterdir()) if out.exists() else []
        assert left == [] and out.exists() == pre, (pre, left)


def test_atmosphere_stage_recorded_only_with_atmosphere(tmp_path):
    """P2-2 (UF-09-04): profile runs record an atmosphere stage (summed UF-04-21/25 time) only with scene.atmosphere."""
    import sys
    from pathlib import Path
    from radarsim.runner import run_scenario
    from radarsim.scenarios import geom0_config
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import p22_support as s
    r = run_scenario(s.atm1_config("HH"), None, tmp_path / "a", {"backend": "cpu", "profile": True})
    st = {x.stage: x.wall_s for x in r.stage_records}
    assert "atmosphere" in st and st["atmosphere"] > 0.0
    r0 = run_scenario(geom0_config("X", grid_cells=(8, 8)), None, tmp_path / "b", {"backend": "cpu", "profile": True})
    assert "atmosphere" not in {x.stage for x in r0.stage_records}
