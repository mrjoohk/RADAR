# SAR Simulator/Imager 프로젝트 종합 요약서

**프로젝트:** Urban SAR Simulator/Imager
**작성일:** 2026-02-13
**총 코드 라인:** 5,144 lines (Python)
**총 소스 파일:** 29개 (라이브러리 20 + 테스트 9)

---

## 1. 프로젝트 개요

도심 환경 SAR(합성 개구 레이더) 시뮬레이션 및 영상 복원 파이프라인입니다.
DEM/GeoTIFF 입력으로부터 산란체 생성, raw echo 시뮬레이션, 역투영(BP) 이미징, 품질 메트릭 산출까지 전 과정을 자동화합니다.

### 핵심 특징
- **Config-driven 파이프라인**: YAML 설정 하나로 전체 실험을 재현
- **GPU 가속**: CuPy/CUDA RawKernel 기반, CPU 자동 폴백
- **2가지 SAR 모드**: Stripmap / Spotlight
- **2가지 산란 모델**: Centroid (단순) / Facet BRDF (물리 기반)
- **실측 데이터 지원**: GeoTIFF 텍스처로부터 도심 장면 구성 (강서구 500m x 500m)

---

## 2. 실행 환경

| 항목 | 사양 |
|------|------|
| GPU | NVIDIA GeForce RTX 4070 Laptop GPU (8 GB VRAM) |
| CUDA | 13.1 |
| CuPy | 13.6.0 |
| Driver | 590.48.01 |
| Python | NumPy, SciPy, Matplotlib, PyYAML, Pillow/Rasterio |

---

## 3. 시스템 아키텍처

### 파이프라인 흐름

```
Config (YAML)
    │
    ▼
┌──────────────────────────────────────────────────────────────┐
│  Stage 0: Config Validation                                   │
│  config.py → load_config() → validate_config()               │
└──────────────────────────┬───────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│  Stage 1: Scene Pre-stage                                     │
│  ┌─ DEM 생성 (synthetic_dem.py) 또는 GeoTIFF 로딩            │
│  ├─ 삼각 메시 + 법선/면적 계산                                │
│  ├─ 산란체 생성 (centroid / facet BRDF)                       │
│  ├─ Point target 추가 (선택)                                  │
│  ├─ Shadow mask (UF-20, ray-march)                            │
│  ├─ Layover flag (UF-21, slope vs incidence)                  │
│  └─ Power normalization (UF-25, R^2 보정)                     │
└──────────────────────────┬───────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│  Stage 2: Platform & Raw Echo                                 │
│  ┌─ 궤적 생성 (stripmap / spotlight)                          │
│  └─ Raw echo 생성 (UF-28, sinc 보간 + 위상)                  │
│     └─ Spotlight: Gaussian 빔 게인 적용                       │
└──────────────────────────┬───────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│  Stage 3: Imaging (Backprojection)                            │
│  UF-27: full BP 또는 tiled streaming BP                       │
│  ┌─ Stage 3.5 (선택): Speckle noise (UF-31)                  │
└──────────────────────────┬───────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│  Stage 4: Metrics (UF-17/UF-26)                               │
│  SNR, PSLR, ISLR, ENL, Dynamic Range                         │
└──────────────────────────┬───────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│  Stage 5: Visual Verification (UF-29)                         │
│  Intensity, phase, histogram, IRF, shadow/layover overlay     │
└──────────────────────────────────────────────────────────────┘
```

### 좌표계
- **Local ENU** (East-North-Up): 모든 장면, 플랫폼, 산란체 좌표
- GeoTIFF 로딩 시 TIF row 0 (북) → ENU row 0 (남) 좌표 변환 수행

---

## 4. 디렉토리 구조

```
sar_project_claude/
├── sar_imaging/                    # 핵심 라이브러리 (3,556 lines)
│   ├── config.py                   # (198L) Config 로딩/검증
│   ├── data_contracts.py           # (162L) 데이터 구조체 정의
│   ├── pipeline/
│   │   └── e2e.py                  # (438L) E2E 파이프라인 오케스트레이션
│   ├── scene/
│   │   ├── synthetic_dem.py        # (215L) 합성 DEM 생성
│   │   ├── scatterers.py           # (142L) 산란체 생성 (centroid/BRDF)
│   │   ├── platform.py             # (170L) 플랫폼 궤적 (stripmap/spotlight)
│   │   └── texture_loader.py       # (201L) GeoTIFF 텍스처 로딩
│   ├── uf/
│   │   ├── uf20_shadow.py          # (142L) 그림자 마스킹
│   │   ├── uf21_layover.py         # (100L) 레이오버 검출
│   │   ├── uf22_enu.py             #  (61L) ENU 좌표계/BP 그리드
│   │   ├── uf25_power_norm.py      #  (62L) 전력 정규화
│   │   ├── uf27_streaming_bp.py    # (265L) 역투영 이미징
│   │   ├── uf28_raw_echo.py        # (325L) Raw echo 생성
│   │   └── uf31_speckle.py         #  (90L) 스펙클 노이즈
│   ├── metrics/
│   │   ├── uf17_metrics.py         # (218L) 품질 메트릭
│   │   └── uf29_visual.py          # (385L) 시각화 검증
│   └── cuda/
│       ├── gpu_backend.py          #  (74L) GPU 유틸리티
│       └── kernels/
│           ├── bp_kernel.py        # (150L) BP CUDA 커널
│           ├── raw_echo_kernel.py  # (361L) Raw echo CUDA 커널 (stripmap+spotlight)
│           ├── scene_kernels.py    # (254L) Scene CuPy 연산
│           └── shadow_kernel.py    # (137L) Shadow ray-march 커널
├── tests/                          # 테스트 (948 lines)
│   ├── unit/
│   │   ├── test_uf19_scattering.py    # (76L) 산란 모델 테스트
│   │   ├── test_uf20_shadow.py        # (67L) 그림자 테스트
│   │   ├── test_uf27_bp.py            # (101L) BP 테스트
│   │   ├── test_uf28_raw_echo.py      # (148L) Raw echo 테스트 (+spotlight)
│   │   ├── test_uf30_texture.py       # (111L) 텍스처 테스트
│   │   ├── test_uf31_speckle.py       # (83L) 스펙클 테스트
│   │   └── test_platform_spotlight.py # (103L) Spotlight 궤적 테스트
│   └── integration/
│       ├── test_exp01_point.py        # (57L) 포인트 타겟 E2E
│       ├── test_exp07_visual.py       # (55L) 도심 블록 E2E
│       ├── test_exp08_gangseo.py      # (74L) 강서구 실측 E2E
│       └── test_spotlight_mode.py     # (73L) Spotlight 통합 테스트
├── configs/exp/                    # 실험 설정
│   ├── exp01_point_target.yaml     # IRF 포인트 타겟 기준선
│   ├── exp07_urban_visual.yaml     # 합성 도심 블록
│   ├── exp_gangseo_urban.yaml      # 강서구 실측 데이터
│   └── exp_spotlight_point.yaml    # Spotlight 포인트 타겟
├── tools/
│   └── run_exp.py                  # (39L) CLI 실험 실행기
└── 문서
    ├── sar_summary.md              # (본 문서) 프로젝트 종합 요약
    ├── gpu_implemented.md          # GPU 가속 구현 보고서
    ├── implement.md                # Spotlight 모드 구현 보고서
    ├── spotlight_validate_result.md # Spotlight 검증 결과
    ├── spotlight_implement.md      # Spotlight 구현 설계서
    └── 01~05_*.md                  # 요구사항/설계/검증 문서
```

---

## 5. 핵심 데이터 구조체 (`data_contracts.py`)

| 구조체 | 필드 | 용도 |
|--------|------|------|
| `RadarMeta` | `fc`, `bandwidth`, `prf`, `tp` | 레이더 파라미터 |
| `PlatformMeta` | `t_k[K]`, `positions[K,3]`, `velocities[K,3]`, `look_vectors[K,3]?` | 플랫폼 상태 벡터 |
| `Scatterers` | `sx,sy,sz[N]`, `s_rcs[N]`, `normals?`, `vis_mask?`, `layover_flag?` | 산란체 SoA |
| `BPGrid` | `x_axis[Nx]`, `y_axis[Ny]`, `z_val` | BP 출력 그리드 |

---

## 6. 주요 수학 모델

### 6.1 산란 모델 (UF-19: Facet BRDF)
```
σ = A × [α·cos(θ_i) + β·|r̂·ŝ|^p]
```
- `A`: 면적, `α/β`: Lambertian/Specular 가중, `p`: 경면 반사 지수
- `θ_i`: 입사각 (`cos(θ_i) = n̂·ŝ`, ŝ = 입사 방향 단위벡터)

### 6.2 Raw Echo 생성 (UF-28)
```
s_rc(k, n) = Σ_i σ_i · sinc(B·(τ_n − 2R_i(k)/c)) · exp(−j·4π·f_c·R_i(k)/c)
```
- Sparse sinc 보간 (halfwidth=8), atomicAdd scatter-add (GPU)

### 6.3 Spotlight 빔 게인
```
G(θ) = exp(−θ_off² / (2σ²)),  σ = θ_3dB / (2√(2·ln2))
θ_off = arccos(d̂_scat · l̂_k)
```
- `l̂_k`: 펄스 k의 boresight 단위벡터 (타겟 방향)

### 6.4 역투영 (UF-27)
```
I(x) = Σ_k s(k, τ(x,k)) · exp(+j·4π·f_c·R(x,k)/c)
```
- Linear interpolation on range bins, complex accumulation

### 6.5 그림자 (UF-20)
- Ground-projected LOS ray-march, DEM 높이 비교
- 차폐 시 `vis_mask = 0` (GPU에서 early exit)

### 6.6 레이오버 (UF-21)
- `slope_angle > incidence_angle` 조건에서 `layover_flag = 1`

### 6.7 전력 정규화 (UF-25)
```
gain = (R / R_ref)^exponent,  R_ref = median(R)
```

---

## 7. 모듈별 함수 목록

### 7.1 Scene 모듈

| 파일 | 함수 | 설명 |
|------|------|------|
| `synthetic_dem.py` | `make_flat_dem()` | 평면 DEM |
| | `make_slope_dem()` | 경사면 DEM |
| | `make_box_dem()` | 건물 블록 DEM |
| | `make_wall_dem()` | 벽면 DEM |
| | `make_corner_dem()` | 코너 DEM |
| | `dem_to_triangles()` | DEM → 삼각 메시 (GPU) |
| | `compute_triangle_normals_and_areas()` | 법선/면적 계산 (GPU) |
| `scatterers.py` | `centroid_scatterers()` | 그리드 중심 산란체 |
| | `facet_brdf_scatterers()` | BRDF 산란체 (GPU) |
| | `add_point_targets()` | 포인트 타겟 추가 |
| `platform.py` | `generate_stripmap_trajectory()` | Stripmap 궤적 |
| | `generate_spotlight_trajectory()` | Spotlight 궤적 + look_vectors |
| `texture_loader.py` | `load_texture_tif()` | GeoTIFF 로딩 + ENU 정합 |
| | `texture_to_rcs()` | 텍스처 → RCS (Sobel edge, GPU) |
| | `texture_to_flat_dem()` | 텍스처 → pseudo-DEM |

### 7.2 Unit Function 모듈

| 파일 | 함수 | 설명 |
|------|------|------|
| `uf20_shadow.py` | `compute_shadow_mask()` | 그림자 마스크 (GPU ray-march) |
| | `apply_shadow_mask()` | 마스크 적용 |
| `uf21_layover.py` | `compute_layover_flag()` | 레이오버 플래그 (GPU) |
| | `apply_layover_flag()` | 플래그 적용 |
| `uf22_enu.py` | `create_bp_grid()` | BP 그리드 생성 |
| | `create_bp_grid_from_dem()` | DEM에서 BP 그리드 생성 |
| `uf25_power_norm.py` | `apply_power_normalization()` | R² 전력 보정 (GPU) |
| `uf27_streaming_bp.py` | `backproject_full()` | 전체 BP (GPU) |
| | `backproject_tiled()` | 타일 스트리밍 BP (GPU) |
| `uf28_raw_echo.py` | `generate_raw_echo()` | Stripmap raw echo (GPU) |
| | `generate_raw_echo_spotlight()` | Spotlight raw echo + 빔 게인 (GPU) |
| `uf31_speckle.py` | `add_speckle()` | 스펙클 노이즈 (GPU) |

### 7.3 Metrics/Visual 모듈

| 파일 | 함수 | 설명 |
|------|------|------|
| `uf17_metrics.py` | `compute_snr()` | 신호 대 잡음비 |
| | `compute_pslr_islr()` | Peak/Integrated Sidelobe Ratio |
| | `compute_enl()` | Equivalent Number of Looks |
| | `compute_dynamic_range()` | 동적 범위 |
| | `compute_all_metrics()` | 전체 메트릭 일괄 계산 |
| `uf29_visual.py` | `generate_intensity_db_plot()` | dB 강도 영상 |
| | `generate_phase_plot()` | 위상 분포 영상 |
| | `generate_irf_plots()` | IRF 1D 컷 (range/azimuth) |
| | `generate_shadow_overlay()` | 그림자 오버레이 |
| | `generate_layover_overlay()` | 레이오버 오버레이 |
| | `generate_texture_comparison()` | 텍스처 비교 영상 |
| | `run_visual_verification()` | 전체 시각 검증 스위트 |

### 7.4 CUDA 커널 모듈

| 파일 | 커널/함수 | 설명 |
|------|----------|------|
| `gpu_backend.py` | `is_gpu_available()` | GPU 사용 가능 여부 |
| | `to_gpu()` / `to_cpu()` | 배열 전송 |
| `bp_kernel.py` | `raw_echo_kernel` (CUDA) | Fused BP 커널 |
| | `bp_full_gpu()` | GPU BP 래퍼 |
| `raw_echo_kernel.py` | `raw_echo_kernel` (CUDA) | Fused raw echo 커널 |
| | `raw_echo_spotlight_kernel` (CUDA) | Spotlight 빔 게인 커널 |
| | `generate_raw_echo_gpu()` | Stripmap GPU 래퍼 |
| | `generate_raw_echo_spotlight_gpu()` | Spotlight GPU 래퍼 |
| `shadow_kernel.py` | `shadow_ray_march_kernel` (CUDA) | Ray-march 그림자 커널 |
| `scene_kernels.py` | (CuPy 벡터 연산) | Mesh, BRDF, layover, power, speckle, texture |

---

## 8. GPU 가속 성능

### 벤치마크 (강서구 500m x 500m, 2m spacing, 128 pulses)

| 스테이지 | CPU 시간 | GPU 시간 | 배속 |
|----------|---------|---------|------|
| Scene (mesh + BRDF + shadow + layover + power) | 0.42s | 0.36s | 1.2x |
| Raw Echo (UF-28) | 4.60s | 0.17s | **27.1x** |
| Backprojection (UF-27) | 0.39s | 0.05s | **7.8x** |
| Metrics + Visual | 1.32s | 1.60s | (CPU bound) |
| **전체 파이프라인** | **6.73s** | **2.18s** | **3.1x** |

### GPU 설계 원칙
1. **자동 GPU/CPU 선택**: `use_gpu=True` 기본, `is_gpu_available()`로 확인
2. **투명 폴백**: GPU 실패 시 CPU 자동 전환 + 경고 로그
3. **P0 병목에 CUDA RawKernel**: BP, Raw Echo, Shadow (수작업 CUDA C)
4. **P1/P2에 CuPy 벡터 연산**: Mesh, BRDF, Layover, Power, Speckle, Texture

---

## 9. SAR 모드 비교

| 특성 | Stripmap | Spotlight |
|------|----------|-----------|
| 빔 방향 | 고정 (side-looking) | 펄스별 타겟 추적 |
| 궤적 함수 | `generate_stripmap_trajectory()` | `generate_spotlight_trajectory()` |
| Echo 함수 | `generate_raw_echo()` | `generate_raw_echo_spotlight()` |
| CUDA 커널 | `raw_echo_kernel` | `raw_echo_spotlight_kernel` |
| 빔 게인 | 없음 (균일) | Gaussian (per-pulse, per-scatterer) |
| `look_vectors` | 미사용 (None) | [K, 3] 단위 벡터 |
| Config | `platform.mode: stripmap` | `platform.mode: spotlight` |
| DR (point target) | 78.4 dB | 78.7 dB |

---

## 10. 실험 설정 목록

| ID | Config | 장면 | 산란 모델 | 모드 | 주요 검증 항목 |
|----|--------|------|----------|------|---------------|
| EXP-01 | `exp01_point_target.yaml` | Flat 128x128, 포인트 타겟 1개 | Centroid | Stripmap | PSLR, ISLR, DR |
| EXP-07 | `exp07_urban_visual.yaml` | Box DEM (30m), 128x128 | Facet BRDF | Stripmap | Shadow, Layover, DR |
| EXP-GANGSEO | `exp_gangseo_urban.yaml` | 강서구 GeoTIFF 500m x 500m | Facet BRDF | Stripmap | 실측 텍스처 비교, DR |
| EXP-SPOT-01 | `exp_spotlight_point.yaml` | Flat 128x128, 포인트 타겟 1개 | Centroid | Spotlight | 빔 게인, DR |

---

## 11. 테스트 결과 종합

### 단위 테스트 (7개 스위트, 20개 테스트)

| 스위트 | 테스트 수 | 결과 | 검증 항목 |
|--------|----------|------|----------|
| UF-19 (Scattering) | 2 | PASS | BRDF RCS, centroid 산란체 |
| UF-20 (Shadow) | 2 | PASS | 벽 뒤 그림자, 평면 가시성 |
| UF-27 (BP) | 2 | PASS | 에너지 보존, 피크 위치 |
| UF-28 (Raw Echo) | 3 | PASS | 에너지, 2-타겟 분리, 빔 게인 |
| UF-30 (Texture) | 3 | PASS | TIF 로딩, RCS 변환, DEM 생성 |
| UF-31 (Speckle) | 3 | PASS | 강도 보존, ENL, 위상 랜덤화 |
| Spotlight 궤적 | 4 | PASS | look_vector, 개구 중심, 호환성 |

### 통합 테스트 (4개 스위트)

| 스위트 | 결과 | 주요 메트릭 |
|--------|------|------------|
| EXP-01 (Point Target) | PASS | PSLR=-49.9 dB, ISLR=-32.3 dB, DR=78.4 dB |
| EXP-07 (Urban Block) | PASS | DR=61.3 dB, shadow_contrast=-23.5 dB |
| EXP-08 (Gangseo Real) | PASS | DR=54.5 dB, total=2.18s |
| Spotlight (Integration) | PASS | DR=78.7 dB, time=1.12s |

---

## 12. 구현 이력

| 단계 | 내용 | 상태 |
|------|------|------|
| **Baseline** | E2E 파이프라인 (DEM, Centroid, Raw Echo, BP, Metrics, Visual) | 완료 |
| **Phase 1: 산란 모델 고도화** | Facet BRDF, Shadow ray-march, Layover, Power norm | 완료 |
| **Phase 2: 좌표/정합 안정화** | ENU 통합, GeoTIFF 좌표 변환, 텍스처 정합 | 완료 |
| **Phase 3: 영상 품질 안정화** | Speckle, 타일 BP 중첩/블렌딩, 메트릭 정밀화 | 완료 |
| **Phase 4: GPU 가속** | CuPy/CUDA RawKernel (BP, Raw Echo, Shadow, Scene) | 완료 |
| **Spotlight 모드** | 궤적, 빔 게인, CUDA 커널, Config-driven 모드 분기 | 완료 |

---

## 13. 관련 문서

| 문서 | 내용 |
|------|------|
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

## 14. 향후 개선 가능 사항

1. **Raw Echo 펄스 병렬화**: 현재 K회 호스트 루프 → 2D 커널 (scatterer × pulse)
2. **GPU 상주 데이터**: 스테이지 간 CPU-GPU 전송 제거
3. **Spotlight 해상도 메트릭**: IRW 측정으로 방위 해상도 향상 정량화
4. **2D 빔 패턴**: 방위/고도 분리 Gaussian 빔 모델
5. **가변 빔폭**: `beamwidth ≈ λ/D` 자동 계산
6. **대규모 장면 스트리밍**: VRAM 초과 시 산란체/펄스 청킹 + CUDA 스트림
7. **실측 Spotlight**: 강서구 데이터에 Spotlight 모드 적용
