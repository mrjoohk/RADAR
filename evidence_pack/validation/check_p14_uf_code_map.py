"""Gate 1 (P1-4, 2026-12-14): every new P1-4 UF and every revised UF maps to a function or class that exists.
Prints a Markdown table. Usage: check_p14_uf_code_map.py"""
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
NEW = {
    "UF-01-11": "config.geo:check_geo_rules",
    "UF-11-01": "geo.readers:read_geotiff_dem",
    "UF-11-02": "geo.readers:read_geopackage_buildings geo.readers:decode_gpkg_geometry",
    "UF-11-03": "geo.utm:to_utm geo.utm:from_utm geo.utm:to_lonlat geo.utm:from_lonlat",
    "UF-11-04": "geo.terrain:build_terrain_mesh",
    "UF-11-05": "geo.buildings:resolve_building_heights",
    "UF-11-06": "geo.buildings:prepare_footprints geo.buildings:build_building_prisms",
    "UF-11-07": "geo.scene:assemble_geo_scene config.geo:build_geo_scene",
    "UF-12-01": "truth.maps:locate_terrain_points", "UF-12-02": "truth.maps:test_segment_occlusion",
    "UF-12-03": "truth.maps:rasterize_building_layover", "UF-12-04": "truth.maps:assemble_truth_maps",
    "UF-08-38": "evaluation.truth_eval:measure_truth_consistency"}
REVISED = {
    "UF-01-02": "config.validate:normalize_config config.geo:normalize_geo_target",
    "UF-01-03": "config.validate:compute_derived_quantities config.geo:expanded_values",
    "UF-01-10": "config.mesh:check_mesh_structure config.mesh:check_mesh_rules",
    "UF-02-05": "trajectory:recheck_geometry", "UF-03-05": "scene:build_scene_and_mesh config.geo:scene_targets",
    "UF-03-20": "mesh:build_scene_mesh config.geo:expand_targets", "UF-03-21": "scene:_mesh_partials scene:_drop_inside",
    "UF-07-01": "products.metadata:build_model_assumptions products.metadata:_geo_assumptions",
    "UF-07-02": "products.metadata:collect_metadata", "UF-07-03": "products.metadata:validate_metadata",
    "UF-07-04": "products.metadata:write_arrays products.metadata:write_products",
    "UF-08-12": "evaluation.evaluate:evaluate_products",
    "UF-09-05": "runner.core:run_scenario runner.core:input_hash",
    "UF-09-08": "runner.raytracing_benchmark:run_raytracing_benchmark"}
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
