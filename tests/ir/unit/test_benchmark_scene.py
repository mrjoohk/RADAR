"""REQ-019 reference scene (Q-06 proposal) and the hardware record of benchmark.json."""
from __future__ import annotations

import numpy as np
import pytest

from irsim.config.validate import validate_ir_config
from irsim.errors import IrRunLog
from irsim.scenarios import BENCH_BOX_M, BENCH_SLAB20, benchmark_config, write_benchmark_obj
from irsim.scene.assembly import assemble_scene

WEATHER = "evidence_pack/ir/atmosphere_sources/weather_20260604_20260614.csv"


def test_benchmark_obj_counts_closed_outward_boxes(tmp_path):
    """Given 2000 requested triangles, the OBJ holds whole boxes (972 triangles each) totalling ≥ 2000, every box
    is closed with outward normals (its signed volume is the box volume)."""
    n = write_benchmark_obj(tmp_path / "b.obj", 2000)
    assert n == 3 * 972
    v, f = [], []
    for line in (tmp_path / "b.obj").read_text(encoding="utf-8").splitlines():
        if line.startswith("v "):
            v.append([float(x) for x in line.split()[1:]])
        elif line.startswith("f "):
            f.append([int(x) - 1 for x in line.split()[1:]])
    v, f = np.array(v), np.array(f)
    assert len(f) == n
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    vol = np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0
    assert vol == pytest.approx(3 * np.prod(BENCH_BOX_M), rel=1e-9)


def test_benchmark_config_matches_the_q06_proposal(tmp_path):
    """Given the default scene, P0 and P1 configs validate with 640 × 512, s = 4, 201 spectral points and
    ≥ 1e5 triangles; P1 adds a 48 h spin-up and 24 hourly frames with fixed geometry and needs a weather path."""
    p0 = validate_ir_config(benchmark_config(tmp_path / "p0", "P0"))
    assert p0.phase == "P0" and p0.get("sensor.supersample") == 4 and p0.get("sensor.spectral.n_lambda") == 201
    assert (p0.get("sensor.fpa.nx"), p0.get("sensor.fpa.ny")) == (640, 512)
    mesh, _, _ = assemble_scene(p0, IrRunLog())
    assert mesh.n_faces >= 100_000
    p1 = validate_ir_config(benchmark_config(tmp_path / "p1", "P1", WEATHER, box_material="concrete_pavement"))
    assert p1.phase == "P1" and len(p1.get("sensor.frame.times_utc")) == 24
    assert p1.get("sensor.frame.geometry") == "fixed" and p1.get("thermal.spinup_h") == 48 * 3600.0
    with pytest.raises(ValueError):
        benchmark_config(tmp_path / "x", "P1")


def test_benchmark_default_box_column_has_q06_twenty_nodes(tmp_path):
    """Given the default P1 scene, the boxes use bench_slab20 from a DB file next to the OBJ, and the node rule
    of the layer grid gives its column exactly 20 nodes (Q-06: 20 layers)."""
    from irsim.scene.materials import load_material_records
    from irsim.thermal.model import _layer_nodes

    cfg = validate_ir_config(benchmark_config(tmp_path, "P1", WEATHER))
    assert cfg.get("scene.objects")[0]["parts"]["body"]["material"] == BENCH_SLAB20
    rec = load_material_records(cfg.get("scene.materials_db"))[BENCH_SLAB20]
    layers = np.array([[x["thickness_m"], x["k_wmk"], x["rho_kgm3"], x["cp_jkgk"]]
                       for x in rec["thermal"]["layers"]])
    nodes = _layer_nodes(layers, 1.0)
    assert sum(nodes) - (len(nodes) - 1) == 20


def test_benchmark_verdict_checks_each_limited_stage_and_peak_memory():
    """REQ-019 verdict: pass only when every limited stage median and the peak RSS are within their limits; a
    limited but unmeasured value fails; no limits gives null."""
    from irsim.runner.run import judge_benchmark

    st = {"prepare": 500.0, "total": 1200.0}
    lim = {"prepare": 600.0, "peak_rss_bytes": 8 * 2 ** 30}
    assert judge_benchmark(st, 3 * 2 ** 30, lim) is True
    assert judge_benchmark(dict(st, prepare=601.0), 3 * 2 ** 30, lim) is False
    assert judge_benchmark(st, 9 * 2 ** 30, lim) is False
    assert judge_benchmark(st, None, lim) is False
    assert judge_benchmark(st, 3 * 2 ** 30, None) is None


def test_benchmark_hardware_record_names_cpu_cores_ram_and_gpu():
    """benchmark.json's hardware: CPU name, logical CPUs, RAM in bytes and, with a GPU, its name and memory."""
    from irsim.runner.run import _hardware

    hw = _hardware(lambda: False)
    assert hw["gpu"] is False and hw["logical_cpus"] >= 1 and hw["ram_bytes"] > 0
    assert isinstance(hw["cpu"], str) and hw["cpu"]
