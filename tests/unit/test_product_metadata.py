"""UF-07-01 .. UF-07-04 (IF-07 products and metadata)."""
import copy
import dataclasses
import hashlib
import json
import sys

import numpy as np
import pytest

from radarsim.errors import ProductError
from radarsim.products import build_model_assumptions, collect_metadata, validate_metadata, write_arrays
from radarsim.runner import last_trace, run_scenario
from radarsim.scenarios import geom0_config
from radarsim.trace import ExecutionTrace

FLAGS = {"mode": "truth", "noise_enabled": True, "range_window": {"kind": "hamming"},
         "range_compression": "matched_filter", "receiver_filter": {"kind": "ideal_nyquist", "rolloff": None},
         "synthesis_method": "impulse_fft", "synthesis_engine": "builtin", "processing_delay_model": "stop_and_go"}


@pytest.fixture(scope="module")
def full_run(tmp_path_factory):
    out = tmp_path_factory.mktemp("prod") / "run"
    cfg = geom0_config("X", grid_cells=(8, 8), noise=True, extra={"platform": {"n_pulses": 140}})
    res = run_scenario(cfg, output_dir=out)
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    return res, md, last_trace()


def test_assumptions_reflect_flags():
    tr = ExecutionTrace(flags=dict(FLAGS))
    a = build_model_assumptions(tr)
    assert a["noise"].startswith("thermal noise") and a["range_window"] == "hamming"
    assert a["range_compression"].startswith("matched filter") and a["processing_delay_model"] == "stop_and_go"
    assert list(a) == sorted(a)
    tr2 = ExecutionTrace(flags=dict(FLAGS, noise_enabled=False, mode="fast", range_compression="ideal_sinc",
                                    receiver_filter={"kind": "raised_cosine", "rolloff": 0.1}))
    b = build_model_assumptions(tr2)
    assert b["noise"] == "noise disabled" and b["mode"].startswith("fast") and "raised_cosine" in b["receiver_filter"]
    missing = dict(FLAGS)
    del missing["synthesis_engine"]
    with pytest.raises(ProductError) as ei:
        build_model_assumptions(ExecutionTrace(flags=missing))
    assert "synthesis_engine" in ei.value.detail


def test_assumptions_exclude_unexecuted_modules():
    tr = ExecutionTrace(flags=dict(FLAGS))
    tr.record("A", ("antenna_pattern: sinc^2",))
    tr.declared_assumptions["B"] = ("never_run: should not appear",)
    a = build_model_assumptions(tr)
    assert a["antenna_pattern"] == "sinc^2" and "never_run" not in a
    tr.record("C", ("antenna_pattern: something else",))
    with pytest.raises(ProductError) as ei:
        build_model_assumptions(tr)
    assert "conflicting assumption" in ei.value.detail


def test_metadata_fields_present_for_full_run(full_run):
    res, md, tr = full_run
    for key in ("radar", "platform", "fast_time", "receiver_filter", "synthesis", "noise", "range_compression",
                "imaging", "calibration", "geo", "model_assumptions", "scene_truth", "products", "warnings",
                "config_hash", "input_hash", "seed", "backend_used", "code_version", "mode"):
        assert key in md, key
    assert md["synthesis"]["method"] == "impulse_fft" and md["noise"]["enabled"] is True
    assert md["fast_time"]["t0_s"] > 0 and md["platform"]["n_pulses"] == 140
    assert set(md["products"]) == {"raw", "slc", "beta0_db", "sigma0_db"}
    ps = np.load(res.bundle.output_dir / md["platform"]["file"])
    assert ps.shape == (140, 7)  # t_k, position, velocity per pulse in a referenced file (not inline)
    assert md["model_assumptions"]["synthesis_method"] == "impulse_fft"
    assert "raw_delay" in md["model_assumptions"] and "antenna_pattern" in md["model_assumptions"]


def test_metadata_rejects_non_finite(full_run):
    res, md, tr = full_run
    bad = copy.deepcopy(md)
    bad["noise"]["power_per_sample_w"] = float("nan")
    from radarsim.products.metadata import _check_finite
    with pytest.raises(ProductError) as ei:
        _check_finite(bad)
    assert "$.noise.power_per_sample_w" in ei.value.detail
    from radarsim.products.metadata import _jsonable
    with pytest.raises(ProductError):
        _jsonable(np.zeros(20_000))  # large arrays must be file references


def test_schema_accepts_valid_metadata(full_run):
    res, md, tr = full_run
    assert validate_metadata(md) is True


def test_schema_reports_first_error_path(full_run, tmp_path):
    res, md, tr = full_run
    bad = copy.deepcopy(md)
    del bad["radar"]
    bad["mode"] = "turbo"
    with pytest.raises(ProductError) as ei:
        validate_metadata(bad)
    assert "2 error(s)" in ei.value.detail and "$.mode" in ei.value.detail
    extra = dict(md, unexpected_field=1)
    with pytest.raises(ProductError) as ei:
        validate_metadata(extra)
    assert "unexpected_field" in ei.value.detail
    with pytest.raises(ProductError):
        validate_metadata({})
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    with pytest.raises(ProductError) as ei:
        validate_metadata(md, tmp_path / "broken.json")
    assert "schema unreadable" in ei.value.detail


def test_write_arrays_atomic_and_hashed(tmp_path):
    a = np.arange(12, dtype=np.float32).reshape(3, 4)
    files = write_arrays({"sigma0_db": a, "slc": (a + 1j).astype(np.complex64)}, tmp_path)
    assert [f.name for f in files] == ["sigma0_db", "slc"]
    for f in files:
        assert f.sha256 == hashlib.sha256(f.path.read_bytes()).hexdigest()
    assert files[1].dtype == "complex64" and files[1].shape == (3, 4)
    assert not list((tmp_path / ".partial").glob("*"))


def test_write_arrays_no_overwrite(tmp_path):
    write_arrays({"slc": np.zeros((2, 2), np.complex64)}, tmp_path)
    with pytest.raises(ProductError) as ei:
        write_arrays({"slc": np.ones((2, 2), np.complex64)}, tmp_path)
    assert "output exists" in ei.value.detail
    assert np.all(np.load(tmp_path / "slc.npy") == 0)


def test_write_arrays_cleanup_on_failure(tmp_path, monkeypatch):
    with pytest.raises(ProductError):
        write_arrays({"slc": np.zeros((2, 2), np.complex64), "bogus": np.zeros(2)}, tmp_path)
    assert not (tmp_path / "slc.npy").exists()
    monkeypatch.setitem(sys.modules, "h5py", None)  # h5py absent, whether or not it is installed
    with pytest.raises(ProductError) as ei:
        write_arrays({"slc": np.zeros((2, 2), np.complex64)}, tmp_path / "h", "hdf5")
    assert "h5py not installed" in ei.value.detail


def test_schema_reports_type_range_and_pattern_violations(tmp_path):
    schema = {"type": "object", "required": ["n", "h", "x", "s"],
              "properties": {"n": {"type": "integer", "minimum": 2, "maximum": 4},
                             "h": {"type": "string", "pattern": "^[0-9a-f]{4}$"},
                             "x": {"type": "number", "maximum": 1.0},
                             "s": {"type": "string"}}}
    path = tmp_path / "s.json"
    path.write_text(json.dumps(schema), encoding="utf-8")
    assert validate_metadata({"n": 3, "h": "beef", "x": 0.5, "s": "ok"}, path) is True
    with pytest.raises(ProductError) as ei:
        validate_metadata({"n": 9, "h": "BEEF", "x": 2.0, "s": 5}, path)
    d = ei.value.detail
    assert "4 error(s)" in d and "$.h" in d  # errors sorted by path; first reported path is $.h


def test_metadata_records_range_gain_without_imaging(tmp_path):
    cfg = geom0_config("X", grid_cells=(8, 8), extra={"output": {"products": ["raw"]}})
    res = run_scenario(cfg, output_dir=tmp_path / "raw_only")
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    assert [f.name for f in res.bundle.files] == ["raw", "platform_state"]
    rc = md["range_compression"]
    assert rc["peak_gain"] > 0 and rc["noise_gain"] > 0 and rc["convention"] == "matched_filter_fft_rx"


def test_write_arrays_rejects_unknown_format(tmp_path):
    with pytest.raises(ProductError) as ei:
        write_arrays({"slc": np.zeros((2, 2), np.complex64)}, tmp_path / "z", "zarr")
    assert "unknown format" in ei.value.detail
    assert not (tmp_path / "z" / "slc.npy").exists()


# ---------------------------------------------------------------- P1-3 (2026-12-05)
P1_FLAGS = {"density_rule": ["slant_cell"],
            "texture": [{"target": "s", "nu": 4.0, "patch_m": 10.0}],
            "microstructure": [{"target": "p", "m": 16, "size_m": [1.0, 0.0, 0.0], "axes": "enu"}],
            "epoch": {"sigma_m": [0.0, 0.0, 0.003], "seed": 5, "targets": ["s"]},
            "subaperture": [{"center_rad": -0.001, "width_rad": 0.002}, {"center_rad": 0.001, "width_rad": 0.002}]}


def test_model_assumptions_include_p1_flags():
    p0 = build_model_assumptions(ExecutionTrace(flags=dict(FLAGS)))
    a = build_model_assumptions(ExecutionTrace(flags={**FLAGS, **P1_FLAGS}))
    new = set(a) - set(p0)
    assert new == {"scene_density_rule", "speckle_texture", "scatterer_microstructure", "epoch_displacement",
                   "subaperture_looks"}
    assert "K-distributed" in a["speckle_texture"] and "nu=4" in a["speckle_texture"]
    assert "slant cell" in a["scene_density_rule"] and "m=16" in a["scatterer_microstructure"]
    assert "epoch stream" in a["epoch_displacement"] and a["subaperture_looks"].startswith("2 sub-apertures")
    assert all(a[k] == p0[k] for k in p0) and list(a) == sorted(a)
    # only the flags that ran produce sentences
    b = build_model_assumptions(ExecutionTrace(flags={**FLAGS, "subaperture": P1_FLAGS["subaperture"]}))
    assert set(b) - set(p0) == {"subaperture_looks"}


def test_metadata_records_p1_scene_fields(full_run, tmp_path):
    _res, md0, _tr = full_run
    for key in ("scene_seed", "epoch", "subapertures"):
        assert key not in md0
    assert all(set(r) <= {"id", "kind", "index", "nominal_pos_m", "sigma_m2", "sigma0_db", "polygon_m", "pattern"}
               for r in md0["scene_truth"])
    face = {"id": "s", "kind": "surface", "sigma0_db": -10.0, "density": 10,
            "polygon_m": [[-4.0, -4.0, 0.5], [4.0, -4.0, 0.5], [4.0, 4.0, -0.5], [-4.0, 4.0, -0.5]],
            "texture": {"model": "gamma", "nu": 4.0, "patch_m": 2.0}}
    cfg = geom0_config("X", grid_cells=(20, 8), targets=[face], products=("slc", "slc_subaperture"),
                       extra={"platform": {"n_pulses": 140},
                              "scene": {"seed": 11, "epoch": {"sigma_m": [0.0, 0.0, 0.001], "seed": 5}},
                              "processing": {"subaperture": [{"center_deg": -0.05, "width_deg": 0.1},
                                                             {"center_deg": 0.05, "width_deg": 0.1}]}})
    res = run_scenario(cfg, output_dir=tmp_path / "p1")
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    assert validate_metadata(md)
    assert md["scene_seed"] == 11
    assert md["epoch"] == {"seed": 5, "sigma_m": [0.0, 0.0, 0.001], "targets": None}
    assert len(md["subapertures"]) == 2 and md["subapertures"][0]["width_rad"] == pytest.approx(np.radians(0.1))
    ny, nx = md["products"]["slc"]["shape"]
    assert md["products"]["slc_subaperture"]["shape"] == [2, ny, nx]
    assert md["products"]["slc_subaperture"]["dtype"] == "complex64"
    rec = md["scene_truth"][0]
    assert rec["density_rule"] == "slant_cell" and rec["n_points"] == rec["index"][1] - rec["index"][0]
    assert rec["texture"]["nu"] == 4.0 and rec["texture"]["n_patches"] == [4, 5]   # tilted side 8.06 m
    assert rec["epoch_sigma_m"] == [0.0, 0.0, 0.001] and len(rec["normal"]) == 3 and rec["pattern"] == "face:s"
    for key in ("scene_density_rule", "speckle_texture", "epoch_displacement", "subaperture_looks"):
        assert key in md["model_assumptions"]


@pytest.mark.parametrize("fmt", ["npy", "hdf5"])
def test_write_arrays_accepts_slc_subaperture(tmp_path, fmt):
    a = (np.arange(2 * 3 * 4, dtype=np.float32).reshape(2, 3, 4) * (1 + 1j)).astype(np.complex64)
    files = write_arrays({"slc_subaperture": a}, tmp_path, fmt)
    f = files[0]
    assert f.name == "slc_subaperture" and f.shape == (2, 3, 4) and f.dtype == "complex64"
    from radarsim.products import load_product_array
    back = load_product_array(tmp_path, {"file": f.path.name, **({"dataset": f.name} if fmt == "hdf5" else {})})
    assert np.array_equal(np.asarray(back), a)
    if fmt == "npy":
        assert f.sha256 == hashlib.sha256(f.path.read_bytes()).hexdigest()


# ---------------------------------------------------------------- P1-2 (2026-12-07)
P12_FLAGS = {"polarization": "HV",
             "surface_models": [{"target": "f", "model": "oh", "validity": "0.1 <= ks <= 6, theta_loc 10-70 deg, soil"}],
             "dielectric_models": ["hallikainen1985"], "sigma0_db_polarization_rule": True}
_P12_TARGETS = [
    {"id": "f", "kind": "surface", "polygon_m": [[-4.0, -4.0], [4.0, -4.0], [4.0, 4.0], [-4.0, 4.0]], "density": 10,
     "scattering": {"model": "oh", "rms_height_m": 5e-3, "rho_hhvv": [0.5, 0.0]},
     "material": {"name": "soil", "soil": {"mv": 0.2, "sand_pct": 40.0, "clay_pct": 20.0}}},
    {"id": "m", "kind": "surface", "polygon_m": [[-4.0, 6.0], [4.0, 6.0], [4.0, 9.0], [-4.0, 9.0]], "density": 10,
     "scattering": {"model": "spm", "rms_height_m": 1e-3, "corr_length_m": 10e-3, "correlation": "gaussian"},
     "material": {"name": "metal"}},
    {"id": "p", "kind": "point", "position_m": [0.0, -8.0, 0.0], "sigma_m2": 1.0,
     "scattering_matrix": [[[1.0, 0.0], [0.0, 0.5]], [[0.0, 0.5], [-0.5, 0.0]]]}]


def test_model_assumptions_include_p12_flags():
    p0 = build_model_assumptions(ExecutionTrace(flags=dict(FLAGS)))
    a = build_model_assumptions(ExecutionTrace(flags={**FLAGS, **P12_FLAGS}))
    assert set(a) - set(p0) == {"polarization_basis", "surface_scattering", "dielectric", "sigma0_db_polarization"}
    assert "BSA, reciprocal (S_hv = S_vh)" in a["polarization_basis"] and "HV" in a["polarization_basis"]
    assert a["surface_scattering"].startswith("surface scattering: f: oh (")
    assert a["dielectric"] == "dielectric: hallikainen1985"
    assert "HH = VV" in a["sigma0_db_polarization"] and "cross-pol zero" in a["sigma0_db_polarization"]
    assert all(a[k] == p0[k] for k in p0)


@pytest.fixture(scope="module")
def pol_run(tmp_path_factory):
    cfg = geom0_config("X", grid_cells=(20, 20), targets=copy.deepcopy(_P12_TARGETS), products=("slc",),
                       extra={"platform": {"n_pulses": 64}, "radar": {"polarization": "HV"}})
    res = run_scenario(cfg, output_dir=tmp_path_factory.mktemp("p12"))
    return json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))


def test_metadata_records_polarization_and_material(full_run, pol_run):
    _res, md0, _tr = full_run
    assert "polarization" not in md0 and validate_metadata(md0)
    md = pol_run
    assert validate_metadata(md)
    assert md["polarization"] == {"channel": "HV", "basis": "BSA"}
    f, m, p = md["scene_truth"]
    assert f["channel"] == m["channel"] == p["channel"] == "HV"
    assert f["material"]["name"] == "soil" and f["material"]["model"] == "hallikainen1985"
    assert len(f["material"]["eps"]) == 2 and f["material"]["eps"][1] < 0 and f["material"]["pec"] is False
    assert f["scattering"] == {"model": "oh", "rms_height_m": 5e-3, "rho_hhvv": [0.5, 0.0]}
    assert m["material"] == {"name": "metal", "model": "pec", "extrapolated": False, "pec": True}   # no eps key
    assert p["scattering_matrix"] == [[[1.0, 0.0], [0.0, 0.5]], [[0.0, 0.5], [-0.5, 0.0]]]
    for key in ("polarization_basis", "surface_scattering", "dielectric"):
        assert key in md["model_assumptions"]
    assert "sigma0_db_polarization" not in md["model_assumptions"]          # no sigma0_db face in this scene


def test_metadata_config_values_complex_as_re_im(pol_run):
    cv = pol_run["config_values"]
    assert cv["radar.polarization"] == "HV"
    tg = cv["scene.targets"]
    assert tg[0]["scattering"]["rho_hhvv"] == [0.5, 0.0]
    assert tg[2]["scattering_matrix"] == [[[1.0, 0.0], [0.0, 0.5]], [[0.0, 0.5], [-0.5, 0.0]]]


def test_schema_accepts_polarization_and_rejects_bad_channel(pol_run):
    md = copy.deepcopy(pol_run)
    assert validate_metadata(md)
    md["polarization"]["channel"] = "RR"
    with pytest.raises(ProductError) as ei:
        validate_metadata(md)
    assert "polarization.channel" in str(ei.value)
    md = copy.deepcopy(pol_run)
    md["polarization"]["basis"] = "FSA"
    with pytest.raises(ProductError):
        validate_metadata(md)


# ---------------------------------------------------------------- P1-1 (2026-12-10)
def _p11_run(tmp_path, order=1, **rt):
    import json
    from radarsim.runner import run_scenario
    from radarsim.scenarios import box_building, mesh_config, rough_sigma0
    s = rough_sigma0(-10.0)
    cfg = mesh_config([box_building("b", (0.0, 0.0), (4.0, 3.0), 3.0, s, s, s)], {"max_order": order, **rt},
                      polarization="HH" if order > 1 else None, products=("slc",))
    r = run_scenario(cfg, output_dir=tmp_path / "run", options={"backend": "cpu"})
    return json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))


def test_raytracing_metadata_recorded(tmp_path):
    """metadata.raytracing and the mesh fields of scene_truth; block_deg is null for a pulse update."""
    md = _p11_run(tmp_path, update="pulse")
    rt = md["raytracing"]
    assert rt["update"] == "pulse" and rt["block_deg"] is None and rt["n_blocks"] == md["platform"]["n_pulses"]
    t = md["scene_truth"][0]
    assert t["kind"] == "building" and t["n_triangles"] == 10 and t["source"] == "building" and len(t["faces"]) == 5


def test_raytracing_assumptions_from_flags(tmp_path):
    """Shadow sentences always, multi-bounce sentences only for runs with a channel."""
    from radarsim.products.metadata import _p1_assumptions
    base = {"shadow": True, "max_order": 1, "update": "block", "block_deg": 0.4, "ray_spacing_lambda": 0.5, "cell_m": 0.1}
    a = _p1_assumptions({"raytracing": {**base, "polarized": False}})
    b = _p1_assumptions({"raytracing": {**base, "polarized": True, "max_order": 2}})
    assert "raytracing_shadow" in a and "raytracing_chains" not in a and "0.4 deg" in a["raytracing_update"]
    assert "raytracing_mixed_paths" in b and _p1_assumptions({}) == {}
    assert "raytracing_shadow" in _p11_run(tmp_path)["model_assumptions"]


def test_schema_accepts_optional_raytracing(tmp_path):
    """The schema accepts metadata with and without the raytracing object and rejects a malformed one."""
    import pytest
    from radarsim.errors import ProductError
    from radarsim.products.metadata import validate_metadata
    md = _p11_run(tmp_path)
    assert validate_metadata(md)
    assert validate_metadata({k: v for k, v in md.items() if k != "raytracing"})
    with pytest.raises(ProductError):
        validate_metadata({**md, "raytracing": {**md["raytracing"], "max_order": 7}})


# ---------------------------------------------------------------- P1-4 (2026-12-14)
@pytest.fixture(scope="module")
def geo_run(tmp_path_factory):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p14_support import tiny_geo_run
    r = tiny_geo_run(tmp_path_factory.mktemp("geo"))
    return r, json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))


def test_p14_assumptions_from_flags():
    """The geo flag gives the P1-A30 ~ P1-A35 sentences; without it the assumptions have no geo key."""
    from radarsim.products.metadata import _p1_assumptions
    a = _p1_assumptions({"geo": {"floor_m": 2.8, "default_levels": {"house": 2, "other": 3}, "truth_maps": True}})
    assert {"geo_dem", "geo_heights", "geo_building_height", "geo_lod1", "geo_ground", "geo_truth_maps"} <= set(a)
    assert "2.8 m" in a["geo_building_height"] and "house 2" in a["geo_building_height"]
    assert not any(k.startswith("geo") for k in _p1_assumptions({}))
    b = _p1_assumptions({"geo": {"floor_m": 3.0, "default_levels": {"other": 3}, "truth_maps": False}})
    assert "geo_truth_maps" not in b


def test_scene_geo_and_truth_maps_metadata(geo_run):
    """metadata.scene_geo has the sources, origin = frame, region, terrain and building records; truth_maps the legend
    and the track."""
    _r, md = geo_run
    sg = md["scene_geo"]
    assert sg["source"]["dem"]["crs"] == 32652 and len(sg["source"]["buildings"]["sha256"]) == 64
    assert sg["origin"]["lat0_deg"] == pytest.approx(37.60795474, abs=1e-12)
    assert sg["buildings"][0]["id"] == "g:b1" and sg["buildings"][0]["height_source"] == "osm_height"
    assert sg["terrain"]["n_triangles"] == 2 * sg["terrain"]["n_cells"]
    tm = md["truth_maps"]
    assert tm["legend"]["2"] == "roof" and len(tm["track_origin_m"]) == 3 and tm["terrain_foldover_pixels"] >= 0
    assert any(k.startswith("geo_") for k in md["model_assumptions"])


def test_schema_accepts_scene_geo_and_truth_maps(geo_run):
    """The schema accepts the geo keys, rejects a malformed one and still accepts metadata without them."""
    import copy
    from radarsim.errors import ProductError
    from radarsim.products.metadata import validate_metadata
    _r, md = geo_run
    assert validate_metadata(md)
    bad = copy.deepcopy(md)
    del bad["truth_maps"]["legend"]
    with pytest.raises(ProductError):
        validate_metadata(bad)
    plain = copy.deepcopy(md)
    for k in ("scene_geo", "truth_maps"):
        del plain[k]
    assert validate_metadata(plain)


def test_truth_map_arrays_written_with_dtypes(geo_run):
    """Five arrays of the SLC shape with float32, int32 and uint8 dtypes, each with a sha256."""
    _r, md = geo_run
    p = md["products"]
    shape = p["slc"]["shape"]
    want = {"truth_terrain_height_m": "float32", "truth_building": "int32", "truth_shadow": "uint8",
            "truth_layover": "uint8", "truth_material": "uint8"}
    for k, dt in want.items():
        assert p[k]["shape"] == shape and p[k]["dtype"] == dt and len(p[k]["sha256"]) == 64


# ---------------------------------------------------------------- P1-5 (2026-12-17)
@pytest.fixture(scope="module")
def land_cover_run(tmp_path_factory):
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
    from p15_support import tiny_land_cover_run
    res = tiny_land_cover_run(tmp_path_factory.mktemp("p15lc"))
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    return res, md


def test_p15_model_assumptions_from_flags():
    p0 = build_model_assumptions(ExecutionTrace(flags=dict(FLAGS)))
    assert not any(k.startswith(("volume_", "land_cover")) for k in p0)
    a = build_model_assumptions(ExecutionTrace(flags={**FLAGS, "volume": [{"target": "f", "pattern": "volume:f", "n": 5}]}))
    assert {"volume_dipoles", "volume_extinction", "volume_first_order"} <= set(a)
    assert "P1-A38" in a["volume_dipoles"] and "Q-54" in a["volume_first_order"]
    geo = {"floor_m": 2.8, "default_levels": {"house": 2}, "truth_maps": True}
    b = build_model_assumptions(ExecutionTrace(flags={**FLAGS, "geo": geo, "land_cover": ["10", "50"],
                                                      "volume": [{"target": "geo", "pattern": "x", "n": 3}]}))
    assert "land-cover classes 10, 50" in b["geo_ground"] and "P1-A44" in b["land_cover_data"]


def test_scene_geo_land_cover_metadata(land_cover_run):
    _res, md = land_cover_run
    lc = md["scene_geo"]["land_cover"]
    assert [f["sha256"][:6] for f in lc["files"]] and set(lc["class_pixels"]) == {"10", "50"}
    assert lc["canopy_height_source"]["default"] >= 1 and set(lc["classes"]) == {"10", "50"}
    geo = next(t for t in md["scene_truth"] if t["id"] == "g")              # small_geo id
    assert set(geo["land_cover"]["class_sub_scatterers"]) == {"10", "50"}
    assert geo["volume"]["n_volume"] > 0 and geo["volume"]["classes"]["10"]["n_volume"] == geo["volume"]["n_volume"]


def test_metadata_schema_accepts_p15_keys(land_cover_run):
    _res, md = land_cover_run
    assert validate_metadata(md) is True
    assert "volume_dipoles" in md["model_assumptions"] and "land_cover_data" in md["model_assumptions"]


def test_truth_maps_seven_arrays_with_land_cover(land_cover_run):
    res, md = land_cover_run
    names = {"truth_terrain_height_m", "truth_building", "truth_shadow", "truth_layover", "truth_material",
             "truth_canopy_height_m", "truth_land_cover_code"}
    assert names <= set(md["products"])
    mat = np.load(res.bundle.output_dir / "truth_material.npy")
    code = np.load(res.bundle.output_dir / "truth_land_cover_code.npy")
    h = np.load(res.bundle.output_dir / "truth_canopy_height_m.npy")
    assert set(np.unique(mat)) <= {0, 1, 2, 3, 4} and (mat == 4).any()
    assert np.all(code[mat == 4] == 10) and np.all(h[mat == 4] > 0) and np.all(h[mat != 4] == 0)
    assert md["truth_maps"]["legend"]["4"] == "vegetation"


def test_land_cover_flags_without_volume_rows():
    """UF-07-01 (3-Gate 2026-12-18): a land-cover run with only ground and water classes still gets the land-cover
    sentences, the water class gets the Bragg sentence, and the one-material ground of P1-A34 is not claimed."""
    fl = {**FLAGS, "geo": {"floor_m": 2.8, "default_levels": {"house": 2}, "truth_maps": True},
          "land_cover": ["50", "80"], "land_cover_water": ["80"]}
    a = build_model_assumptions(ExecutionTrace(flags=fl))
    assert "land_cover_data" in a and "P1-A42" in a["land_cover_water"] and "80" in a["land_cover_water"]
    assert "land-cover classes 50, 80" in a["geo_ground"] and "volume_dipoles" not in a


def test_land_cover_flag_is_set_by_the_scene_without_volume_rows(tmp_path):
    """UF-03-05 (3-Gate 2026-12-18): the scene sets land_cover and land_cover_water although no volume or canopy row
    exists (classes 50 ground and 80 water only)."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p14_support import geo_config
    from p15_support import tiny_land_cover_geo
    from radarsim.config import validate_config
    from radarsim.errors import RunLog
    from radarsim.scene import build_scene_and_mesh
    from radarsim.scenarios import grid_cells_for
    from radarsim.trace import trace_context
    geo = tiny_land_cover_geo(tmp_path)
    geo["land_cover"]["classes"]["10"] = {"kind": "water", "u10_m_s": 6.0, "wind_dir_deg": 0.0,
                                          "material": {"name": "water", "water": {"salinity_ppt": 0.0, "temp_c": 15.0}}}
    del geo["land_cover"]["canopy_height"]
    vc = validate_config(geo_config(geo, aperture_fraction=0.25, h0=40.0, polarization="VV",
                                    grid_cells=grid_cells_for(25.0, 25.0, 0.25)))
    with trace_context() as tr:
        build_scene_and_mesh(vc, np.random.default_rng(0), RunLog())
    assert tr.flags["land_cover"] == ["10", "50"] and tr.flags["land_cover_water"] == ["10"]
    assert "volume" not in tr.flags


# ---------------------------------------------------------------- P2-1 (2026-12-18)
def _p21_support():
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import p21_support
    return p21_support


@pytest.fixture(scope="module")
def p21_run(tmp_path_factory):
    s = _p21_support()
    cfg = s.flight_config(s.level_plan(turbulence={"sigma_mps": [1.0, 1.0, 1.0]}), af=0.5, half=4.0,
                          products=("raw", "slc", "platform_attitude"))
    cfg["grid"]["spacing_m"] = [cfg["grid"]["spacing_m"][0] * 0.8, cfg["grid"]["spacing_m"][1] * 0.8]
    return run_scenario(cfg, output_dir=tmp_path_factory.mktemp("p21") / "r", options={"backend": "cpu"})


def test_p21_assumption_sentences_from_flags():
    """UF-07-01: Given the p21 flag with stabilized pointing and no turbulence, When the assumptions are built, Then
    the mount and stabilisation sentences appear and the Dryden sentence does not; without the flag no p21 sentence."""
    tr = ExecutionTrace(flags=dict(FLAGS, p21={"flight_plan": False, "turbulence": False, "attitude": "stabilized",
                                               "earth_curvature": False}))
    a = build_model_assumptions(tr)
    assert "p21_stabilized" in a and "p21_antenna_mount" in a and "p21_turbulence" not in a
    assert "P2-A7" in a["p21_stabilized"]
    b = build_model_assumptions(ExecutionTrace(flags=dict(FLAGS)))
    assert not any(k.startswith("p21_") for k in b)
    c = build_model_assumptions(ExecutionTrace(flags=dict(FLAGS, p21={"flight_plan": True, "turbulence": True,
                                                                      "attitude": None, "earth_curvature": True})))
    assert {"p21_turbulence", "p21_flight_kinematics", "p21_ellipsoid_scene", "p21_heights"} <= set(c)


def test_platform_metadata_block(p21_run, full_run):
    """UF-07-02: Given a turbulent flight-plan run, When metadata is written, Then metadata.platform carries mode,
    frame_in, attitude ranges, the flight plan with segments and crab, turbulence rms and stream, and the aperture
    (u_ref, psi_c, pulse_rule); a P1-5 run's metadata.platform has none of these keys."""
    md = json.loads(p21_run.bundle.metadata_path.read_text(encoding="utf-8"))
    p = md["platform"]
    assert p["mode"] == "flight_plan" and p["frame_in"] == "flight_plan" and p["source"] == "flight_plan"
    assert p["attitude"]["antenna"] == "body_fixed" and set(p["attitude"]["yaw_deg"]) == {"min", "max"}
    assert p["flight_plan"]["segments"][0]["kind"] == "level" and "crab_deg" in p["flight_plan"]
    assert p["turbulence"]["stream"] == "turbulence" and len(p["turbulence"]["rms"]["position_m"]) == 3
    assert p["aperture"]["pulse_rule"] == "beam_centre" and len(p["aperture"]["u_ref"]) == 3
    assert set(p["aperture"]["psi_c_deg"]) == {"grid_centre", "min", "max"}
    old = full_run[1]["platform"]
    assert not {"mode", "frame_in", "attitude", "flight_plan", "turbulence", "aperture", "earth_curvature"} & set(old)


def test_schema_accepts_platform_block(p21_run):
    """UF-07-03: Given the P2-1 metadata, When validated, Then it passes; a pulse_rule outside the enumeration raises
    ProductError naming the field path."""
    md = json.loads(p21_run.bundle.metadata_path.read_text(encoding="utf-8"))
    assert validate_metadata(md)
    bad = copy.deepcopy(md)
    bad["platform"]["aperture"]["pulse_rule"] = "nominal"
    with pytest.raises(ProductError) as e:
        validate_metadata(bad)
    assert "pulse_rule" in str(e.value)


# ------------------------------------------------------------------ P2-2 (2026-12-21, UF-07-01 .. UF-07-03)
def _atm1_run(tmp, comp=False):
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
    import p22_support as s
    r = run_scenario(s.atm1_config("HV", comp), None, tmp / "run", {"backend": "cpu"})
    return json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))


def test_atmosphere_metadata_block(tmp_path):
    md = _atm1_run(tmp_path)
    a = md["atmosphere"]
    assert a["compensation"] is False and a["f_c_hz"] == 9.65e9 and set(a["params"]) == {"gases", "rain"}
    ref = a["reference"]
    att = ref["attenuation_db"]
    assert att["channel"]["tx"] == pytest.approx(att["V"]["tx"]) and att["channel"]["rx"] == pytest.approx(att["H"]["rx"])
    assert att["channel"]["round_trip"] == pytest.approx(1.533 + 0.0996, abs=0.01)
    assert ref["excess_path_m"] == {"tx": 0.0, "rx": 0.0} and abs(ref["elevation_deg"]["tx"] - 45.0) < 0.1
    assert validate_metadata(md)


def test_metadata_without_atmosphere_has_no_key(tmp_path):
    r = run_scenario(geom0_config("X", grid_cells=(8, 8)), None, tmp_path / "run", {"backend": "cpu"})
    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    assert "atmosphere" not in md and not any(k.startswith("p22_") for k in md["model_assumptions"])
    assert md["model_assumptions"]["atmosphere"].endswith("(A4)")


def test_p22_assumption_sentences_from_flags():
    from radarsim.products.atmosphere_meta import p22_assumptions
    assert p22_assumptions(None) == {}
    full = p22_assumptions({"refractivity": True, "gases": True, "rain": True, "compensation": True})
    assert {"p22_stratified", "p22_straight_path", "p22_non_dispersive", "p22_rain", "p22_rain_polarization",
            "p22_compensation", "p22_no_ionosphere", "p22_round_trip"} <= set(full)
    for k, a in (("p22_stratified", "P2-A11"), ("p22_straight_path", "P2-A12"), ("p22_non_dispersive", "P2-A13"),
                 ("p22_rain", "P2-A14"), ("p22_no_ionosphere", "P2-A15"), ("p22_round_trip", "P2-A16"),
                 ("p22_compensation", "P2-A17"), ("p22_rain_polarization", "P2-A20")):
        assert a in full[k]
    gas = p22_assumptions({"refractivity": False, "gases": True, "rain": False, "compensation": False})
    assert "p22_rain" not in gas and "p22_compensation" not in gas and "p22_straight_path" not in gas
    assert "replaces A4" in gas["atmosphere"]


def test_schema_accepts_atmosphere_block(tmp_path):
    md = _atm1_run(tmp_path)
    assert validate_metadata(md)
    bad = copy.deepcopy(md)
    del bad["atmosphere"]["compensation"]
    with pytest.raises(ProductError):
        validate_metadata(bad)
