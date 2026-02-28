# SAR Simulator/Imager 프로젝트 종합 요약서

**프로젝트:** Urban SAR Simulator/Imager
**최초 작성일:** 2026-02-13 | **최종 갱신일:** 2026-02-23
**총 코드 라인:** ~8,438 lines (라이브러리 6,372 + 테스트 2,066)
**총 소스 파일:** 49개 (라이브러리 26 + 테스트 23)
**통과 테스트:** 92개 (전체)

---

## 1. 프로젝트 개요

도심 환경 SAR(합성 개구 레이더) 시뮬레이션 및 영상 복원 파이프라인.
DEM/GeoTIFF 입력으로부터 산란체 생성, raw echo 시뮬레이션, 역투영(BP) 이미징, 품질 메트릭까지 전 과정을 자동화한다.

### 핵심 특징

| 특징 | 내용 |
|------|------|
| Config-driven | YAML 설정 하나로 전체 실험 재현 |
| GPU 가속 | CuPy/CUDA RawKernel, CPU 자동 폴백 |
| SAR 모드 | Stripmap / Spotlight |
| 산란 모델 | Centroid / Facet BRDF |
| 대규모 장면 | **Tiled Mosaic**: 5km+ 장면을 물리적으로 올바르게 처리 |
| 실측 데이터 | GeoTIFF(강서구 전체 5km × 3.5km, crop 500m × 500m) |

---

## 2. 실행 환경

| 항목 | 사양 |
|------|------|
| GPU | NVIDIA GeForce RTX 4070 Laptop GPU (8 GB VRAM) |
| CUDA | 13.1 / Driver 590.48.01 |
| CuPy | 13.6.0 |
| Python | NumPy, SciPy, Matplotlib, PyYAML, Pillow, Rasterio |

---

## 3. 시스템 아키텍처

### 파이프라인 흐름

```
Config (YAML)
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│  Stage 0: Config Validation                                  │
│  config.py → load_config() → validate_config()              │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Stage 1: Scene Pre-stage                                    │
│  ┌─ DEM 생성 (synthetic_dem.py) 또는 GeoTIFF 로딩           │
│  ├─ 삼각 메시 + 법선/면적 계산                               │
│  ├─ 산란체 생성 (centroid / facet BRDF)                      │
│  ├─ Point target 추가 (선택)                                 │
│  ├─ Shadow mask  — 멀티스트립 자동 적용 (장면 > 1000m)       │
│  ├─ Layover flag — 멀티스트립 자동 적용                      │
│  └─ Power normalization (UF-25, R² 보정)                    │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Stage 2+3: Platform, Raw Echo, Backprojection               │
│                                                             │
│  ① Tiled Mosaic (tile_mosaic.enable=true)                   │
│     타일별 궤적 → raw echo → BP → 블렌딩 모자이크            │
│                                                             │
│  ② Sub-aperture Streaming (beam_gain + K > 1024)            │
│     서브개구 순환: 방위빔 raw echo → BP 누적                  │
│                                                             │
│  ③ Standard Single-pass (기본)                              │
│     궤적 → raw echo → BP (full 또는 tiled)                  │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Stage 3.5 (선택): Speckle noise (UF-31)                    │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Stage 4: Metrics  SNR / PSLR / ISLR / ENL / Dynamic Range  │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Stage 5: Visual Verification (UF-29)                        │
│  Intensity dB, phase, histogram, IRF, shadow/layover overlay │
└─────────────────────────────────────────────────────────────┘
```

### 좌표계
- **Local ENU** (East-North-Up): 모든 장면/플랫폼/산란체 좌표
- GeoTIFF 로딩 시 TIF row 0 (북) → ENU row 0 (남) 좌표 변환 수행

---

## 4. 디렉토리 구조

```
sar_project_claude/
├── sar_imaging/                         # 핵심 라이브러리 (6,372 lines, 26 files)
│   ├── config.py               (224L)   # Config 로딩/검증 (tile_mosaic 키 포함)
│   ├── data_contracts.py       (162L)   # RadarMeta, PlatformMeta, Scatterers, BPGrid
│   ├── pipeline/
│   │   └── e2e.py             (1118L)   # E2E 오케스트레이션 (tiled mosaic 포함)
│   ├── scene/
│   │   ├── synthetic_dem.py    (215L)   # 합성 DEM 생성
│   │   ├── scatterers.py       (142L)   # 산란체 생성 (centroid/BRDF)
│   │   ├── platform.py         (170L)   # 궤적 (stripmap/spotlight)
│   │   └── texture_loader.py   (201L)   # GeoTIFF 텍스처 로딩
│   ├── uf/
│   │   ├── uf20_shadow.py      (142L)   # Shadow ray-march
│   │   ├── uf21_layover.py     (100L)   # Layover 검출
│   │   ├── uf22_enu.py          (61L)   # ENU 좌표계/BP 그리드
│   │   ├── uf25_power_norm.py   (62L)   # R² 전력 정규화
│   │   ├── uf27_streaming_bp.py(322L)   # Backprojection (full/tiled)
│   │   ├── uf28_raw_echo.py    (503L)   # Raw echo (stripmap/spotlight/beam)
│   │   ├── uf31_speckle.py      (90L)   # 스펙클 노이즈
│   │   ├── uf33_moco.py         (99L)   # Motion compensation
│   │   ├── uf34_freq_rcs.py     (90L)   # 주파수 의존 RCS
│   │   ├── uf35_multibounce.py (109L)   # 다중 반사
│   │   ├── uf36_pga.py         (151L)   # Phase Gradient Autofocus
│   │   └── uf37_layover_echo.py (72L)   # Layover echo 합성
│   ├── metrics/
│   │   ├── uf17_metrics.py     (396L)   # SNR/PSLR/ISLR/ENL/DR
│   │   └── uf29_visual.py      (385L)   # 시각화 검증
│   └── cuda/
│       ├── gpu_backend.py      (126L)   # GPU 유틸리티
│       └── kernels/
│           ├── bp_kernel.py    (150L)   # BP CUDA 커널
│           ├── raw_echo_kernel.py(891L) # Raw echo CUDA (stripmap+spotlight+azbeam)
│           ├── scene_kernels.py(254L)   # Scene CuPy 연산
│           └── shadow_kernel.py(137L)   # Shadow ray-march 커널
│
├── tests/                               # 테스트 (2,066 lines, 23 files) — 92개 통과
│   ├── unit/
│   │   ├── test_config.py               # Config 로딩/검증 (8)
│   │   ├── test_gpu_cpu_equivalence.py  # GPU/CPU 동등성 (2)
│   │   ├── test_platform_spotlight.py   # Spotlight 궤적 (4)
│   │   ├── test_tiled_mosaic.py         # 타일 모자이크 (14)  ← 신규
│   │   ├── test_uf19_scattering.py      # 산란 모델 (2)
│   │   ├── test_uf20_shadow.py          # Shadow (2)
│   │   ├── test_uf21_layover.py         # Layover (4)
│   │   ├── test_uf22_enu.py             # ENU 좌표 (5)
│   │   ├── test_uf25_power_norm.py      # 전력 정규화 (3)
│   │   ├── test_uf27_bp.py              # BP (2)
│   │   ├── test_uf28_raw_echo.py        # Raw echo (3)
│   │   ├── test_uf30_texture.py         # 텍스처 (3)
│   │   ├── test_uf31_speckle.py         # 스펙클 (3)
│   │   ├── test_uf33_moco.py            # MoCo (4)
│   │   ├── test_uf34_freq_rcs.py        # 주파수 RCS (7)
│   │   ├── test_uf35_multibounce.py     # 다중반사 (5)
│   │   ├── test_uf36_pga.py             # PGA (6)
│   │   └── test_uf37_layover_echo.py    # Layover echo (5)
│   ├── integration/
│   │   ├── test_exp01_point.py          # 포인트 타겟 E2E
│   │   ├── test_exp07_visual.py         # 도심 블록 E2E
│   │   ├── test_exp08_gangseo.py        # 강서구 실측 E2E
│   │   └── test_spotlight_mode.py       # Spotlight 통합 (2)
│   └── regression/
│       └── test_physics_regression.py  # 물리 회귀 (5)
│
├── configs/exp/
│   ├── exp01_point_target.yaml          # IRF 포인트 타겟 기준선
│   ├── exp07_urban_visual.yaml          # 합성 도심 블록
│   ├── exp_gangseo_urban.yaml           # 강서구 crop (500m)
│   ├── exp_gangseo_full.yaml            # 강서구 full, 고PRF
│   ├── exp_gangseo_tiled_mosaic.yaml    # 강서구 full (_16), 타일 모자이크  ← 신규
│   ├── exp_gangseo17_tiled_mosaic.yaml  # 강서구 full (_17), 타일 모자이크  ← 신규
│   └── exp_spotlight_point.yaml         # Spotlight 포인트 타겟
│
├── run_exp.py                           # 실험 실행 스크립트
└── 문서
    ├── sar_summary.md                   # (본 문서)
    ├── fullscene_tiled_mosaic.md        # 전체 TIF 문제 진단 및 해결 보고서  ← 신규
    ├── gpu_implemented.md               # GPU 가속 구현 보고서
    ├── implement.md                     # Spotlight 모드 구현 보고서
    ├── spotlight_implement.md           # Spotlight 구현 설계서
    ├── spotlight_validate_result.md     # Spotlight 검증 결과
    └── 01~05_*.md                       # 요구사항/설계/검증 문서
```

---

## 5. 핵심 데이터 구조체 (`data_contracts.py`)

| 구조체 | 주요 필드 | 용도 |
|--------|----------|------|
| `RadarMeta` | `fc`, `bandwidth`, `prf`, `tp` | 레이더 파라미터 |
| `PlatformMeta` | `t_k[K]`, `positions[K,3]`, `velocities[K,3]`, `look_vectors[K,3]?` | 플랫폼 상태 벡터 |
| `Scatterers` | `sx,sy,sz[N]`, `s_rcs[N]`, `snx/sny/snz?`, `vis_mask?`, `layover_flag?` | 산란체 SoA |
| `BPGrid` | `x_axis[Nx]`, `y_axis[Ny]`, `z_val` | BP 출력 그리드 |

---

## 6. 주요 수학 모델

### 6.1 산란 모델 (UF-19: Facet BRDF)
```
σ = A × [α·cos(θᵢ) + β·|r̂·ŝ|ᵖ]
```
`A`: 면적, `α/β`: Lambertian/Specular 가중, `p`: 경면 반사 지수

### 6.2 Raw Echo 생성 (UF-28)
```
s_rc(k, n) = Σᵢ σᵢ · sinc(B·(τₙ − 2Rᵢ(k)/c)) · exp(−j·4π·fc·Rᵢ(k)/c)
```
Sparse sinc 보간 (halfwidth=8), GPU atomicAdd scatter-add

### 6.3 방위 전용 빔 게인 (Stripmap, UF-28)
```
G_az(θ_az) = exp(−θ_az² / (2σ²)),   σ = θ_3dB / (2√(2·ln2))
θ_az = arccos(d̂_scat · flight_dir)  # 방위각만 적용, 고도 무제한
```

### 6.4 Spotlight 빔 게인
```
G(θ) = exp(−θ_off² / (2σ²)),   θ_off = arccos(d̂_scat · l̂_k)
```
`l̂_k`: 펄스 k의 boresight 단위벡터 (타겟 방향)

### 6.5 역투영 (UF-27)
```
I(x) = Σ_k w(k) · s(k, τ(x,k)) · exp(+j·4π·fc·R(x,k)/c)
```
Linear interpolation on range bins, aperture windowing `w(k)` 지원

### 6.6 Doppler Nyquist & Tiled Mosaic PRF
```
불모호 구역:  y_max = PRF·λ·R / (4v)
Auto-PRF:    PRF = margin × 4v × tile_width / (λ·R)
             = 1.5 × 4×100×800 / (0.031×7071) = 2186 Hz
```

### 6.7 Shadow (UF-20)
Ground-projected LOS ray-march, DEM 높이 비교. 차폐 시 `vis_mask = 0`.
장면 > 1000m: 멀티스트립 자동 전환 (500m 스트립, strip-local `repr_platform_pos`).

### 6.8 Layover (UF-21)
`slope_angle > incidence_angle` 조건에서 `layover_flag = 1`.

### 6.9 전력 정규화 (UF-25)
```
gain = (R / R_ref)^exponent,   R_ref = median(R)
```

---

## 7. 모듈별 함수 목록

### 7.1 Scene 모듈

| 파일 | 함수 | 설명 |
|------|------|------|
| `synthetic_dem.py` | `make_flat/slope/box/wall_dem()` | DEM 유형 생성 |
| | `dem_to_triangles()` | DEM → 삼각 메시 (GPU) |
| | `compute_triangle_normals_and_areas()` | 법선/면적 계산 (GPU) |
| `scatterers.py` | `centroid_scatterers()` | 그리드 중심 산란체 |
| | `facet_brdf_scatterers()` | BRDF 산란체 (GPU) |
| | `add_point_targets()` | 포인트 타겟 추가 |
| `platform.py` | `generate_stripmap_trajectory(scene_center=...)` | Stripmap 궤적 (타일 중심 오프셋 지원) |
| | `generate_spotlight_trajectory()` | Spotlight 궤적 + look_vectors |
| `texture_loader.py` | `load_texture_tif()` | GeoTIFF 로딩 + ENU 정합 |
| | `texture_to_rcs()` | 텍스처 → RCS (Sobel edge, GPU) |
| | `texture_to_flat_dem()` | 텍스처 → pseudo-DEM |

### 7.2 Unit Function 모듈

| 파일 | 함수 | 설명 |
|------|------|------|
| `uf20_shadow.py` | `compute_shadow_mask()` | Shadow (GPU ray-march) |
| | `apply_shadow_mask()` | 마스크 적용 |
| `uf21_layover.py` | `compute_layover_flag()` | Layover 플래그 (GPU) |
| | `apply_layover_flag()` | 플래그 적용 |
| `uf22_enu.py` | `create_bp_grid_from_dem()` | DEM에서 BP 그리드 생성 |
| `uf25_power_norm.py` | `apply_power_normalization()` | R² 전력 보정 (GPU) |
| `uf27_streaming_bp.py` | `backproject_full()` | Full BP (GPU) |
| | `backproject_tiled()` | 타일 스트리밍 BP (GPU) |
| | `_compute_blend_weight()` | 타일 블렌딩 가중치 |
| `uf28_raw_echo.py` | `generate_raw_echo()` | Stripmap raw echo (GPU) |
| | `generate_raw_echo_stripmap_beam()` | 방위 전용 빔 게인 raw echo (GPU) |
| | `generate_raw_echo_spotlight()` | Spotlight raw echo + 2D 빔 게인 (GPU) |
| `uf31_speckle.py` | `add_speckle()` | 스펙클 노이즈 (GPU) |
| `uf33_moco.py` | `inject_phase_error()`, `compensate_phase_error()` | 위상 오차 주입/보정 |
| `uf34_freq_rcs.py` | `apply_frequency_dependent_rcs()` | 주파수 의존 RCS 스케일링 |
| `uf35_multibounce.py` | `compute_multibounce_scatterers()` | 다중 반사 산란체 추가 |
| `uf36_pga.py` | `inject_random_phase_error()`, `apply_pga()` | Phase Gradient Autofocus |
| `uf37_layover_echo.py` | `compute_layover_echo_scatterers()` | Layover echo 합성 산란체 |

### 7.3 Pipeline 함수 (e2e.py)

| 함수 | 설명 |
|------|------|
| `run_pipeline()` | E2E 오케스트레이션 진입점 |
| `_compute_scatter_effects_multistrip()` | 대형 장면 멀티스트립 Shadow/Layover |
| `_compute_tile_auto_prf()` | Doppler Nyquist 기반 PRF 자동 계산 |
| `_compute_tile_layout()` | Along-track 타일 분할 계획 |
| `_compute_mosaic_blend_weight_1d()` | 1D 모자이크 블렌딩 가중치 |
| `_run_tiled_mosaic_pipeline()` | 타일 모자이크 메인 루프 |
| `_run_subaperture_pipeline()` | 서브개구 스트리밍 (방위 빔 게인) |
| `_compute_auto_aperture()` | 장면 크기에서 num_pulses 자동 계산 |

### 7.4 Metrics/Visual 모듈

| 파일 | 함수 | 설명 |
|------|------|------|
| `uf17_metrics.py` | `compute_snr/pslr_islr/enl/dynamic_range()` | 품질 메트릭 |
| | `compute_all_metrics()` | 전체 메트릭 일괄 계산 |
| `uf29_visual.py` | `run_visual_verification()` | 전체 시각 검증 스위트 |
| | `generate_intensity_db_plot()` | dB 강도 영상 |
| | `generate_phase_plot()` | 위상 분포 |
| | `generate_irf_plots()` | IRF 1D 컷 (range/azimuth) |
| | `generate_shadow/layover_overlay()` | 마스크 오버레이 |
| | `generate_texture_comparison()` | 텍스처 비교 영상 |

### 7.5 CUDA 커널 모듈

| 파일 | 커널/함수 | 설명 |
|------|----------|------|
| `gpu_backend.py` | `is_gpu_available()`, `to_gpu/cpu()` | GPU 유틸리티 |
| `bp_kernel.py` | `bp_full_gpu()` | Fused BP CUDA 커널 |
| `raw_echo_kernel.py` | `generate_raw_echo_gpu()` | Stripmap raw echo CUDA |
| | `generate_raw_echo_stripmap_beam_gpu()` | 방위 전용 빔 게인 CUDA |
| | `generate_raw_echo_spotlight_gpu()` | Spotlight + 2D 빔 게인 CUDA |
| `shadow_kernel.py` | (ray-march CUDA) | Shadow GPU 커널 |
| `scene_kernels.py` | (CuPy 벡터 연산) | Mesh, BRDF, layover, power, speckle, texture |

---

## 8. GPU 가속 성능

### 벤치마크 (강서구 500m × 500m, 2m spacing, 128 pulses)

| 스테이지 | CPU | GPU | 배속 |
|----------|-----|-----|------|
| Scene (mesh + BRDF + shadow + layover + power) | 0.42s | 0.36s | 1.2× |
| Raw Echo (UF-28) | 4.60s | 0.17s | **27×** |
| Backprojection (UF-27) | 0.39s | 0.05s | **8×** |
| 전체 파이프라인 | 6.73s | 2.18s | **3.1×** |

### 강서구 전체 TIF 타일 모자이크 성능 (3m spacing, 5km × 3.5km)

| 단계 | 시간 |
|------|------|
| Scene (shadow 11 strips, 3.9M scatterers) | ~6s |
| Tiled Mosaic (8 tiles × raw echo + BP) | ~27s |
| Visual verification | ~5s |
| **전체** | **~38s** |

---

## 9. SAR 모드 비교

| 특성 | Stripmap (기본) | Stripmap + Beam | Tiled Mosaic | Spotlight |
|------|----------------|-----------------|--------------|-----------|
| 빔 방향 | 균일 | 방위 Gaussian | 균일 (타일별) | 타겟 추적 |
| 궤적 | 직선 | 직선 | 타일별 직선 | 직선 |
| PRF 조건 | 장면 전체 Nyquist | 장면 전체 Nyquist | **타일별 Nyquist** | 타겟 근방 |
| 5km 장면 적용 | 앨리어싱 발생 | 앨리어싱 발생 | **DR=55.4 dB ✓** | N/A |
| look_vectors | 없음 | 없음 | 없음 | [K, 3] 필수 |
| Config | `mode: stripmap` | `enable_beam_gain: true` | `tile_mosaic.enable: true` | `mode: spotlight` |

---

## 10. 주요 발견 및 해결된 문제

### 문제: 전체 TIF에서 건물 형태 없음 (2026-02-20 진단)

**증상:** Crop(500m) DR=55.6 dB (건물 명확) vs Full(5km) DR=34.3 dB (건물 없음)

**원인 분석:**

| 실험 | DR (dB) | 결론 |
|------|---------|------|
| full_3m_nobeam | 34.32 | 기준선 |
| full_3m_multistrip | 34.23 | 멀티스트립 효과 미미 |
| full_1m_multistrip | 39.67 | **수평 줄무늬** → 방위 앨리어싱 확진 |

**핵심 수식:**
```
불모호 구역 = PRF × λ × R / (4v) = 500 × 0.031 × 7071 / 400 = ±274m
장면 반폭   = 2519m   →   9× 초과
```

**해결책 — Tiled Mosaic:**
```
Auto-PRF   = 1.5 × 4×100×800 / (0.031×7071) = 2186 Hz
K per tile = 2186 × 0.5s = 1093
타일 수    = 8  (800m 폭, 100m 중첩)
결과       = DR 55.42 dB, 처리 시간 37s
```

---

## 11. 실험 설정 목록

| ID | Config | 장면 | 모드 | 주요 검증 항목 |
|----|--------|------|------|---------------|
| EXP-01 | `exp01_point_target.yaml` | Flat 128×128, pt target | Stripmap | PSLR, ISLR, DR |
| EXP-07 | `exp07_urban_visual.yaml` | Box DEM 30m | Stripmap | Shadow, Layover, DR |
| EXP-GANGSEO | `exp_gangseo_urban.yaml` | 강서구 crop 500m | Stripmap | 실측 텍스처, DR |
| EXP-GANGSEO-FULL | `exp_gangseo_full.yaml` | 강서구 full 5km | Stripmap 고PRF | 비교 기준 |
| **EXP-GANGSEO-MOSAIC** | `exp_gangseo_tiled_mosaic.yaml` | 강서구 full (_16) | **Tiled Mosaic** | DR, 건물 형태 |
| **EXP-GANGSEO17-MOSAIC** | `exp_gangseo17_tiled_mosaic.yaml` | 강서구 full (_17) | **Tiled Mosaic** | DR, 재현성 |
| EXP-SPOT-01 | `exp_spotlight_point.yaml` | Flat 128×128, pt target | Spotlight | 빔 게인, DR |

---

## 12. 테스트 결과 종합

### 전체: 92개 통과 / 0개 실패

### 단위 테스트 (18개 스위트, 73개)

| 스위트 | 수 | 검증 항목 |
|--------|---|----------|
| Config | 8 | YAML 로딩, 검증, 중첩 키 |
| GPU/CPU 동등성 | 2 | Raw echo, BP GPU=CPU 수치 동등 |
| UF-19 Scattering | 2 | BRDF RCS, centroid |
| UF-20 Shadow | 2 | 벽 그림자, 평면 가시성 |
| UF-21 Layover | 4 | 급경사 검출, 평면 미검출 |
| UF-22 ENU | 5 | 그리드 생성, 좌표 일관성 |
| UF-25 Power norm | 3 | RCS 보존, 원거리 부스트 |
| UF-27 BP | 2 | 에너지 보존, 선형성 |
| UF-28 Raw echo | 3 | 에너지, 2-타겟 분리, 빔 게인 |
| UF-30 Texture | 3 | TIF 로딩, RCS 변환, DEM |
| UF-31 Speckle | 3 | 강도 보존, ENL, 재현성 |
| UF-33 MoCo | 4 | 오차 주입, 보정 효과 |
| UF-34 Freq RCS | 7 | 주파수별 스케일링 |
| UF-35 Multibounce | 5 | 산란체 추가, RCS 감쇠 |
| UF-36 PGA | 6 | 위상 오차 주입/보정 |
| UF-37 Layover echo | 5 | Echo 합성, RCS 감쇠 |
| Platform Spotlight | 4 | look_vector, 개구 중심 |
| **Tiled Mosaic** | **14** | **PRF Nyquist, 타일 레이아웃, 블렌딩, E2E** |

### 통합/회귀 테스트 (5개 스위트, 19개)

| 스위트 | 수 | 주요 메트릭 |
|--------|---|------------|
| EXP-01 Point Target | 1 | PSLR=−49.9 dB, ISLR=−32.3 dB, DR=78.4 dB |
| EXP-07 Urban Block | 1 | DR=61.3 dB |
| EXP-08 Gangseo Real | 1 | DR=54.5 dB, time=2.18s |
| Spotlight | 2 | DR=78.7 dB |
| Physics Regression | 5 | DR/PSLR/SNR/IRW/pipeline 안정성 |

---

## 13. 구현 이력

| 단계 | 내용 | 상태 |
|------|------|------|
| **Baseline** | E2E 파이프라인 (DEM, Centroid, Raw Echo, BP, Metrics, Visual) | 완료 |
| **Phase 1** | Facet BRDF, Shadow ray-march, Layover, Power norm | 완료 |
| **Phase 2** | ENU 통합, GeoTIFF 좌표 변환, 텍스처 정합 | 완료 |
| **Phase 3** | Speckle, 타일 BP 블렌딩, 메트릭 정밀화 | 완료 |
| **Phase 4** | CuPy/CUDA RawKernel (BP, Raw Echo, Shadow, Scene) | 완료 |
| **Spotlight 모드** | 궤적, 2D 빔 게인, CUDA 커널, Config-driven 분기 | 완료 |
| **Physics 확장** | MoCo, Freq-RCS, Multibounce, PGA, Layover echo | 완료 |
| **대규모 장면 처리** | 멀티스트립 Shadow, 방위 전용 빔, **Tiled Mosaic** | 완료 |

---

## 14. 관련 문서

| 문서 | 내용 |
|------|------|
| `fullscene_tiled_mosaic.md` | **전체 TIF 문제 진단 및 Tiled Mosaic 해결 보고서** |
| `01_requirements_urban_sar.md` | 시스템 요구사항 정의 |
| `02_unit_functions_urban_sar.md` | 단위 함수 설계 |
| `03_unit_verification_urban_sar.md` | 단위 함수 검증 계획 |
| `04_integration_design_urban_sar.md` | 통합 설계 (파이프라인 구조) |
| `05_integration_verification_urban_sar.md` | 통합 검증 계획 |
| `urban_sar_math_detailed_design.md` | 수학 모델 상세 설계 |
| `urban_sar_improvement_roadmap.md` | 개선 로드맵 (Phase 1~4) |
| `gpu_implemented.md` | GPU 가속 구현 보고서 |
| `implement.md` | Spotlight 모드 구현 보고서 |
| `spotlight_implement.md` | Spotlight 구현 설계서 |
| `spotlight_validate_result.md` | Spotlight 검증 결과 |

---

## 15. 향후 개선 방향

| 우선순위 | 항목 | 내용 |
|---------|------|------|
| High | 타일 경계 아티팩트 정량화 | 이음매 에너지 손실/위상 불연속 측정 지표 |
| High | 일반 방위각 지원 | Tiled Mosaic을 azimuth ≠ 0 장면으로 확장 |
| Medium | 자동 tile_width 결정 | 장면 크기 + PRF 조건에서 최적 tile_width 계산 |
| Medium | GPU 상주 데이터 | 스테이지 간 CPU-GPU 전송 제거 |
| Medium | 병렬 타일 처리 | 타일 독립성 활용, 멀티 GPU 또는 asyncio |
| Low | 실측 Spotlight | 강서구 전체 TIF에 Spotlight 모드 적용 |
| Low | 가변 빔폭 | `beamwidth ≈ λ/D` 자동 계산 |
