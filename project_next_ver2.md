# SAR Simulator 개선 방향 및 실행 계획 (v2)

**작성일:** 2026-02-14
**현재 상태:** Baseline + Phase 1~4 + Spotlight 모드 완료 (5,144 lines, 11개 테스트 스위트 전체 통과)
**v2 변경 사항:** 마일스톤 종료 기준, 벤치마크 프로토콜, 리스크 레지스터, GPU 데이터 계약, 물리 검증 체계, 엔지니어링 운영 항목 추가

---

## 1. 현재 시스템 분석 요약

### 강점
- Config-driven E2E 파이프라인 (재현성 확보)
- GPU 가속 전체 적용 (CPU 대비 3.1x, Raw Echo 27.1x)
- Stripmap / Spotlight 이중 모드
- Facet BRDF 물리 기반 산란 + Shadow/Layover
- 실측 데이터 처리 (강서구 GeoTIFF)

### 개선 영역 도출

| 영역 | 현재 한계 | 영향도 |
|------|----------|--------|
| GPU 커널 효율 | 펄스별 호스트 루프, 스테이지간 CPU 전환 | 성능 |
| 산란 물리 | 단일 반사, 주파수 무관 RCS | 정확도 |
| 이미징 품질 | 윈도잉 없음, 자동 초점 없음 | 영상 품질 |
| 메트릭 체계 | IRW/NESZ 미구현, 해상도 정량화 불가 | 검증력 |
| 실측 데이터 | 건물 높이 균일, 재료 분류 없음 | 현실성 |
| 테스트/인프라 | UF-21/22/25 테스트 부재, 벤치 프로토콜 없음, CI 없음 | 안정성 |

---

## 2. 마일스톤 정의 및 종료 기준

### 전략: 검증 인프라 → 성능 → 화질 → 물리

물리 모델 확장 전에, 성능/검증 인프라를 먼저 마일스톤 기반으로 고정합니다.

### M0: 검증 인프라 구축

| 항목 | 종료 기준 |
|------|----------|
| 벤치마크 하네스 | `tools/benchmark.py` 작동, 표준 설정으로 E2E + 커널별 시간 측정 |
| 벤치 프로토콜 | 고정 HW/SW, warmup 1회, 측정 5회, median/p95 보고 |
| 테스트 보강 | UF-21/22/25/Config 단위 테스트 추가, 커버리지 11→15 스위트 |
| GPU/CPU 동등성 | `test_gpu_cpu_equivalence.py` 통과 (raw echo, BP 오차 < 1e-4) |
| 산출물 정책 | `.gitignore` 정비, `results/` 산출물 분리 |

**합격 판정:** 벤치마크 3회 연속 median 편차 < 5%, 모든 테스트 통과

### M1: 성능 최적화

| 항목 | 종료 기준 |
|------|----------|
| 2D Raw Echo 커널 | 표준 벤치셋(128x128, 256 pulse) 기준 기존 대비 ≥ 1.5x |
| GPU 상주 파이프라인 | E2E 기준 기존 대비 ≥ 15% 단축 |
| 성능 회귀 없음 | 기존 테스트 전체 통과, CPU 폴백 정상 |
| 디바이스 데이터 계약 | `GpuTensor` 래퍼 도입, 전송 경계 명시 |

**합격 판정:** 표준 벤치셋 기준 측정, 회귀 테스트 통과, 벤치 결과 문서화

### M2: 이미징 품질 향상

| 항목 | 종료 기준 |
|------|----------|
| 개구 윈도잉 | EXP-01에서 PSLR < -55 dB (Hamming), config `bp.window` 동작 |
| IRW 메트릭 | EXP-01 range IRW 이론값 대비 ±20% 이내 |
| NESZ 메트릭 | EXP-01에서 NESZ 측정값 산출 성공 |
| 타일 블렌딩 | Tukey/Hann 추가, seam energy < uniform 대비 -10 dB |
| 아티팩트 정량 | seam energy, 위상 연속성, blur score 지표 구현 |

**합격 판정:** 포인트 타겟 PSLR/IRW 기준 충족, 아티팩트 지표 자동 산출

### M3: 물리 모델 확장

| 항목 | 종료 기준 |
|------|----------|
| 주파수 의존 RCS | 합성 검증: 금속/식생 2종, 이론 곡선 대비 오차 < 10% |
| 다중 반사 (1차) | 합성 검증: corner reflector 장면에서 이중 반사 피크 검출 |
| 레이오버 통합 | 합성 검증: Box DEM에서 레이오버 중첩 에코 확인 |
| 물리 회귀 테스트 | 기존 EXP-01 PSLR/ISLR/DR 변동 < 0.5 dB |

**합격 판정:** 기능별 합성 검증 케이스 통과 + 물리 회귀 테스트 통과

---

## 3. 벤치마크 프로토콜

### 3.1 표준 벤치마크 설정

| 구분 | 설정 | 비고 |
|------|------|------|
| **마이크로 벤치** | 128x128 flat DEM, 1m spacing, 256 pulses, 1 point target | 커널 단위 |
| **E2E 벤치** | 250x250 box DEM, 2m spacing, 128 pulses, facet BRDF | 파이프라인 전체 |
| **대규모 벤치** | 500x500 GeoTIFF (강서구), 2m spacing, 128 pulses | 실측 기준 |

### 3.2 측정 프로토콜

```
1. HW/SW 환경 기록 (GPU 모델, CUDA 버전, CuPy 버전, driver)
2. GPU 워밍업: 1회 실행 (결과 폐기)
3. 측정: 5회 반복 실행
4. 보고: median, p5, p95, max
5. 커널별 분리: scene_time, raw_time, bp_time, metrics_time, total_time
6. 메모리: GPU peak VRAM 사용량 기록
```

### 3.3 벤치마크 구현

```python
# tools/benchmark.py
def run_benchmark(config_path, n_warmup=1, n_repeat=5):
    """표준 벤치마크 실행 및 보고."""
    times = []
    for i in range(n_warmup + n_repeat):
        result = run_pipeline(config_path, ...)
        if i >= n_warmup:
            times.append({
                'total': result['total_time_s'],
                'scene': result['scene_time_s'],
                'raw': result['raw_time_s'],
                'bp': result['bp_time_s'],
            })
    report = {
        stage: {
            'median': np.median([t[stage] for t in times]),
            'p5': np.percentile([t[stage] for t in times], 5),
            'p95': np.percentile([t[stage] for t in times], 95),
        }
        for stage in ['total', 'scene', 'raw', 'bp']
    }
    return report
```

### 3.4 벤치마크 기준선 (현재)

| 스테이지 | 마이크로 (median) | E2E (median) | 대규모 (median) |
|----------|-----------------|-------------|----------------|
| Scene | - | - | 0.36 s |
| Raw Echo | - | - | 0.17 s |
| BP | - | - | 0.05 s |
| **Total** | **~0.5 s** | **~1.0 s** | **2.18 s** |

> M0 완료 시 위 표를 정밀 측정값으로 교체

---

## 4. 개선 과제 상세

### 4.1 GPU 커널 최적화

#### A. 2D Raw Echo 커널

**현재 문제:**
- `raw_echo_kernel.py`: K 펄스에 대해 호스트에서 루프 (`for k in range(K)`)
- 펄스마다 GPU 버퍼 할당/해제, 플랫폼 좌표 전송
- atomicAdd scatter-add로 range bin 충돌 발생

**개선안: 2D 커널 (scatterer × pulse)**
```
Grid:  (ceil(N/256), K, 1)
Block: (256, 1, 1)
Thread(i, k): scatterer i, pulse k → 독립 연산
Output: raw[K, Nr] 전체를 단일 커널 호출로 생성
```

**기대 효과:**
- K회 커널 호출 → 1회로 감소
- 산란체 데이터 1회 로드 후 K 펄스 재사용
- 예상 속도 향상: 1.5~4x (벤치마크로 확인)

**VRAM 추정:** K=256, Nr=2048 → 출력 버퍼 8 MB (8 GB VRAM 대비 무시 가능)

**커널 전략 대안 및 리스크 대응:**

| 전략 | 장점 | 단점 | 적용 조건 |
|------|------|------|----------|
| **A: atomicAdd (현재 확장)** | 구현 간단, 기존 패턴 유지 | N↑ 시 range bin 경합 | N < 50k |
| **B: per-pulse 출력 분리** | 경합 없음 (pulse별 독립 버퍼) | VRAM K×Nr×16 bytes | K×Nr < VRAM/16 |
| **C: segmented reduction** | 경합 없음, VRAM 절약 | 구현 복잡도 높음 | N > 100k |

**런타임 자동 경로 선택:**
```python
def _select_kernel_strategy(N, K, Nr, vram_gb):
    """N, K, Nr, VRAM 기반 최적 커널 전략 선택."""
    per_pulse_mem = Nr * 16  # bytes (real + imag float64)
    total_output = K * per_pulse_mem
    if total_output < vram_gb * 0.3e9:  # VRAM 30% 이내
        return 'per_pulse_separate'    # 전략 B: 경합 없음
    elif N < 50000:
        return 'atomic_2d'             # 전략 A: atomicAdd
    else:
        return 'segmented_reduction'   # 전략 C: 분할 리덕션
```

**폴백:** 모든 GPU 전략 실패 시 기존 CPU `_generate_cpu()` 자동 전환 (현재와 동일)

#### B. GPU 상주 파이프라인 및 디바이스 데이터 계약

**현재 문제:**
- 스테이지간 CPU↔GPU 전송이 암묵적으로 발생
- 데이터 소유권(CPU ndarray vs CuPy array)이 함수 시그니처에 명시되지 않음

**디바이스 데이터 계약 정의:**

```python
# gpu_backend.py에 추가
@dataclass
class DeviceArray:
    """CPU/GPU 배열 래퍼. 전송 경계를 명시적으로 관리."""
    _data: Any          # np.ndarray 또는 cp.ndarray
    _on_gpu: bool

    @property
    def is_gpu(self) -> bool:
        return self._on_gpu

    def to_gpu(self) -> 'DeviceArray':
        if self._on_gpu:
            return self
        return DeviceArray(cp.asarray(self._data), True)

    def to_cpu(self) -> 'DeviceArray':
        if not self._on_gpu:
            return self
        return DeviceArray(self._data.get(), False)

    def numpy(self) -> np.ndarray:
        return self.to_cpu()._data
```

**전송 경계 원칙:**
1. **Stage 내부**: GPU 상주 유지 (전송 없음)
2. **Stage 간 전달**: `DeviceArray` 타입으로 전달, 수신 측에서 필요시 변환
3. **Stage 출구 (디스크 저장)**: `numpy()` 호출로 명시적 CPU 전환
4. **폴백 제어**: `gpu_backend.is_gpu_available()` 단일 체크 포인트

**파이프라인 전환 구조:**
```python
# e2e.py 개선 흐름
raw = generate_raw_echo(...)       # → DeviceArray (GPU preferred)
image = backproject_full(raw, ...)  # → DeviceArray (GPU→GPU, 전송 없음)
metrics = compute_metrics(image)    # → dict (GPU 연산, 결과만 CPU)
np.save(path, image.numpy())        # 최종 1회 전송
```

#### C. BP 타일 블렌딩 개선

**현재:** 선형 램프(`linear_blend`) 1종만 지원
**개선:** Config-driven 다중 블렌딩 + 아티팩트 정량 지표

```python
stitch_method: 'linear_blend' | 'tukey' | 'hann' | 'phase_aware'
```

**아티팩트 정량 지표 (신규):**

| 지표 | 정의 | 합격 기준 |
|------|------|----------|
| **Seam energy** | 타일 경계 ±2px 영역의 강도 분산 / 전체 분산 | < 1.2 (경계 에너지 ≤ 전체의 1.2배) |
| **위상 연속성** | 경계 양측 위상 차이의 RMS [rad] | < 0.3 rad |
| **Blur score** | 경계 ±8px에서 IRW 확대 비율 | < 1.1 (10% 이내) |

```python
# uf17_metrics.py에 추가
def compute_tile_seam_metrics(image, tile_size, overlap):
    """타일 경계 아티팩트 정량화."""
    # 경계 영역 추출 및 비경계 대비 분산 비교
    ...
    return {'seam_energy_ratio': ..., 'phase_rms_rad': ..., 'blur_ratio': ...}
```

---

### 4.2 이미징 품질 향상

#### A. 개구 윈도잉 (Apodization)

**현재:** 균일 가중 → 높은 사이드로브
**개선:** 방위(azimuth) 방향 윈도우 적용

| 윈도우 | PSLR 개선 | 해상도 손실 | 용도 |
|--------|----------|-----------|------|
| 균일 (현재) | 기준 | 0% | 최대 해상도 |
| Hamming | ~10 dB | ~15% | 일반 영상 |
| Hann | ~8 dB | ~20% | 스펙트럼 분석 |
| Kaiser (β=6) | ~12 dB | ~18% | 조절 가능 |

**Config 확장:**
```yaml
bp:
  window: hamming    # uniform | hamming | hann | kaiser
  kaiser_beta: 6.0   # kaiser 전용
```

**검증 기준:**
- EXP-01 포인트 타겟: PSLR < -55 dB (Hamming), IRW 확대 < 20%
- 전/후 IRF 비교 그래프 자동 생성

#### B. Motion Compensation (MoCo)

**현재:** 이상적 직선 궤적 가정
**개선:** 궤적 오차 모델 + 보상

```python
# 신규: sar_imaging/uf/uf33_moco.py
def add_trajectory_error(platform, std_m=0.01, seed=42):
    """궤적 오차 주입 (시뮬레이션 검증용)."""

def motion_compensate(raw, platform, platform_ideal, radar):
    """궤적 편차에 대한 위상 보상."""
```

**검증 체계:**
1. 오차 주입: `std_m = 0.001, 0.01, 0.1` 3단계
2. 보정 전/후 PSLR, IRW 비교
3. 합격 기준: `std_m=0.01` 에서 보정 후 PSLR 열화 < 3 dB

#### C. 자동 초점 (Phase Gradient Autofocus)

**PGA 알고리즘:**
1. BP 영상에서 강한 산란체 추출
2. 각 펄스에 대한 위상 기울기 추정
3. 위상 오차 보정 후 재집속

**검증 기준:**
- 인공 위상 오차(random walk, ±π/4) 주입 후 PGA 적용
- 보정 후 잔여 위상 오차 RMS < 0.1 rad
- 보정 후 PSLR: 오차 없는 경우의 3 dB 이내

---

### 4.3 산란 모델 고도화

> **원칙:** 각 물리 모델 확장 시, 반드시 (1) 해석해 검증 (2) 통제된 합성 장면 검증 (3) 허용 오차 정의를 수행합니다.

#### A. 주파수 의존 RCS

**개선안:**
```python
MATERIAL_FREQ_RESPONSE = {
    'metal':      lambda f, f_ref: (f / f_ref) ** 0.1,
    'concrete':   lambda f, f_ref: 1.0,
    'vegetation': lambda f, f_ref: (f / f_ref) ** -0.3,
    'water':      lambda f, f_ref: (f / f_ref) ** 0.5,
}
```

**검증 사다리:**

| 단계 | 검증 방법 | 합격 기준 |
|------|----------|----------|
| 해석해 | 단일 산란체, fc 변경 시 RCS 변화 비교 | 이론 곡선 대비 오차 < 1% |
| 합성 장면 | 금속+식생 2종 혼합, fc=5/10/15 GHz | 상대 RCS 비율이 이론과 < 5% |
| 회귀 | EXP-01 (기본 재료) 결과 변동 | DR < 0.5 dB, PSLR < 1 dB |

#### B. 다중 반사 (Multi-bounce)

**1차 (간이):**
```python
# 수직 벽면 산란체에 ground bounce 경로 추가
R_secondary = R_primary + 2 * wall_height / sin(incidence_angle)
rcs_secondary = rcs_primary * bounce_attenuation  # 0.3~0.5
```

**검증 사다리:**

| 단계 | 검증 방법 | 합격 기준 |
|------|----------|----------|
| 해석해 | 단일 벽면, 이중 반사 이론 지연 시간 vs 측정 | 지연 오차 < 1 range bin |
| 합성 장면 | Box DEM (30m), 이중 반사 피크 존재 확인 | 피크 강도 > noise floor + 10 dB |
| 회귀 | 기존 EXP-07 결과와 비교 | 기존 산란체 DR 변동 < 1 dB |

#### C. 레이오버 물리 통합

**현재:** 레이오버 플래그는 계산하지만 raw echo에 미반영
**개선:** 레이오버 산란체에 대해 중첩 에코 경로 추가

**검증 사다리:**

| 단계 | 검증 방법 | 합격 기준 |
|------|----------|----------|
| 해석해 | 단일 경사면에서 레이오버 주/부 경로 분리 | 경로 차이가 2×Δz/sin(θ) 이론과 일치 |
| 합성 장면 | Wall DEM에서 레이오버 중첩 확인 | 중첩 영역 강도 > 비중첩의 1.3x |
| 회귀 | EXP-01 (평면) 영향 없음 | PSLR/DR 변동 < 0.1 dB |

---

### 4.4 메트릭 체계 확장

#### 추가 메트릭

| 메트릭 | 카테고리 | 현재 | 우선도 | 합격 기준 |
|--------|---------|------|--------|----------|
| SNR | 방사 | 구현됨 | - | - |
| PSLR/ISLR | IRF 품질 | 구현됨 | - | - |
| DR | 방사 | 구현됨 | - | - |
| ENL | 스펙클 | 구현됨 | - | - |
| **IRW** | **해상도** | 미구현 | **M2 필수** | range: c/(2B)±20%, az: λR/(2Lsa)±20% |
| **NESZ** | **방사** | 미구현 | **M2 필수** | 측정값 산출 (절대 기준 없음) |
| **Phase stability** | **위상** | 미구현 | M2 권장 | std < 0.5 rad (포인트 타겟) |
| **Seam energy** | **아티팩트** | 미구현 | M2 권장 | ratio < 1.2 |
| **Blur score** | **아티팩트** | 미구현 | M2 권장 | < 1.1 (경계 대비) |
| Azimuth ambiguity | 방위 | 미구현 | M3 선택 | - |

---

### 4.5 실측 데이터 처리 강화

#### A. 건물 높이 다양화

**현재:** `texture_to_flat_dem()` — 모든 건물 동일 높이
**개선:** 밝기 비례 높이 할당 (`texture_to_gradient_dem()`)

**검증:** 강서구 장면에서 건물 높이 분산 σ > 5 m 확인

#### B. 재료 분류 (다중 밴드)

**개선:** RGB 밴드 기반 간이 재료 분류 (식생/건물/수면/기타)
**검증:** 분류 결과와 수동 레이블 비교, 일치율 > 70%

#### C. 좌표계 검증 강화

**개선:**
```yaml
real_data:
  fallback_resolution_m: 0.25     # 하드코딩 → config
  require_projected_crs: true     # WGS84 거부
  enu_origin: auto                # 또는 [lat, lon]
```

**검증:** WGS84 입력 시 명시적 에러 발생 확인 (테스트 케이스)

---

### 4.6 테스트 보강

#### 현재 커버리지 공백 및 추가 계획

| 모듈 | 현재 | 추가 테스트 | 마일스톤 |
|------|------|-----------|---------|
| UF-21 (Layover) | 없음 | steep slope 검출, flat 미검출 | M0 |
| UF-22 (ENU Grid) | 없음 | 그리드 생성, 좌표 변환 | M0 |
| UF-25 (Power Norm) | 없음 | 상대 RCS 보존, median gain=1 | M0 |
| Config Validation | 없음 | 잘못된 모드, spotlight target 누락 | M0 |
| GPU/CPU 동등성 | 없음 | raw echo, BP 오차 < 1e-4 | M0 |
| Metrics 정확도 | 없음 | 알려진 입력에 대한 PSLR/IRW 검증 | M2 |
| 물리 회귀 | 없음 | 물리 모델 변경 시 기존 결과 안정성 | M3 |

#### 물리 회귀 테스트 체계 (신규)

성능 회귀와 분리된 물리 회귀 테스트:
```python
# tests/regression/test_physics_regression.py
PHYSICS_BASELINE = {
    'exp01_pslr_db': -49.9, 'exp01_islr_db': -32.3, 'exp01_dr_db': 78.4,
    'exp07_dr_db': 61.3, 'spotlight_dr_db': 78.7,
}
TOLERANCE_DB = 0.5

def test_physics_regression_exp01():
    """물리 모델 변경이 EXP-01 결과에 영향 없음 확인."""
    results = run_pipeline('configs/exp/exp01_point_target.yaml')
    assert abs(results['metrics']['pslr_db'] - PHYSICS_BASELINE['exp01_pslr_db']) < TOLERANCE_DB
    assert abs(results['metrics']['dynamic_range_db'] - PHYSICS_BASELINE['exp01_dr_db']) < TOLERANCE_DB
```

---

## 5. 리스크 레지스터

| ID | 리스크 | 심각도 | 발생 가능성 | 영향 | 완화 전략 |
|----|--------|--------|-----------|------|----------|
| R1 | 2D 커널 atomic 경합으로 대규모 장면에서 성능 역전 | 높음 | 중간 | 성능 개선 무효화 | 전략 B/C 대안 준비, 런타임 자동 선택 |
| R2 | GPU 상주 파이프라인에서 숨은 host-device 전송 | 중간 | 높음 | 성능 저하 | DeviceArray 래퍼로 전송 명시화 |
| R3 | VRAM 초과 (대규모 장면 + 2D 커널) | 높음 | 중간 | OOM 크래시 | VRAM 사전 추정 + 자동 폴백 |
| R4 | 물리 모델 확장 시 기존 결과 회귀 | 중간 | 높음 | 검증 신뢰성 파괴 | 물리 회귀 테스트 + 허용 오차 정의 |
| R5 | 수치 안정성 (double→float, GPU 정밀도) | 중간 | 중간 | 미세 오차 누적 | GPU/CPU 동등성 테스트, float64 내부 연산 유지 |
| R6 | 자동초점(PGA) 수렴 실패 | 중간 | 중간 | 위상 보정 불가 | 반복 횟수 상한, 수렴 지표 모니터링, 미수렴 시 원본 유지 |
| R7 | 다중 반사 계산 비용 초과 | 낮음 | 중간 | 파이프라인 시간 2x+ | 반사 깊이 상한(2), GPU 병렬화, config로 on/off |

### 리스크별 대응 상세

**R1 (atomic 경합):**
```
감지: 마이크로 벤치에서 N > 10k/50k/100k 각각 측정
전환: N 기반 자동 전략 선택 (_select_kernel_strategy)
폴백: 모든 GPU 경로 실패 시 CPU 경로 자동 전환 (logging 기록)
```

**R3 (VRAM 초과):**
```
사전 추정: VRAM_required = N*3*8 + N*8 + K*Nr*16 + overhead
체크: if VRAM_required > 0.8 * get_free_vram_gb() * 1e9:
          → 타일링 또는 CPU 폴백
```

---

## 6. 프로젝트 방향성

### 방향 1: 시뮬레이션 정밀도 향상 (물리 중심)

```
다중 반사 모델 → 주파수 의존 RCS → 레이오버 물리 통합
→ 편파 산란 (HH/HV/VV) → 대기 전파 손실
```

**목표:** 실측 SAR 영상과 시뮬레이션 영상의 정량적 일치도 향상
**대상:** SAR 시스템 설계, 센서 시뮬레이션 검증

### 방향 2: 이미징 알고리즘 고도화 (영상 품질 중심)

```
개구 윈도잉 → MoCo → PGA 자동초점
→ 다중 해상도 이미징 → SAR 간섭법 (InSAR)
```

**목표:** 실측 데이터 처리 품질 극대화
**대상:** 원격 탐사, 지형 변화 탐지, 인프라 모니터링

### 방향 3: 성능/확장성 최적화 (엔지니어링 중심)

```
2D 커널 → GPU 상주 파이프라인 → 멀티-GPU
→ 대규모 장면 (km급) → 실시간 처리
```

**목표:** km 단위 대형 장면의 실시간 SAR 처리
**대상:** 무인기 탑재, 실시간 정찰, 대규모 도시 매핑

---

## 7. 실행 계획

### 전달 순서

```
M0 검증 인프라          M1 성능              M2 화질              M3 물리
──────────────          ──────              ──────              ──────
[0a] 벤치 하네스 ──────→ [1a] 2D 커널
[0b] 테스트 보강 ──────→ [1b] GPU 상주 ─────→ [2c] 타일 블렌딩
[0c] GPU/CPU 동등성      [1c] 디바이스 계약    [2a] 윈도잉
[0d] 산출물 정책                              [2b] IRW/NESZ ─────→ [3a] freq-RCS
                                              [2d] 아티팩트 지표    [3b] multi-bounce
                                              [2e] MoCo ─────────→ [3c] PGA
                                                                    [3d] layover 통합
                                                                    [3e] 물리 회귀
```

### 실행 계획 표

| 워크스트림 | 과제 | 의존성 | 종료 기준 | 주요 리스크 |
|-----------|------|--------|----------|-----------|
| **M0-a** | 벤치마크 하네스 | 없음 | 표준 3설정 벤치 자동 실행 | 없음 |
| **M0-b** | 테스트 보강 (UF-21/22/25/Config) | 없음 | 15개 스위트 전체 통과 | 없음 |
| **M0-c** | GPU/CPU 동등성 테스트 | 없음 | raw echo, BP 오차 < 1e-4 | R5 |
| **M0-d** | 산출물 정책 (.gitignore) | 없음 | results/ 추적 제외 | 없음 |
| **M1-a** | 2D Raw Echo CUDA 커널 | M0-a, M0-c | 마이크로 벤치 ≥ 1.5x | R1, R3 |
| **M1-b** | GPU 상주 파이프라인 | M1-a | E2E 벤치 ≥ 15% 단축 | R2 |
| **M1-c** | DeviceArray 데이터 계약 | M1-a | 전송 경계 래퍼 적용 | R2 |
| **M2-a** | 개구 윈도잉 | 없음 | PSLR < -55 dB (Hamming) | 없음 |
| **M2-b** | IRW/NESZ/Phase 메트릭 | 없음 | EXP-01 IRW ±20% | 없음 |
| **M2-c** | 타일 블렌딩 다양화 | M2-a | seam energy < 1.2 | 없음 |
| **M2-d** | 아티팩트 정량 지표 | M2-b | 3개 지표 자동 산출 | 없음 |
| **M2-e** | MoCo (궤적 보상) | M2-b | std=0.01 보정 후 PSLR 열화 < 3 dB | 없음 |
| **M3-a** | 주파수 의존 RCS | M2-b | 이론 곡선 대비 < 10% | R4 |
| **M3-b** | 다중 반사 (1차) | M3-a | corner reflector 피크 검출 | R4, R7 |
| **M3-c** | PGA 자동초점 | M2-e | 잔여 위상 RMS < 0.1 rad | R6 |
| **M3-d** | 레이오버 통합 | M3-a | 중첩 에코 확인 | R4 |
| **M3-e** | 물리 회귀 테스트 체계 | M3-a | 기존 결과 변동 < 0.5 dB | 없음 |

---

## 8. 워크스트림별 수용 기준

### 성능 (M0 + M1)

| 기준 | 측정 방법 | 합격 |
|------|----------|------|
| E2E 지연 목표 | 표준 벤치셋 median, 5회 | 대규모 벤치 < 1.5 s |
| 커널 개선 비율 | 마이크로 벤치 GPU raw echo | 기존 대비 ≥ 1.5x |
| 벤치 안정성 | 5회 측정 median 편차 | < 5% |
| CPU 폴백 | GPU 비활성화 후 전체 테스트 | 전체 통과 |
| VRAM 사용량 | `nvidia-smi` peak 기록 | < 6 GB (8 GB 중) |

### 화질 (M2)

| 기준 | 측정 방법 | 합격 |
|------|----------|------|
| PSLR (Hamming) | EXP-01 포인트 타겟 | < -55 dB |
| IRW (range) | EXP-01 -3dB 폭 | c/(2B) ± 20% |
| IRW (azimuth) | EXP-01 -3dB 폭 | λR/(2L_sa) ± 30% |
| NESZ | EXP-01 하위 10% 영역 | 측정값 산출 |
| Seam energy | 타일 경계 분산 비율 | < 1.2 |
| 위상 연속성 | 타일 경계 위상 RMS | < 0.3 rad |
| MoCo 효과 | std=0.01 오차 보정 전/후 | PSLR 열화 < 3 dB |

### 물리 (M3)

| 기준 | 측정 방법 | 합격 |
|------|----------|------|
| freq-RCS 정확도 | 해석해 비교 (금속, 식생) | 오차 < 10% |
| 다중 반사 검출 | Box DEM corner reflector | 피크 > noise + 10 dB |
| 레이오버 중첩 | Wall DEM 레이오버 영역 | 강도 > 비중첩의 1.3x |
| PGA 수렴 | 인공 위상 오차 ±π/4 | 잔여 RMS < 0.1 rad |
| 물리 회귀 | EXP-01/07/Spotlight | DR/PSLR 변동 < 0.5 dB |

---

## 9. 엔지니어링 운영

### 9.1 산출물 관리

```gitignore
# .gitignore 추가 항목
results/
*.npy
*.png
__pycache__/
*.pyc
.ipynb_checkpoints/
```

**정책:**
- `results/` 디렉토리는 git 추적 제외 (실행 시 자동 생성)
- 벤치마크 결과는 `docs/benchmarks/` 에 JSON으로 보존 (git 추적)
- 대용량 데이터셋 (`dataset/`)은 `.gitignore` 또는 Git LFS

### 9.2 의존성 고정

```
# requirements.txt
numpy>=1.24,<2.0
scipy>=1.10
matplotlib>=3.7
pyyaml>=6.0
pillow>=9.0
rasterio>=1.3
cupy-cuda12x>=13.0  # GPU 선택 의존성
```

### 9.3 CI 게이트 (향후)

| 게이트 | 트리거 | 내용 |
|--------|--------|------|
| Unit tests | 모든 커밋 | `python -m pytest tests/unit/ -v` |
| Integration tests | PR 생성/업데이트 | `python -m pytest tests/integration/ -v` |
| Physics regression | PR 생성/업데이트 | `python -m pytest tests/regression/ -v` |
| Bench smoke | 주간 | 표준 벤치셋 3회, 이전 결과 대비 > 20% 열화 시 경고 |
| Lint | 모든 커밋 | `flake8 sar_imaging/` (선택) |

---

## 10. 품질 기준선 목표

### 현재 달성 수치

| 메트릭 | EXP-01 (Point) | EXP-07 (Urban) | EXP-GANGSEO (Real) | Spotlight |
|--------|----------------|-----------------|---------------------|-----------|
| DR | 78.4 dB | 61.3 dB | 54.5 dB | 78.7 dB |
| PSLR | -49.9 dB | — | — | — |
| ISLR | -32.3 dB | — | — | — |
| 시간 (GPU) | ~0.5 s | ~1.0 s | 2.18 s | 1.12 s |

### M0 이후 목표

| 메트릭 | 목표 | 수단 |
|--------|------|------|
| 벤치마크 재현성 | median 편차 < 5% | 표준 프로토콜 |
| 테스트 스위트 | 15개 (현재 11개) | 누락 테스트 추가 |
| GPU/CPU 동등성 | 오차 < 1e-4 | 동등성 테스트 |

### M1 이후 목표

| 메트릭 | 목표 | 수단 |
|--------|------|------|
| Raw Echo GPU 시간 | < 0.10 s (대규모 벤치) | 2D 커널 |
| 전체 파이프라인 | < 1.5 s (대규모 벤치) | GPU 상주 |
| 전송 횟수 | Raw→BP 0회 | DeviceArray |

### M2 이후 목표

| 메트릭 | 목표 | 수단 |
|--------|------|------|
| PSLR | < -55 dB | Hamming 윈도잉 |
| IRW (range) | 이론값 ±20% | IRW 메트릭 |
| Seam energy | < 1.2 | Tukey 블렌딩 |

### M3 이후 목표

| 메트릭 | 목표 | 수단 |
|--------|------|------|
| freq-RCS 정확도 | < 10% | 주파수 의존 모델 |
| 다중 반사 검출 | 피크 > noise + 10 dB | multi-bounce |
| 물리 회귀 | 기존 결과 변동 < 0.5 dB | 회귀 테스트 |
