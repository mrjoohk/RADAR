"""Gate 1 (P1-5, 2026-12-17): every new P1-5 UF and every revised UF maps to a function or class that exists.
Prints a Markdown table. Usage: check_p15_uf_code_map.py"""
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
NEW = {
    "UF-01-12": "config.volume:check_volume_water_rules config.volume:overlap_area",
    "UF-03-24": "scattering.wind_sea:wind_sea_spectrum scattering.wind_sea:friction_velocity",
    "UF-03-25": "scattering.volume:sample_volume_scatterers scattering.volume:VolumeRows",
    "UF-03-26": "scattering.volume:dipole_channel_amplitude scattering.volume:VolumePattern",
    "UF-03-27": "scene_volume:assign_land_cover_models",
    "UF-04-17": "signal.canopy:canopy_attenuation",
    "UF-08-39": "evaluation.volume_pred:predict_volume_sigma0",
    "UF-08-40": "evaluation.volume_pred:predict_rvog_coherence",
    "UF-08-41": "evaluation.volume_pred:predict_wind_sea_sigma0 evaluation.volume_pred:_elfouhaily_reference",
    "UF-08-42": "evaluation.volume_eval:measure_vegetation_consistency",
    "UF-08-43": "evaluation.volume_pred:measure_volume_shadow_zones evaluation.volume_eval:volume_shadow_metric",
    "UF-11-08": "geo.landcover:read_land_cover_rasters",
    "UF-11-09": "geo.landcover:lookup_land_cover",
    "UF-12-05": "truth.maps:rasterize_land_cover_truth"}
REVISED = {
    "UF-01-02": "config.volume:normalize_volume_target config.volume:normalize_bragg_scattering "
                "config.volume:normalize_land_cover",
    "UF-01-03": "config.validate:compute_derived_quantities config.validate:scene_regions",
    "UF-01-08": "config.incidence:face_incidence_range",
    "UF-02-05": "trajectory:recheck_geometry",
    "UF-03-04": "scene_volume:append_volume_rows scene_volume:ground_canopy",
    "UF-03-05": "scene:build_scene_and_mesh scene_volume:polygon_volume_block config.volume:expand_volume_target",
    "UF-03-14": "scattering.surface:surface_backscatter", "UF-03-17": "scattering.channel:ChannelPattern",
    "UF-04-07": "signal.geometry:aspect_sigma_phase", "UF-04-15": "signal.synth_impulse_fft_gpu:_aspect_sigma",
    "UF-07-01": "products.metadata:build_model_assumptions products.metadata:_volume_assumptions",
    "UF-07-02": "products.metadata:collect_metadata", "UF-07-03": "products.metadata:validate_metadata",
    "UF-07-04": "products.metadata:write_arrays",
    "UF-08-12": "evaluation.evaluate:evaluate_products evaluation.evaluate:_p15_metrics",
    "UF-08-18": "evaluation.coherence_pred:predict_pair_coherence",
    "UF-08-24": "evaluation.pair:evaluate_pair evaluation.pair:_canopy_mu",
    "UF-08-30": "evaluation.pol_eval:_volume_region",
    "UF-09-01": "runner.core:make_volume_rng",
    "UF-09-05": "runner.core:run_scenario runner.core:input_hash",
    "UF-09-08": "runner.raytracing_benchmark:run_raytracing_benchmark",
    "UF-10-04": "raytracing.visibility:compute_visibility",
    "UF-10-09": "raytracing.mixed:trace_mixed_paths raytracing.mixed:_surfaces",
    "UF-11-07": "geo.scene:assemble_geo_scene geo.landcover:summarize_region",
    "UF-12-04": "truth.maps:assemble_truth_maps"}
bad = 0
for title, table in (("new", NEW), ("revised", REVISED)):
    print(f"| UF ({title}) | code |\n|---|---|")
    for uf, names in table.items():
        for n in names.split():
            mod, attr = n.split(":")
            obj = importlib.import_module("radarsim." + mod)
            try:
                for a in attr.split("."):
                    obj = getattr(obj, a)
            except AttributeError:
                bad += 1
                print("MISSING", uf, n)
        print(f"| {uf} | {', '.join('`' + n.replace(':', '.') + '`' for n in names.split())} |")
print(f"new {len(NEW)}, revised {len(REVISED)}, missing {bad}")
sys.exit(1 if bad else 0)
