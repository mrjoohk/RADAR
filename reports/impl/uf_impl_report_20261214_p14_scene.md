# UF Implementation Report — P1-4 scene truth data (REQ-037 ~ REQ-042)

Date: 2026-12-14, revised 2026-12-15 (Q-46)
Gate G2: PASS (`rd/uf_if_coverage_review.md`, P1-4 section)
Scope: the 13 new UFs (IF-11, IF-12, UF-01-11, UF-08-38) and the 14 revised UFs. Not committed.

## Summary

| Item | Result |
|---|---|
| New UFs | 13 / 13 implemented |
| Revised UFs | 14 / 14 implemented |
| UF → code map | 0 missing (`evidence_pack/validation/check_p14_uf_code_map.py`) |
| Declared test references in `rd/uf.md` and `rd/requirements.md` | 738 / 738 present; all 78 `(PLANNED P1-4)` markers removed (10 in requirements, 68 in uf) |
| Regression (P0 5 + P1-2 6 + P1-1 5 scenes, CPU sha256, P14-D7) | 16 / 16 equal to the records taken before the change (`evidence_pack/p1_scene/p14_regression_cpu_20261214.txt`) |
| Full test suite | 751 passed, 1 failed, 0 skipped in 65 min (`evidence_pack/validation/junit_full_20261215.xml`; `tests/ir` belongs to another session and was left out). The failure was the P1-2 GPU regression pre-check: the NVIDIA driver changed from 13010 to 13050 since its record, so it refused to compare. After the record was renewed on 2026-12-16 (below) the suite was rerun: 752 passed, 0 failed, 0 skipped in 95 min (`evidence_pack/validation/junit_full_20261216.xml`; 30 min longer than on 2026-12-15, cause not examined) |
| Acceptance | REQ-037 ~ REQ-042 met. The GEOREG0 main run of REQ-041 / REQ-042 was changed from max_order 2 to max_order 1 by the user on 2026-12-15 (Q-46, below) |

## New code

| Area | Files |
|---|---|
| IF-11 geo data → scene | `geo/{readers,utm,terrain,buildings,scene}.py`, `config/geo.py` |
| IF-12 truth maps | `truth/{__init__,maps}.py` |
| UF-08-38 truth consistency | `evaluation/truth_eval.py` |
| Wiring | `runner/core.py` (geo stage, truth_maps stage), `products/metadata.py` (truth arrays, scene_geo, truth_maps, P1-A30 ~ A35 sentences), `schemas/metadata.schema.json`, `evaluation/evaluate.py`, `runner/raytracing_benchmark.py` (GEOREG0 record) |

## Acceptance results (evidence in `evidence_pack/p1_scene/`)

| REQ | Check | Measured | Limit |
|---|---|---|---|
| 037 | building vertices, own UTM vs QGIS (4,469 vertices) | max 5.1e-9 m | 1 mm |
| 037 | UTM and ENU round trips | 3.3e-9, 2.4e-9 m | 1e-6 m |
| 038 | flat DEM: triangle normal to local zenith | 5.7e-5 rad | 1e-4 rad |
| 038 | GEOREG0: terrain σ sum vs 3D area outside footprints | +0.012 % | ±1 % |
| 039 | GEOREG0 buildings | 89 rows, fid 289 excluded ("footprint outside DEM"), 88 included (osm_height 38, default 50) | as specified |
| 040 | BOX0 on flat DEM: shadow, building, layover interval ends | worst 0.35, 0.15, 0.35 cell | ±1 cell |
| 041 | GEOREG0 CPU run | warnings MESH_FACE_GRAZING, WORKERS_CAPPED only (148); 4,010,486 sub-scatterers; five maps and scene_geo written | allowed list; ≤ 1e7 |
| 041 | shadow depth (CPU run, max_order 1) | 18.42 dB; 11,858 shadow and 192,855 ground pixels | ≥ 10 dB; ≥ 1e3 each |
| 041 | shadow = false control (GPU) | depth 1.87 dB on the same 11,858 shadow pixels | ±3 dB |
| 042 | peak host memory CPU / GPU | 2.15 / 2.03 GB (GPU device 4.05 GB) | ≤ 8 GB |
| 042 | SLC GPU vs CPU; GPU repeat; truth maps | 1.7e-8; sha256 equal; all five bit-identical | ≤ 1e-4; equal; bit-identical |

GEOREG0 record: `reports/performance/p1_geo_georeg0.json` (max_order 1, 1,822 pulses, 50 blocks, 2,345 triangles, no equivalent scatterers).

| Stage (s) | CPU | GPU |
|---|---|---|
| geo (read, terrain, buildings) | 2.6 (0.01, 0.32, 0.17) | 2.4 (0.01, 0.30, 0.16) |
| scene | 4.8 | 4.5 |
| visibility | 1,189 | 16 |
| raw | 2,888 | 873 |
| bp | 247 | 0.6 |
| truth maps (CPU on both) | 17.3 | 16.9 |
| total | 4,447 | 926 |

## The main run changed on 2026-12-15 (Q-46)

- The design (P14-D5) estimated two blocks from the processed aperture (0.158°). The block count depends on the change of instantaneous squint across the scene: 607 m of track at 7,071 m range is 4.9°. With the default block_deg 0.1° this gives 50 blocks.
- At max_order 2, the GPU run had 4.8e10 order-1 and 3.9e10 order-2 rays and 7.9e7 equivalent scatterers. It took 4.2 hours (paths 15,285 s), and the peak host memory was 20.6 GB, above the 8 GB of REQ-042. The CPU run was stopped.
- The user chose max_order 1 for the main run. The shadow and layover check against the truth maps is unchanged. Double bounce stays validated on the synthetic scenes (REQ-034, REQ-036 URBAN0).
- Written back to REQ-041, REQ-042, Q-46 and P14-D5. The separate max_order 1 runs of the first design are no longer needed: the depth is read from the main CPU run, and only the shadow = false control is an extra GPU run.

## Speed-ups made during implementation (results bit-identical)

| Step | Before | After | How |
|---|---|---|---|
| truth maps (GEOREG0) | 245 s | 20 s | global bounding-box prefilter of prisms and terrain triangles in the occlusion test |
| terrain mesh (GEOREG0) | 16.6 s | 0.33 s | footprint bounding-box prefilter in `build_terrain_mesh` |

The five truth maps, and the vertices, triangles, indices and records of the terrain, were compared before and after.

## Fixes during implementation

- Truth product names were missing from `ARRAY_NAMES`, so `write_arrays` refused them.
- The benchmark counted sub-scatterers of `mesh` targets only; buildings (`building`) are counted too.
- Two unit-test expectations were wrong, not the code: the fold-over test slope must rise away from the radar, and the back-wall test must allow wall pixels inside the footprint interval.

## The GPU regression pre-check and the driver update

`test_p0_and_p13_configs_match_recorded_hashes` compares GPU hashes of the P0 and P1-3 scenes with a record that carries a
device fingerprint (`evidence_pack/p1_scattering/regression_hashes_gpu.json`). The driver of the RTX 5080 is now 13050
(record 13010), so the check exited with status 2 instead of comparing; this is its designed behaviour, not a regression.
The P0 scenes are also in the P1-4 CPU regression (16 / 16 equal). The P1-3 scenes were checked on the CPU with
`regression_check.py check --backend cpu`: 11 / 11 equal to the CPU record on 2026-12-15 (`evidence_pack/p1_scene/p13_regression_cpu_20261215.txt`, 95 min).

On 2026-12-16 the GPU record was renewed for driver 13050. `record-gpu` ran in a temporary worktree at commit c4a03ab,
so the record holds code from before P1-4. Every product sha256 equals the 2026-12-08 record; only the driver, the date
and the timings changed. `check --backend gpu` on the P1-4 code then gave 11 / 11 equal, and
`test_p0_and_p13_configs_match_recorded_hashes` passes (`evidence_pack/p1_scene/p13_regression_gpu_20261216.txt`).

## Limits

- COP30 is a surface model, so terrain under buildings may be raised (P1-A30). Recorded, not corrected.
- Truth maps assume a straight horizontal track (zero-Doppler geometry). A curved track would need a per-point search.
- Double bounce is not part of the GEOREG0 acceptance (Q-46).
- The URBAN0 E2E test in the full suite judged the finished 2026-12-10 runs (`RADAR_URBAN0_WORK`); its GPU repeat on the current code gave the same SLC sha256.

## UF to code

All paths are under `src/radarsim`. Checked by `evidence_pack/validation/check_p14_uf_code_map.py`.

| UF (new) | code |
|---|---|
| UF-01-11 | `config.geo.check_geo_rules` |
| UF-11-01 | `geo.readers.read_geotiff_dem` |
| UF-11-02 | `geo.readers.read_geopackage_buildings`, `geo.readers.decode_gpkg_geometry` |
| UF-11-03 | `geo.utm.to_utm`, `geo.utm.from_utm`, `geo.utm.to_lonlat`, `geo.utm.from_lonlat` |
| UF-11-04 | `geo.terrain.build_terrain_mesh` |
| UF-11-05 | `geo.buildings.resolve_building_heights` |
| UF-11-06 | `geo.buildings.prepare_footprints`, `geo.buildings.build_building_prisms` |
| UF-11-07 | `geo.scene.assemble_geo_scene`, `config.geo.build_geo_scene` |
| UF-12-01 | `truth.maps.locate_terrain_points` |
| UF-12-02 | `truth.maps.test_segment_occlusion` |
| UF-12-03 | `truth.maps.rasterize_building_layover` |
| UF-12-04 | `truth.maps.assemble_truth_maps` |
| UF-08-38 | `evaluation.truth_eval.measure_truth_consistency` |

| UF (revised) | code |
|---|---|
| UF-01-02 | `config.validate.normalize_config`, `config.geo.normalize_geo_target` |
| UF-01-03 | `config.validate.compute_derived_quantities`, `config.geo.expanded_values` |
| UF-01-10 | `config.mesh.check_mesh_structure`, `config.mesh.check_mesh_rules` |
| UF-02-05 | `trajectory.recheck_geometry` |
| UF-03-05 | `scene.build_scene_and_mesh`, `config.geo.scene_targets` |
| UF-03-20 | `mesh.build_scene_mesh`, `config.geo.expand_targets` |
| UF-03-21 | `scene._mesh_partials`, `scene._drop_inside` |
| UF-07-01 | `products.metadata.build_model_assumptions`, `products.metadata._geo_assumptions` |
| UF-07-02 | `products.metadata.collect_metadata` |
| UF-07-03 | `products.metadata.validate_metadata` |
| UF-07-04 | `products.metadata.write_arrays`, `products.metadata.write_products` |
| UF-08-12 | `evaluation.evaluate.evaluate_products` |
| UF-09-05 | `runner.core.run_scenario`, `runner.core.input_hash` |
| UF-09-08 | `runner.raytracing_benchmark.run_raytracing_benchmark` |
