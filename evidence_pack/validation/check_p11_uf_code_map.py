"""(2026-12-14: UF-09-04 is profile_stage and UF-09-05 is run_scenario with input_hash, as in rd/if_decomposition.md.)
Gate 1: every new P1-1 UF and every revised UF maps to a function or class that exists (2026-12-11).
Prints a Markdown table. Usage: check_p11_uf_code_map.py"""
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
NEW = {
    "UF-01-09": "config.mesh:load_mesh_source", "UF-01-10": "config.mesh:check_mesh_structure config.mesh:check_mesh_rules",
    "UF-03-19": "mesh:building_polygons", "UF-03-20": "mesh:build_scene_mesh", "UF-03-21": "mesh:sample_triangle scene:_mesh_partials",
    "UF-03-22": "scattering.reflection:coherent_reflection scattering.reflection:reflect_field",
    "UF-03-23": "scattering.bistatic:bistatic_spm",
    "UF-08-31": "evaluation.raytracing_pred:shadow_interval", "UF-08-32": "evaluation.raytracing_eval:measure_shadow",
    "UF-08-33": "evaluation.raytracing_pred:reference_bistatic_spm", "UF-08-34": "evaluation.raytracing_pred:predict_double_bounce",
    "UF-08-35": "evaluation.raytracing_eval:measure_line", "UF-08-36": "evaluation.raytracing_pred:predict_mesh_rcs",
    "UF-08-37": "evaluation.raytracing_eval:evaluate_block_update",
    "UF-09-08": "runner.raytracing_benchmark:run_raytracing_benchmark",
    "UF-10-01": "raytracing.blocks:plan_blocks", "UF-10-02": "raytracing.bvh:build_bvh",
    "UF-10-03": "raytracing.intersect:Intersector.query", "UF-10-04": "raytracing.visibility:compute_visibility",
    "UF-10-05": "raytracing.equivalent:equivalent_position", "UF-10-06": "raytracing.tubes:ray_tubes",
    "UF-10-07": "raytracing.chains:propagate_tubes", "UF-10-08": "raytracing.chains:po_amplitude",
    "UF-10-09": "raytracing.mixed:trace_mixed_paths", "UF-10-10": "raytracing.scene:trace_scene",
    "UF-10-11": "raytracing.equivalent:CellAccumulator"}
REVISED = {
    "UF-01-02": "config.validate:normalize_config config.mesh:normalize_mesh_target",
    "UF-01-03": "config.validate:compute_derived_quantities", "UF-01-04": "config.validate:check_config_rules",
    "UF-01-08": "config.mesh:mesh_face_incidence", "UF-02-05": "trajectory:recheck_geometry",
    "UF-03-04": "scene:HalfspacePattern", "UF-03-05": "scene:build_scene_and_mesh", "UF-03-08": "scene_structure:sample_face",
    "UF-04-02": "signal.contributions:active_rows", "UF-04-07": "signal.geometry:illumination_factor signal.geometry:row_segments",
    "UF-04-12": "signal.registry:RawSynthesizer.capabilities", "UF-04-14": "signal.synth_impulse_fft:ImpulseFftSynthesizer",
    "UF-04-15": "signal.synth_impulse_fft_gpu:synthesize_gpu", "UF-07-01": "products.metadata:build_model_assumptions products.metadata:_raytracing_assumptions",
    "UF-07-02": "products.metadata:collect_metadata", "UF-07-03": "products.metadata:validate_metadata", "UF-08-12": "evaluation.raytracing_eval:raytracing_metrics",
    "UF-08-30": "evaluation.raytracing_eval:polarimetric_double_bounce", "UF-09-04": "runner.core:profile_stage",
    "UF-09-05": "runner.core:run_scenario runner.core:input_hash"}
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
