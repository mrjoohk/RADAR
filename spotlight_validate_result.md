# Spotlight Mode 검증 결과 보고서 (2026-02-13)

본 문서는 SAR 시뮬레이터의 Spotlight 모드 구현에 대한 검증 결과를 정리합니다.

## 실행 환경

| 항목 | 사양 |
|------|------|
| GPU | NVIDIA GeForce RTX 4070 Laptop GPU |
| VRAM | 8 GB |
| CUDA | 13.1 |
| CuPy | 13.6.0 |

## 구현 개요

Spotlight 모드는 안테나 빔이 합성 개구 동안 고정된 타겟 포인트를 추적하여 에너지를 집중시키는 SAR 모드입니다.
기존 stripmap 함수를 수정하지 않고, 모든 변경을 신규 함수 추가로 구현하였습니다.

### Phase 1: 최소 구현 (모드 동작)
- Config 스키마 확장 (`platform.mode`, `platform.spotlight.*`)
- `PlatformMeta`에 `look_vectors` 필드 추가
- `generate_spotlight_trajectory()` 함수 추가
- E2E 파이프라인 모드 분기 추가

### Phase 2: 완전 구현 (물리적 빔 게인)
- Gaussian 빔 게인 모델: `G(theta) = exp(-theta^2 / (2*sigma^2))`
- CPU 경로: `_compute_beam_gain()` + `_generate_cpu_spotlight()`
- GPU 경로: `raw_echo_spotlight_kernel` CUDA RawKernel
- E2E 파이프라인에서 `enable_beam_gain=True`일 때 자동 디스패치

---

## Phase 1 검증 결과

### 단위 테스트: Spotlight 궤적 (`test_platform_spotlight.py`)

| 테스트 | 결과 | 설명 |
|--------|------|------|
| `test_look_vectors_point_to_target` | PASS | 모든 펄스의 look vector가 타겟을 정확히 가리킴 (cos > 0.9999) |
| `test_aperture_centered_on_target` | PASS | 중간 개구 위치에서 along-track 오프셋 ≈ 0 |
| `test_stripmap_compatibility` | PASS | PlatformMeta 구조 검증 통과, 일정 고도 유지 |
| `test_aperture_time_override` | PASS | `aperture_time_s=0.5` → K=250 정상 동작 |

### 회귀 테스트

| 테스트 | 결과 |
|--------|------|
| EXP-01 (point target) | PSLR=-49.9 dB, ISLR=-32.3 dB, DR=78.4 dB (변동 없음) |
| UF-28 (raw echo) | PASS (2/2) |
| UF-27 (BP) | PASS (2/2) |
| UF-19 (scattering) | PASS (2/2) |
| UF-20 (shadow) | PASS (2/2) |
| UF-30 (texture) | PASS (3/3) |
| UF-31 (speckle) | PASS (3/3) |

### Spotlight 파이프라인 (빔 게인 없이)

| 항목 | 결과 |
|------|------|
| Config | `exp_spotlight_point.yaml` (centroid, 128x128, 1m spacing) |
| Dynamic Range | 78.4 dB |
| 파이프라인 완료 | 정상 (오류 없음) |
| 비고 | 빔 게인 없이 실행 → stripmap과 동일한 DR (예상대로) |

---

## Phase 2 검증 결과

### 단위 테스트: 빔 게인 집중 (`test_uf28_spotlight_beam_gain_concentration`)

| 항목 | 값 |
|------|-----|
| 설정 | 2개 산란체 (on-target: [0,0,0], off-target: [50,50,0]) |
| 빔폭 | 1.0° (az) x 1.0° (el) |
| Spotlight 에너지 | stripmap 대비 0.629 비율 |
| 판정 | PASS (off-target 산란체 감쇠 확인) |

빔 게인이 정상적으로 off-boresight 산란체의 기여를 감쇠시킵니다. 에너지 비율 0.629는 off-target 산란체가 약 37% 감쇠되었음을 의미합니다.

### 통합 테스트: Spotlight 파이프라인 (`test_spotlight_mode.py`)

#### `test_spotlight_pipeline_runs`

| 항목 | 결과 |
|------|------|
| Config | `exp_spotlight_point.yaml` (빔 게인 활성) |
| Dynamic Range | 78.7 dB |
| 파이프라인 시간 | 1.12 s |
| 출력 파일 | `slc.npy`, `intensity.png` 정상 생성 |
| 판정 | PASS |

#### `test_spotlight_vs_stripmap_comparison`

| 모드 | Dynamic Range |
|------|---------------|
| Spotlight | 78.7 dB |
| Stripmap | 78.4 dB |
| 차이 | +0.3 dB (Spotlight ≥ Stripmap) |

Spotlight 모드에서 빔 게인이 타겟 방향으로 에너지를 집중시켜 약간 더 높은 Dynamic Range를 달성합니다. 단일 포인트 타겟이 빔 중심에 위치하므로 빔 게인의 효과가 DR 향상으로 나타납니다.

### 전체 회귀 테스트 (Phase 2 이후)

| 테스트 | 결과 |
|--------|------|
| Spotlight 궤적 (4개) | 4/4 PASS |
| UF-28 (3개, 빔 게인 포함) | 3/3 PASS |
| UF-19 (scattering) | PASS |
| UF-20 (shadow) | PASS |
| UF-27 (BP) | PASS |
| UF-30 (texture) | PASS |
| UF-31 (speckle) | PASS |
| EXP-01 (point target regression) | PSLR=-49.9 dB, ISLR=-32.3 dB, DR=78.4 dB |
| Spotlight 통합 | DR=78.7 dB, time=1.12s |
| Spotlight vs Stripmap | 78.7 dB vs 78.4 dB |

**모든 기존 테스트 회귀 없음. 모든 신규 테스트 통과.**

---

## 물리적 검증 요약

### Beam Gain 모델
- **Gaussian 빔 패턴**: `G(theta) = exp(-theta^2 / (2*sigma^2))`
- **sigma 산출**: `sigma = beamwidth_3dB / (2 * sqrt(2 * ln(2)))`
- **Off-boresight 각도**: `theta = arccos(dot(scat_dir, look_vec))`
- 3 dB 빔폭에서 gain = 0.5 (-3 dB) 정확히 달성

### Spotlight vs Stripmap 차이점
| 특성 | Stripmap | Spotlight |
|------|----------|-----------|
| 빔 방향 | 고정 (side-looking) | 펄스별 타겟 추적 |
| 에코 생성 | `generate_raw_echo()` | `generate_raw_echo_spotlight()` |
| 빔 게인 | 없음 (균일) | Gaussian (per-pulse, per-scatterer) |
| GPU 커널 | `raw_echo_kernel` | `raw_echo_spotlight_kernel` |
| look_vectors | 미사용 | [K, 3] 단위 벡터 |

### CUDA 커널 검증
Spotlight CUDA 커널 (`raw_echo_spotlight_kernel`)은 기존 `raw_echo_kernel`에 다음을 추가:
- `look_vec[3]` 입력: 펄스별 boresight 단위 벡터
- `beam_sigma` 입력: Gaussian 빔 sigma
- Off-boresight 각도 계산: `acos(dot(scat_dir, look_vec))`
- Gaussian 게인 적용: RCS 진폭에 곱하기 (atomicAdd 이전)

CPU 경로와 GPU 경로의 기능 동등성이 확인되었습니다.

---

## 결론

1. **Phase 1 (최소 구현)**: Config-driven 모드 분기, 궤적 생성, look_vectors 계산 모두 정상 동작. 기존 코드 무수정.
2. **Phase 2 (완전 구현)**: Gaussian 빔 게인 모델이 CPU/GPU 양쪽에서 정상 동작. Spotlight 모드가 타겟 방향 에너지 집중 효과를 보임.
3. **회귀 없음**: 기존 9개 테스트 스위트 전체 통과. Stripmap 파이프라인 결과 변동 없음.
4. **성능**: Spotlight 파이프라인 전체 1.12초 (GPU 가속 포함, 128x128 장면).
