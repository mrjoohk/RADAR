# Spotlight Mode Implementation Summary (Config-Driven)

## Goal
Implement `spotlight` mode using a **specific target point** as scene focus, while keeping mode selection in config.

Example target point (ENU):
- `platform.spotlight.target_enu: [0.0, 0.0, 0.0]`

## Current Status (in this project)
- Only stripmap trajectory is implemented.
- Pipeline always calls `generate_stripmap_trajectory(...)`.
- There is no `platform.mode` parsing/branch in runtime code.
- Important: Current raw echo/backprojection mainly depend on platform positions. If only trajectory is changed but beam steering is not modeled, spotlight effect is limited.

## Required Code Changes

### 1) `sar_imaging/config.py`
Change scope: schema/default/validation for mode-driven platform config.

What to add:
- Default keys:
  - `platform.mode: stripmap`
  - `platform.scene_center_enu: [0.0, 0.0, 0.0]`
  - `platform.spotlight.target_enu: [0.0, 0.0, 0.0]`
  - `platform.spotlight.aperture_length_m` or `platform.spotlight.aperture_time_s`
  - `platform.spotlight.beamwidth_az_deg`, `platform.spotlight.beamwidth_el_deg` (if beam model enabled)
- Validation:
  - `platform.mode in {stripmap, spotlight}`
  - spotlight mode requires `platform.spotlight.target_enu`

Why:
- User requested mode handling by config.

---

### 2) `sar_imaging/scene/platform.py`
Change scope: trajectory generation for spotlight.

What to add:
- New function:
  - `generate_spotlight_trajectory(...)`
- Keep existing:
  - `generate_stripmap_trajectory(...)`

Spotlight function requirements:
- Platform still follows a motion path (typically straight for this project).
- Trajectory centered around spotlight target point.
- Return per-pulse state vectors compatible with existing pipeline.
- Prefer including per-pulse boresight/look vectors toward target.

Why:
- Spotlight requires target-fixed observation geometry.

---

### 3) `sar_imaging/data_contracts.py`
Change scope: `PlatformMeta` contract extension.

What to add (recommended):
- Optional per-pulse pointing vectors, e.g.:
  - `look_vectors: Optional[np.ndarray]` shape `[K, 3]`
- Validation for optional field shape.

Why:
- Needed to represent steering toward target point in spotlight mode.

---

### 4) `sar_imaging/pipeline/e2e.py`
Change scope: mode branch + point-based trajectory wiring.

What to change:
- Read `platform.mode`.
- Branch:
  - stripmap -> `generate_stripmap_trajectory(...)`
  - spotlight -> `generate_spotlight_trajectory(...)`
- Read spotlight target point from config.
- Use this point as scene focus reference (not hardcoded side-looking approximation).

Additional adjustment:
- Current `repr_platform_pos` is single fixed approximation for shadow/layover/power normalization.
- For spotlight, use at least mid-aperture platform state and target-based geometry.

Why:
- Runtime mode selection and point-centered behavior must happen here.

---

### 5) `configs/exp/*.yaml` (experiment templates)
Change scope: expose mode and spotlight point in config files.

What to add:
- `platform.mode: stripmap` (default in existing templates)
- spotlight test template example:
  - `platform.mode: spotlight`
  - `platform.spotlight.target_enu: [x, y, z]`

Why:
- Reproducible experiments and no hardcoded mode.

## Strongly Recommended Changes (for real spotlight effect)

If you stop at trajectory-only changes, spotlight impact is weak because current signal model has no explicit antenna steering gain.

### 6) `sar_imaging/uf/uf28_raw_echo.py`
Change scope: per-pulse beam weighting/gating.

What to add:
- Use `platform.look_vectors[k]` (or equivalent) to compute off-boresight angle per scatterer.
- Apply antenna gain model (Gaussian/cosine/sinc-like) and optional beam gate.

Why:
- This is what makes spotlight physically distinct from stripmap in echo formation.

---

### 7) `sar_imaging/cuda/kernels/raw_echo_kernel.py`
Change scope: GPU raw echo kernel input and accumulation.

What to add:
- Kernel inputs for per-pulse look vector and beam parameters.
- Compute beam gain inside fused kernel before scatter-add.

Why:
- Keep GPU/CPU feature parity and preserve performance.

---

### 8) `sar_imaging/cuda/kernels/bp_kernel.py` (optional)
Change scope: optional imaging-time beam compensation.

When needed:
- If beam pattern compensation is applied in imaging stage, add corresponding weighting path.
- If all beam effects are handled in raw echo generation, this file may remain unchanged.

## Test/Verification Files to Update

### 9) `tests/unit` and `tests/integration`
Add new tests:
- `tests/unit/test_platform_spotlight.py`
  - checks target-point tracking geometry (look vectors point to target)
- update/add `tests/unit/test_uf28_raw_echo.py`
  - verify spotlight beam gain concentrates energy near spotlight point
- add integration test (e.g. `tests/integration/test_spotlight_mode.py`)
  - config-driven mode switch works and output is generated

## Suggested Config Shape

```yaml
platform:
  mode: spotlight   # stripmap | spotlight
  altitude_m: 5000.0
  velocity_m_s: 100.0
  azimuth_deg: 0.0
  num_pulses: 256
  scene_center_enu: [0.0, 0.0, 0.0]
  spotlight:
    target_enu: [0.0, 0.0, 0.0]
    aperture_time_s: 0.512
    beamwidth_az_deg: 3.0
    beamwidth_el_deg: 3.0
    enable_beam_gate: true
```

## Minimal vs Complete Implementation

Minimal (mode functional):
- `config.py`, `platform.py`, `data_contracts.py`, `pipeline/e2e.py`, config templates, mode tests.

Complete (physically meaningful spotlight):
- Minimal + `uf28_raw_echo.py` + `cuda/kernels/raw_echo_kernel.py` beam-steering/gain path.

## Files Likely Unchanged
- `sar_imaging/uf/uf27_streaming_bp.py`
- `sar_imaging/cuda/kernels/bp_kernel.py` (unless imaging-side beam compensation is introduced)

Reason:
- BP already uses per-pulse platform positions; spotlight distinction mainly enters at trajectory + beam steering in echo generation.
