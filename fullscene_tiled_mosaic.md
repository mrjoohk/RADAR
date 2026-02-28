# Full-Scene Imaging Fix: Azimuth Aliasing Diagnosis & Tiled Mosaic Pipeline

**작성일:** 2026-02-20
**대상 데이터:** `dataset/gangseo_202403407C01760016.tif`, `gangseo_202403407C01760017.tif`
**해결된 문제:** 강서구 전체 TIF(5km × 3.5km)에서 건물 형태가 전혀 보이지 않는 현상

---

## 1. 문제 정의

Crop 버전(500m × 500m)에서는 DR = 55.6 dB, 건물 형태 명확하게 보임.
동일 설정으로 전체 TIF(5km × 3.5km)를 처리하면 DR = 34.3 dB, 건물 형태 전혀 없음.

| 조건 | DR (dB) | 건물 형태 |
|------|---------|----------|
| Crop 500m, PRF=500, K=256 | 55.60 | 명확 ✓ |
| Full 5km, PRF=500, K=256  | 34.32 | 없음 ✗ |

---

## 2. 원인 분석 (진단 실험 순서)

### 2.1 멀티스트립 산란 효과 → 부분적 원인

대형 장면에서 단일 `repr_platform_pos`(장면 중심)로 Shadow/Layover 계산 시,
장면 끝 scatterer에 대해 Shadow 방향 오차 발생 (~27°).

**실험 결과 (멀티스트립 적용 후):**
```
full_3m_multistrip:   DR = 34.23 dB  (단일패스 34.32 dB 대비 거의 변화 없음)
full_2m_multistrip:   DR = 35.51 dB
full_1m_multistrip:   DR = 39.67 dB  → 수평 줄무늬 나타남
```

DR 개선이 미미함 → Shadow 방향 오차가 주원인이 아님.

### 2.2 방위 앨리어싱 (Azimuth Aliasing) → 핵심 원인

1m 결과에서 **수평 줄무늬(horizontal stripes)**가 관찰됨 → 방위 앰비규이티(ambiguity) 아티팩트.

**불모호 방위 구역 계산:**
```
y_max = PRF × λ × R / (4v)
      = 500 × 0.031 × 7071 / (4 × 100)
      = ±274m
```

| 파라미터 | 값 |
|---------|---|
| PRF | 500 Hz |
| 파장 λ (X-band) | 0.031 m |
| 슬랜트 거리 R | 7071 m |
| 속도 v | 100 m/s |
| **불모호 구역** | **±274 m** |
| Crop 장면 반폭 | 250 m → 겨우 통과 |
| Full 장면 반폭 | 2519 m → **9× 초과** |

**결론:** PRF=500 Hz는 Crop(500m)에는 우연히 맞지만, Full(5km)에는 심각하게 부족.

---

## 3. 임시 해결책 (물리적으로 비현실적)

PRF를 강제로 높이면 문제가 해결됨을 확인:

```
full_3m_highprf (PRF=5000, K=2560):  DR = 55.71 dB  ✓
full_2m_highprf (PRF=5000, K=2560):  DR = 55.70 dB  ✓
full_1m_highprf (PRF=5000, K=2560):  DR = 59.67 dB  ✓
```

단, PRF=5000 Hz는 비물리적 — 실제 SAR는 안테나 빔폭이 유한하여 5km를 동시에 조명하지 못함.

---

## 4. 최종 해결책: Tiled Mosaic Stripmap

### 4.1 설계 원칙

장면을 Along-track 방향으로 타일 분할:
- 각 타일은 충분히 작아서 적절한 PRF로 Nyquist 조건 만족
- 타일별로 독립적인 궤적 생성 + Raw Echo + BP 수행
- 중첩(overlap) 구간에서 선형 블렌딩으로 타일 경계 제거

### 4.2 핵심 수식

**Auto-PRF (Doppler Nyquist for tile):**
```
PRF_min = margin × 4v × tile_width / (λ × R)
         = 1.5 × 4×100×800 / (0.031×7071)
         = 2186 Hz
```

**K per tile:**
```
K = PRF × aperture_time = 2186 × 0.5 = 1093
```

**방위 해상도:**
```
δaz = λR / (2v × T_aperture) = 0.031×7071 / (2×100×0.5) = 2.19 m
```

**불모호 구역 (PRF=2186):**
```
y_max = 2186 × 0.031 × 7071 / (4×100) = ±1201 m  >>  tile_width/2 = 400 m  ✓
```

### 4.3 파라미터 (강서구 3m 기준)

| 파라미터 | 값 | 근거 |
|---------|---|------|
| tile_width_m | 800 m | < 2 × unambiguous_zone |
| overlap_m | 100 m | 블렌딩 구간 |
| aperture_time_s | 0.5 s | 방위 해상도 2.2m |
| auto_prf | True | Nyquist × 1.5 마진 |
| PRF (auto) | 2186 Hz | 자동 계산 |
| K per tile | 1093 | PRF × aperture_time |
| n_tiles | 8 | 5038m / 700m step |
| blend_method | linear | 중첩 구간 선형 감쇠 |

---

## 5. 구현 내용

### 5.1 수정/추가된 파일

| 파일 | 변경 내용 |
|------|----------|
| `sar_imaging/config.py` | `tile_mosaic.*` 기본값 8개 + 유효성 검사 |
| `sar_imaging/pipeline/e2e.py` | 함수 4개 추가 + dispatch 로직 |
| `configs/exp/exp_gangseo_tiled_mosaic.yaml` | `_16` TIF 타일 모자이크 실험 설정 |
| `configs/exp/exp_gangseo17_tiled_mosaic.yaml` | `_17` TIF 타일 모자이크 실험 설정 |
| `tests/unit/test_tiled_mosaic.py` | 단위 테스트 14개 신규 |

**기존 함수는 단 하나도 수정하지 않음 — 모든 변경이 추가(additive).**

### 5.2 신규 함수 (e2e.py)

#### `_compute_tile_auto_prf(tile_width_m, velocity, wavelength, slant_range, margin)`
Doppler Nyquist 기준으로 타일 PRF 자동 계산.

#### `_compute_tile_layout(y_axis, tile_width_m, overlap_m, scatterer_margin_m)`
Along-track 축을 따라 타일 분할 계획 반환.
각 타일 dict: `{center_y, y_min, y_max, scat_y_min, scat_y_max, bp_idx_start, bp_idx_end, overlap_prev_px, overlap_next_px}`

#### `_compute_mosaic_blend_weight_1d(ny, overlap_prev, overlap_next, method)`
1D 블렌딩 가중치 계산. 이웃 타일과의 가중치 합 = 1.0 보장.
지원 방식: `'linear'` (기본), `'hann'`

#### `_run_tiled_mosaic_pipeline(scatterers, bp_grid, radar_cfg, plat_cfg, cfg)`
타일 모자이크 메인 루프:
1. 타일별 scatterer 선택 (margin 포함)
2. 타일 중심 기준 `generate_stripmap_trajectory(scene_center=...)` 호출
3. `generate_raw_echo()` 타일별 raw echo 생성
4. `backproject_full()` 타일별 BP
5. 블렌딩 가중치 누적 → 정규화

### 5.3 Config 키 추가 (config.py DEFAULTS)

```yaml
platform.stripmap.tile_mosaic.enable:             false
platform.stripmap.tile_mosaic.tile_width_m:       800.0
platform.stripmap.tile_mosaic.overlap_m:          100.0
platform.stripmap.tile_mosaic.aperture_time_s:    0.5
platform.stripmap.tile_mosaic.auto_prf:           true
platform.stripmap.tile_mosaic.prf_nyquist_margin: 1.5
platform.stripmap.tile_mosaic.scatterer_margin_m: 50.0
platform.stripmap.tile_mosaic.blend_method:       linear
```

### 5.4 실험 설정 파일

```yaml
# configs/exp/exp_gangseo_tiled_mosaic.yaml (발췌)
platform:
  stripmap:
    tile_mosaic:
      enable: true
      tile_width_m: 800.0
      overlap_m: 100.0
      aperture_time_s: 0.5
      auto_prf: true
      prf_nyquist_margin: 1.5
```

---

## 6. 추가 구현 (이전 세션): 멀티스트립 산란 + 방위 빔 게인

### 6.1 멀티스트립 Shadow/Layover (`_compute_scatter_effects_multistrip`)

장면이 1000m 이상일 때 자동 적용.
500m 스트립별로 strip_local `repr_platform_pos`를 계산하여 Shadow 방향 정확도 개선.

```
strip_plat_pos = flight_dir × at_center + look_dir × ground_range + altitude
```

강서구 전체: 11스트립 × ~360K scatterers/스트립, shadow 9.6%, layover 2.5%

### 6.2 방위 전용 빔 게인 (`generate_raw_echo_stripmap_beam`)

Stripmap 실제 물리: 방위(along-track)만 빔 게인, 고도(range)는 무제한.
기존 잘못된 구현(3° 원형 콘)에서 교정.

```python
# CUDA kernel: azimuth-only Gaussian gain
az_off = acos(clamp(dot(d_scat, flight_dir), -1, 1))
gain = exp(-az_off² / (2σ²))
```

---

## 7. 전체 실험 결과

| 실험명 | 격자 | PRF | K | DR (dB) | SNR (dB) | 비고 |
|--------|------|-----|---|---------|----------|------|
| crop_1m_baseline | 1m | 500 | 256 | 55.60 | +0.79 | 기준선 (건물 형태 명확) |
| full_3m_nobeam | 3m | 500 | 256 | 34.32 | −0.10 | **문제 현상** |
| full_3m_azbeam | 3m | 500 | 256 | 27.63 | +0.52 | 방위빔 적용, 오히려 악화 (PRF 부족) |
| full_3m_noscatter | 3m | 500 | 256 | 32.68 | +0.34 | Shadow/Layover 제거해도 개선 미미 |
| full_3m_multistrip | 3m | 500 | 256 | 34.23 | −0.10 | 멀티스트립 효과 미미 → 앨리어싱이 주원인 |
| full_2m_multistrip | 2m | 500 | 256 | 35.51 | −0.13 | |
| full_1m_multistrip | 1m | 500 | 256 | 39.67 | +0.01 | **수평 줄무늬** → 앨리어싱 확진 |
| full_3m_highprf | 3m | 5000 | 2560 | 55.71 | −1.31 | 비물리적 brute-force 검증 |
| full_2m_highprf | 2m | 5000 | 2560 | 55.70 | −0.94 | |
| full_1m_highprf | 1m | 5000 | 2560 | 59.67 | −0.29 | 최고 DR (비물리적) |
| **full_3m_tiled_mosaic (_16)** | 3m | 2186 (auto) | 1093/tile | **55.42** | −0.79 | **최종 해결책** ✓ |
| **full17_3m_tiled_mosaic (_17)** | 3m | 2186 (auto) | 1093/tile | **54.73** | −0.36 | **_17 TIF 검증** ✓ |
| crop_regression | 1m | 500 | 256 | 55.60 | +0.79 | 회귀 없음 ✓ |

---

## 8. 테스트

### 8.1 신규 단위 테스트 (`tests/unit/test_tiled_mosaic.py`, 14개)

| 테스트 클래스 | 테스트명 | 검증 항목 |
|-------------|---------|----------|
| `TestAutoTilePRF` | `test_auto_prf_satisfies_nyquist` | PRF > 2 × max_Doppler |
| | `test_auto_prf_scales_with_tile_width` | 넓은 타일 → 높은 PRF |
| | `test_auto_prf_reasonable_range` | 500 < PRF < 10000 |
| `TestTileLayout` | `test_tile_layout_basic` | 타일 수 ≥ 5, 전체 커버 |
| | `test_tile_layout_single_tile` | 소형 장면 → 타일 1개 |
| | `test_tile_layout_no_gaps` | 인접 타일 간 갭 없음 |
| | `test_tile_layout_scatterer_margin` | Scatterer 범위 > BP 범위 |
| `TestBlendWeights` | `test_blend_weight_sums_to_one` | 중첩 구간 w1+w2=1.0 |
| | `test_blend_weight_center_is_one` | 타일 중심 weight=1.0 |
| | `test_blend_weight_no_overlap` | 무중첩 → 전부 1.0 |
| | `test_blend_weight_hann` | Hann 램프 부드러움 |
| `TestSingleTileEquivalence` | `test_single_tile_point_target` | 단일 타일 DR > 20 dB |
| `TestMultiTilePointTarget` | `test_multi_tile_point_target` | 다중 타일 DR > 15 dB |
| `TestTiledMosaicPipelineE2E` | `test_tiled_mosaic_dispatches` | E2E dispatch DR > 10 dB |

### 8.2 전체 테스트 결과

```
92 passed in 7.36s   (78 기존 + 14 신규, 회귀 없음)
```

---

## 9. 성능 비교

| 방법 | PRF | K | 타일 | 처리 시간 | DR (dB) | 물리적 정합성 |
|------|-----|---|------|----------|---------|------------|
| Monolithic PRF=500 | 500 | 256 | 1 | ~11s | 34.3 | 앨리어싱 |
| Brute-force PRF=5000 | 5000 | 2560 | 1 | ~55s | 55.7 | 비현실적 |
| **Tiled Mosaic (new)** | **2186** | **1093/tile** | **8** | **~37s** | **55.4** | **물리적 ✓** |

Brute-force 대비 **처리 시간 33% 단축**, **DR 동등**, **물리적으로 올바름**.

---

## 10. 실행 방법

### 강서구 전체 TIF (_16) 타일 모자이크

```python
# run_exp.py 패턴
import time
from sar_imaging.pipeline.e2e import run_pipeline

ts = time.strftime('%y%m%d_%H%M%S')
run_id = f'exp_{ts}_full_3m_tiled_mosaic'

result = run_pipeline(
    config_path='configs/exp/exp_gangseo_tiled_mosaic.yaml',
    config_override={'output': {'run_id': run_id, 'root_dir': 'results'}},
)
print(f"DR = {result['metrics']['dynamic_range_db']:.2f} dB")
```

```bash
python run_exp.py
```

### 강서구 전체 TIF (_17)

```python
result = run_pipeline(config_path='configs/exp/exp_gangseo17_tiled_mosaic.yaml', ...)
```

### 타일 파라미터 조정 예시

```yaml
platform:
  stripmap:
    tile_mosaic:
      enable: true
      tile_width_m: 600.0      # 좁은 타일 → 더 높은 PRF
      overlap_m: 80.0
      aperture_time_s: 0.8     # 긴 개구 → 더 좋은 방위 해상도
      auto_prf: true
      prf_nyquist_margin: 2.0  # 넉넉한 마진
```

---

## 11. 관련 파일 목록

```
sar_project_claude/
├── sar_imaging/
│   ├── config.py                          ← tile_mosaic 기본값 추가
│   └── pipeline/
│       └── e2e.py                         ← 함수 4개 + dispatch 추가
├── configs/exp/
│   ├── exp_gangseo_tiled_mosaic.yaml      ← _16 TIF 전용 설정
│   └── exp_gangseo17_tiled_mosaic.yaml    ← _17 TIF 전용 설정
├── tests/unit/
│   └── test_tiled_mosaic.py               ← 14개 단위 테스트
└── run_exp.py                             ← 실험 실행 스크립트
```

---

## 12. 향후 개선 방향

1. **일반 방위각(azimuth ≠ 0) 지원**
   현재 along-track = y축 가정. 일반 방위각에서는 회전 좌표 투영 필요.

2. **타일 경계 아티팩트 정량화**
   타일 이음매에서 위상 불연속/에너지 손실 정밀 측정 (seam energy metric).

3. **메모리 최적화**
   현재 타일별 full raw[K×Nr] 생성. Sub-aperture + tile 조합으로 피크 VRAM 절감 가능.

4. **자동 tile_width_m 설정**
   장면 크기와 PRF 조건으로 최적 tile_width 자동 결정.

5. **병렬 타일 처리**
   타일 간 독립성 이용, 멀티 GPU 또는 asyncio 병렬 실행.
