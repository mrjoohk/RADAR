"""UF-09-08 run_raytracing_benchmark on a small scene: the record, the merge of backends and the failure rule (REQ-036)."""
import json

import numpy as np
import pytest

import radarsim.runner.raytracing_benchmark as rb
from radarsim.errors import BackendError, RadarSimError
from radarsim.scenarios import box_building, ground0, mesh_config, rough_sigma0, rough_spm


def _config(**raytracing):
    b = box_building("b", (0.0, 0.0), (4.0, 3.0), 3.0, rough_spm({"name": "concrete"}), rough_sigma0(-15.0),
                     rough_sigma0(-20.0))
    return mesh_config([ground0((8.0, 12.0)), b], {"max_order": 2, "ray_spacing_lambda": 2.0, **raytracing},
                       polarization="HH", products=("slc",), grid_cells=(40, 10))


def test_record_merges_backends_and_survives_a_failed_run(tmp_path, monkeypatch):
    """The CPU record has every field of the contract; a machine without a GPU records a skip and keeps the CPU entry; a
    failing run raises and leaves the file as it was."""
    path = rb.run_raytracing_benchmark(_config(), tmp_path, ("cpu",), work_dir=tmp_path / "w")
    cpu = json.loads(path.read_text(encoding="utf-8"))["backends"]["cpu"]
    assert cpu["backend_used"] == "cpu" and cpu["hardware"] and cpu["bvh_build_s"] > 0 and cpu["peak_host_mem_b"] > 0
    assert set(cpu["stage_s"]) == {"scene", "visibility", "paths", "raw", "bp", "total"}
    assert sum(cpu["rays_by_order"].values()) > 0 and cpu["n_equivalents"]["2"] > 0 and len(cpu["slc_sha256"]) == 64
    monkeypatch.setattr(rb, "probe_gpu", lambda: False)
    rb.run_raytracing_benchmark(_config(), tmp_path, ("gpu",), reference_block_deg=0.1, work_dir=tmp_path / "w2")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["backends"] == {"cpu": cpu, "gpu": {"skipped": "no CUDA device"}} and data["block_vs_reference"] is None
    before = path.read_bytes()
    with pytest.raises(RadarSimError, match="max_order"):
        rb.run_raytracing_benchmark(_config(max_order=7), tmp_path, ("cpu",), work_dir=tmp_path / "w3")
    with pytest.raises(BackendError, match="unknown backend"):
        rb.run_raytracing_benchmark(_config(), tmp_path, ("tpu",), work_dir=tmp_path / "w4")
    assert path.read_bytes() == before


def test_reference_block_difference_is_recorded_on_the_gpu(tmp_path):
    """reference_block_deg adds a finer-block GPU run and its SLC difference."""
    if not rb.probe_gpu():
        pytest.skip("no CUDA device")
    path = rb.run_raytracing_benchmark(_config(), tmp_path, ("gpu",), reference_block_deg=0.1, work_dir=tmp_path / "w")
    data = json.loads(path.read_text(encoding="utf-8"))
    d = data["block_vs_reference"]
    assert data["backends"]["gpu"]["backend_used"] == "gpu" and data["backends"]["gpu"]["peak_device_mem_b"] > 0
    assert d["block_deg"] > d["reference_block_deg"] == 0.1 and -400.0 < d["diff_energy_db"] < 0.0


def test_slc_difference_in_db():
    """10 log10 of the error energy over the reference energy; identical images give -400."""
    ref = np.ones((3, 4), np.complex64)
    assert rb.slc_difference_db(ref, ref) == -400.0
    assert abs(rb.slc_difference_db(ref * 1.1, ref) + 20.0) < 1e-4


def test_geo_record_name_and_fields(tmp_path):
    """P1-4: record_name and geo_fields write p1_geo_georeg0.json with the geo stage times, the sub-scatterer and
    triangle counts and the truth-map time; the URBAN0 record name is unchanged by default."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p14_support import geo_config, small_geo
    from radarsim.scenarios import grid_cells_for
    (tmp_path / "in").mkdir()
    cfg = geo_config(small_geo(tmp_path / "in", size=(40.0, 40.0)), aperture_fraction=0.25, h0=40.0,
                     products=("slc", "truth_maps"), grid_cells=grid_cells_for(25.0, 25.0, 0.25))
    path = rb.run_raytracing_benchmark(cfg, tmp_path, ("cpu",), work_dir=tmp_path / "w", record_name=rb.GEO_RESULT_NAME,
                                       geo_fields=True)
    assert path.name == "p1_geo_georeg0.json" and not (tmp_path / rb.RESULT_NAME).exists()
    cpu = json.loads(path.read_text(encoding="utf-8"))["backends"]["cpu"]
    assert set(cpu["geo_s"]) == {"read", "terrain", "buildings"} and all(v >= 0 for v in cpu["geo_s"].values())
    assert cpu["truth_maps_s"] > 0 and cpu["stage_s"]["geo"] > 0 and cpu["n_buildings"] == 1
    assert cpu["n_subscatterers"] > 0 and cpu["n_triangles"] > 0 and cpu["peak_host_mem_b"] > 0
