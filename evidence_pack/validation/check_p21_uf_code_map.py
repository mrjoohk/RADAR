"""Gate 1 (P2-1, 2026-12-19): every new P2-1 UF and every revised UF maps to a function or class that exists.
Prints a Markdown table. Usage: check_p21_uf_code_map.py"""
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
NEW = {
    "UF-01-13": "config.platform:check_p21_rules config.platform:check_generated_flight "
                "config.platform:normalize_flight_plan",
    "UF-02-07": "attitude:convert_external_states",
    "UF-02-08": "flight:generate_flight_plan",
    "UF-02-09": "flight:apply_turbulence flight:axis_system flight:discretize",
    "UF-02-10": "attitude:interpolate_attitude",
    "UF-02-11": "attitude:build_antenna_axes attitude:mount_vectors",
    "UF-02-12": "attitude:find_beam_centre attitude:aperture_reference",
    "UF-03-28": "curvature:move_points curvature:move_targets curvature:reference_point",
    "UF-08-44": "evaluation.platform_ref:predict_pointing evaluation.platform_ref:pointing_axes "
                "evaluation.platform_ref:matched_filter_peak_gain",
    "UF-08-45": "evaluation.platform_ref:pulse_peak_profile",
    "UF-08-46": "evaluation.platform_ref:accc_doppler_centroid",
    "UF-08-47": "evaluation.platform_ref:vincenty_inverse evaluation.platform_ref:ecef_to_geodetic_ref "
                "evaluation.platform_ref:enu_to_ecef_ref evaluation.platform_ref:height_above",
    "UF-08-48": "evaluation.platform_ref:turbulence_reference evaluation.platform_ref:delta_p_psd_hz",
    "UF-08-49": "evaluation.p21_eval:p21_metrics"}
REVISED = {
    "UF-01-02": "config.validate:normalize_config config.platform:normalize_flight_plan "
                "config.platform:check_platform_required",
    "UF-01-03": "config.validate:compute_derived_quantities config.platform:flight_pulse_times "
                "config.platform:beam_centre_pulse_window config.platform:generate_flight",
    "UF-01-04": "config.validate:check_config_rules config.validate:grid_spacing_limits",
    "UF-02-03": "trajectory:check_state_vectors", "UF-02-04": "trajectory:hermite_interpolate",
    "UF-02-05": "trajectory:recheck_geometry",
    "UF-02-06": "trajectory:build_platform_state trajectory:_with_attitude trajectory:yaw_anchor_rad",
    "UF-03-05": "scene:build_scene_and_mesh config.geo:scene_targets",
    "UF-04-03": "signal.geometry:antenna_frame",
    "UF-04-14": "signal.contributions:PulseContributionSource",
    "UF-04-15": "signal.synth_impulse_fft_gpu:synthesize_gpu",
    "UF-05-04": "imaging.form_slc:curvature_z_map imaging.grid:make_bp_grid",
    "UF-05-05": "imaging.bp:azimuth_weights",
    "UF-05-07": "imaging.form_slc:beam_centre_tiles imaging.bp_gpu:backproject_gpu",
    "UF-05-08": "imaging.form_slc:form_slc imaging.form_slc:aperture_coverage",
    "UF-05-09": "imaging.delay_model:stop_and_go_budget",
    "UF-05-10": "imaging.bp:subaperture_weights",
    "UF-06-01": "calibration.calibrate:compute_incidence_map",
    "UF-06-02": "calibration.calibrate:kg_at_points",
    "UF-07-01": "products.metadata:build_model_assumptions products.platform_meta:p21_assumptions",
    "UF-07-02": "products.metadata:collect_metadata products.platform_meta:platform_record",
    "UF-07-03": "products.metadata:validate_metadata",
    "UF-07-04": "products.metadata:write_products products.platform_meta:platform_arrays",
    "UF-08-06": "evaluation.evaluate:_beam_centre_cut_axes evaluation.metrics:centre_spectrum "
                "evaluation.p21_eval:los_axes",
    "UF-08-12": "evaluation.evaluate:evaluate_products",
    "UF-09-01": "runner.core:make_turbulence_rng",
    "UF-09-05": "runner.core:run_scenario",
    "UF-09-08": "runner.raytracing_benchmark:run_platform_benchmark",
    "UF-12-04": "runner.core:truth_track truth.maps:assemble_truth_maps"}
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
