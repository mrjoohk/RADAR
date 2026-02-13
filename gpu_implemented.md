# GPU 구현 완료 보고서 (2026-02-13)

본 문서는 SAR 시뮬레이터의 GPU 가속 구현 내용을 정리합니다.
모든 GPU 경로는 CuPy(CUDA) 기반이며, GPU 미사용 시 CPU NumPy 폴백이 자동 적용됩니다.

## 실행 환경

| 항목 | 사양 |
|------|------|
| GPU | NVIDIA GeForce RTX 4070 Laptop GPU |
| VRAM | 8 GB |
| CUDA | 13.1 |
| CuPy | 13.6.0 |
| Driver | 590.48.01 |

## 벤치마크 요약 (강서구 500m x 500m, 2m spacing, 128 pulses)

| 스테이지 | CPU 시간 | GPU 시간 | 배속 |
|----------|---------|---------|------|
| Scene (mesh + BRDF + shadow + layover + power) | 0.42s | 0.36s | 1.2x |
| Raw Echo (UF-28) | 4.60s | 0.17s | **27.1x** |
| Backprojection (UF-27) | 0.39s | 0.05s | **7.8x** |
| Metrics + Visual | 1.32s | 1.60s | (CPU) |
| **전체 파이프라인** | **6.73s** | **2.18s** | **3.1x** |

## 신규 파일 목록

| 파일 | 역할 |
|------|------|
| `sar_imaging/cuda/__init__.py` | GPU 모듈 패키지 |
| `sar_imaging/cuda/gpu_backend.py` | GPU 감지, 배열 전송, 메모리 관리 유틸리티 |
| `sar_imaging/cuda/kernels/__init__.py` | 커널 모듈 패키지 |
| `sar_imaging/cuda/kernels/bp_kernel.py` | UF-27 BP fused CUDA RawKernel |
| `sar_imaging/cuda/kernels/raw_echo_kernel.py` | UF-28 raw echo fused CUDA RawKernel |
| `sar_imaging/cuda/kernels/shadow_kernel.py` | UF-20 shadow ray-march CUDA RawKernel |
| `sar_imaging/cuda/kernels/scene_kernels.py` | P1/P2 CuPy 벡터 연산 (mesh, BRDF, layover, power, speckle, texture) |

## 수정 파일 및 변경 내역

### 1) `sar_imaging/uf/uf27_streaming_bp.py` (P0)

**변경 내용:**
- `backproject_full()`: `use_gpu` 파라미터 추가. GPU 사용 시 fused CUDA 커널(`bp_kernel.py`)으로 디스패치.
- `backproject_tiled()`: `use_gpu` 파라미터 추가. 타일별로 GPU 커널 호출, CPU 폴백 유지.
- CPU 경로(`_bp_kernel_batch`)는 그대로 유지.

**GPU 커널 설계 (`bp_kernel.py`):**
- CuPy `RawKernel`로 구현된 fused BP 커널.
- 1 thread = 1 output pixel. 각 thread가 모든 K개 펄스를 순회.
- 거리 계산 + linear interpolation + phase compensation + complex accumulation을 단일 패스로 처리.
- raw echo는 real/imag float32로 분리하여 GPU에 업로드, platform positions는 float64 유지.
- 출력: float64 precision (double)으로 누적 후 complex64로 변환.

**입출력 dtype:**
- 입력 raw: complex64 -> float32 real/imag
- 입력 grid_xyz: float32
- 입력 plat_pos: float64
- 내부 누적: float64
- 출력 image: complex64

### 2) `sar_imaging/uf/uf28_raw_echo.py` (P0)

**변경 내용:**
- `generate_raw_echo()`: `use_gpu` 파라미터 추가. 범위 계산/tau 축은 CPU에서 공통 수행.
- GPU 사용 시 fused CUDA 커널(`raw_echo_kernel.py`)으로 디스패치.
- 공통 로직(`_compute_range_extent`, `_compute_tau_axis`)을 헬퍼로 추출.
- CPU 경로(`_generate_cpu`)는 기존 sparse sinc 누적 유지.

**GPU 커널 설계 (`raw_echo_kernel.py`):**
- CuPy `RawKernel`로 구현된 fused raw echo 커널.
- 1 thread = 1 scatterer. 각 thread가 거리 + 위상 + sinc 보간 + atomic scatter-add 수행.
- `atomicAdd`로 range bin에 누적 (concurrent write handling).
- sinc(x) 직접 계산: `sin(pi*x)/(pi*x)`, |x| < 1e-12이면 1.0.
- 펄스 루프는 호스트에서 K회 반복 (산란체 데이터는 GPU resident).

**입출력 dtype:**
- 입력 scat_pos: float64
- 입력 effective_rcs: float64
- 입력 plat_pos: float64
- 내부 누적: float64 (atomicAdd)
- 출력 raw: complex64

### 3) `sar_imaging/uf/uf20_shadow.py` (P1)

**변경 내용:**
- `compute_shadow_mask()`: `use_gpu` 파라미터 추가. GPU 사용 시 `shadow_kernel.py`로 디스패치.
- CPU 경로는 기존 vectorized step 루프 유지.

**GPU 커널 설계 (`shadow_kernel.py`):**
- 1 thread = 1 scatterer의 ray-march.
- ground-projected LOS 방향으로 step_size 단위 순회, DEM 높이 비교.
- 차폐 감지 시 `break`로 조기 종료 (early-exit).
- DEM은 GPU global memory에 1회 업로드.

**입출력 dtype:**
- 입력 scat_pos: float64
- 입력 DEM: float64
- 출력 vis_mask: float32

### 4) `sar_imaging/scene/synthetic_dem.py` (P1)

**변경 내용:**
- `dem_to_triangles()`: `use_gpu` 파라미터 추가.
  - GPU: CuPy meshgrid + 벡터화 인덱스 생성. CPU 폴백도 Python 이중 루프를 numpy meshgrid로 대체.
- `compute_triangle_normals_and_areas()`: `use_gpu` 파라미터 추가.
  - GPU: CuPy cross product + norm 벡터 연산.

**입출력 dtype:** 기존과 동일 (vertices float64, triangles int32, normals float32, areas float32)

### 5) `sar_imaging/scene/scatterers.py` (P1)

**변경 내용:**
- `facet_brdf_scatterers()`: `use_gpu` 파라미터 추가.
  - GPU: CuPy로 incidence vector, cos_theta, specular direction, BRDF RCS 전체 벡터 연산.

**입출력 dtype:** 기존과 동일 (sigma float32, positions float32, normals float32)

### 6) `sar_imaging/scene/texture_loader.py` (P1)

**변경 내용:**
- `texture_to_rcs()`: `use_gpu` 파라미터 추가.
  - GPU: `cupyx.scipy.ndimage.sobel`로 Sobel edge detection, CuPy 벡터 연산으로 RCS 매핑.
  - SciPy Sobel fallback 유지.

**입출력 dtype:** 기존과 동일 (rcs_map float32)

### 7) `sar_imaging/uf/uf21_layover.py` (P2)

**변경 내용:**
- `compute_layover_flag()`: `use_gpu` 파라미터 추가.
  - GPU: CuPy 벡터화 (dot product, arccos, comparison).

**입출력 dtype:** 기존과 동일 (layover_flag float32)

### 8) `sar_imaging/uf/uf25_power_norm.py` (P2)

**변경 내용:**
- `apply_power_normalization()`: `use_gpu` 파라미터 추가.
  - GPU: CuPy norm + median + power 벡터 연산.

**입출력 dtype:** 기존과 동일 (s_rcs float32)

### 9) `sar_imaging/uf/uf31_speckle.py` (P2)

**변경 내용:**
- `add_speckle()`: `use_gpu` 파라미터 추가.
  - GPU: CuPy RNG (gamma + uniform) + element-wise complex multiply.
  - 주의: GPU RNG은 CPU RNG과 다른 난수 시퀀스를 생성하므로, seed 재현성은 CPU/GPU 각각 내에서만 보장.

**입출력 dtype:** 기존과 동일 (speckled complex64)

## 공통 설계 원칙

1. **자동 GPU/CPU 선택**: 모든 GPU 함수에 `use_gpu=True` 기본 파라미터 추가. `is_gpu_available()`로 CuPy/CUDA 존재 여부 확인.
2. **투명 폴백**: GPU 경로 실패 시 `except Exception`으로 CPU 경로 자동 전환 + 경고 로그.
3. **dtype 보존**: GPU 경로의 최종 출력 dtype은 CPU 경로와 동일 (float32/float64/complex64).
4. **기존 API 호환**: 모든 함수 시그니처에 기존 파라미터 유지, `use_gpu`만 추가 (기본값 True).
5. **CUDA RawKernel**: P0 병목(BP, Raw Echo, Shadow)에 수작업 CUDA C 커널 사용, P1/P2는 CuPy 벡터 연산.

## 테스트 결과

모든 9개 테스트 스위트 통과:

| 테스트 | 결과 |
|--------|------|
| UF-19 (scattering) | PASS (2/2) |
| UF-20 (shadow) | PASS (2/2) |
| UF-27 (BP) | PASS (2/2) |
| UF-28 (raw echo) | PASS (2/2) |
| UF-30 (texture) | PASS (3/3) |
| UF-31 (speckle) | PASS (3/3) |
| EXP-01 (point target) | PSLR=-49.9dB, ISLR=-32.3dB, DR=78.4dB |
| EXP-07 (synthetic urban) | DR=61.3dB, shadow_contrast=-23.5dB |
| EXP-08 (Gangseo real) | DR=54.5dB, total=2.18s |

## 향후 개선 가능 사항

1. **Raw Echo 펄스 병렬화**: 현재 펄스 루프는 호스트에서 K회 반복. 2D 커널(scatterer x pulse)로 확장 시 추가 속도 향상 가능.
2. **GPU 상주 데이터 유지**: 현재 각 스테이지에서 CPU-GPU 전송 발생. 스테이지 간 데이터를 GPU에 유지하면 전송 오버헤드 제거 가능.
3. **texture_to_flat_dem GPU**: 형태학 연산(binary_opening, median_filter)은 cucim/cv-cuda로 GPU 이동 가능.
4. **대규모 장면 스트리밍**: VRAM 초과 시 산란체/펄스 청킹 + CUDA 스트림 중첩 파이프라인.
