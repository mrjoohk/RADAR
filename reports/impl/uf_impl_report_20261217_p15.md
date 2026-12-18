# UF Implementation Report — P1-5 volume (vegetation) and wind-sea scattering (REQ-043 ~ REQ-049)

Date: 2026-12-17
Gate G2: PASS (`rd/uf_if_coverage_review.md`, P1-5 section)
Scope: the 14 new UFs (UF-01-12, UF-03-24 ~ 27, UF-04-17, UF-08-39 ~ 43, UF-11-08 ~ 09, UF-12-05) and the 25 revised UFs. Not committed.

## Summary

| Item | Result |
|---|---|
| New UFs | 14 / 14 implemented |
| Revised UFs | 25 / 25 implemented |
| UF → code map | 0 missing (`evidence_pack/validation/check_p15_uf_code_map.py`, table in `evidence_pack/p1_volume/uf_code_map_20261217.md`) |
| `(PLANNED P1-5)` markers | all 80 removed (73 in uf, 12 in requirements, counted by line); declared test references 833 / 833 present, 0 planned, 0 missing (uf-chain-validator `validate_test_paths.py`) |
| Unit tests | 727 passed, 0 failed, 0 skipped (`evidence_pack/validation/junit_unit_20261217_p15.xml`) |
| P1-5 integration and e2e tests | 10 + 3 passed, 0 skipped (each file run on its own; GEOREG0 runs took 1.5 and 1.7 h) |
| Regression, P0 5 + P1-2 6 + P1-1 5 scenes (CPU sha256) | 16 / 16 equal to the records taken before P1-5 (`evidence_pack/p1_volume/regression/p15_regression_cpu_20261217.txt`) |
| Regression, GEOREG0 (SLC, σ⁰, five truth maps) | bit-identical to the record made on the CPU with commit e3e2a03 (`georeg0_hashes_before_p15.json`, `georeg0_hashes_after_p15.json`) |
| Acceptance | REQ-043 ~ REQ-049 met. The REQ-048 vegetation-share criterion was revised by the user on 2026-12-17 (Q-55, below) |

## New code

| Area | Files |
|---|---|
| Config (UF-01-02, UF-01-12) | `config/volume.py` (kind volume, bragg_wind, geo land_cover; P1-5 boundary rules; polygon overlap area) |
| Wind sea (UF-03-24) | `scattering/wind_sea.py` (Elfouhaily 1997 spectrum, Wu 1982 drag coefficient, wind angle, rms height) |
| Volume rows (UF-03-25, UF-03-26) | `scattering/volume.py` (dipole sub-scatterers in the canopy layer, dipole channel amplitude, VolumePattern) |
| Scene assembly (UF-03-27, UF-03-04/05) | `scene_volume.py` (land-cover model assignment, volume blocks, rows appended after all targets) |
| Canopy attenuation (UF-04-17) | `signal/canopy.py` |
| Land cover (UF-11-08, UF-11-09) | `geo/landcover.py` |
| Predictions and metrics (UF-08-39 ~ 43) | `evaluation/volume_pred.py`, `evaluation/volume_eval.py` |
| Truth maps (UF-12-05) | `truth/maps.py` (`rasterize_land_cover_truth`, legend 4 vegetation and 5 water, two new arrays) |
| Wiring | `types.py`, `scene.py`, `mesh.py`, `scattering/{surface,channel}.py`, `raytracing/mixed.py`, `signal/{geometry,contributions,synth_impulse_fft_gpu}.py`, `runner/{core,raytracing_benchmark}.py`, `products/metadata.py`, `schemas/metadata.schema.json`, `evaluation/{evaluate,coherence_pred,pair,pol_eval}.py`, `config/{validate,schema,geo}.py`, `geo/scene.py` |

## Acceptance results (evidence in `evidence_pack/p1_volume/`)

| REQ | Check | Measured | Limit |
|---|---|---|---|
| 043 | GEOREG0 terrain rows: class share vs class share of the terrain area outside the footprints | tree 17.59 / 17.64 %, built-up 80.11 / 80.04 %, cropland 1.68 / 1.69 %, bare 0.32 / 0.32 %, grass 0.30 / 0.31 % | ±1 %p |
| 043 | GEOREG0 scene with land cover | 4,393,028 rows, 382,542 volume rows, canopy height from data for 555 pixels and from the class default for 28 (nodata) | ≤ 1e7 |
| 044 | FOREST0, 30°/45°/60°, HH/VV/HV: mean σ⁰ vs layer prediction | worst 0.07 dB; ≥ 13,604 cells per look; same look trend as predicted | ±0.5 dB, ≥ 1e4 |
| 044 | FOREST0 / FOREST0B ground attenuation τ² | −7.12 dB vs −7.07 dB | ±0.5 dB |
| 045 | FOREST0 polarimetry | HV/VV −4.81 dB, HH/VV −0.08 dB, \|γ_hhvv\| 0.336 (14,000 cells) | −4.77 ± 0.3, 0 ± 0.3, 0.33 ± 0.05 |
| 045 | FOREST1 RVoG, μ ≈ 0 and μ ≈ 0.5, B⊥ 0/10/20 m | \|γ\| within 0.011 of RVoG (1.000 at B⊥ 0); h_c within 0.20 m (9.35/9.63 m and 6.17/5.97 m) | ±0.05, ≥ 0.99, ±1 m |
| 046 | WATER0, U10 5/10 m/s, φ_w 0/90°, look 30/45°, HH/VV (16 cases) | worst 0.03 dB; upwind/crosswind ratio within 0.01 dB; 10 m/s brighter than 5 m/s in all; ≥ 68,334 cells | ±0.5 dB, ±0.3 dB |
| 047 | canopy behind BOX1, shadow on | fully shadowed zone 21.4 dB darker (2,163 and 17,922 pixels) | ≥ 10 dB, ≥ 100 |
| 047 | shadow off control | 0.12 dB | ±3 dB |
| 047 | canopy in front of the BOX1 wall (max_order 2) vs the same polygon without canopy | 321,772 equivalent scatterers, all arrays bit-identical | bit-identical |
| 049 | FOREST0 VV and WATER0 VV, CPU vs GPU, GPU repeat | 1.7e-9 and 2.5e-8; SLC sha256 equal | ≤ 1e-4; equal |

## Changes to the design during implementation

- **Phase sign of the canopy phase centre (UF-08-24).** The echo carries exp(−j4πR/λ). So arg(s_a·s_b*) of a point raised by h along n is (4π/λ)·h·n·(l_a − l_b), where l is the unit vector from the point to the antenna. The design divided the mean phase by k_z. The first FOREST1 run gave −9.35 m against +9.34 m predicted. The measurement now divides by s·k_z, with s = sign(n·(l_a − l_b)), and records `phase_per_height_sign` (−1 for the REQ-017 pair, whose second track is shifted upward). `rd/uf.md` UF-08-24 records this.
- **Units of the normalized config (UF-01-02).** The design converted dB/m to Np/m, γ⁰ dB to linear and wind_dir_deg to rad during normalization. The code keeps config units in the normalized form and converts where the values are used (`scene_volume.kappa_np`, `gamma0_lin`, `mesh.scattering_spec`), like the other target sub-dictionaries. `rd/uf.md` UF-01-02 records this.
- **Sidelobe sources of the vegetation check (UF-08-42).** The leakage sources are the non-vegetation pixels. A homogeneous canopy's own sidelobes do not bias its mean, and with the canopy as a source every forest pixel was excluded in the unit test.
- **Profile stages (UF-09-02, UF-09-05).** `land_cover` (raster read and lookup) and `volume` (land-cover assignment, volume blocks, appended rows) are their own stages. `GeoScene.timing_s` has a `land_cover` key only when land cover is used, so the P1-4 record fields stay as they were.
- **Performance record (UF-09-08).** `run_raytracing_benchmark(..., record_name=VOLUME_RESULT_NAME, geo_fields=True)` adds `stage_s.land_cover`, `stage_s.volume`, `n_volume_subscatterers`, `n_water_subscatterers` and `class_sub_scatterers` when land cover is used.

## GEOREG0 (REQ-048, REQ-049)

| REQ | Check | Measured | Limit |
|---|---|---|---|
| 049 | GEOREG0 without land cover, CPU, P1-5 code vs the e3e2a03 record | SLC, σ⁰ and five truth maps bit-identical (`georeg0_hashes_after_p15.json`) | equal |
| 049 | land-cover GEOREG0, CPU vs GPU; GPU repeat; seven truth maps | 1.2e-8; SLC sha256 equal; all seven bit-identical | ≤ 1e-4; equal; bit-identical |
| 049 | peak host memory CPU / GPU | 2.55 / 2.55 GB (GPU device 4.09 GB) | ≤ 8 GB |
| 048 | warnings; sub-scatterers | MESH_FACE_GRAZING, WORKERS_CAPPED only; 4,010,486 + 382,542 volume (no water) | allowed list; ≤ 1e7 |
| 048 | vegetation σ⁰ vs prediction (after the slope fix below) | −0.51 dB over 12,703 pixels (3-Gate 2026-12-18, after F-05/F-07: −0.51 dB over 12,576 pixels) | ±1 dB, ≥ 1e3 |
| 048 | share of 4 among the {1, 4, 5} pixels whose terrain point is inside the region vs an independent land-cover lookup at the same points (Q-55) | 22.87 % vs 23.19 % over 304,157 pixels; 99.4 % of pixels agree | ±2 %p |

Performance record `reports/performance/p1_volume_georeg0.json` (second run, the machine otherwise idle):

| Stage (s) | CPU | GPU |
|---|---|---|
| geo / land_cover | 2.1 / 0.002 | 2.0 / 0.002 |
| scene / volume | 4.7 / 6.3 | 4.7 / 6.5 |
| visibility | 1,167 | 17.3 |
| raw | 3,304 | 725 |
| bp | 241 | 0.5 |
| truth maps | 17.2 | 16.9 |
| total | 4,842 | 787 |

Peak host memory 2.55 / 2.59 GB, GPU device 4.08 GB. Against P1-4 GEOREG0 (4,447 / 926 s) the CPU total is 9 % longer with 9.5 % more rows.

### Bug found by the GEOREG0 run: slope in the vegetation prediction (UF-08-42)

The first run gave +1.24 dB (limit ±1 dB). A flat synthetic forest (−0.04 dB) and one with random canopy heights (+0.02 dB) were within tolerance, but a forest on a 10° slope gave −1.58 dB with a prediction equal to the flat one. Two defects:
1. The range component α_r had the wrong sign, so the area factor F cancelled the cos θ_n change.
2. The truth maps hold each terrain point where it images, shifted towards the radar by z·cot θ_i. A slope taken from the map is therefore distorted along range: g = s/(1 − s·cot θ_i). The 10° slope read as 8.5°; slopes facing the radar were steepened until F diverged.

After the fix the 10° forest gives −0.03 dB and GEOREG0 −0.51 dB. New unit test `test_vegetation_consistency.py::test_sloped_forest_uses_local_geometry` (±10°, fails with the old code). By class the GEOREG0 differences are −0.88 dB (tree, 10,025 pixels) and +1.30 dB (cropland, 1,083 pixels). This fits canopy layover across class boundaries inside the vegetation (trees up to 24 m image up to 24 m towards the radar); the margin only covers the vegetation border.

### Vegetation-share criterion revised (Q-55)

The truth map is correct. Each terrain point's class, looked up again independently from the WorldCover raster at its true position, agrees on 99.4 % of the {1, 4, 5} pixels inside the region: vegetation 22.87 % on the map vs 23.19 % from the lookup. The pixel-centre class share of the region outside footprints is 19.4 %, matching the area share of 19.6 %. The difference comes from the rule that roof and wall pixels override ground (REQ-048 constraint): those 146,800 pixels hide ground that is 91–93 % built-up, and the image grid extends 43 m past the region in azimuth, where trees are 42 %. The criterion as written compared two different ground sets. The first run gave 23.6 % against 19.6 %. On 2026-12-17 the user chose to compare against the independent lookup at the same pixels (`rd/requirements.md` REQ-048, `rd/clarification_log.md` Q-55); the test helper is `tests/p15_support.py::vegetation_share_vs_lookup`.

## Limits and notes

- FOREST1 has 7,081 evaluation cells, not the ~2.6·10⁴ estimated in the requirements. The coherence mask also insets 3 resolution units plus the canopy layover margin. The tolerance is met.
- The GEOREG0 baseline script could not read its commit hash (git refused the temporary worktree as "dubious ownership"); the worktree was at e3e2a03 (`git worktree list`), recorded by hand in the JSON.
- Evidence of `evidence_pack/p1_scattering/canonical_polarimetry/*.json` changes on every test run and is left out of commits, as before.
