# UF Implementation Report

- Date: 2026-11-28
- Gate G2: PASS. `rd/uf_if_coverage_review.md`에 UNCOVERED가 없습니다. 게이트를 무시하지 않았습니다.
- 입력: `rd/uf.md`(72 UF), `rd/if_list.md`, `rd/requirements.md`
- 환경: Windows 11, Python 3.14.3, NumPy 2.4.3, SciPy 1.17.1, PyYAML 6.0.3, pytest 9.0.2
  - 설치되지 않은 것: CuPy, FINUFFT, jsonschema, h5py, statsmodels
  - 이번 작업에서 아무것도 새로 설치하지 않았습니다.
- 코드: `src/radarsim/`(약 6,200줄, 48개 파일)
- 시험: `tests/`(unit 47, integration 15, e2e 12, conformance 1 파일)

## 요약

| 항목 | 결과 |
|---|---|
| 전체 시험 (`pytest tests`) | 191 passed, 2 skipped(GPU 장치 없음 · FINUFFT 미설치), 0 failed, 600 s. 이후 추가한 시험 2개 포함 시 193개 |
| 설계 선언 시험 경로 (`validate_test_paths.py --strict`) | 236건 OK / MISSING 0 / GHOST_FUNC 0 |
| 단위 시험 커버리지 (unit + conformance) | 전체 88%. UF-local 모듈 대부분 ≥ 90%(아래 표) |
| 결함 주입 점검 (시험이 실제로 결함을 잡는지) | 10건 주입, 10건 모두 실패로 검출 |
| 구현 상태 | 72 UF 중 69 IMPLEMENTED. 3 UF는 CPU 경로만 구현(GPU 미구현), 2 UF는 선택 기능 일부가 미시험·미구현 |

**절차상 이탈:** 스킬이 요구하는 "시험 먼저 작성하고 실패 확인(RED)"을 지키지 못했습니다. 구현을 먼저 쓰고 시험을 나중에 썼습니다. 대신 핵심 시험 10개에 결함을 일부러 넣어, 모두 실패하는 것을 확인했습니다(아래 "결함 주입 점검").

## UF → 코드 대응과 상태

| UF | 함수 (모듈) | 상태 | 시험 |
|---|---|:---:|---|
| UF-01-01 | `load_config_source` (config/validate.py) | IMPLEMENTED | unit 2 |
| UF-01-02 | `normalize_config` | IMPLEMENTED | unit 4 |
| UF-01-03 | `compute_derived_quantities` | IMPLEMENTED | unit 3 |
| UF-01-04 | `check_config_rules` | IMPLEMENTED | unit 5 |
| UF-01-05 | `compute_config_hash` | IMPLEMENTED | unit 2 |
| UF-01-06 | `validate_config` | IMPLEMENTED | guard 2 + chain 2 |
| UF-01-07 | `audit_config_usage` (config/audit.py) | IMPLEMENTED | unit 3 (실제 소스 트리: 사문 키 0, 단위 없는 키 0) |
| UF-02-01~05 | `make_pulse_times`, `straight_line_trajectory`, `check_state_vectors`, `hermite_interpolate`, `recheck_geometry` (trajectory.py) | IMPLEMENTED | unit 12 |
| UF-02-06 | `build_platform_state` | IMPLEMENTED | guard 2 + chain 2 |
| UF-03-01~04 | `canonical_rcs`, `point_targets_to_scatterers`, `sample_surface`, `build_aspect_patterns` (scene.py) | IMPLEMENTED | unit 9 |
| UF-03-05 | `assemble_scatterers` (+ `build_scene` 래퍼) | IMPLEMENTED | guard 2 + chain 1 |
| UF-04-01 | `make_lfm_waveform`, `WaveformSpec` (signal/waveform.py) | IMPLEMENTED | unit 4 |
| UF-04-02 | `resolve_raw_synthesizer`, `register_raw_synthesizer` (signal/registry.py) | IMPLEMENTED | unit 5 |
| UF-04-03~08, 13 | `antenna_frame`, `pulse_scatterer_geometry`, `two_way_delay`, `antenna_gain`, `aspect_sigma`, `radar_equation_amplitude`, `illumination_gate` (signal/geometry.py) | IMPLEMENTED | unit 21 |
| UF-04-09 | `DirectSynthesizer` (signal/synth_direct.py) | IMPLEMENTED (CPU). GPU 융합 커널 미구현 | unit 4 |
| UF-04-10 | `synthesize_ideal_rc` (signal/fast.py) | IMPLEMENTED | unit 3 |
| UF-04-11 | `ThermalNoise`, `add_thermal_noise` (signal/noise.py) | IMPLEMENTED | unit 4 |
| UF-04-12 | `synthesize_echo` (signal/echo.py) | IMPLEMENTED | guard 2 + chain 2 |
| UF-04-14 | `PulseContributionSource` (signal/contributions.py) | IMPLEMENTED | guard 2 + chain 2 |
| UF-04-15 | `ImpulseFftSynthesizer` (signal/synth_impulse_fft.py) | IMPLEMENTED (builtin, CPU). FINUFFT 엔진 경로는 코드만 있고 미시험(라이브러리 미설치). GPU 미구현 | unit 3 + skip 1 |
| UF-04-16 | `check_synthesizer_conformance` (signal/conformance.py) | IMPLEMENTED. GPU 항목은 skip으로 보고 | conformance 1 |
| UF-05-01~02 | `make_range_window`, `compress_range` (imaging/compression.py) | IMPLEMENTED | unit 5 |
| UF-05-03, 06 | `upsample_rc`, `interpolate_range` (imaging/interp.py) | IMPLEMENTED | unit 6 |
| UF-05-04 | `make_bp_grid` (imaging/grid.py) | IMPLEMENTED | unit 2 |
| UF-05-05, 07 | `azimuth_weights`, `backproject_block` (imaging/bp.py) | IMPLEMENTED (CPU). GPU 커널 미구현 | unit 5 |
| UF-05-08 | `form_slc` (imaging/form_slc.py) | IMPLEMENTED | guard 2 + chain 3 |
| UF-05-09 | `select_processing_delay_model` (imaging/delay_model.py) | IMPLEMENTED | chain 1 |
| UF-06-01~03 | `compute_incidence_map`, `derive_calibration_map`, `apply_calibration` (calibration/calibrate.py) | IMPLEMENTED | unit 4 + chain 1 |
| UF-06-04 | `convert_enu_geodetic` (calibration/geodesy.py) | IMPLEMENTED | unit 3 |
| UF-06-05 | `calibrate_slc` | IMPLEMENTED | guard 2 + chain 2 |
| UF-07-01~04 | `build_model_assumptions`, `collect_metadata`, `validate_metadata`, `write_arrays` (products/metadata.py) | IMPLEMENTED. hdf5 형식은 미구현(npy 기본만) | unit 9 |
| UF-07-05 | `write_products` | IMPLEMENTED | e2e 1 |
| UF-08-01~04 | `theoretical_psf`, `reference_bp`, `predict_nesz`, `stop_and_go_budget_extremes` (evaluation/oracles.py, _physics.py) | IMPLEMENTED (IF-04/05/06 import 없음, 시험으로 확인) | unit 8 |
| UF-08-05~11 | `extract_point_chip`, `measure_psf_cuts`, `measure_peak_offset`, `point_rcs_integral`, `distributed_stats`, `measure_nesz`, `compare_to_reference` (evaluation/metrics.py) | IMPLEMENTED | unit 14 |
| UF-08-12 | `evaluate_products` (evaluation/evaluate.py) | IMPLEMENTED | chain 4 |
| UF-09-01, 02, 04 | `make_rng_streams`, `select_backend`, `profile_stage` (runner/core.py) | IMPLEMENTED. CuPy 경로는 장치가 없어 미시험 | unit 7 |
| UF-09-03 | `traced`, `trace_context` (trace.py) | IMPLEMENTED | unit 2 |
| UF-09-05, 06 | `run_scenario`, `run_benchmark` | IMPLEMENTED | chain 4 |
| UF-09-07 | `ArrayStore` (runner/array_store.py) | IMPLEMENTED | unit 4 |

## 설계와 다르게 구현한 점

변경은 모두 정확도를 높이거나 설계의 오류를 바로잡는 쪽입니다.

2026-12-01에 아래 항목을 모두 `rd/uf.md`의 해당 UF 블록에 반영했습니다(문구에 "구현 반영 2026-12-01" 표시).

1. **UF-04-01 `spectrum()`**: S(f)를 Fresnel 적분 닫힌식으로 계산합니다. 설계는 "과표본 replica의 FFT"였는데, 이 닫힌식은 그 과표본 배율을 무한대로 보낸 극한과 같습니다. 펄스 내 도플러 보정에 쓰는 모멘트 스펙트럼 M_m(f)도 추가했습니다.
2. **UF-04-09 direct**:
   - 펄스 양 끝 표본은 표본 구간 안에 펄스가 걸친 비율만큼 가중합니다(면적 표본화).
   - Nyquist 빈 판정에 부동소수 허용오차를 넣었습니다.
   - 이 두 수정으로 direct의 오차가 L 2 µs에서 −52 dB → −82 dB로 줄었습니다. 과표본 배율을 2배로 올릴 때마다 오차가 11~13 dB씩 줄어듭니다(설계 기준은 6 dB 이상).
3. **UF-04-15 impulse_fft**:
   - 도플러 묶음 안에서 2차 Taylor 보정을 합니다.
   - 펄스 내 시간 축척 1/(1+τ̇)을 1차로 보정합니다.
   - Kaiser-sinc 커널의 연속 푸리에 변환으로 deconvolution합니다.
   - 계산 속도를 위해 커널을 표로 미리 만들어 둡니다(`kernels.py`, 정확 커널과의 오차 1e-7 이하). BP 보간에도 같은 표를 씁니다.
4. **UF-04-05**: τ̇를 송신 시각 기준 정확 미분 (ṙ_tx + ṙ_rx)/(c − ṙ_rx)로 계산합니다. 설계식과 상대 1e-6 수준만 다릅니다.
5. **UF-06-02 K_g**: k-공간 Parseval로 직접 유도한 식을 씁니다. 유도는 `docs/calibration_derivation.md`에 적었습니다. RangeGain에 스펙트럼 밀도 필드를 선택 필드로 추가했습니다.
6. **UF-08-01 이론 PSF**: 윈도우만 쓰지 않고 다음 세 효과를 함께 반영합니다.
   - LFM 스펙트럼 리플 |S(f)|²
   - 처리 개구 안 안테나 양방향 테이퍼
   - 극좌표 k-공간 결합 (1 + f/f_c)
   이 세 효과를 넣어야 측정값과 0.01~0.2 dB 안에서 맞습니다. 빼면 방위 ISLR이 0.5 dB 어긋납니다.
7. **UF-08-02 기준 BP**: 화소별 역 DFT를 Gaussian gridding으로 계산합니다(평가 패키지 안의 독립 구현). 명시적 합산과의 차이는 −200 dB 이하이고(시험으로 확인), 명시적 합산도 `method="direct"`로 고를 수 있습니다. 실행 시간은 132 s에서 1.7 s로 줄었습니다.
8. **UF-08-03 NESZ 예측식**: 설계식은 대역폭 B가 빠져 차원이 맞지 않았습니다. 유도한 식으로 바꿨습니다. 계수는 4이고, 적분 에너지 σ⁰ 규약에서는 윈도우 손실이 상쇄됩니다. 유도는 `docs/nesz_derivation.md`에 적었습니다.
9. **UF-07-03**: jsonschema가 있으면 그것을 쓰고, 없으면 내장한 2020-12 부분집합 검증기를 씁니다(type·enum·required·properties·additionalProperties·items·minimum·maximum·pattern).
10. **UF-08-09**: Lilliefors 검정을 statsmodels 대신 `scipy.stats.goodness_of_fit`(Monte Carlo, 고정 seed)로 계산합니다.
11. **UF-09-07 / UF-07-04**: Windows에서는 memmap 뷰가 살아 있으면 파일 이름을 바꿀 수 없습니다. 그래서 `run_scenario`가 산출물을 기록하기 전에 대용량 배열 대신 shape만 담은 대체 배열을 넘깁니다. 파일은 복사하지 않고 이름만 바꾸는 원칙을 지켰습니다.
12. **UF-01-02**: 설계에 config 키 목록이 없어서 `config/schema.py`에 정했습니다. 각도 키(*_deg)는 정규화하면서 *_rad 이름으로 바뀝니다.
13. **UF-05-09**: 화소 단위로 격자 간격 중 작은 쪽을 씁니다. 비행 방향이 격자 축과 어긋날 때 보수적인 값이 됩니다.
14. **truth 모드 rc 산출물**: 요청하면 기록합니다. 설계에서 정해 두지 않았던 부분입니다.

## 요구사항과 충돌한 결과 (결정 필요)

| # | 내용 | 측정 | 제안 |
|---|---|---|---|
| D-A (해결, Q-15) | REQ-005의 PSLR 문헌값(평탄 스펙트럼 가정) ±0.3 dB를 tp 10 µs에서 3개 조합이 못 지킴. 원인은 LFM Fresnel 리플 | L Hamming −42.0 dB(문헌 −42.7), L Taylor −34.0(−35), C Taylor −34.6(−35). 리플을 포함한 독립 이론과는 모두 0.01 dB 안. 기록: `reports/range_compression/req005_literature_gap.json` | REQ-005의 이론값을 "윈도우 × \|S(f)\|²"로 바꾸기, 또는 진폭을 평탄화하는 비정합 필터 옵션 추가 |
| D-B (해결, Q-15) | REQ-010의 fast/truth IRW 차이 ≤ 2%를 TB가 작을 때 못 지킴 | L 대역 2 µs(TB 160)에서 2.2%, TB ≥ 800에서는 0.9% 이하. 기록: `reports/fast_mode/` | REQ-010에 TBP ≥ 800 조건 추가, 또는 fast 응답에 \|S\|² 형상을 반영 |
| D-C | GPU 경로(REQ-023 등가성) 미구현·미시험 | CuPy 미설치, 커널 미작성. GPU 시험은 skip으로 보고(통과로 세지 않음) | CuPy 설치 여부 결정 후 커널 구현 |
| D-D | FINUFFT 엔진 미시험 | 미설치(피어 세션 지시로 설치 전 확인 필요) | 설치 결정 후 `test_builtin_and_finufft_engines_agree` 실행 |
| D-E | 가정 A9(빔이 속도 방향을 따름) 때문에, 외부 궤적의 빠른 요(yaw) 변화가 처리 개구 자체를 바꿈 | 진폭 0.25 m, 0.7 rad/s 흔들림에서 방위 IRW −2.9%. E2E 시험은 요 각속도가 작은 곡선 궤적으로 판정 | P2에서 자세(요) 입력 추가 검토 |
| D-F | hdf5 출력 미구현 | npy만 지원 | 필요 시 h5py 설치 후 구현 |

## 커버리지 (unit + conformance)

| 모듈 | 커버리지 | 비고 |
|---|---:|---|
| config/validate.py | 94% | UF-01-01~05 |
| config/audit.py | 100% | |
| trajectory.py | 96% | |
| scene.py | 92% | |
| signal/geometry.py · waveform.py · noise.py · fast.py · contributions.py · registry.py | 95–98% | |
| signal/synth_direct.py | 100% | |
| signal/synth_impulse_fft.py | 87% | FINUFFT 경로 미실행 |
| imaging/* | 89–98% | form_slc 89%는 guard-rail+chain UF |
| calibration/* | 94–95% | |
| products/metadata.py | 84% | UF-07-05는 IF-acceptance(e2e) |
| evaluation/metrics.py · oracles.py · _physics.py | 92–98% | |
| evaluation/evaluate.py | 11% | IF-acceptance, integration·e2e에서 실행 |
| runner/array_store.py | 91% | |
| runner/core.py | 56% | run_scenario·run_benchmark는 chain 시험에서 실행 |

## 결함 주입 점검 (RED 단계 대체)

| 주입한 결함 | 검출한 시험 | 결과 |
|---|---|:---:|
| 레이더 방정식 R⁴ → R³ | test_amplitude_r4_scaling_minus_12db | 검출 |
| deg → rad 변환 누락 | test_normalize_converts_deg_to_rad | 검출 |
| 잡음 표준편차 √2배 | test_noise_power_within_0p05db | 검출 |
| 펄스 내 시간 축척 보정 제거 | test_intrapulse_doppler_term_applied | 검출 |
| BP 위상 보상 부호 반전 | test_single_pulse_bp_matches_direct_formula | 검출 |
| τ̇에서 수신 항 누락 | test_tau_rate_sign_and_magnitude | 검출 |
| K_g의 sin²θ → sinθ | test_uniform_surface_sigma0_minus10db | 검출 |
| direct 면적 표본화 제거 | test_os_factor_convergence_6db_per_doubling | 검출 |
| NESZ 계수 4 → 2 | test_noise_only_scene_nesz_matches_prediction | 검출 |
| f_s ≥ 1.2B 규칙을 1.1B로 완화 | test_nine_violation_types_each_raise_matching_rule | 검출 |

## 주요 측정값

| 항목 | 측정 | 기준 |
|---|---|---|
| impulse_fft vs direct, raw / 대역 내 (L·C·X) | −80.5~−91.5 / −81.7~−93.0 dB | ≤ −60 / −70 dB |
| 점표적 시각·위상·전력 (X) | 0.0004 표본 · 2e-7 rad · +0.007 dB | ≤ 0.01 표본 · 0.01 rad · ±0.1 dB |
| R/2R 전력비 · 3 dB 반폭 양방향 감쇠 | −12.041 dB · −6.02 dB | −12.04±0.05 · −6.0±0.1 |
| 게이트 −60 dB가 만드는 raw 오차 | −55.2 dB | ≤ −45 dB |
| 기준 BP 대비 영상 오차 (12조합) | −44.4~−93.7 dB | ≤ −40 dB |
| PSF 6조합 (IRW · PSLR · ISLR, 이론 대비) | ≤ 0.06% · ≤ 0.09 dB · ≤ 0.23 dB | ±2% · ±0.3 dB |
| 점표적 RCS (L·C·X) | 9.94 dBsm | 10 ± 0.5 |
| σ⁰ −10 dB 분포면 | −10.02 / −10.16 / −10.02 dB | ±0.5 dB |
| NESZ 측정 vs 예측 (L·C·X) | 차이 0.14 / 0.09 / 0.07 dB. Pt 10배에서 −10.00 dB | ±0.5 dB · −10 ± 0.3 dB |
| 스페클 (밀도 10, 셀 10,300개) | ENL 0.97, K-S p 0.18 | ENL 1±0.15, p ≥ 0.05 |
| 9점 측위 최대 오차 (L·C·X) | 0.018 / 0.008 / 0.022 px | ≤ 0.1 px |
| 회전 불변성 (0·45·90·180°) | 전력 ≤ 0.014 dB, 위치 ≤ 0.019 px | ≤ 0.1 dB · 0.1 px |
| ENU↔WGS84 왕복 오차 | ≤ 1 mm (10⁴점, 극점 포함) | ≤ 1 mm |
| CPU 2회 재실행 | raw·slc 비트 동일 | 비트 동일 |

## Action Items

- [x] D-A·D-B: 2026-11-29 사용자 결정(Q-15)으로 REQ-005는 LFM 이론값 기준, REQ-010 IRW는 TBP ≥ 800에서 판정하도록 개정. 해당 시험은 이미 이 기준으로 판정하고 있어 수정 없이 통과
- [ ] D-C~D-F 결정(CuPy·FINUFFT·h5py 설치 여부, 자세 입력)
- [x] uf.md UF-08-01 이론 구성 반영(Q-15)
- [x] uf.md 갱신(2026-12-01): "설계와 다르게 구현한 점" 1~14를 모두 해당 UF 블록에 반영. UF-04-02·04-15 params(taps 12, β 10, taylor_order), UF-04-16 넓은 방위 장면, UF-07-04 hdf5 미구현(D-F) 표시 포함
- [x] 3-Gate 재검증(2026-12-01): Overall PASS. 198 passed, 2 skipped, 커버리지 94.7%. 보고서 `reports/validation/uf_chain_validation_post_impl_20261201.md`, 증적 `evidence_pack/validation/`
- [ ] REQ-024 처리 시간 상한(Q-05·Q-06) 확정 후 벤치마크 기준 추가

## 실행 기록

- `evidence_pack/impl/pytest_full.log`, `evidence_pack/impl/junit_full.xml`: 전체 시험 1회 실행 결과(191 passed, 2 skipped, 600.74 s)
- 그 실행 이후 커버리지 보강 시험 2개를 추가했고(`test_finalize_conflict_and_restore`, `test_normalize_rejects_malformed_values_and_targets`), 단위 시험만 다시 돌려 168 passed, 1 skipped를 확인했습니다.
