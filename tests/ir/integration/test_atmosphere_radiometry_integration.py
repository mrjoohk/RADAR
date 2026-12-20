"""IF-01 → IF-03 → IF-06 → IF-07 chain (IR:REQ-007, REQ-008; UF-06-05, UF-07-07 chain verification)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import flat_sample_field, p1_config, write_atm_table  # noqa: E402

from irsim.atmosphere.models import build_atmosphere_model
from irsim.config.validate import validate_ir_config
from irsim.errors import ConfigError, IrRunLog
from irsim.geometry.frames import build_frame_set
from irsim.geometry.solar import build_solar_spectrum
from irsim.radiometry.band import band_coefficients
from irsim.radiometry.planck import planck_radiance
from irsim.radiometry.radiance import compute_radiometry
from irsim.scene.assembly import assemble_scene
from irsim.scenarios import geom_ir0_config


def _chain(cfg, log=None):
    v = validate_ir_config(cfg)
    fs = build_frame_set(v)
    atm = build_atmosphere_model(v.values, v.derived.spectral, float(fs.pos_m[:, 2].mean()),
                                 v.derived.view_zenith_range_rad, fs.suns, log)
    return v, fs, atm


def test_isothermal_blackbody_through_chain():
    for preset in ("SW0", "MW0", "LW0"):
        cfg = geom_ir0_config(preset, background_material="blackbody", background_temperature_k=288.0,
                              atmosphere={"model": "homogeneous",
                                          "homogeneous": {"extinction_per_km": 0.2, "t_air_k": 288.0}})
        cfg["solar"] = {"enabled": False}
        v, fs, atm = _chain(cfg)
        assert all(s.below_horizon for s in fs.suns)
        mesh, ground, mats = assemble_scene(v)
        g = v.derived.spectral
        b = planck_radiance(g.lam_m, np.array([288.0]))[0]
        st = atm.frame_state(fs.suns[0], float(fs.pos_m[0, 2]))
        th = np.radians([0.0, 45.0, 60.0])
        spectral = st.tau_v(th) * b + st.l_path(th)
        assert np.max(np.abs(spectral / b - 1.0)) <= 1e-9
        s, M, ny, nx = 2, 4, 2, 2
        sf = flat_sample_field((ny + 2 * M) * s, (nx + 2 * M) * s, view_zenith_rad=math.radians(45.0))
        sol = build_solar_spectrum("blackbody", None, g)
        out = compute_radiometry(sf, mesh, ground, mats, fs.suns[0], sol.e_sun(fs.suns[0].earth_sun_au), st, g,
                                 v.get("sensor.detector.kind"), s, M, ny, nx)
        ref = float(b @ band_coefficients(g))
        assert np.max(np.abs(out.rad.l_band / ref - 1.0)) <= 1e-9
        assert np.max(np.abs(out.brightness_temp_k - 288.0)) <= 1e-3
        assert np.all(out.truth_temperature_k == np.float32(288.0))


def test_table_coverage_and_altitude_warning(tmp_path):
    def cfg_with(path):
        return geom_ir0_config("MW0", atmosphere={"model": "table", "table": {"path": str(path)}})
    ok = write_atm_table(tmp_path / "ok.npz", lam_um=(3.0, 5.0), view_deg=(0.0, 30.0, 60.0),
                         sun_deg=(0.0, 30.0, 60.0, 95.0))
    log = IrRunLog()
    _, _, atm = _chain(cfg_with(ok), log)
    assert atm.kind == "table" and log.entries == []
    narrow_lam = write_atm_table(tmp_path / "lam.npz", lam_um=(3.9, 5.0))
    narrow_view = write_atm_table(tmp_path / "view.npz", lam_um=(3.0, 5.0), view_deg=(0.0, 30.0, 45.0))
    for p in (narrow_lam, narrow_view):
        with pytest.raises(ConfigError) as ei:
            _chain(cfg_with(p))
        assert ei.value.violated_rule == "table_coverage"
    high = write_atm_table(tmp_path / "high.npz", lam_um=(3.0, 5.0), sensor_alt_m=5000.0)
    log = IrRunLog()
    _chain(cfg_with(high), log)
    assert log.codes() == ["ATMOSPHERE_ALTITUDE_MISMATCH"]


def test_air_temperature_follows_weather(tmp_path):
    """A weather-driven frame equals the same frame run with that moment's air temperature fixed."""
    import json

    from irsim.runner.run import run_ir_scenario

    times = ("2026-06-20T18:00:00Z", "2026-06-21T06:00:00Z")           # 03 h and 15 h local

    def run(name, **air):
        cfg = p1_config(tmp_path, times=times, background={"material": "gray_0p7", "temperature_k": 300.0})
        cfg["atmosphere"] = {"model": "homogeneous", "homogeneous": {"extinction_per_km": 0.3, **air}}
        out = run_ir_scenario(cfg, tmp_path / name, backend="cpu").bundle.output_dir
        return np.load(out / "radiance_ap.npy"), json.loads((out / "metadata.json").read_text(encoding="utf-8"))

    rad, meta = run("w", t_air_source="weather")
    t_air = meta["atmosphere_source"]["t_air_k"]
    assert meta["atmosphere_source"]["t_air_source"] == "weather" and len(t_air) == 2
    assert t_air[1] - t_air[0] > 10.0                                  # ±6 K synthetic day, coolest near 03 h
    for k in range(2):
        fixed, m = run(f"f{k}", t_air_k=t_air[k])
        assert np.array_equal(fixed[k], rad[k])
        assert not np.array_equal(fixed[1 - k], rad[1 - k]) and m["atmosphere_source"]["t_air_k"] == t_air[k]


def test_diffuse_sun_lights_the_swir_shadow(tmp_path):
    """REQ-041: in the afternoon in SW0, ground in a pole's shadow sees almost nothing but its own (tiny) emission
    without diffuse sunlight; with atmosphere.homogeneous.diffuse_sun = weather it reflects the weather DHI, so the
    shadow-to-sunlit radiance ratio (medians) rises to roughly V_sky·DHI / (DNI·cos θs + DHI)."""
    import json
    from datetime import datetime

    import numpy as np

    from irsim.runner.run import run_ir_scenario
    from irsim.thermal.model import load_weather
    from ir_support import p1_config, write_box_obj

    noon = "2026-06-21T06:00:00Z"                                   # 15 h local, sun about 45° up in the west
    out = {}
    for mode in ("none", "weather"):
        d = tmp_path / mode
        d.mkdir()
        pole = write_box_obj(d / "pole.obj", 1, 1, 10, material="p")
        cfg = p1_config(d, preset="SW0", times=(noon,), n=128, objects=[
            {"id": "pole", "mesh_path": str(pole), "axes": "z_up", "parts": {"p": {"material": "paint_black_metal"}}}])
        cfg["atmosphere"] = {"model": "homogeneous", "homogeneous": {"extinction_per_km": 0.05, "t_air_k": 293.0,
                                                                      "diffuse_sun": mode}}
        cfg["output"] = {"truth": ["sunlit", "material_id"]}
        run_ir_scenario(cfg, d / "run", backend="cpu")
        meta = json.loads((d / "run" / "metadata.json").read_text(encoding="utf-8"))
        rad = np.load(d / "run" / "radiance_ap.npy")[0]
        lit = np.load(d / "run" / "truth_sunlit.npy")[0]
        mat = np.load(d / "run" / "truth_material_id.npy")[0]
        soil = next(v["index"] for k, v in meta["material_sources"].items() if k.startswith("soil_dry"))
        ground = mat == soil
        out[mode] = (np.median(rad[ground & (lit == 1)]), rad[ground & (lit == 0)], meta["atmosphere_source"], cfg)
    (lit0, shade0, src0, cfg), (lit1, shade1, src1, _) = out["none"], out["weather"]
    assert shade0.size >= 10 and "diffuse_sun" not in src0 and src1["diffuse_sun"] == "weather"
    t = datetime.fromisoformat(noon.replace("Z", "+00:00"))
    series = load_weather(cfg["thermal"]["weather_path"], t, t)
    w = series.at((t - series.t0).total_seconds())
    assert src1["dhi_wm2"][0] == w["dhi_wm2"] > 0
    assert np.median(shade0) < 0.01 * lit0                           # no diffuse light: the shadow is black
    ratio = np.median(shade1) / lit1
    print(f"DHI {w['dhi_wm2']:.1f} DNI {w['dni_wm2']:.1f} lit {lit0:.3f}->{lit1:.3f} shade median "
          f"{np.median(shade0):.2e}->{np.median(shade1):.3f} ratio {ratio:.4f} n_shade {shade1.size}")
    assert 0.3 * w["dhi_wm2"] / (w["dni_wm2"] + w["dhi_wm2"]) < ratio < 1.5 * w["dhi_wm2"] / w["dni_wm2"], ratio
    assert lit1 > lit0


def test_mixed_gas_scale_height_run(tmp_path):
    """REQ-043: splitting extinction 0.3/km into 0.2 + a mixed 0.1 with mixed_scale_height_m = scale_height_m gives the
    same image (1e-9); the default 8 km mixed column changes it and the metadata records both mixed keys."""
    import json

    from irsim.runner.run import run_ir_scenario

    def run(name, hom):
        d = tmp_path / name
        d.mkdir()
        cfg = p1_config(d, background={"material": "gray_0p7", "temperature_k": 300.0})
        cfg["atmosphere"] = {"model": "homogeneous", "homogeneous": {"t_air_k": 293.0, **hom}}
        out = run_ir_scenario(cfg, d / "run", backend="cpu").bundle.output_dir
        return np.load(out / "radiance_ap.npy"), json.loads((out / "metadata.json").read_text(encoding="utf-8"))

    plain, _ = run("plain", {"extinction_per_km": 0.3})
    split, _ = run("split", {"extinction_per_km": 0.2, "mixed_extinction_per_km": 0.1, "mixed_scale_height_m": 2000.0})
    np.testing.assert_allclose(split, plain, rtol=1e-9)
    tall, meta = run("tall", {"extinction_per_km": 0.2, "mixed_extinction_per_km": 0.1})
    src = meta["atmosphere_source"]
    assert src["mixed_scale_height_m"] == 8000.0 and src["mixed_extinction_per_m"] == pytest.approx(1e-4)
    assert not np.allclose(tall, plain, rtol=1e-6)


def test_extinction_follows_weather_humidity(tmp_path):
    """REQ-042: with humidity_source = weather each frame's β is β_ref + k_w·(ρ_frame − ρ_ref), ρ from the weather's
    q_gkg, p_kpa and t_air_k at the frame time. A frame at the reference humidity equals the plain run bit for bit; the
    other equals a plain run whose extinction is fixed at that frame's β; a weather file without q_gkg is refused."""
    import csv
    import json
    from datetime import datetime

    from irsim.atmosphere.models import absolute_humidity_gm3
    from irsim.runner.run import run_ir_scenario
    from irsim.thermal.model import load_weather

    times = ("2026-06-20T18:00:00Z", "2026-06-21T06:00:00Z")           # 03 h and 15 h local

    def config(name, hom, q_column=True):
        d = tmp_path / name
        d.mkdir()
        cfg = p1_config(d, times=times, background={"material": "gray_0p7", "temperature_k": 300.0})
        path = Path(cfg["thermal"]["weather_path"])
        rows = list(csv.DictReader(path.open(encoding="utf-8")))
        for r in rows:                                                  # humid nights, drier afternoons
            hour_local = (datetime.fromisoformat(r["time_utc"][:-1]).hour + 9) % 24
            r["q_gkg"] = f"{12.0 + 3.0 * math.cos(2 * math.pi * (hour_local - 3.0) / 24.0):.4f}"
            r["p_kpa"] = "100.5"
        cols = list(rows[0]) if q_column else [c for c in rows[0] if c != "q_gkg"]
        with path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, cols, extrasaction="ignore", lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        cfg["atmosphere"] = {"model": "homogeneous", "homogeneous": {"t_air_k": 293.0, **hom}}
        return d, cfg

    def run(d, cfg):
        out = run_ir_scenario(cfg, d / "run", backend="cpu").bundle.output_dir
        return np.load(out / "radiance_ap.npy"), json.loads((out / "metadata.json").read_text(encoding="utf-8"))

    d, cfg = config("probe", {"extinction_per_km": 0.3})
    t = [datetime.fromisoformat(x.replace("Z", "+00:00")) for x in times]
    series = load_weather(cfg["thermal"]["weather_path"], t[0], t[-1])
    rho = []
    for x in t:
        w = series.at((x - series.t0).total_seconds())
        rho.append(absolute_humidity_gm3(w["t_air_k"], w["q_gkg"], w["p_kpa"]))
    assert rho[0] - rho[1] > 3.0                                       # the night frame is clearly wetter
    k_w = 0.02
    hum = {"extinction_per_km": 0.3, "humidity_source": "weather", "water_extinction_per_km": k_w,
           "reference_humidity_gm3": rho[0]}
    rad, meta = run(*config("hum", hum))
    src = meta["atmosphere_source"]
    assert src["humidity_source"] == "weather" and src["humidity_gm3"] == pytest.approx(rho, rel=1e-12)
    plain, _ = run(d, cfg)
    assert np.array_equal(rad[0], plain[0]) and not np.array_equal(rad[1], plain[1])
    fixed, _ = run(*config("fixed", {"extinction_per_km": 0.3 + k_w * (rho[1] - rho[0])}))
    np.testing.assert_allclose(rad[1], fixed[1], rtol=1e-9)
    with pytest.raises(ConfigError) as ei:
        run(*config("noq", hum, q_column=False))
    assert ei.value.key == "thermal.weather_path" and ei.value.violated_rule == "missing_required"


def test_sky_takes_weather_clouds(tmp_path):
    """REQ-044: with clouds = weather each frame's sky adds the cloud term with c = cloud_pct/100 of the weather at the
    frame time. A frame with no cloud equals the plain run bit for bit; a cloudy frame is brighter where the sky is
    reflected and the metadata records the fractions; a weather file without cloud_pct is refused."""
    import csv
    import json
    from datetime import datetime

    from irsim.runner.run import run_ir_scenario

    times = ("2026-06-20T18:00:00Z", "2026-06-21T06:00:00Z")           # 03 h and 15 h local

    def config(name, hom, cloud_column=True):
        d = tmp_path / name
        d.mkdir()
        cfg = p1_config(d, times=times, background={"material": "gray_0p7", "temperature_k": 300.0})
        path = Path(cfg["thermal"]["weather_path"])
        rows = list(csv.DictReader(path.open(encoding="utf-8")))
        for r in rows:                                                  # clear nights, cloudy afternoons
            hour_local = (datetime.fromisoformat(r["time_utc"][:-1]).hour + 9) % 24
            r["cloud_pct"] = "0.0" if hour_local < 9 or hour_local >= 21 else "40.0"
        cols = list(rows[0]) if cloud_column else [c for c in rows[0] if c != "cloud_pct"]
        with path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, cols, extrasaction="ignore", lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        cfg["atmosphere"] = {"model": "homogeneous", "homogeneous": {"t_air_k": 293.0, "extinction_per_km": 0.3,
                                                                      **hom}}
        return d, cfg

    def run(d, cfg):
        out = run_ir_scenario(cfg, d / "run", backend="cpu").bundle.output_dir
        return np.load(out / "radiance_ap.npy"), json.loads((out / "metadata.json").read_text(encoding="utf-8"))

    plain, _ = run(*config("plain", {}))
    rad, meta = run(*config("cloudy", {"clouds": "weather"}))
    src = meta["atmosphere_source"]
    assert src["clouds"] == "weather" and src["cloud_fraction"] == pytest.approx([0.0, 0.4], abs=1e-12)
    assert np.array_equal(rad[0], plain[0])
    assert np.all(rad[1] >= plain[1]) and rad[1].mean() > plain[1].mean() * (1 + 1e-4)
    with pytest.raises(ConfigError) as ei:
        run(*config("nocloud", {"clouds": "weather"}, cloud_column=False))
    assert ei.value.key == "thermal.weather_path" and ei.value.violated_rule == "missing_required"
