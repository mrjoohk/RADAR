# UF→IF Coverage Review (Stage 7.5, Gate G2)

> 입력: `rd/uf.md` (UF 72개), `rd/if_list.md` (IF 9개), `rd/if_decomposition.md`, `rd/requirements.md`
> 판정: **Gate G2 PASS**. UNCOVERED 0건, REDUNDANT 0건이며 의도적 독립 중복 4건은 사유를 기록했습니다. 연결 간선 검사에서 CHAIN BREAK 2건을 찾았고 둘 다 고쳤습니다.
> 개정(2026-11-28, Q-14 반영): 수신기 필터 H_rx, 대역 제한 direct(os_factor 16), 대역 내 −70 dB 기준, 게이트 기본값 없음, impulse_fft 엔진 선택지에 맞춰 IF-01·IF-04·IF-05·IF-07·IF-08 항목과 간선을 갱신했습니다. UF 수와 Verification Owner는 바뀌지 않았습니다.
> 사슬 검증 반영(2026-11-28, `rd/uf_chain_validation_report.md`): 형·shape 누락 2건, 암묵 변환 1건, fast 모드 입력 1건, 분해 트리 의존 2건을 고쳤습니다. REQ 시험 모듈 9개를 조립·수락 UF의 사슬 검증에 연결했습니다.
> 남은 제약(2026-12-01 갱신): Q-05가 정해져 REQ-024의 GATE-BLOCKED가 풀렸습니다. 2026-12-03: Q-06으로 기준 장면과 처리 시간 상한이 정해져 UF-09-06에 시간 판정을 넣었습니다.

## 1. IF 수락 항목 × UF 커버리지

### IF-01 — config 검증과 파생량

| 수락 항목 (출처) | 담당 UF | 상태 |
|---|---|---|
| 유효 config → ValidatedConfig + 64자리 해시, 같은 입력 같은 해시 (REQ-001) | UF-01-01, 01-02, 01-03, 01-05, 01-06 | PASS |
| 위반 9종 각각 ConfigError, key·violated_rule 일치 (REQ-001) | UF-01-02(미등록 키), 01-04(나머지 8종) | PASS |
| fast 모드 raw 요청 거부 (REQ-010) | UF-01-04 | PASS |
| 합성 방식 이름·params(os_factor·engine·nufft_tol 등 단위 포함)·backend·엔진 가용성 검증 (REQ-003, IF-01 제약) | UF-01-02, 01-04, 04-02 | PASS |
| receiver.filter 종류·rolloff·통과 대역 ≥ B/2 검증 (REQ-003, A10) | UF-01-02, 01-04 | PASS |
| 수신창 = 장면∪격자 + ±16 단위 여유 (IF-01 제약, SAR-B01) | UF-01-03 | PASS |
| Taylor nbar·높이 불일치 경고 (REQ-005, IF-01 제약) | UF-01-04 | PASS |
| 사문 키 0건, 단위 없는 truth 키 0건 (REQ-025) | UF-01-07 | PASS |

### IF-02 — 궤적

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| 직선 등속 궤적 생성 (REQ-013) | UF-02-01, 02-02 | PASS |
| 50 Hz 외부 상태벡터 보간 오차 ≤ 0.1 mm (REQ-013) | UF-02-03, 02-04 | PASS |
| 범위 밖 펄스 시각 → 첫 시각 담은 오류, 산출물 없음 (REQ-013) | UF-02-04, 09-05(정리) | PASS |
| 출처 모호·누락 거부 (IF-02 Failure) | UF-02-06 | PASS |
| 실궤적 PRF·단일 PRI·수신창 재검사 (REQ-001, IF-02 제약) | UF-02-05 | PASS |

### IF-03 — 장면

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| 정준 RCS ±0.01 dB, L-band 1 m trihedral 오류 (REQ-009) | UF-03-01 | PASS |
| 분포면 Σσ = σ⁰·A, 균일 위치, 위상 균일 (REQ-009) | UF-03-03 | PASS |
| 스페클 K-S p ≥ 0.05·ENL 1.0 ± 0.15 (REQ-009) | UF-03-03 + 08-09 (사슬: test_surface_speckle_integration) | PASS |
| 산란체 계약·aspect 패턴 (REQ-008) | UF-03-02, 03-04, 03-05 | PASS |
| 빈 장면 EMPTY_SCENE 경고 (IF-03 Failure) | UF-03-05 | PASS |

### IF-04 — 신호 합성

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| LFM 순시 주파수·자기상관·에너지 (REQ-002) | UF-04-01 | PASS |
| 수신기 필터를 곱한 스펙트럼 S(f)·H_rx(f) 제공 (REQ-002, REQ-003) | UF-04-01 | PASS |
| truth raw = H_rx를 거친 대역 제한 신호, 필터 없는 f_s 직접 평가 경로 없음 (REQ-003, A10) | UF-04-09, 04-15 | PASS |
| 기준 direct = os_factor ≥ 16 과표본 → H_rx → 데시메이션, 과표본 2배마다 6 dB 수렴 (REQ-003) | UF-04-09 | PASS |
| 레이더 방정식 진폭, R/2R −12.04 dB (REQ-003) | UF-04-08 (+ 04-06) | PASS |
| 3 dB 반폭 −6.0 dB 양방향 감쇠 (REQ-003) | UF-04-03, 04-04, 04-06 | PASS |
| 압축 피크 시각 ≤ 0.01 표본·위상 ≤ 0.01 rad·전력 ±0.1 dB (REQ-003) | UF-04-09·15 → 05-02 (사슬: test_raw_to_range_compression_integration) | PASS |
| raw 지연 항상 exact(왕복 중·펄스 내) (REQ-003, D-2) | UF-04-05, 04-14 | PASS |
| 펄스별 실제 위치에서 aspect 계산, 하드코딩 없음 (REQ-008) | UF-04-04, 04-07, 04-14 | PASS |
| 조사 게이트(기본 없음), −60 dB 게이트 오차 ≤ −45 dB 기록 (REQ-003, Q-14) | UF-04-13, 04-14, 04-16 | PASS |
| 합성 방식 교체 경계·방식 적합성(direct os 16 대비 raw ≤ −60 dB, 정합필터 후 대역 내 ≤ −70 dB) (REQ-003, Q-14) | UF-04-02, 04-09, 04-15, 04-16 | PASS |
| impulse_fft 엔진 builtin·finufft 결과 일치 (REQ-003, Q-14) | UF-04-15 | PASS |
| 열잡음 ±0.05 dB·K-S·비트 재현·enable=false 동일 (REQ-004) | UF-04-11, 09-01 | PASS |
| fast 모드 rc 합성과 fast 잡음 정형 (REQ-010) | UF-04-10, 04-11 | PASS |
| 수신창 밖 처리·전부 밖 정책 (IF-04 Failure) | UF-04-14, 04-12 | PASS |

### IF-05 — 결상

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| 윈도우별 PSLR ±0.3 dB·IRW ±2% (REQ-005) | UF-05-01, 05-02 | PASS |
| 정합 기준 = conj(S(f)·H_rx(f)), 앨리어싱 replica 미사용 (REQ-005, A10) | UF-05-02 (+ 04-01) | PASS |
| 순환 겹침 ≤ −80 dB (REQ-005) | UF-05-02 | PASS |
| 업샘플 ≥ 8, 해상도 셀 단위 보간 지원 폭 (REQ-006) | UF-05-03, 05-06 | PASS |
| 기준 BP 대비 영상 오차 ≤ −40 dB, 피크 손실 ≤ 0.05 dB (REQ-006, REQ-020) | UF-05-07, 05-08 + 08-02, 08-11 | PASS |
| SAR-B01 조건(1 셀 미만 장면) IRW ±2% (REQ-006) | UF-01-03(창 여유), 05-08 | PASS |
| 결상 지연 모델 선택과 예산 (REQ-022, D-2) | UF-05-09 (+ 08-04 대조) | PASS |
| 블록·타일 스트리밍 불변 ≤ 1e-6 (공통 규약) | UF-05-08 | PASS |

### IF-06 — 방사 보정·지리좌표

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| 해석적 보정 지도, 경험 상수 없음 (REQ-007) | UF-06-02 | PASS |
| σ⁰ −10 ± 0.5 dB, 점표적 10 ± 0.5 dBsm (REQ-007, REQ-021) | UF-06-01~03 + 08-08, 08-09 | PASS |
| dB 하한·경고 (IF-06 제약) | UF-06-03, 06-05 | PASS |
| ENU↔WGS84 왕복 ≤ 1 mm (REQ-022) | UF-06-04 | PASS |
| 결합점 지리 격자 (IF-06 계약, R-07) | UF-06-05 | PASS |

### IF-07 — 산출물

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| model_assumptions 자동 생성, 설정 조합과 100% 일치 (REQ-011) | UF-07-01, 09-03 | PASS |
| JSON Schema 오류 0건 (REQ-011) | UF-07-02, 07-03 | PASS |
| 파일 shape·dtype = 메타데이터 (REQ-011) | UF-07-04, 07-05 | PASS |
| synthesis·수신기 필터·결상 지연 모델·input_hash 기록 (REQ-011, R-06, Q-14) | UF-07-01, 07-02 | PASS |
| 원자적 기록·복사 없는 확정 (IF-07 제약, R-08) | UF-07-04, 09-07 | PASS |

### IF-08 — 평가

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| 해석 sinc 칩 IRW·PSLR·ISLR 규약 (REQ-012) | UF-08-05, 08-06 | PASS |
| 잡음 off면 NESZ 키 없음 (REQ-012) | UF-08-10, 08-12 | PASS |
| 전 대역 PSF 6조합·오차 에너지 12조합 (REQ-020) | UF-08-01, 08-02, 08-06, 08-11, 08-12 | PASS |
| NESZ 예측 ±0.5 dB, Pt ×10 → −10 ± 0.3 dB (REQ-021) | UF-08-03, 08-10 | PASS |
| 측위 ≤ 0.1 px (REQ-022) | UF-08-07 | PASS |
| stop-and-go 예산 정량 (REQ-022) | UF-08-04 | PASS |
| fast/truth IRW·RCS 차이 기록 (REQ-010) | UF-08-06, 08-08, 08-12 (두 실행 비교는 test_fast_vs_truth_integration) | PASS |
| 기준모델 독립(import 금지) (IF-08 제약) | UF-08-01~04 + test_reference_independence | PASS |

### IF-09 — 실행 조정

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| 호스트 단일 난수, 백엔드 무관 (REQ-004, REQ-023) | UF-09-01 | PASS |
| CPU 2회 비트 동일 (REQ-023) | UF-09-05 | PASS |
| GPU backend_used == "gpu", 상대오차 ≤ 1e-4, GPU 없으면 skip (REQ-023) | UF-09-02, 09-05, 04-16 | PASS |
| truth 모드 금지 함수 미호출 (REQ-025) | UF-09-03, 09-05 | PASS |
| benchmark.json 필드 완비·작업자 sweep·비용 모델·메모리 ≤ 8 GB·작업자 간 raw 비트 동일·기준 장면 시간 상한 (REQ-024) | UF-04-12, 04-14, 04-15, 09-04, 09-06 | PASS |
| 대용량 배열 1회 할당·정리 (공통 규약) | UF-09-07 | PASS |

## 2. I/O 연결 검사 (DAG 간선)

IF 안의 UF는 순차 사슬이 아니라 DAG입니다. 그래서 ID 순서 대신 실제 생산자 → 소비자 간선마다 형·shape를 대조했습니다.

| 간선 | 생산 출력 | 소비 입력 | 상태 |
|---|---|---|---|
| UF-01-01 → 01-02 | raw_config: dict | raw_config: dict | OK |
| UF-01-02 → 01-03 / 01-04 / 01-05 | normalized: Mapping[str, ConfigValue] | 같음 | OK |
| UF-01-03 → 01-04 | derived: DerivedQuantities | 같음 | OK |
| UF-02-01 → 02-02 / 02-04 | t_s: float64 [K] | 같음 | OK |
| UF-02-03 → 02-04 | StateVectors(검증본) | 같음 | OK |
| UF-02-02 / 02-04 → 02-05 | pos_m, vel_mps float64 [K,3] | 같음 | OK |
| UF-03-01 → 03-02 | sigma_m2: float64 | canonical σ | OK |
| UF-03-02 / 03-03 → 03-05 | partial: Scatterers | partials: list[Scatterers] | OK |
| UF-03-04 → 03-05 | patterns, name_to_id | 같음 | OK |
| UF-04-03 → 04-04 | frame float64 [k,3] ×3 | 같음 | OK |
| UF-04-04 → 04-06 | dir_cos [k,n_c,2], **forward bool [k,n_c]** | dir_cos, forward | **FIXED** (forward 출력 누락) |
| UF-04-04 → 04-07 / 04-08 | los_unit [k,n_c,3], R_m [k,n_c] | 같음 | OK |
| UF-04-06 → 04-13 | G [k,n_c], **G0 float64** | G, G0 | **FIXED** (G0 출력 누락) |
| UF-04-06 / 04-07 → 04-08 | G, sigma_eff_m2 [k,n_c] | 같음 | OK |
| UF-04-05 / 04-08 / 04-13 → 04-14 | tau0·tau_rate, amp, keep_mask [k,n_c] | 묶음 입력 | OK |
| UF-04-14 → 04-09 / 04-15 / 04-10 | PulseContributionSource | request.contributions | OK |
| UF-04-01 → 04-09 / 04-15 | WaveformSpec(evaluate, spectrum = S·H_rx, receiver_filter) | request.waveform | OK |
| UF-04-01 → 05-02 / 04-10 / 04-11 | spectrum(n_fft) complex128 [n_fft] = S·H_rx | S_rx / filt | **FIXED** (앨리어싱 replica FFT 대신 대역 제한 스펙트럼) |
| UF-04-02 → 04-12 | RawSynthesizer, params_checked | 같음 | OK |
| UF-04-09·15 → 04-11 (UF-04-12 경유) | out complex64 [K, n_fast] | block complex64 [k, n_fast] | OK |
| UF-04-10 → 04-11 | rc_block complex128 [k, N_rc] | block (rc) | OK |
| UF-04-12 → 05-08 | EchoData | echo: EchoData | OK |
| UF-05-01 → 05-02 | W_f float64 [n_fft] | 같음 | OK |
| UF-05-02 → 05-03 | rc_block complex128 [k, N_rc], rc_axis | 같음 | OK |
| UF-05-03 → 05-06 / 05-07 | rc_up complex128 [k, N_up], up_axis | line / rc_up | OK |
| UF-05-04 → 05-05 / 05-07 / 05-09 | grid, tiles (화소 좌표 [n_pix,3]) | pix_xyz_m / grid | OK |
| UF-05-05 → 05-07 | w float64 [k, n_pix] | 같음 | OK |
| UF-05-09 → 05-07 / 05-08 | processing_delay_model, delay_budget | 같음 | OK |
| UF-05-08 → 06-05 / 07-05 / 08-12 | SLCImage | 같음 | OK |
| UF-06-01 → 06-02 / 06-03 | incidence_rad float32 [Ny,Nx] | 같음 | OK |
| UF-06-02 → 06-03 | cal_map float64 [Ny,Nx] | 같음 | OK |
| UF-06-04 → 06-05 | converted float64 [n,3] | 결합점 좌표 | OK |
| UF-09-03 → 07-01 | ExecutionTrace | 같음 | OK |
| UF-07-01 → 07-02 → 07-03 | model_assumptions → metadata dict | 같음 | OK |
| UF-07-04 → 07-05 | files: list[FileEntry] | 같음 | OK |
| UF-08-05 → 08-06 / 08-07 | chip complex128, chip_axes | 같음 | OK |
| UF-08-02 → 08-11 | slc_ref complex128 [Ny,Nx] | 같음 | OK |
| UF-09-01 → 03-03 / 04-11 | rng_scene / rng_noise Generator | 같음 | OK |
| UF-09-02 → 04-02 / 04-12 / 05-08 | BackendHandle | 같음 | OK |
| UF-09-07 → 04-12 / 05-08 / 06-05 / 07-04 | ArrayStore | 같음 | OK |

**IF 간 공유 UF (복제 금지):**

| UF | 공유 위치 | 사유 |
|---|---|---|
| UF-04-03 | IF-05 UF-05-05 (u_along) | 결상 가중이 합성과 같은 안테나 좌표계를 써야 함 |
| UF-04-05 | IF-05 UF-05-07, 05-09 | 지연 함수 하나를 공유하고 모델만 인자로 바꿈 |
| UF-04-06, 04-08 | IF-06 UF-06-02 (단위 σ 수신전력 P_k) | 보정 지도가 합성과 같은 이득식을 써야 함 |
| UF-05-01 | IF-04 UF-04-10, 04-11 (fast 모드 윈도우·잡음 필터) | fast·truth가 같은 윈도우 정의를 써야 함 |
| UF-05-05 | IF-06 UF-06-02 | 보정 지도가 결상과 같은 방위 가중을 써야 함 |

## 3. 중복 책임 검사

| 후보 | 판정 | 사유 |
|---|---|---|
| UF-04-05(결상 사슬 지연) ↔ UF-08-04(기준 지연) | INTENTIONAL | REQ-022 예산은 사슬과 독립인 구현으로 검증해야 함 |
| UF-05-01(윈도우) ↔ UF-08-01(이론 PSF 윈도우) | INTENTIONAL | 이론값이 사슬 윈도우 구현의 오류를 공유하지 않도록 함 |
| UF-06-02(보정 지도) ↔ UF-08-03(NESZ 예측) | INTENTIONAL | REQ-021의 독립 예측 요건, 서로 다른 식(Parseval vs 고전 stripmap 식) |
| UF-05-07(BP) ↔ UF-08-02(직접 BP 기준) | INTENTIONAL | 보간 없는 기준으로 보간 오차를 판정(REQ-006) |
| UF-01-04 ↔ UF-02-05(같은 규칙 이름) | NOT REDUNDANT | 공칭 기하 1차 판정과 실궤적 재판정, 입력이 다름 |
| UF-04-09 ↔ UF-04-15 | NOT REDUNDANT | 같은 플러그인 계약의 기준 방식과 기본 방식, 적합성 시험으로 묶음 |

REDUNDANT 판정은 0건입니다.

## 4. Gate G2 판정

- UNCOVERED: 0건
- REDUNDANT: 0건 (의도적 독립 중복 4건은 사유 기록)
- CHAIN BREAK: 3건 발견, 3건 수정(UF-04-04 forward 출력, UF-04-06 G0 출력, Q-14 반영 후 정합 기준을 S·H_rx로 통일)
- Verification Owner: `if_decomposition.md`와 72개 모두 일치. UF-local 57, guard-rail+chain 8, IF-acceptance 7
- `validate_uf_design.py`: 통과(72 UF blocks)
- **Gate G2: PASS.** 구현(`uf-implementor`)에 들어갈 수 있습니다. REQ-024 시간 상한은 Q-06 기준 장면에서 UF-09-06이 판정합니다(2026-12-03).
