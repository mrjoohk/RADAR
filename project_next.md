# SAR Simulator 개선 방향 및 로드맵

**작성일:** 2026-02-13
**현재 상태:** Baseline + Phase 1~4 + Spotlight 모드 완료 (5,144 lines, 테스트 전체 통과)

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
| 테스트 범위 | UF-21/22/25 단위 테스트 부재 | 안정성 |

---

## 2. 개선 과제 상세

### 2.1 GPU 커널 최적화

#### A. 2D Raw Echo 커널 (현재: 1D scatterer 병렬 × K 호스트 루프)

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
- 예상 속도 향상: 2~4x (현재 GPU 0.17s → ~0.05s)

**VRAM 추정:** K=256, Nr=2048 → 출력 버퍼 8 MB (현재 8 GB VRAM 대비 무시할 수준)

#### B. GPU 상주 파이프라인 (스테이지간 전송 제거)

**현재 문제:**
- Raw Echo: GPU에서 생성 → CPU로 복사 → BP에서 다시 GPU로 복사
- 불필요한 2회 왕복 전송 (K×Nr×16 bytes ≈ 수 MB~GB)

**개선안:**
```python
# 현재:
raw_cpu = generate_raw_echo(...)        # GPU → CPU
image = backproject_full(raw_cpu, ...)   # CPU → GPU → CPU

# 개선:
raw_gpu = generate_raw_echo_gpu(...)     # GPU 상주
image_gpu = backproject_gpu(raw_gpu, ...)  # GPU → GPU
image_cpu = image_gpu.get()              # 최종 1회만 전송
```

**적용 범위:**
- Raw Echo → BP: 최대 전송 병목 제거
- BP → Metrics: SNR/DR 등 GPU CuPy 연산으로 전환 가능
- Speckle: 이미 CuPy 경로 존재, GPU 상주 연결만 필요

**기대 효과:** 전체 파이프라인 20~30% 추가 속도 향상

#### C. BP 타일 블렌딩 개선

**현재 문제:**
- `uf27_streaming_bp.py`: 선형 램프(`linear_blend`) 1종만 지원
- 선형 블렌딩은 위상 정합 SAR 데이터에서 타일 경계 아티팩트 유발 가능

**개선안:**
```python
stitch_method: 'linear_blend' | 'tukey' | 'hann' | 'phase_aware'
```
- **Tukey**: `0.5 * (1 + cos(π·x/overlap))` — 부드러운 전환, 위상 보존
- **Hann**: `0.5 * (1 - cos(2π·x/overlap))` — 사이드로브 억제
- **Phase-aware**: 복소 보간으로 위상 불연속 방지

---

### 2.2 이미징 품질 향상

#### A. 개구 윈도잉 (Apodization)

**현재:** BP에서 모든 펄스에 균일 가중 → 높은 사이드로브
**개선:** 방위(azimuth) 방향 윈도우 적용

```python
# uf27_streaming_bp.py의 BP 루프 내
window = np.hamming(K)   # 또는 np.hann(K), np.kaiser(K, beta)
contribution_k *= window[k]
```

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

#### B. 자동 초점 (Autofocus) — Phase Gradient Autofocus (PGA)

**현재:** 궤적 오차 보정 없음 (이상적 직선 궤적 가정)
**영향:** 실측 데이터에서 위상 오차 > λ/8 시 영상 흐림

**PGA 알고리즘 개요:**
1. BP 영상에서 강한 산란체(point target) 추출
2. 각 펄스에 대한 위상 기울기(phase gradient) 추정
3. 위상 오차 보정 후 재집속

**구현 범위:**
```
신규 파일:
  sar_imaging/uf/uf33_autofocus.py
    - estimate_phase_error(image, raw, platform) → phase_corrections[K]
    - apply_phase_correction(raw, phase_corrections) → raw_corrected
```

**복잡도:** 높음 (2D FFT + 반복 수렴 필요, 2~3주 소요 추정)

#### C. Motion Compensation (MoCo)

**현재:** 궤적을 그대로 사용 (이상적 가정)
**개선:** 궤적 오차 모델 + 보상

```python
# 궤적 오차 주입 (시뮬레이션 검증용)
def add_trajectory_error(platform, std_m=0.01, seed=42):
    """Add random trajectory error for MoCo testing."""
    rng = np.random.default_rng(seed)
    error = rng.normal(0, std_m, platform.positions.shape)
    platform.positions += error
    return platform

# MoCo 보정
def motion_compensate(raw, platform, platform_ideal):
    """Compensate raw echo for trajectory deviation."""
    delta_R = np.linalg.norm(platform.positions - platform_ideal.positions, axis=1)
    phase_corr = np.exp(1j * 4 * np.pi * fc * delta_R / c)
    raw_corrected = raw * phase_corr[:, np.newaxis]
    return raw_corrected
```

---

### 2.3 산란 모델 고도화

#### A. 주파수 의존 RCS

**현재:** RCS가 중심 주파수 `fc`와 무관 (모든 대역에서 동일)
**실제:** 금속/콘크리트/식생 등 재료별로 RCS의 주파수 의존성이 다름

**개선안:**
```python
# scatterers.py에 추가
MATERIAL_FREQ_RESPONSE = {
    'metal':      lambda f, f_ref: (f / f_ref) ** 0.1,    # 약한 증가
    'concrete':   lambda f, f_ref: 1.0,                    # 거의 일정
    'vegetation': lambda f, f_ref: (f / f_ref) ** -0.3,   # 감소 (투과)
    'water':      lambda f, f_ref: (f / f_ref) ** 0.5,    # Bragg 산란
}
```

**구현 위치:** `scatterers.py`에 `s_material` 필드 추가, `uf28_raw_echo.py`에서 echo 생성 시 적용

#### B. 다중 반사 (Multi-bounce)

**현재:** 단일 반사만 모델링 (직접 경로만)
**실제:** 도심에서는 ground-wall-radar 경로(이중 반사)가 강한 corner reflector 효과 생성

**단계적 접근:**
1. **1차 (간이):** 수직 벽면 산란체에 대해 ground bounce 경로 추가
   - 추가 슬랜트 레인지 = 2 × 벽 높이 / sin(incidence_angle)
   - RCS 보정: 원래 RCS × 0.3~0.5 (감쇠 계수)

2. **2차 (정밀):** 레이 트레이싱 기반 다중 반사
   - 반사 경로 최대 2회 (ground → wall → radar)
   - 프레넬 반사 계수 적용
   - GPU 병렬화 필요 (반사 경로 추적은 불규칙 메모리 접근)

**복잡도:** 1차 = 낮음 (1주), 2차 = 높음 (3~4주)

#### C. 레이오버 물리 통합

**현재 문제:**
- `uf21_layover.py`: 레이오버 플래그는 계산하지만 raw echo에 반영하지 않음
- 레이오버 산란체가 제거(0)되기만 하고, 실제 물리에서는 중첩 신호 발생

**개선안:**
```python
# uf28_raw_echo.py에서
if layover_flag[i] > 0.5:
    # 주 경로 (직접 반사)
    R_primary = compute_range(scat_pos[i], plat_pos[k])
    # 레이오버 경로 (지면 반사)
    R_secondary = R_primary + 2 * scat_z[i] / sin(incidence_angle)
    # 두 경로 합산 (코히어런트 합)
    echo += rcs[i] * exp(-j*4π*fc*R_primary/c) +
            rcs[i] * 0.5 * exp(-j*4π*fc*R_secondary/c)
```

---

### 2.4 메트릭 체계 확장

#### A. IRW (Impulse Response Width) — 해상도 직접 측정

**현재 부재:** PSLR/ISLR은 있으나 해상도 자체의 정량값이 없음

```python
# uf17_metrics.py에 추가
def compute_irw(image, peak_yx=None, spacing_m=1.0):
    """Impulse Response Width at -3dB and -6dB."""
    if peak_yx is None:
        peak_yx = find_peak(image)

    results = {}
    for axis_name, cut in [
        ('range', np.abs(image[peak_yx[0], :])**2),
        ('azimuth', np.abs(image[:, peak_yx[1]])**2),
    ]:
        peak_val = cut.max()
        for db, label in [(-3, '3dB'), (-6, '6dB')]:
            threshold = peak_val * 10**(db/10)
            above = cut >= threshold
            width_px = np.sum(above)
            results[f'irw_{axis_name}_{label}_px'] = width_px
            results[f'irw_{axis_name}_{label}_m'] = width_px * spacing_m
    return results
```

**검증:** EXP-01 포인트 타겟에서 이론 해상도(c/2B = 0.5m)와 비교

#### B. NESZ (Noise Equivalent Sigma Zero) — 방사 성능 기준

```python
def compute_nesz(image, noise_region=None):
    """Estimate NESZ from image noise floor."""
    intensity = np.abs(image)**2
    if noise_region is None:
        # 하위 10% 강도 영역을 노이즈로 간주
        threshold = np.percentile(intensity, 10)
        noise_region = intensity < threshold
    noise_power = np.mean(intensity[noise_region])
    nesz_db = 10 * np.log10(noise_power + 1e-30)
    return nesz_db
```

#### C. 위상 안정성 메트릭

```python
def compute_phase_stability(image, peak_yx=None, radius=5):
    """Phase stability around peak (coherent target)."""
    if peak_yx is None:
        peak_yx = find_peak(image)
    r, c = peak_yx
    roi = image[r-radius:r+radius+1, c-radius:c+radius+1]
    phase = np.angle(roi)
    phase_std = np.std(np.unwrap(phase.ravel()))
    return {'phase_std_rad': phase_std, 'phase_std_deg': np.degrees(phase_std)}
```

#### D. 메트릭 체계 종합

| 메트릭 | 카테고리 | 현재 | 추가 대상 |
|--------|---------|------|----------|
| SNR | 방사 | 구현됨 | - |
| PSLR/ISLR | IRF 품질 | 구현됨 | - |
| Dynamic Range | 방사 | 구현됨 | - |
| ENL | 스펙클 | 구현됨 | - |
| **IRW** | **해상도** | **미구현** | **우선** |
| **NESZ** | **방사** | **미구현** | **우선** |
| **Phase stability** | **위상** | **미구현** | **권장** |
| Azimuth ambiguity | 방위 | 미구현 | 선택 |
| Cross-correlation | 절대 검증 | 미구현 | 선택 |

---

### 2.5 실측 데이터 처리 강화

#### A. 건물 높이 다양화

**현재:** `texture_to_flat_dem()`에서 모든 건물을 동일 높이로 설정
**개선:**

```python
# texture_loader.py 수정
def texture_to_gradient_dem(x_axis, y_axis, texture_gray,
                            height_min=5.0, height_max=40.0,
                            building_threshold=0.65):
    """DEM with brightness-proportional building height."""
    bright = texture_gray > building_threshold
    bright_clean = binary_opening(bright, iterations=2)
    # 밝기에 비례한 높이 할당
    height_map = np.where(
        bright_clean,
        height_min + (texture_gray - building_threshold) /
        (1.0 - building_threshold) * (height_max - height_min),
        0.0
    )
    return height_map
```

#### B. 재료 분류 (다중 밴드 활용)

**현재:** 단일 밴드(grayscale) 텍스처만 사용
**개선:** RGB 밴드가 있을 경우 색상 기반 재료 분류

```python
def classify_materials(texture_rgb, texture_gray):
    """Simple material classification from RGB bands."""
    r, g, b = texture_rgb[:,:,0], texture_rgb[:,:,1], texture_rgb[:,:,2]
    ndvi = (g.astype(float) - r.astype(float)) / (g + r + 1e-6)

    material = np.zeros_like(texture_gray, dtype=np.int32)
    material[ndvi > 0.2] = 1       # vegetation
    material[texture_gray > 0.8] = 2  # bright (metal/concrete)
    material[texture_gray < 0.2] = 3  # dark (shadow/water)
    return material  # 0=unknown, 1=veg, 2=building, 3=dark
```

#### C. 좌표계 검증 강화

**현재 문제:**
- `texture_loader.py`에서 GeoTIFF fallback이 0.25 m/pixel로 하드코딩
- WGS84 좌표계 GeoTIFF 입력 시 투영 변환 없이 처리 → 좌표 오차

**개선:**
```yaml
# config에 추가
real_data:
  fallback_resolution_m: 0.25    # 하드코딩 제거
  require_projected_crs: true    # WGS84 거부
  enu_origin: auto               # 또는 [lat, lon] 수동 지정
```

---

### 2.6 테스트 보강

#### 현재 커버리지 공백

| 모듈 | 단위 테스트 | 상태 |
|------|-----------|------|
| UF-19 (Scattering) | `test_uf19_scattering.py` | 있음 |
| UF-20 (Shadow) | `test_uf20_shadow.py` | 있음 |
| **UF-21 (Layover)** | **없음** | **추가 필요** |
| **UF-22 (ENU Grid)** | **없음** | **추가 필요** |
| **UF-25 (Power Norm)** | **없음** | **추가 필요** |
| UF-27 (BP) | `test_uf27_bp.py` | 있음 |
| UF-28 (Raw Echo) | `test_uf28_raw_echo.py` | 있음 |
| UF-30 (Texture) | `test_uf30_texture.py` | 있음 |
| UF-31 (Speckle) | `test_uf31_speckle.py` | 있음 |
| **Config Validation** | **없음** | **추가 필요** |
| **GPU/CPU 동등성** | **없음** | **추가 권장** |
| **Metrics 정확도** | **없음** | **추가 권장** |

#### 추가해야 할 테스트

```python
# tests/unit/test_uf21_layover.py
def test_layover_steep_slope():
    """경사면이 입사각보다 급할 때 layover 검출."""

def test_layover_flat_surface():
    """평면에서 layover 없음 확인."""

# tests/unit/test_uf25_power_norm.py
def test_power_norm_preserves_relative_rcs():
    """거리 보정 후 RCS 상대 비율 보존."""

def test_power_norm_median_reference():
    """중간 거리에서 gain = 1.0 확인."""

# tests/unit/test_config_validation.py
def test_invalid_mode_rejected():
    """platform.mode='invalid' → ValueError."""

def test_spotlight_without_target_rejected():
    """spotlight 모드에서 target_enu 누락 → ValueError."""

# tests/unit/test_gpu_cpu_equivalence.py
def test_raw_echo_gpu_cpu_match():
    """GPU와 CPU raw echo 결과 오차 < 1e-4."""

def test_bp_gpu_cpu_match():
    """GPU와 CPU BP 영상 오차 < 1e-4."""
```

---

## 3. 프로젝트 방향성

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

## 4. 구현 우선순위 로드맵

### Phase A: 즉시 적용 (낮은 난이도, 높은 효과)

| 과제 | 대상 파일 | 난이도 | 효과 |
|------|----------|--------|------|
| 개구 윈도잉 (Hamming/Hann) | `uf27_streaming_bp.py` | 낮음 | PSLR 10 dB 개선 |
| IRW 메트릭 추가 | `uf17_metrics.py` | 낮음 | 해상도 정량화 |
| NESZ 메트릭 추가 | `uf17_metrics.py` | 낮음 | 방사 성능 검증 |
| 누락 단위 테스트 보강 | `tests/unit/` | 낮음 | 안정성 확보 |
| Config 검증 강화 | `config.py` | 낮음 | 오류 방지 |

### Phase B: 단기 개선 (중간 난이도, 핵심 성능)

| 과제 | 대상 파일 | 난이도 | 효과 |
|------|----------|--------|------|
| 2D Raw Echo CUDA 커널 | `raw_echo_kernel.py` | 중간 | 2~4x 속도 향상 |
| GPU 상주 파이프라인 | `e2e.py`, `uf28`, `uf27` | 중간 | 20~30% 추가 향상 |
| 타일 블렌딩 다양화 | `uf27_streaming_bp.py` | 중간 | 아티팩트 제거 |
| 건물 높이 다양화 | `texture_loader.py` | 낮음 | 장면 현실성 |
| 주파수 의존 RCS | `scatterers.py`, `uf28` | 낮음 | 산란 정확도 |

### Phase C: 중기 도전 (높은 난이도, 전략적 가치)

| 과제 | 대상 파일 | 난이도 | 효과 |
|------|----------|--------|------|
| MoCo (궤적 오차 보정) | 신규 `uf33_moco.py` | 중간 | 실측 데이터 대응 |
| PGA 자동 초점 | 신규 `uf34_autofocus.py` | 높음 | 위상 오차 보정 |
| 다중 반사 (1차: 간이) | `scatterers.py`, `uf28` | 중간 | 도심 현실성 |
| 레이오버 물리 통합 | `uf21_layover.py`, `uf28` | 중간 | 물리 정합성 |
| 재료 분류 (RGB 활용) | `texture_loader.py` | 중간 | 장면 현실성 |

### Phase D: 장기 목표

| 과제 | 난이도 | 효과 |
|------|--------|------|
| 편파 산란 (HH/HV/VV) | 높음 | 편파 SAR 시뮬레이션 |
| InSAR (간섭법) | 높음 | 지형 높이 추정 |
| 멀티-GPU / 분산 처리 | 높음 | km급 장면 |
| 다중 반사 (2차: 레이 트레이싱) | 매우 높음 | 정밀 도심 모델 |
| 실시간 스트리밍 처리 | 매우 높음 | 무인기 탑재 |

---

## 5. 과제별 예상 소요 및 의존성

```
Phase A (즉시 적용)          Phase B (단기)              Phase C (중기)
─────────────────          ──────────────              ──────────────
[A1] 개구 윈도잉 ─────────→ [B3] 타일 블렌딩
[A2] IRW 메트릭  ─────────→                           [C1] MoCo
[A3] NESZ 메트릭                                      [C2] PGA 자동초점
[A4] 테스트 보강 ─────────→ [B1] 2D 커널 ──────────→ [B2] GPU 상주
[A5] Config 검증             [B4] 건물 높이             [C3] 다중 반사
                             [B5] 주파수 RCS ────────→ [C5] 재료 분류
                                                       [C4] 레이오버 통합
```

**의존 관계:**
- B2 (GPU 상주)는 B1 (2D 커널) 이후가 효율적
- C2 (자동초점)는 C1 (MoCo) 기반 위에 구축
- C3 (다중 반사)는 B5 (주파수 RCS) + C4 (레이오버)와 연관

---

## 6. 품질 기준선 목표

### 현재 달성 수치
| 메트릭 | EXP-01 (Point) | EXP-07 (Urban) | EXP-GANGSEO (Real) | Spotlight |
|--------|----------------|-----------------|---------------------|-----------|
| DR | 78.4 dB | 61.3 dB | 54.5 dB | 78.7 dB |
| PSLR | -49.9 dB | — | — | — |
| ISLR | -32.3 dB | — | — | — |
| 시간 (GPU) | ~0.5 s | ~1.0 s | 2.18 s | 1.12 s |

### Phase A 이후 목표
| 메트릭 | 목표 | 개선 수단 |
|--------|------|----------|
| PSLR | < -60 dB | 개구 윈도잉 (Hamming) |
| IRW (range) | 이론값 ±10% | IRW 메트릭 정량화 |
| NESZ | 측정 가능 | NESZ 메트릭 추가 |
| 테스트 커버리지 | 11개 스위트 (현재 7+4) | 누락 테스트 보강 |

### Phase B 이후 목표
| 메트릭 | 목표 | 개선 수단 |
|--------|------|----------|
| Raw Echo GPU 시간 | < 0.05 s | 2D 커널 |
| 전체 파이프라인 | < 1.5 s | GPU 상주 |
| 건물 높이 분산 | σ > 5 m | 그래디언트 DEM |
