"""UF-02-04 load_material_records, UF-02-05 band_gray (IR:REQ-003)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from irsim.config.validate import build_spectral_grid
from irsim.errors import ConfigError
from irsim.scene.materials import build_emissivity_model, load_material_records
from irsim.scene.thermal_scene import build_thermal_material

GRIDS = {
    "SW": build_spectral_grid({"band_um": (0.9e-6, 1.7e-6), "n_lambda": 17}, {"kind": "photon", "qe": 0.8})[0],
    "MW": build_spectral_grid({"band_um": (3.7e-6, 4.8e-6), "n_lambda": 17}, {"kind": "photon", "qe": 0.8})[0],
    "LW": build_spectral_grid({"band_um": (8e-6, 12e-6), "n_lambda": 17}, {"kind": "bolometer", "absorptance": 0.9})[0],
}
MW_DICT = {"eps_r": [5.0, -0.5], "notes": ["kept", {"nested": 1}]}


def _write(path, materials):
    path.write_text(yaml.safe_dump({"materials": materials}, sort_keys=False), encoding="utf-8")
    return path


def _three(tmp_path):
    return _write(tmp_path / "a.yaml", [
        {"id": "paint", "infrared": {"model": "band_gray", "sw": 0.91, "mw": 0.8731, "lw": 0.9437,
                                     "source": "lab sheet 12"}},
        {"id": "dual", "microwave": MW_DICT,
         "infrared": {"model": "band_gray", "sw": 0.1, "mw": 0.2, "lw": 0.3, "source": {"doi": "x"}}},
        {"id": "checked", "status": "validated",
         "infrared": {"model": "band_gray", "sw": 0.5, "mw": 0.5, "lw": 0.5, "source": "s"}},
    ])


def test_load_records_and_preserve_microwave(tmp_path):
    recs = load_material_records([_three(tmp_path)])
    assert list(recs) == ["paint", "dual", "checked"]
    assert recs["paint"]["status"] == "unvalidated" and recs["checked"]["status"] == "validated"
    assert recs["dual"]["microwave"] == MW_DICT and recs["dual"]["microwave"] is not MW_DICT
    assert recs["dual"]["infrared"]["source"] == {"doi": "x"}
    d = tmp_path / "db"
    d.mkdir()
    _write(d / "b.yaml", [{"id": "z", "infrared": {"model": "band_gray", "lw": 1.0, "source": "s"}}])
    _write(d / "a.yaml", [{"id": "y", "infrared": {"model": "band_gray", "lw": 1.0, "source": "s"}}])
    (d / "readme.txt").write_text("not yaml", encoding="utf-8")
    assert list(load_material_records([d])) == ["y", "z"]                 # name order in a directory
    empty = _write(tmp_path / "empty.yaml", [])
    assert load_material_records([empty]) == {}


def test_band_gray_values_exact(tmp_path):
    recs = load_material_records([_three(tmp_path)])
    for band, key in (("SW", "sw"), ("MW", "mw"), ("LW", "lw")):
        m = build_emissivity_model("paint", recs["paint"]["infrared"], band, GRIDS[band])
        expected = recs["paint"]["infrared"][key]
        assert m.band_value == expected and m.is_gray_isotropic
        e = m.emissivity([1.0, 0.5, 0.0, -0.3])
        assert e.shape == (4, 17) and (e == expected).all()                # bit-identical
        assert m.clamp_count([0.0, 1.0]) == 0


def test_db_errors(tmp_path):
    a = _three(tmp_path)
    b = _write(tmp_path / "b.yaml", [{"id": "paint", "infrared": {"model": "band_gray", "lw": 1.0, "source": "s"}}])
    cases = [
        ([_write(tmp_path / "ns.yaml", [{"id": "q", "infrared": {"model": "band_gray", "lw": 0.5}}])], "missing_source"),
        ([_write(tmp_path / "es.yaml", [{"id": "q", "infrared": {"model": "band_gray", "lw": 0.5, "source": " "}}])],
         "missing_source"),
        ([a, b], "duplicate_material"),
        ([_write(tmp_path / "d2.yaml", [{"id": "q", "infrared": {"lw": 1, "source": "s"}},
                                        {"id": "q", "infrared": {"lw": 1, "source": "s"}}])], "duplicate_material"),
        ([tmp_path / "nope.yaml"], "source_unreadable"),
        ([_write(tmp_path / "st.yaml", [{"id": "q", "status": "maybe", "infrared": {"source": "s"}}])], "invalid_choice"),
        ([_write(tmp_path / "uk.yaml", [{"id": "q", "colour": "red", "infrared": {"source": "s"}}])], "unknown_key"),
    ]
    bad = tmp_path / "bad.yaml"
    bad.write_text("materials: [\n", encoding="utf-8")
    cases.append(([bad], "parse_error"))
    nolist = tmp_path / "nolist.yaml"
    nolist.write_text("other: 1\n", encoding="utf-8")
    cases.append(([nolist], "parse_error"))
    for paths, rule in cases:
        with pytest.raises(ConfigError) as ei:
            load_material_records(paths)
        assert ei.value.violated_rule == rule, rule
    with pytest.raises(ConfigError) as ei:
        load_material_records([a, b])
    assert ei.value.key == "materials.paint"
    # ε = 1.2 and a missing LW value are rejected when the model is built
    with pytest.raises(ConfigError) as ei:
        build_emissivity_model("hot", {"model": "band_gray", "sw": 1.2, "lw": 0.9, "source": "s"}, "LW", GRIDS["LW"])
    assert (ei.value.key, ei.value.violated_rule) == ("materials.hot.infrared.sw", "out_of_range")
    with pytest.raises(ConfigError) as ei:
        build_emissivity_model("sw_only", {"model": "band_gray", "sw": 0.9, "source": "s"}, "LW", GRIDS["LW"])
    assert (ei.value.key, ei.value.violated_rule) == ("materials.sw_only.infrared.lw", "missing_band_value")
    with pytest.raises(ConfigError) as ei:
        build_emissivity_model("q", {"model": "glow", "source": "s"}, "LW", GRIDS["LW"])
    assert ei.value.violated_rule == "invalid_choice"


def test_thermal_material_parsing_and_errors():
    from irsim.scene.thermal_scene import build_thermal_material

    ok = {"solar_absorptivity": 0.7, "emissivity_lw": 0.9, "source": "lab",
          "layers": [{"thickness_m": 0.1, "k_wmk": 1.0, "rho_kgm3": 2000, "cp_jkgk": 900}],
          "back": {"type": "convective", "t_k": 290.0, "h_wm2k": 5.0}}
    tm = build_thermal_material("soil", ok)
    assert tm.alpha_s == 0.7 and tm.layers.shape == (1, 4) and tm.back.type == "convective" and tm.back.h_wm2k == 5.0
    assert build_thermal_material("p", {**ok, "back": {"type": "heat_flux", "q_wm2": -3.0}}).back.q_wm2 == -3.0
    assert build_thermal_material("p", {k: v for k, v in ok.items() if k != "back"}).back.type == "adiabatic"
    layer = ok["layers"][0]
    cases = [
        (None, "missing_required"),
        ({**ok, "layers": []}, "out_of_range"),
        ({**ok, "layers": [layer] * 51}, "out_of_range"),
        ({**ok, "back": {"type": "fixed_temp"}}, "missing_required"),
        ({**ok, "back": {"type": "convective", "t_k": 290.0}}, "missing_required"),
        ({**ok, "back": {"type": "glue"}}, "invalid_choice"),
        ({**ok, "layers": [{**layer, "k_wmk": float("nan")}]}, "non_finite"),
        ({**ok, "layers": [{**layer, "thickness_m": 1e-5}]}, "out_of_range"),
        ({**ok, "solar_absorptivity": 1.2}, "out_of_range"),
        ({**ok, "source": ""}, "missing_source"),
        ({**ok, "colour": 1}, "unknown_key"),
    ]
    for th, rule in cases:
        with pytest.raises(ConfigError) as ei:
            build_thermal_material("m", th)
        assert ei.value.violated_rule == rule, rule


# ------------------------------------------------------------------ shipped reference DB
REPO = Path(__file__).resolve().parents[3]


def test_reference_db_is_cited():
    """Every shipped material loads, names a source, and none is still a placeholder."""
    recs = load_material_records([REPO / "data" / "materials"])
    assert {"soil_dry", "asphalt", "armor_olive", "armor_carc383", "armor_lowe", "armor_cover", "track"} <= set(recs)
    for mid, rec in recs.items():
        assert rec["status"] == "unvalidated"                            # no own measurement behind any of them
        for part in (rec["infrared"], rec["thermal"]):
            if part is not None:
                assert "placeholder" not in part["source"].lower(), mid
        if rec["thermal"] is not None:
            build_thermal_material(mid, rec["thermal"])


@pytest.mark.parametrize("mid, group", [("soil_dry", "soil_inceptisol"), ("asphalt", "paving_asphalt"),
                                        ("paint_black_metal", "black_paint_on_aluminum"), ("track", "black_rubber"),
                                        ("aluminum_bare", "bare_aluminum")])
def test_reference_db_matches_spectral_library(mid, group):
    """DB values equal the ECOSTRESS band averages they cite, to the two decimals written."""
    doc = json.loads((REPO / "evidence_pack/ir/material_sources/ecostress_bands.json").read_text(encoding="utf-8"))
    mean, rec = doc[group]["mean"], load_material_records([REPO / "data" / "materials"])[mid]
    for key in ("sw", "mw", "lw"):
        assert rec["infrared"][key] == pytest.approx(mean[key], abs=0.0051)
    if rec["thermal"] is not None:
        assert rec["thermal"]["solar_absorptivity"] == pytest.approx(mean["alpha_solar"], abs=0.0051)
        assert rec["thermal"]["emissivity_lw"] == pytest.approx(mean["eps_total"], abs=0.0051)
