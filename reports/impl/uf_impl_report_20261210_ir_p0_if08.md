# UF Implementation Report — irsim P0 5차 (IF-08 센서, IF-10 일부)

Date: 2026-12-10
Design: `rd/ir/uf.md` IF-08, IF-10(UF-10-01 ~ 04), Gate G2 PASS
Code: `src/irsim/sensor/{optics,detector}.py`, `src/irsim/evaluation/metrics.py`, `src/irsim/types.py`(FpnMaps, FocalPlaneImage, DetectorOutput)
Test run: `python -m pytest tests/ir -q --cov=irsim` → 105 passed(느린 시험 2개 포함, 58 s), irsim 라인 커버리지 97 %

시험은 구현과 같은 차례에 썼습니다. 먼저 실행해 실패를 확인하는 RED 단계는 거치지 않았습니다. 센서 시험은 렌더링 대신 합성 복사량 필드(균일 장면, 기울어진 가장자리)를 씁니다.

## Implementation Status

| UF-ID | Function | Status | Tests | Notes |
|---|---|:---:|---|---|
| UF-08-01 | `irsim.sensor.optics.focal_plane_irradiance` | IMPLEMENTED | 균일 장면 ≤ 1e-9, cos⁴ 모서리 비 ≤ 1e-6, 광학 방출 항 | |
| UF-08-02 | `build_system_mtf`, `SystemMtf` | IMPLEMENTED | 성분별 인자, DC = 1, 다색 가중 | 회절 MTF는 분광 표본마다 정확 계산, FFT 격자 OTF는 크기별 캐시 |
| UF-08-03 | `apply_mtf_and_sample` | IMPLEMENTED | 균일장 보존, 점광원 = 역 OTF, 음수 거부, 경고 1회 | |
| UF-08-04 | `irsim.sensor.detector.make_fpn_maps` | IMPLEMENTED | 통계·결정성·0 항 무추출 | |
| UF-08-05 | `photon_detector` | IMPLEMENTED | 평균·분산·양자화, 포화·불량 화소, 정규 근사 | |
| UF-08-06 | `bolometer_detector` | IMPLEMENTED | 응답 40 DN/K ± 2 %, 잡음 σ, 상·하한 포화 | |
| UF-08-07 | `bolometer_reference` | IMPLEMENTED | P_ref, dP/dT vs 중앙 차분 ≤ 1e-6 | |
| UF-08-08 | `run_sensor`, `sensor_params` | IMPLEMENTED | 경계 + 통합 2 | FFT는 backend, 난수는 호스트 |
| UF-10-01 | `irsim.evaluation.metrics.planck_band_reference`, `brightness_reference` | IMPLEMENTED | σT⁴, 역산 | |
| UF-10-02 | `measure_netd` | IMPLEMENTED | 합성 가우시안 프레임 | |
| UF-10-03 | `measure_edge_mtf` | IMPLEMENTED | 해석 가우시안 가장자리 ≤ 0.01 | |
| UF-10-04 | `mtf_reference` | IMPLEMENTED | 한계값 | |

## 수락 기준 결과

| 기준 | 결과 |
|---|---|
| REQ-009 기울어진 가장자리 MTF(s = 8, 160 × 160 화소, 5°) | SW0·MW0·LW0 모두 해석 MTF 대비 ≤ 0.02(0 ~ 0.5 cyc/px) |
| REQ-009 균일 장면 π·L/(1 + 4F²) | 상대 ≤ 1e-9 |
| REQ-009 cos⁴ 모서리 비 | 상대 ≤ 1e-6 |
| REQ-010 MW0 시간 NETD(64 프레임) | 측정 59.86 mK, 해석 59.77 mK(상대 +0.16 %) |
| REQ-010 LW0 NETD | 측정 50.36 mK(지정 50 mK 대비 +0.72 %), 1 K 평균 DN 차 = 1.005 × dn_per_k |
| REQ-010 MW0 1000 K 포화 | 단위 시험으로 dn = 2^b − 1, saturated = 1, 경고 PIXELS_SATURATED 확인 |

- MW0 300 K 신호는 4.16e5 e⁻입니다. 장면 항 3.48e5 e⁻는 설계 점검값 3.5e5 e⁻와 맞고, 차이는 광학 자체 방출(τ_o = 0.8, 293 K) 6.7e4 e⁻입니다.
- 가장자리 MTF는 측정 창이 짧으면 낮은 주파수에서 치우칩니다(MW0 64 화소 창 0.022, 128 화소 창 0.010). PSF 꼬리가 창 밖으로 잘리는 측정 효과라 수락 시험은 160 화소 창을 씁니다.
- REQ-010의 "n_frames 4와 8의 FPN·DN 비트 동일"은 실행 조정(IF-11)의 난수 흐름이 필요해 아직 시험하지 못했습니다.

## 설계와 다르게 정한 점

- 다색 회절 가중은 REQ-009 식 그대로 Σ W_j·MTF_circ / Σ W_j입니다(Simpson 구적 가중을 곱하지 않음). 평가 쪽 `mtf_reference`도 같은 식입니다.
- `sensor.detector.dead_fraction` 상한을 0.1, `netd_ref_k` 범위를 150–400 K로 스키마에서도 검사합니다(UF-08-04·07 규칙을 검증 단계로 앞당김).
- 포화 경고 PIXELS_SATURATED는 프레임마다 남습니다. 실행당 1회로 합치는 것은 IF-11에서 정합니다.

## Action Items

- [ ] IF-09 산출물, IF-11 실행(난수 흐름 포함), IF-10 나머지(UF-10-05, 06 판정, 08 ~ 10)
- [ ] REQ-010 프레임 수 무관 난수 흐름 시험(IF-11 뒤)
