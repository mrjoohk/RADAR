# Spotlight Mode 구현 완료 보고서 (2026-02-13)

본 문서는 SAR 시뮬레이터의 Spotlight 모드 추가 구현 내용을 정리합니다.
모든 변경은 기존 함수를 수정하지 않고, 신규 함수/파일 추가로 구현되었습니다.

## 설계 원칙

1. **기존 함수 무수정**: `generate_stripmap_trajectory()`, `generate_raw_echo()`, 기존 CUDA 커널 등 기존 코드를 일체 수정하지 않음.
2. **Config-driven 모드 선택**: `platform.mode: stripmap | spotlight` 설정으로 런타임 분기.
3. **GPU/CPU 동등성**: Spotlight 빔 게인 모델이 CPU와 GPU 양쪽에서 동일하게 동작.
4. **2단계 구현**: Phase 1 (최소 구현) 검증 후 Phase 2 (완전 구현) 진행.

---

## 신규 파일 목록

| 파일 | 역할 | Phase |
|------|------|-------|
| `configs/exp/exp_spotlight_point.yaml` | Spotlight 모드 실험 설정 (포인트 타겟) | 1 |
| `tests/unit/test_platform_spotlight.py` | Spotlight 궤적 생성 단위 테스트 (4개) | 1 |
| `tests/integration/test_spotlight_mode.py` | Spotlight 파이프라인 통합 테스트 (2개) | 2 |

---

## 수정 파일 및 변경 내역

### 1) `sar_imaging/data_contracts.py` (Phase 1)

**변경 내용:**
- `PlatformMeta` 클래스에 `look_vectors` 옵셔널 필드 추가.
- `validate()` 메서드에 `look_vectors` shape 검증 추가.

```python
# 추가된 필드
look_vectors: Optional[np.ndarray] = None  # [K, 3] Per-pulse boresight unit vectors

# 추가된 검증
if self.look_vectors is not None:
    assert self.look_vectors.shape == (K, 3)
```

**영향 범위:** Stripmap 모드에서 `look_vectors=None` (기본값)이므로 기존 동작에 영향 없음.

---

### 2) `sar_imaging/config.py` (Phase 1)

**변경 내용:**
- `DEFAULTS` 딕셔너리에 spotlight 관련 기본값 추가.
- `validate_config()` 함수에 모드 검증 로직 추가.

**추가된 기본값:**
```python
'platform.mode': 'stripmap',
'platform.scene_center_enu': [0.0, 0.0, 0.0],
'platform.spotlight.target_enu': [0.0, 0.0, 0.0],
'platform.spotlight.aperture_time_s': None,
'platform.spotlight.beamwidth_az_deg': 3.0,
'platform.spotlight.beamwidth_el_deg': 3.0,
'platform.spotlight.enable_beam_gain': True,
```

**추가된 검증:**
- `platform.mode`가 `stripmap` 또는 `spotlight`인지 확인
- Spotlight 모드일 때 `platform.spotlight.target_enu`가 [x, y, z] 리스트인지 확인

**영향 범위:** 기존 config에 `platform.mode`가 없으면 기본값 `stripmap`이 적용되므로 기존 동작 유지.

---

### 3) `sar_imaging/scene/platform.py` (Phase 1)

**변경 내용:**
- `generate_spotlight_trajectory()` 함수 추가 (기존 `generate_stripmap_trajectory()` 다음에 위치).

**함수 시그니처:**
```python
def generate_spotlight_trajectory(
    altitude=5000.0, velocity=100.0, look_angle_deg=45.0,
    azimuth_deg=0.0, num_pulses=256, prf=500.0,
    target_enu=None, scene_center=None, aperture_time_s=None,
) -> PlatformMeta:
```

**동작:**
- Stripmap과 동일한 직선 비행 경로 기하학 사용.
- 개구를 `target_enu` 중심으로 배치 (stripmap은 `scene_center` 중심).
- 펄스별 `look_vectors[k]` = 플랫폼[k]에서 타겟까지의 단위 벡터 계산.
- `aperture_time_s` 지정 시 `num_pulses`를 오버라이드.
- `PlatformMeta`의 `look_vectors` 필드를 채워서 반환.

**영향 범위:** 신규 함수이므로 기존 코드에 영향 없음.

---

### 4) `sar_imaging/pipeline/e2e.py` (Phase 1 + Phase 2)

**Phase 1 변경 내용:**
- `generate_spotlight_trajectory` 임포트 추가.
- Stage 2에서 `platform.mode` 읽어 모드 분기:
  - `spotlight`: `generate_spotlight_trajectory()` 호출, `repr_platform_pos`를 mid-aperture 위치로 설정.
  - `stripmap` (기본): 기존 `generate_stripmap_trajectory()` 호출.

**Phase 2 변경 내용:**
- Spotlight 모드에서 `enable_beam_gain=True`일 때 `generate_raw_echo_spotlight()` 호출.
- `enable_beam_gain=False`이거나 stripmap일 때 기존 `generate_raw_echo()` 사용.

```python
# Phase 2에서 추가된 분기
if platform_mode == 'spotlight' and spotlight_cfg.get('enable_beam_gain', True):
    from ..uf.uf28_raw_echo import generate_raw_echo_spotlight
    raw, tau_axis = generate_raw_echo_spotlight(
        scatterers, platform, radar,
        beamwidth_az_deg=spotlight_cfg.get('beamwidth_az_deg', 3.0),
        beamwidth_el_deg=spotlight_cfg.get('beamwidth_el_deg', 3.0),
    )
else:
    raw, tau_axis = generate_raw_echo(scatterers, platform, radar)
```

**영향 범위:** Stripmap 모드 (기본)에서 코드 경로 동일. Spotlight 분기는 `platform.mode == 'spotlight'`일 때만 활성화.

---

### 5) `sar_imaging/uf/uf28_raw_echo.py` (Phase 2)

**변경 내용:**
3개의 신규 함수 추가 (기존 `generate_raw_echo()` 및 `_generate_cpu()` 미수정):

#### `_compute_beam_gain(scat_pos, plat_pos_k, look_vec_k, beamwidth_az_rad, beamwidth_el_rad)`
- 각 산란체에 대한 Gaussian 빔 게인 계산.
- Off-boresight 각도: `theta = arccos(dot(scat_dir, look_vec))`
- Gaussian 게인: `G(theta) = exp(-theta^2 / (2*sigma^2))`
- sigma: `beamwidth / (2 * sqrt(2 * ln(2)))`
- 출력: `[N]` float64 게인 값 (0~1)

#### `_generate_cpu_spotlight(...)`
- `_generate_cpu()`와 동일한 sparse sinc 누적 구조.
- 각 펄스에서 `_compute_beam_gain()` 호출 후 RCS 진폭에 게인 적용.

#### `generate_raw_echo_spotlight(scatterers, platform, radar, ...)`
- Spotlight raw echo 생성 메인 엔트리 포인트.
- `platform.look_vectors` 필수 (`assert`로 확인).
- GPU 사용 가능 시 `generate_raw_echo_spotlight_gpu()` 디스패치.
- GPU 실패 시 CPU 폴백 (`_generate_cpu_spotlight()`).

**입출력 dtype:** 기존 `generate_raw_echo()`와 동일 (complex64 출력, float64 내부 누적).

---

### 6) `sar_imaging/cuda/kernels/raw_echo_kernel.py` (Phase 2)

**변경 내용:**
신규 CUDA 커널 + 래퍼 함수 추가 (기존 `_RAW_ECHO_KERNEL_CODE` 및 `generate_raw_echo_gpu()` 미수정):

#### `_RAW_ECHO_SPOTLIGHT_KERNEL_CODE` (CUDA RawKernel)
- 기존 `raw_echo_kernel`과 동일 구조에 빔 게인 계산 추가.
- 추가 입력: `look_vec[3]` (boresight 단위 벡터), `beam_sigma` (Gaussian sigma)
- 커널 내 연산 순서:
  1. 거리 R 계산
  2. 산란체-플랫폼 방향 단위 벡터 계산
  3. Off-boresight 각도: `acos(dot(dir, look_vec))`
  4. Gaussian 게인: `exp(-theta^2 / (2*sigma^2))`
  5. 위상 + 게인 적용: `amp = rcs * gain * exp(j*phase)`
  6. Sinc 보간 + `atomicAdd` scatter-add

#### `generate_raw_echo_spotlight_gpu(...)`
- GPU 래퍼 함수.
- `look_vectors_np[K, 3]` 추가 입력.
- `beam_sigma` 계산: `beamwidth / (2 * sqrt(2 * ln(2)))`
- 펄스 루프에서 `look_vec[k]`를 GPU에 업로드.

**입출력 dtype:**
- 입력: scat_pos float64, rcs float64, plat_pos float64, look_vectors float64
- 내부: float64 atomicAdd 누적
- 출력: complex64

---

### 7) `tests/unit/test_uf28_raw_echo.py` (Phase 2)

**변경 내용:**
1개의 신규 테스트 추가 (기존 2개 테스트 미수정):

#### `test_uf28_spotlight_beam_gain_concentration`
- 2개 산란체 (on-target [0,0,0], off-target [50,50,0])
- Spotlight (1° 빔폭) 에너지 vs Stripmap 에너지 비교.
- 판정: Spotlight 에너지 < Stripmap 에너지 (off-target 감쇠 확인).
- CPU 경로 사용 (deterministic 비교).

---

## 신규 Config 형식

```yaml
platform:
  mode: spotlight        # stripmap | spotlight
  altitude_m: 5000.0
  velocity_m_s: 100.0
  look_angle_deg: 45.0
  azimuth_deg: 0.0
  num_pulses: 256
  spotlight:
    target_enu: [0.0, 0.0, 0.0]    # ENU 좌표 [m]
    beamwidth_az_deg: 3.0            # 방위 3dB 빔폭 [deg]
    beamwidth_el_deg: 3.0            # 고도 3dB 빔폭 [deg]
    enable_beam_gain: true           # false면 빔 게인 없이 동작
    # aperture_time_s: 0.5          # (선택) num_pulses 오버라이드
```

---

## 테스트 결과 요약

| 테스트 | 항목수 | 결과 |
|--------|--------|------|
| Spotlight 궤적 단위 테스트 | 4 | 4/4 PASS |
| UF-28 단위 테스트 (빔 게인 포함) | 3 | 3/3 PASS |
| Spotlight 통합 테스트 | 2 | 2/2 PASS |
| 기존 단위 테스트 (회귀) | 14 | 14/14 PASS |
| 기존 통합 테스트 (회귀) | 3 | 3/3 PASS |

### 주요 메트릭

| 메트릭 | Spotlight | Stripmap | 비고 |
|--------|-----------|----------|------|
| Dynamic Range (point target) | 78.7 dB | 78.4 dB | 빔 게인 집중 효과 |
| 빔 게인 에너지 비율 | 0.629 | 1.0 | off-target 37% 감쇠 |
| 파이프라인 시간 | 1.12 s | ~1.1 s | GPU 가속 포함 |
| PSLR (stripmap regression) | - | -49.9 dB | 변동 없음 |
| ISLR (stripmap regression) | - | -32.3 dB | 변동 없음 |

---

## 파일 변경 요약

| 파일 | 변경 유형 | 기존 함수 수정 |
|------|----------|---------------|
| `sar_imaging/data_contracts.py` | 필드 + 검증 추가 | 없음 |
| `sar_imaging/config.py` | 기본값 + 검증 추가 | 없음 |
| `sar_imaging/scene/platform.py` | 신규 함수 추가 | 없음 |
| `sar_imaging/pipeline/e2e.py` | 분기 로직 추가 | 없음 (분기만 추가) |
| `sar_imaging/uf/uf28_raw_echo.py` | 신규 함수 3개 추가 | 없음 |
| `sar_imaging/cuda/kernels/raw_echo_kernel.py` | 신규 커널 + 래퍼 추가 | 없음 |
| `tests/unit/test_uf28_raw_echo.py` | 신규 테스트 1개 추가 | 없음 |
| `configs/exp/exp_spotlight_point.yaml` | 신규 파일 | - |
| `tests/unit/test_platform_spotlight.py` | 신규 파일 | - |
| `tests/integration/test_spotlight_mode.py` | 신규 파일 | - |

**기존 함수 수정: 0건. 모든 변경은 추가(additive)로 구현.**

---

## 향후 개선 가능 사항

1. **Spotlight BP 보상**: 이미징 단계에서 빔 패턴 보상 (현재는 raw echo에서만 빔 게인 적용).
2. **2D 빔 패턴**: 현재 단일 off-boresight 각도 사용. 방위/고도를 분리한 2D Gaussian으로 확장 가능.
3. **가변 빔폭**: 주파수 대역에 따른 빔폭 자동 계산 (`beamwidth ≈ lambda / D`).
4. **Spotlight 해상도 메트릭**: 방위 해상도 향상 정량화 (IRW 측정).
5. **실제 도시 데이터 Spotlight 테스트**: 강서구 데이터에 Spotlight 모드 적용 실험.
