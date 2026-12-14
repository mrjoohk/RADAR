# UF Implementation Report — P1-1 mesh ray tracing (REQ-031 ~ REQ-036)

Date: 2026-12-10, revised 2026-12-11 (Q-37)
Gate G2: PASS (`rd/uf_if_coverage_review.md`, P1-1 section)
Scope: the 26 new UFs (IF-10 and additions to IF-01, IF-03, IF-08, IF-09) and the 20 revised UFs. Not committed.

## Summary

| Item | Result |
|---|---|
| New UFs | 26 / 26 implemented |
| Revised UFs | 20 / 20 implemented |
| Declared test references in `rd/uf.md` and `rd/requirements.md` | 661 / 661 present after the 3-Gate validation (two P1-1 names were only aliases of other tests before) |
| REQ-031 regression (P0 5 + P1-3 6 + P1-2 6 scenes, CPU sha256) | 17 / 17 equal to the records taken before the change (`evidence_pack/p1_raytracing/p11_regression_cpu_20261210.txt`) |
| Full test suite | 630 passed, then 50 tests added in the 3-Gate validation: 680 passed, 0 failed, 0 skipped (`evidence_pack/validation/junit_full_20261211.xml`; `tests/ir` belongs to another session and was left out; the URBAN0 test judged the finished CPU and GPU runs instead of repeating the 106-minute CPU run) |
| Acceptance | REQ-031 ~ REQ-036 met. One criterion each of REQ-032 and REQ-036 was revised by the user on 2026-12-11 (Q-37, below) |

## New code

| Area | Files |
|---|---|
| Input, mesh | `config/mesh.py`, `mesh.py` |
| Reflection, bistatic SPM | `scattering/reflection.py`, `scattering/bistatic.py` |
| IF-10 | `raytracing/{blocks,bvh,intersect,visibility,tubes,chains,equivalent,mixed,scene}.py` |
| Prediction, metrics | `evaluation/raytracing_pred.py`, `evaluation/raytracing_eval.py` |
| Benchmark (UF-09-08) | `runner/raytracing_benchmark.py` |

## Acceptance results (evidence in `evidence_pack/p1_raytracing/`)

| REQ | Check | Measured | Limit |
|---|---|---|---|
| 031 | BOX0 building vs the same five P1-3 faces | positions, phases, sigma, SLC bit-identical | bit-identical |
| 032 | shadow edges of BOX0 (−14.99, +5 m) | −14.866, +4.916 m (0.35 and 0.24 cell) | ±1 cell (0.353 m) |
| 032 | outside ground change; shadow off | 0.002 dB; 0.004 dB | ±0.5 dB |
| 032 | shadow depth | 28.0 dB | ≥ 20 dB |
| 033 | plate, dihedral, trihedral, concrete plate vs analytic RCS (dB) | +0.17, −0.06, −0.08, −0.11 | ±0.5, ±1.0, ±1.0, ±0.5 |
| 033 | dihedral HH−VV phase; max_order 1 drop of the corner reflectors | 180.0°; > 40 dB | 180 ± 10°; ≥ 20 dB |
| 034 | BOX1 line position; length | 4.997 m; 60.9 m | 5.0 ± 0.177 m; 60 ± 2.26 m |
| 034 | line energy HH, VV vs prediction | −0.05, −0.05 dB | ±1.0 dB |
| 034 | line HH/VV; co-pol phase | −0.001 dB; 0.002° off | ±0.5 dB; ±10° |
| 034 | mixed-path family sums; max_order 1 energy | < 0.001 dB; −0.50 dB | ±0.5; ±1.5 dB |
| 035 | default block 0.8° vs pulse update | −48.0 dB; shadow edge 0.0007 cell (max_order 1 runs), line < 0.0001 cell | −30 dB, 0.1 cell |
| 035 | the same at max_order 1, without the bright line (record only) | −37.2 dB | none |
| 036 | SLC GPU vs CPU; equivalent scatterers; visibility | 3.0e-9; 5,475,077 on both; 0 different pairs | ≤ 1e-4 each |
| 036 | GPU repeat; peak host memory CPU / GPU | sha256 equal; 5.0 / 3.3 GB | equal; ≤ 8 GB |
| 036 | front-row line positions (50 m) | 49.992, 49.997, 49.996 m | ±0.177 m |
| 036 | back-row far shadow edges, max_order 1 run | 0.04, 0.48, 0.64 cell | ±1 cell |

URBAN0 has 4,085,531 sub-scatterers, 1,218 pulses, 5 blocks, 257 million rays and 5.5 million equivalent scatterers.
Record: `reports/performance/p1_raytracing_urban0.json`. GPU 166 s in total, of which raw synthesis 131 s and paths 20 s; CPU 6,370 s, of which raw synthesis 4,934 s (one worker, capped by the 8 GB budget), paths 1,087 s and imaging 250 s.
The CPU time was taken while a regression run used the same machine, so it is an upper value.

## The two criteria revised on 2026-12-11 (Q-37)

1. **REQ-032 shadow depth and edges.**
   - As first specified, the depth was 16.4 dB (limit 20). A sigma0 wall keeps −10 dB at 89 degrees of incidence and drops to zero the moment the radar passes its plane, so the side walls were switched on for half of the aperture and the sharp cut spread their return into the shadow.
   - The side and back walls are now rough concrete SPM, which the grazing rule already zeroes above 70 degrees.
   - The edge is now 6 dB below the bright area beside it, instead of halfway in dB between ground and shadow. The halfway rule read the near edge 1.16 cells off on average over 12 seeds, because that level lies on the skirt of the bright layover.
   - The −3 dB first proposed was dropped: speckle moved it by up to 1.61 cells. At −6 dB the largest error over 12 seeds is 0.53 cell, and 0.64 cell over 4 seeds of URBAN0 (`evidence_pack/p1_raytracing/shadow/edge_rule/`).
2. **REQ-036 back-row shadows.**
   - The coherent wall-ground lines of URBAN0 reach about 60 dB above the ground, and their range sidelobes cover the shadows at the same azimuth. With the first rule two edges were 1.56 and 1.70 cells off and one was not found.
   - The shadow is now judged in the max_order 1 run of the same scene. The shadow-edge shift of REQ-035 is read the same way: with the −6 dB rule the full runs gave no edge at all, so the first value (below 0.0002 cell) was not a shadow edge.

## Deviations from the design, written back to `rd/uf.md`

| UF | Change |
|---|---|
| UF-10-09 | sign of the Oh and sigma0 matrix: f = [[−s_hh, −s_hv], [s_hv, s_vv]]; the scatterer-to-radar leg of order 2 is checked too |
| UF-10-03 | the CPU traversal is breadth-first (same result) |
| UF-10-11 | path_tri is the first tube of the cell |
| UF-08-34, 08-36 | the aperture mean includes the two-way antenna pattern (was 1.3 dB in URBAN0); the single-scatter part includes the other faces of the building |
| UF-03-23 | back-scatter limit tolerance 1e-9 → 1e-7 (rounding of the P1-2 rotation) |
| UF-09-08 | the finer-block reference replaces the pulse reference: the URBAN0 pulse run needs about 70 million rows (estimate), more than 8 GB. Measured 0.8° vs 0.2°: −34.5 dB |

## Existing defects found and fixed

1. `pol_eval.py::_peak_values` cut each channel's chip at that channel's own peak, so two channels could be one pixel apart. All channels are now read in the window of the strongest channel.
2. `contributions.py`: in a channel run, a chunk without a ChannelPattern row had no phase column. It is now filled with the scatterer phase.

## Fixed in the 3-Gate validation (2026-12-11)

`reports/validation/uf_chain_validation_post_impl_20261211.md` lists the findings. The numbers above are unchanged:
the URBAN0 GPU image is bit-identical before and after.

## Limits

- The −48 dB of REQ-035 is an energy ratio dominated by one bright line. Without the line (max_order 1) the difference is −37.2 dB, still inside the −30 dB limit.
- The bistatic prediction solves the first-order boundary equations numerically instead of copying the closed form, but both rest on first-order SPM. An error of that approximation itself would not show.
- The wall-ground line assumes a perfectly flat wall and ground apart from a 1 mm roughness. Real facades are much weaker.

## UF to code

All paths are under `src/radarsim`. Checked by `evidence_pack/validation/check_p11_uf_code_map.py`.

| UF (new) | code |
|---|---|
| UF-01-09 | `config.mesh.load_mesh_source` |
| UF-01-10 | `config.mesh.check_mesh_structure`, `config.mesh.check_mesh_rules` |
| UF-03-19 | `mesh.building_polygons` |
| UF-03-20 | `mesh.build_scene_mesh` |
| UF-03-21 | `mesh.sample_triangle`, `scene._mesh_partials` |
| UF-03-22 | `scattering.reflection.coherent_reflection`, `scattering.reflection.reflect_field` |
| UF-03-23 | `scattering.bistatic.bistatic_spm` |
| UF-08-31 | `evaluation.raytracing_pred.shadow_interval` |
| UF-08-32 | `evaluation.raytracing_eval.measure_shadow` |
| UF-08-33 | `evaluation.raytracing_pred.reference_bistatic_spm` |
| UF-08-34 | `evaluation.raytracing_pred.predict_double_bounce` |
| UF-08-35 | `evaluation.raytracing_eval.measure_line` |
| UF-08-36 | `evaluation.raytracing_pred.predict_mesh_rcs` |
| UF-08-37 | `evaluation.raytracing_eval.evaluate_block_update` |
| UF-09-08 | `runner.raytracing_benchmark.run_raytracing_benchmark` |
| UF-10-01 | `raytracing.blocks.plan_blocks` |
| UF-10-02 | `raytracing.bvh.build_bvh` |
| UF-10-03 | `raytracing.intersect.Intersector.query` |
| UF-10-04 | `raytracing.visibility.compute_visibility` |
| UF-10-05 | `raytracing.equivalent.equivalent_position` |
| UF-10-06 | `raytracing.tubes.ray_tubes` |
| UF-10-07 | `raytracing.chains.propagate_tubes` |
| UF-10-08 | `raytracing.chains.po_amplitude` |
| UF-10-09 | `raytracing.mixed.trace_mixed_paths` |
| UF-10-10 | `raytracing.scene.trace_scene` |
| UF-10-11 | `raytracing.equivalent.CellAccumulator` |

| UF (revised) | code |
|---|---|
| UF-01-02 | `config.validate.normalize_config`, `config.mesh.normalize_mesh_target` |
| UF-01-03 | `config.validate.compute_derived_quantities` |
| UF-01-04 | `config.validate.check_config_rules` |
| UF-01-08 | `config.mesh.mesh_face_incidence` |
| UF-02-05 | `trajectory.recheck_geometry` |
| UF-03-04 | `scene.HalfspacePattern` |
| UF-03-05 | `scene.build_scene_and_mesh` |
| UF-03-08 | `scene_structure.sample_face` |
| UF-04-02 | `signal.contributions.active_rows` |
| UF-04-07 | `signal.geometry.illumination_factor`, `signal.geometry.row_segments` |
| UF-04-12 | `signal.registry.RawSynthesizer.capabilities` |
| UF-04-14 | `signal.synth_impulse_fft.ImpulseFftSynthesizer` |
| UF-04-15 | `signal.synth_impulse_fft_gpu.synthesize_gpu` |
| UF-07-01 | `products.metadata.build_model_assumptions`, `products.metadata._raytracing_assumptions` |
| UF-07-02 | `products.metadata.collect_metadata` |
| UF-07-03 | `products.metadata.validate_metadata` |
| UF-08-12 | `evaluation.raytracing_eval.raytracing_metrics` |
| UF-08-30 | `evaluation.raytracing_eval.polarimetric_double_bounce` |
| UF-09-04 | `runner.core.profile_stage` |
| UF-09-05 | `runner.core.run_scenario`, `runner.core.input_hash` |
