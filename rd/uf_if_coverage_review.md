# UF→IF Coverage Review (Stage 7.5, Gate G2)

> 입력: `rd/uf.md` (UF 188개, 2026-12-21 P2-2 추가 15개, 2026-12-18 P2-1 추가 14개, 2026-12-17 P1-5 추가 14개, 2026-12-14 P1-4 추가 13개, 2026-12-10 P1-1 추가 26개, 2026-12-07 P1-2 추가 14개, 2026-12-05 P1-3 추가 20개), `rd/if_list.md` (IF 10개), `rd/if_decomposition.md`, `rd/requirements.md`
> 판정: **Gate G2 PASS**. UNCOVERED 0건, REDUNDANT 0건이며 의도적 독립 중복 22건은 사유를 기록했습니다. 연결 간선 검사에서 CHAIN BREAK 16건을 찾았고 모두 고쳤습니다(회차별 내역은 §4).
> 개정(2026-11-28, Q-14 반영): 수신기 필터 H_rx, 대역 제한 direct(os_factor 16), 대역 내 −70 dB 기준, 게이트 기본값 없음, impulse_fft 엔진 선택지에 맞춰 IF-01·IF-04·IF-05·IF-07·IF-08 항목과 간선을 갱신했습니다. UF 수와 Verification Owner는 바뀌지 않았습니다.
> 사슬 검증 반영(2026-11-28, `rd/uf_chain_validation_report.md`): 형·shape 누락 2건, 암묵 변환 1건, fast 모드 입력 1건, 분해 트리 의존 2건을 고쳤습니다. REQ 시험 모듈 9개를 조립·수락 UF의 사슬 검증에 연결했습니다.
> 남은 제약(2026-12-01 갱신): Q-05가 정해져 REQ-024의 GATE-BLOCKED가 풀렸습니다. 2026-12-03: Q-06으로 기준 장면과 처리 시간 상한이 정해져 UF-09-06에 시간 판정을 넣었습니다.
> P1-3 개정(2026-12-05): REQ-014 ~ REQ-019 수락 항목 23개, 새 간선 20개, 공유 UF 3개, 중복 후보 4개를 검토했습니다. CHAIN BREAK 1건(UF-03-08/03-03 → 03-09의 uv 입력)을 찾아 고쳤습니다. UNCOVERED 0건, REDUNDANT 0건입니다.
> P1-2 개정(2026-12-07): REQ-026 ~ REQ-030 수락 항목과 IF 제약 23개, 새 간선 24개, 공유 UF 3개, 중복 후보 6개를 검토했습니다. CHAIN BREAK 1건(UF-03-18 → 03-02의 σ·phase0 적용 시점)을 찾아 고쳤습니다. UNCOVERED 0건, REDUNDANT 0건입니다. 편파 회전·추정량의 부호 규약을 uf.md IF-03 §P1-2 머리말에 고정했습니다.
> P1-1 개정(2026-12-10): REQ-031 ~ REQ-036 수락 항목과 IF 제약 23개, 새 간선 27개, 공유 UF 3개, 중복 후보 6개를 검토했습니다. CHAIN BREAK 3건(삼각형 번호 출력 누락, 반사장 형태, 등가 산란체의 블록 지정)을 찾아 고쳤습니다. UNCOVERED 0건, REDUNDANT 0건입니다.
> P1-4 개정(2026-12-14): REQ-037 ~ REQ-042 수락 항목과 IF 제약 18개, 새 간선 14개, 공유 UF 2개, 중복 후보 4개를 검토했습니다. CHAIN BREAK 1건(UF-11-04 → 11-06의 지형 입력이 MeshSource와 삼각형 배열 [T, 3, 3]로 달랐음)을 찾아 고쳤습니다. UNCOVERED 0건, REDUNDANT 0건입니다.
> P1-5 개정(2026-12-17): REQ-043 ~ REQ-049 수락 항목과 IF 제약 20개, 새 간선 16개, 공유 UF 3개, 중복 후보 6개를 검토했습니다. CHAIN BREAK 1건(UF-12-05 → UF-08-42: 분류별 κ·γ⁰_v로 예측하려면 화소의 분류 코드가 필요한데 정답 지도에 없었음)을 찾아 일곱째 정답 지도 truth_land_cover_code를 더해 고쳤습니다(REQ-048·IF-07·IF-12 함께 개정). UNCOVERED 0건, REDUNDANT 0건입니다.
> P2-1 개정(2026-12-18): REQ-050 ~ REQ-056 수락 항목과 IF 제약 31개, 새 간선 19개, 공유 UF 5개, 중복 후보 7개를 검토했습니다. CHAIN BREAK 4건을 찾아 고쳤습니다: (1) UF-02-12 → UF-05-05의 빔 중심 사각 ψ_c를 IF 목록은 점으로 가는 시선으로, 가정 문서는 안테나 보어사이트로 정의해 크랩 3°에서 화소마다 최대 약 0.18°(Ψ의 약 23 %) 달랐음 — 점으로 가는 시선(u = 0 선형 보간)으로 통일. (2) UF-07-04 → UF-08-44: 펄스별 자세는 platform_attitude 산출물에만 있는데 CRAB0·TURB0·TURB0A config가 그 산출물을 요청하지 않았음 — 수락 장면 products에 더함. (3) UF-02-10 → UF-07-04: 두 자세 산출물이 각자 첫 값을 [0, 360)에 두면 펄스가 360°를 지난 뒤 시작할 때 서로 360° 어긋나 REQ-052의 1e-9° 일관성이 깨짐 — 궤적 출처 첫 표본 기준의 360° 배수 하나를 공유. (4) UF-02-06 → UF-02-12: flight_plan + velocity에서는 antenna_axes가 없는데 입력을 [K,3,3]로 받음 — 입력을 길이 축 [K,3](없으면 A9 u_along)로 바꿈. UNCOVERED 0건, REDUNDANT 0건입니다.
> P2-1 무맥락 감사(2026-12-19, `review_docs/261219_1530_fresh_eyes_audit.md`): 판정을 바꾸는 지적 셋을 반영했습니다. 부개구 수락의 예측·지표·시험이 없었음(UF-08-44·08-49에 부개구 더함), 공칭 궤적 대조 결상의 경로가 없었음(UF-02-06·05-08과 E2E 시험), ATT0 판정 담당을 UF-04-07로 잘못 적었음(UF-04-14). 판정은 그대로 PASS입니다.
> P2-2 개정(2026-12-21): REQ-057 ~ REQ-061 수락 항목과 IF 제약 27개, 새 간선 17개, 공유 UF 7개, 중복 후보 7개를 검토했습니다. CHAIN BREAK 2건을 찾아 고쳤습니다: (1) UF-04-05 → UF-04-25: 대기 다리 기하에 송신 다리 길이 R_tx가 필요한데 UF-04-05는 지연만 내므로, R_tx를 선택 입력으로 두고 없으면 |p_k − x|로 구함(UF-04-14는 UF-04-04의 R_m을 넘김). (2) UF-08-53: 판정 점마다 처리 개구 안 펄스 마스크의 생산자가 없었음 — 마스크가 없으면 이 UF가 u_ref ⟂ 면 사각으로 만듦. UNCOVERED 0건, REDUNDANT 0건입니다. 새 시험 81건(중복 표시 포함 86개)은 `(PLANNED P2-2)`입니다.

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

### P1-3 — 원인 수준 스페클과 탈상관 (REQ-014 ~ REQ-019, 2026-12-05)

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| 기울어진 면 3개 β⁰ = σ⁰/\|n̂·n̂_sp\| ±0.5 dB, 단일 look K-S p ≥ 0.05 (REQ-014) | UF-03-06, 03-07, 03-08, 03-05, 08-20, 08-09, 08-12 (사슬: test_tilted_surface_radiometry_integration) | PASS |
| 레이더를 등진 면(목록 끝, 범위 안) → raw·SLC 비트 동일 (REQ-014, P1-D3) | UF-03-05(face 패턴), 04-07(halfspace σ_eff = 0), 04-14(amp > 0 선택) | PASS |
| 다각형 1개 vs 삼각형 64개 ENL 차 ≤ 0.1, β⁰ 차 ≤ 0.2 dB (REQ-014) | UF-03-03, 08-09, 08-12 (e2e: test_tessellation_independence_e2e) | PASS |
| 동일 평면 오차 > 1 mm → SceneError("non-planar polygon") (REQ-014) | UF-03-06 | PASS |
| P0 기준 config의 raw·SLC 해시 불변 (REQ-014 회귀) | UF-01-02, 01-05, 03-07, 05-08, 09-01, 09-05 | PASS |
| 부개구 겹침 {0, .25, .5, .75}의 \|γ\| 예측 대비 ±0.05 (REQ-015) | UF-05-10, 05-11, 08-13, 08-16 | PASS |
| 겹치지 않는 4-look ENL 4.0 ± 0.4 (REQ-015) | UF-05-11, 08-14 | PASS |
| 강도 자기공분산 vs \|R_h\|² 절대오차 ≤ 0.05 (REQ-015) | UF-08-15, 08-17 | PASS |
| 3 dB 빔 밖 부개구 → outside_beam (REQ-015) | UF-01-04 | PASS |
| K-분포 K-S p ≥ 0.05, ν̂ ±25%, β⁰ ±0.5 dB (REQ-016) | UF-03-09, 08-21, 08-12 | PASS |
| nu = 0·patch_m = 0 → out_of_range (REQ-016) | UF-01-04 | PASS |
| 장면 정의·scene.seed가 같으면 궤적·run.seed와 무관하게 Scatterers 비트 동일 (REQ-017, P1-D1) | UF-09-01, 03-07, 03-05 | PASS |
| B⊥ {0, 110, 220} m의 \|γ\| = 1 − Δf/B ±0.05 (REQ-017) | UF-08-13, 08-18, 08-20, 08-24 | PASS |
| SNR = 1에서 \|γ\| = 0.50 ± 0.05 (REQ-017) | UF-08-03, 08-18, 08-24 | PASS |
| +10° 면 위상 기울기 k_z ±5%, 수평면 \|φ̄\| ≤ 0.05 rad (REQ-017) | UF-08-20, 08-22, 08-24 | PASS |
| 변위 σ 1.65·2.91 mm의 \|γ\| ±0.05, 강도 차 ≤ 0.2 dB (REQ-018) | UF-03-11, 08-13, 08-18, 08-24 | PASS |
| 변위 면만 탈상관(A 0.50, B ≥ 0.99) (REQ-018) | UF-03-11, 08-20, 08-24 | PASS |
| sigma_m 음수·비유한 → out_of_range (REQ-018) | UF-01-04 | PASS |
| 고립 미세 군집 인접 부개구 \|γ\| ≈ 0.7 ±0.05, 점이면 ≥ 0.99 (REQ-019) | UF-03-10, 05-11, 08-23, 08-13, 08-19, 08-12 | PASS |
| 높이 폭 D_n = 0.3 m의 기선 \|γ\| = γ_geo·\|sinc(k_z D_n/2)\| ±0.05 (REQ-019) | UF-03-10, 08-18, 08-24 | PASS |
| 높이 폭 0 군집 유무에 따른 \|γ\| 차 ≤ 0.03, β⁰ 차 ≤ 0.2 dB (REQ-019, P1-A8) | UF-03-10, 05-11, 08-13, 08-12 | PASS |
| m = 1·면 내 크기 초과 → ConfigError (REQ-019, P1-D2) | UF-01-04 | PASS |
| 새 예측식·면 투영의 사슬 독립(import 금지) (IF-08 제약) | UF-08-16 ~ 08-20 + test_reference_independence 대상 확장 | PASS |

### P1-2 — 물리 산란 모델과 편파 (REQ-026 ~ REQ-030, 2026-12-07)

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| 실수 ε = 4의 브루스터 격자 최솟값 θ_B ± 0.01°, \|R_v(θ_B)\| ≤ 1e-9, R_v(0) = −R_h(0) = 1/3, \|R\| ≤ 1 (REQ-026) | UF-03-13 | PASS |
| 토양 유전율이 독립 옮김 대비 ≤ 1e-12, 측정값 편차 기록 (REQ-026) | UF-03-12, 08-25 | PASS |
| 물 L ±2 %(Klein-Swift), C·X ±10 %(Meissner·Wentz), X 경고 (REQ-026) | UF-03-12, 08-25, 01-04(경고), 07-02(metadata.warnings) | PASS |
| 콘크리트·아스팔트 값마다 출처, 독립 옮김과 같음 (REQ-026) | UF-03-12, 08-25 | PASS |
| 1.3 GHz 토양 경고, m_v 0.6·granite·name 누락 오류 (REQ-026) | UF-01-02(invalid_choice), 01-04, 07-02 | PASS |
| SPM 도체 극한 비 ±1e-9 dB(metal)·±0.01 dB(ε = 10¹⁰), s 두 배 → 6.02 dB (REQ-027) | UF-03-13, 03-14 | PASS |
| SOIL0 SPM·Oh 채널 σ⁰ ±0.5 dB, 비 ±0.3 dB, look 증가 시 감소 방향 (REQ-027) | UF-03-12 ~ 03-17, 03-05, 03-07, 03-08, 04-07, 04-14, 08-25, 08-26, 08-12 (사슬: test_incidence_dependent_sigma0_integration) | PASS |
| 유효 범위·재질·키 조합 오류 6종 (REQ-027) | UF-01-02, 01-03, 01-04, 01-08 | PASS |
| SPM \|γ_hhvv\| ≥ 0.98, 위상 arg(R_s·R_p*) ±5° (REQ-028) | UF-03-14, 03-16, 03-17, 03-05, 04-07, 04-14, 09-01, 08-13, 08-30 | PASS |
| Oh \|γ_hhhv\| ≤ 0.05, rho_hhvv = 0.5 → \|γ_hhvv\| = 0.50 ± 0.05 (REQ-028) | UF-03-14, 03-17, 08-13, 08-30 | PASS |
| HV·VH 잡음 off 비트 동일, 잡음 on 빈 영역 \|γ\| ≤ 0.05 (REQ-028) | UF-03-17((0,1) 식 공유), 04-15(GPU 같은 식), 09-01(채널별 noise), 04-11, 08-30 | PASS |
| P0 5종·P1-3 6종 산출물 해시 불변 (REQ-028 회귀) | UF-01-02, 01-05, 03-05, 04-07, 04-14, 09-01, 09-05 | PASS |
| "RR" invalid_choice, polarization 없는 scattering_matrix missing_required, metadata 스키마·가정 (REQ-028) | UF-01-02, 01-04, 07-01, 07-02, 07-03 | PASS |
| 삼면각 비 0 ± 0.1 dB·위상 0 ± 5°·RCS ±0.5 dB, 이면각 0° 위상 180 ± 5°·HV ≤ −40 dB, 22.5° HV/HH 0 ± 0.2 dB (REQ-029) | UF-03-01, 03-02, 03-18, 03-05, 08-05, 08-30(zero_peak 규약) | PASS |
| 사용자 산란 행렬 점표적 세기비 ±0.1 dB·위상 ±5°, non_reciprocal, 삼면각 orientation_deg unknown_key (REQ-029) | UF-03-18, 01-04, 08-05, 08-30 | PASS |
| Pauli 분리 ≤ −30 dB, 수평면 홀수 > 짝수 (REQ-029) | UF-08-29, 08-30 (e2e: test_quad_pol_scene_e2e) | PASS |
| 편파 방위각 ±2°(Lee 2000), ω = 20° HV/VV ±0.5 dB (REQ-030) | UF-03-15, 03-17, 08-27, 08-28, 08-30 | PASS |
| β⁰ 평균 vs 회전 후 σ⁰_vv/\|n̂·n̂_sp\| ±0.5 dB (REQ-030) | UF-03-06, 03-08, 03-17, 08-20, 08-27, 08-12 | PASS |
| 수평면 HV ≤ −40 dB, \|θ̂_or\| ≤ 2° (REQ-030) | UF-03-14(σ⁰_hv = 0), 03-15(β = 0), 08-28, 08-30 | PASS |
| θ_loc 유효 범위를 실궤적으로 재판정 (IF-02 제약) | UF-01-08, 02-05 | PASS |
| 독립 기준식의 사슬 import 금지·계수표 따로 옮김 (IF-08 제약, P12-D8) | UF-08-25 ~ 08-29 (각 module_imports_no_chain_module 시험) | PASS |
| 채널마다 CPU·GPU 등가와 GPU 실행 간 비트 동일 (IF-04 제약, REQ-023) | UF-04-15 | PASS |
| 묶음 불일치 오류·채널 부족 skipped (IF-08 Failure Modes) | UF-08-30 | PASS |

### P1-1 — 메시 레이트레이싱 (REQ-031 ~ REQ-036, 2026-12-10)

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| 다섯 형태로 준 BOX0가 같은 형상(삼각형 10개, 면별 넓이, 바깥 법선), metadata n_triangles·source (REQ-031) | UF-01-09, 03-19, 03-20, 07-02 | PASS |
| building과 P1-3 3D 면 다섯 개의 부산란체·SLC 비트 동일, tri_id가 그 점의 삼각형 (REQ-031) | UF-03-05, 03-08, 03-19 ~ 03-21, 04-07(모두 보임이면 비트 동일), 09-05 | PASS |
| P1-1 키 없는 P0·P1-3·P1-2 장면 산출물 해시 불변 (REQ-031) | UF-01-02, 01-05, 03-05, 04-07, 04-14, 04-15, 07-02, 09-05 | PASS |
| 오류 config 9종의 violated_rule (REQ-031) | UF-01-09, 01-10 | PASS |
| 옆벽 θ_loc ≈ 89° config 통과, MESH_FACE_GRAZING, 기여 0 (REQ-031) | UF-01-04, 01-10, 02-05, 10-04, 10-10 | PASS |
| OBJ·STL 문법, 건너뛴 문장·법선 불일치 경고 (경계 조건표) | UF-01-09 | PASS |
| 영상 어두운 구간 ±1셀, 깊이 ≥ 20 dB, 바깥 ±0.5 dB (REQ-032) | UF-10-01 ~ 10-04, 10-10, 04-07, 08-31, 08-32, 08-12 | PASS |
| 그림자 안·밖 점표적의 v (REQ-032) | UF-10-03, 10-04 | PASS |
| shadow = false면 건물 뒤 지면이 그대로 (REQ-032) | UF-10-04 | PASS |
| 메시 평판·이면각·삼면각 RCS·편파, max_order 1 대조, 유전체 평판 (REQ-033) | UF-03-22, 10-05 ~ 10-08, 10-11, 10-10, 08-36, 08-12, 08-30 | PASS |
| 이중 반사 선 위치·길이·에너지·HH/VV·위상 (REQ-034) | UF-03-22, 10-05 ~ 10-11, 08-34, 08-35, 08-12, 08-30 | PASS |
| 혼합 경로 가족별 Σ\|a\|² ±0.5 dB (REQ-034) | UF-03-23, 10-09, 10-10(families), 08-33, 08-34 | PASS |
| max_order 1·sigma0_db 면에서 경로 0개 (REQ-034) | UF-10-06, 10-07, 10-09, 08-34 | PASS |
| 벽 높이에 따른 근거리 손실 반영 (REQ-034, Q-36) | UF-10-05, 08-34 | PASS |
| 기본 block_deg의 차 에너지 ≤ −30 dB, block_error.json (REQ-035) | UF-10-01, 10-11, 08-37 | PASS |
| metadata.raytracing의 update·block_deg (REQ-035) | UF-01-03, 10-10, 07-02, 07-03 | PASS |
| URBAN0 성능 JSON, 호스트 메모리 ≤ 8 GB, 허용 경고만 (REQ-036) | UF-09-08, 09-04, 10-04(묶음 처리), 10-11, 04-14, 01-03(수신창 확장) | PASS |
| CPU·GPU slc ≤ 1e-4, GPU 반복 비트 동일, 가시성·행 수 차 ≤ 1e-4 (REQ-036) | UF-10-02, 10-03, 10-11, 04-15 | PASS |
| URBAN0 9동 지표(측정 또는 skipped), 앞·뒷줄 위치 (REQ-036) | UF-08-12, 08-31 ~ 08-35 | PASS |
| 계수를 모르는 합성 방식 거부 (IF-04 제약, P11-D2) | UF-04-02, 04-12 | PASS |
| input_hash에 메시 파일 포함 (IF-09 제약, P11-D4) | UF-01-09(sha256), 09-05 | PASS |
| 메모리·광선 수 상한 초과를 오류로 알림(조용히 줄이지 않음) (IF-10 제약) | UF-10-06, 10-09, 10-11 | PASS |
| 독립 기준식의 사슬 import 금지 (IF-08 제약) | UF-08-31, 08-33, 08-34, 08-36 | PASS |

### P1-4 — 장면 정답 데이터 경로 (REQ-037 ~ REQ-042, 2026-12-14)

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| dem_clip.tif 64 × 62, EPSG 32652, PIL 비트 동일, 통계 1e-4 m (REQ-037) | UF-11-01 | PASS |
| buildings 표 563행(조각 3, height 172, levels 184), QGIS 대비 1 mm (REQ-037) | UF-11-02, 11-03 | PASS |
| UTM·ENU 왕복 1e-6 m (REQ-037) | UF-11-03, 06-04(공유) | PASS |
| 오류 config 8종의 violated_rule (REQ-037) | UF-11-01, 11-02, 11-04, 01-11 | PASS |
| geo 표적 없는 P0·P1-2·P1-1 장면 해시 불변 (REQ-037) | UF-01-02, 01-03, 03-05, 03-21, 07-02, 09-05(모두 geo 없으면 경로 불변) | PASS |
| 평탄 DEM 법선 ≤ 1e-4 rad, 영역 덮음, ENU 1e-9 m (REQ-038) | UF-11-04 | PASS |
| 경사 DEM 법선이 수렴각만큼 돈 해석 법선 대비 2e-4 rad (REQ-038) | UF-11-04, 11-03 | PASS |
| 실제 DEM 삼각형 수, 원천 값 비트 동일, 윤곽 안 부산란체 0, σ 합 1 % (REQ-038) | UF-11-04, 11-07, 03-05, 03-21 | PASS |
| 합성 GeoPackage 여덟 경우의 높이·출처·제외, 넓이 1e-9 (REQ-039) | UF-11-05, 11-06 | PASS |
| GEOREG0 89행, fid 289 제외, 포함 88동(38·50), 바닥·지붕 부등식 (REQ-039) | UF-11-06, 11-07 | PASS |
| BOX0 그림자·건물·layover 구간 ±1셀, 재질 값 (REQ-040) | UF-12-01 ~ 12-04 | PASS |
| 경사 평면 지형 높이 0.01 m, 그림자·layover 0 (REQ-040) | UF-12-01, 12-04 | PASS |
| GEOREG0 지도 다섯 [Ny, Nx], metadata.truth_maps, sha256 목록 (REQ-040) | UF-12-04, 07-02, 07-04, 09-05 | PASS |
| 허용 경고만, 부산란체 ≤ 10⁷, 지도·scene_geo 기록 (REQ-041) | UF-09-05, 01-03, 03-05 | PASS |
| max_order 1에서 그림자 ≥ 10 dB 어두움, 화소 각 10³ 이상 (REQ-041) | UF-08-38, 08-12, 12-04 | PASS |
| shadow = false면 ±3 dB (REQ-041) | UF-08-38(기존 IF-10 shadow 플래그) | PASS |
| CPU·GPU 기록, 메모리 ≤ 8 GB, slc ≤ 1e-4, 정답 지도 비트 동일 (REQ-042) | UF-09-08, 09-05, 12-04(CPU) | PASS |
| 정답 지도가 사슬과 독립(IF-10 import 금지), 대조 지표가 IF-12와 독립 (IF-12·IF-08 제약) | UF-12-01 ~ 12-04, 08-38 | PASS |

### P1-5 — 체적 산란(식생)과 수면 산란 (REQ-043 ~ REQ-049, 2026-12-17)

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| 두 래스터 PIL 비트 동일, 왼쪽 위 모서리 ± 1e-9°, 화소 크기, GEOREG0 분류별 화소 수 (REQ-043) | UF-11-08, 11-09 | PASS |
| 4 × 4 합성 래스터 분류 배정, nodata 화소의 기본 h_v (REQ-043) | UF-11-09, 03-27 | PASS |
| GEOREG0 분류별 지면 부산란체 비율(지형 메시 면적 기준) ±1 %p, metadata.scene_geo.land_cover (REQ-043) | UF-03-27, 11-07, 07-02 | PASS |
| 분류 파일 CRS, 수관 높이 격자 어긋남, 분류표에 없는 코드의 violated_rule (REQ-043) | UF-11-08, 11-07 | PASS |
| FOREST0 채널 σ⁰ ±0.5 dB, look 30° → 60° 경향 (REQ-044) | UF-03-25, 03-26, 03-04, 04-07, 04-17, 08-39, 08-12 | PASS |
| FOREST0·FOREST0B 차로 구한 τ² ±0.5 dB(체적 행 비트 동일) (REQ-044) | UF-03-05, 03-25, 04-17, 09-01, 08-39 | PASS |
| 체적 표적 config 오류 네 가지 (REQ-044) | UF-01-12, 03-25(density SceneError) | PASS |
| σ⁰_hv/σ⁰_vv −4.77 ± 0.3 dB, σ⁰_hh/σ⁰_vv 0 ± 0.3 dB, \|γ_hhvv\| 0.33 ± 0.05 (REQ-045) | UF-03-26, 08-30 | PASS |
| FOREST1 \|γ\| ±0.05, 위상 중심 높이 ±1 m (REQ-045) | UF-09-01(두 촬영이 같은 체적 행), 08-18, 08-24, 08-40 | PASS |
| 가우스 스펙트럼 Bragg 식 = SPM 가우스 식 1e-12 (REQ-046) | UF-03-14, 08-41 | PASS |
| WATER0 채널 σ⁰ ±0.5 dB, 풍상/측풍 비 ±0.3 dB, U10 경향 (REQ-046) | UF-03-24, 03-14, 03-17, 08-41, 08-12 | PASS |
| bragg config 오류 네 가지(실궤적 입사각 포함) (REQ-046) | UF-01-12, 01-08, 02-05 | PASS |
| 건물 뒤 완전 그림자 구역이 열린 구역보다 10 dB 이상 어두움, 구역 화소 ≥ 10² (REQ-047) | UF-10-04, 08-43 | PASS |
| shadow = false면 두 구역 ±3 dB (REQ-047) | UF-08-43(기존 IF-10 shadow 플래그) | PASS |
| 체적 표적 ↔ 다각형 대체 config의 등가 산란체 비트 동일 (REQ-047) | UF-03-05, 09-01, 10-09 | PASS |
| GEOREG0 허용 경고만, 부산란체 ≤ 10⁷, 정답 지도 일곱, 식생 비율 ±2 %p(같은 화소의 독립 조회 대비, Q-55 개정 2026-12-17) (REQ-048) | UF-09-05, 12-04, 12-05, 07-02, 07-04, 03-05 | PASS |
| 식생 화소 σ⁰ 평균이 예측 대비 ±1 dB, 화소 ≥ 10³ (REQ-048) | UF-08-42, 08-39, 12-05(분류 코드 지도) | PASS |
| land_cover를 뺀 config가 P1-4 기록과 SLC·정답 지도 다섯 비트 동일 (REQ-048) | UF-11-07, 12-04, 03-05(land_cover 없으면 경로 불변) | PASS |
| P1-5 키 없는 회귀 config의 raw·SLC·σ⁰·GEOREG0 정답 지도 해시 불변, CPU/GPU 등가, 성능 기록 (REQ-049) | UF-09-05, 04-15, 09-08과 개정 UF 25개(모두 P1-5 키가 없으면 경로 불변) | PASS |
| 독립 기준식이 IF-03 체적·Bragg 구현과 IF-04를 import하지 않음, IF-12는 IF-11 조회만 씀 (IF-08·IF-12 제약) | UF-08-39 ~ 08-43, 12-05 | PASS |

### P2-1 — 지구 곡률, 항공기 기동·난류 궤적, 자세와 안테나 지향 (REQ-050 ~ REQ-056, 2026-12-18)

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| ENU·ECEF·측지 npz의 표본점 1e-8 m·1e-9 m/s, 펄스 위치 1e-8 m·속도 1e-6 m/s, SLC ≤ 1e-5 (REQ-050) | UF-02-07, 02-03, 02-04, 02-06, 06-04(공유) | PASS |
| 50 Hz 자세 열을 펄스로 보간한 시선이 해석 자세 대비 1e-4 rad (REQ-050) | UF-02-10, 02-11 | PASS |
| 자세 열 둘, frame utm, h_m 없음, 롤 70°의 오류 (REQ-050) | UF-02-07, 01-13(npz 자세 열 확인), 02-10 | PASS |
| level 120 s의 높이 ±1 mm, 속도 1e-6, Vincenty 도착 방위 1e-6 rad, 2 km 접선 낙차 0.31 ± 0.01 m (REQ-051) | UF-02-08, 08-47 | PASS |
| 선회 반경 상대 1e-4, 롤 20°, 경계 위치 ≤ 1e-9 m (REQ-051) | UF-02-08 | PASS |
| 표본별 크랩 1e-9 rad, 측지선 이탈 ≤ 1 mm, climb 높이 변화율·피치, 경계 연속 (REQ-051) | UF-02-08, 08-47 | PASS |
| 항적 300°에서 선회할 때 요 연속, 끝 약 418.5° (REQ-051) | UF-02-08, 02-10, 07-04(출처 기준 요, CHAIN BREAK (3) 수정) | PASS |
| 경사 50°, 바람 45 m/s, γ 12°의 out_of_range와 외삽 거부 (REQ-051) | UF-01-02(스키마 범위), 01-13, 02-04 | PASS |
| 64 실현 스펙트럼 ±1 dB(0.05 ~ 5 Hz), 표준편차 ±5 % (REQ-052) | UF-02-09, 08-48, 09-01 | PASS |
| 같은 seed 비트 동일, seed만 바꾸면 다른 실현 (REQ-052) | UF-02-09, 09-01 | PASS |
| TURB0A 산출물: 위치 = 공칭 + 회전 편차 1e-9 m, 펄스 위치 = Hermite 1e-9 m, 펄스 자세 = SLERP 1e-9° (REQ-052) | UF-02-09, 02-04, 02-10, 07-04 | PASS |
| σ = 0 난류 블록이 블록 없음과 비트 동일 (REQ-052) | UF-02-09 | PASS |
| σ 12 m/s, L 5 m, T_ap 0.5 s의 out_of_range (REQ-052) | UF-01-02, 01-13 | PASS |
| 무작위 자세 10⁴의 축 ≤ 1e-12 rad, body_fixed 수평 자세 = 타원체 법선 A9 (REQ-053) | UF-02-11, 08-44 | PASS |
| ATT0·ATT0S 펄스 피크 ±0.2 dB, 안정화 대조 ≥ 1 dB (REQ-053) | UF-02-10, 02-11, 04-03, 04-14, 07-04, 08-44, 08-45, 08-49(contrast) | PASS |
| CRAB0·무풍 피크 ≤ 0.1 화소, IRW ±2 %, 세기 비 ±0.3 dB, 도플러 ±0.02 PRF, 균일 면 σ⁰ ±0.3 dB (REQ-053) | UF-02-12, 05-05, 05-07, 06-02, 08-06, 08-44, 08-46, 08-49 | PASS |
| CRAB0 부개구 둘의 피크 위치와 세기 비 (REQ-053) | UF-05-10, 01-04(ψ_c 상대 판정), 08-44(image_peak_pred_sub), 08-49(subapertures) | PASS |
| 펄스 범위를 옮긴 CRAB0만 APERTURE_TRUNCATED (REQ-053) | UF-05-08, 02-12, 01-03(기본 펄스 범위) | PASS |
| stabilized 출처 없음, s_m 50°, body_fixed + truth_maps, 지평선 위 빔의 오류 (REQ-053) | UF-01-13, 02-11 | PASS |
| 10⁴ 점의 측지 높이 ≤ 1e-6 m, 수평 좌표 불변 (REQ-054) | UF-03-28, 08-47 | PASS |
| 200 m 다각형·상자 건물의 기준점 높이, 법선 1e-9 rad, 꼭짓점 거리 1e-9 m (REQ-054) | UF-03-28 | PASS |
| CURV0 피크 ≤ 0.1 화소, 접평면 격자 대조 ≥ 4 m (REQ-054) | UF-03-28, 03-05, 05-04, 01-03, 02-05, 06-01, 08-47, 08-49 | PASS |
| earth_curvature "yes", 기준점 60 km의 오류 (REQ-054) | UF-01-02(type_mismatch), 01-13, 03-28 | PASS |
| TURB0 다섯 피크 ≤ 0.1 화소, IRW ±2 %, 거리 PSLR 이론값 ±0.3 dB·방위 PSLR LEVEL0-5 대비 ±0.3 dB(Q-60), LEVEL0-5 대비 세기 비 ±0.3 dB, 공칭 궤적 결상 대조 > 3 dB 하락 (REQ-055) | UF-01-03(격자 방위 범위를 덮는 펄스 기본값), 02-09, 02-04, 05-05, 05-07, 08-06, 08-44, 08-49, 대조는 02-06(같은 t_k의 공칭 PlatformState)·05-08 | PASS |
| TURB0A 피크 위치, TURB0 대비 세기 비 ±0.3 dB (REQ-055) | UF-02-09, 02-10, 02-11, 07-04, 08-44, 08-49 | PASS |
| 회귀 config의 raw·SLC·σ⁰·GEOREG0 정답 지도 해시 불변 (REQ-056) | UF-09-05, 09-01과 개정 UF 28개(모두 P2-1 키가 없으면 경로 불변) | PASS |
| ATT0·CRAB0·TURB0A·CURV0 CPU/GPU ≤ 1e-4, GPU 재실행 비트 동일, PlatformState 비트 동일 (REQ-056) | UF-04-15, 05-07, 02-06(백엔드 무관 생성) | PASS |
| p2_platform.json 항목과 메모리 ≤ 8 GB (REQ-056) | UF-09-08, 09-05 | PASS |
| 수신창 실패의 detail에 run.seed와 모자란 여유 (IF-01 제약, P21-D2) | UF-01-03 | PASS |
| metadata.platform, 모델 가정 P2-A1 ~ A8·A10, 스키마 선택 속성 (IF-07 제약) | UF-07-01, 07-02, 07-03 | PASS |
| flight_plan 정답 지도 track_dir = u_ref 수평 (IF-12 제약) | UF-12-04 | PASS |
| 독립 기준식이 IF-02 생성·축, UF-03-28, IF-04·IF-05를 import하지 않음 (IF-08 제약) | UF-08-44 ~ 08-49 | PASS |

### P2-2 — 대기 지연·감쇠와 stop-and-go 예산 (REQ-057 ~ REQ-061, 2026-12-21)

| 수락 항목 | 담당 UF | 상태 |
|---|---|---|
| 쌍 10⁴, (N_s, H) 두 조합, 평탄 높이의 ΔL이 독립 수치 적분 대비 max(0.1 mm, 10⁻⁵ΔL) (REQ-057) | UF-04-22, 04-23, 08-51 | PASS |
| 같은 표본, 곡률(측지 높이)의 ΔL이 타원체 직선 적분 대비 max(1 mm, 5·10⁻³ΔL) (REQ-057) | UF-04-22(UF-06-04 공유), 04-23, 08-47, 08-51 | PASS |
| ATM0 원점 표적의 펄스별 위상 이력 0.05 rad, metadata 기준점 ΔL 0.1 mm (REQ-057) | UF-04-14, 04-25, 07-02, 08-51, 08-52 | PASS |
| N_s −1, H_m 0, 대기 없이 보상 키의 오류 (REQ-057) | UF-01-02(범위), 01-14(conflicting_fields) | PASS |
| γ_gas가 독립 구현 대비 1 %, 독립 구현이 검증 예제 대비 상대 10⁻⁶ (REQ-058) | UF-04-18, 04-19, 08-50 | PASS |
| 강우 비감쇠가 독립 계산 대비 10⁻⁶ dB/km, 독립 계산이 검증 예제 P.838 16행 대비 상대 10⁻⁶ (REQ-058) | UF-04-20, 08-50 | PASS |
| 쌍 10⁴, ATM1 대기, 두 높이 정의의 다리 감쇠 0.001 dB (REQ-058) | UF-04-21, 04-22, 04-24, 08-51 | PASS |
| ATM1 네 채널 피크 세기 비 −(A_tx + A_rx) 0.05 dB, HV·VH는 A_H + A_V (REQ-058) | UF-04-14, 04-25(채널 다리), 08-52, 08-55 | PASS |
| 강우율 0, −1, 강우 높이 9000 m, height_m 없는 rain의 오류 (REQ-058) | UF-01-02 | PASS |
| ATM0·ATM0F 보상 true 피크 ≤ 0.1 화소 (REQ-059) | UF-04-05, 04-25, 05-07, 05-08, 08-55 | PASS |
| ATM0·ATM0F 보상 false 이동이 예측 대비 0.1 화소, ATM0 중앙 거리 이동 ≥ 5 화소 (REQ-059) | UF-08-52, 08-55, 01-03(수신창 먼 끝, P22-D4) | PASS |
| ATM1S 보상 true σ⁰가 대기 없는 실행 대비 ±0.05 dB (REQ-059) | UF-06-02, 04-25, 08-55 | PASS |
| ATM1S 보상 false σ⁰ 편향이 예측(화소별 −(A_tx + A_rx) 면 평균) ±0.05 dB (REQ-059) | UF-08-52, 08-55 | PASS |
| metadata.atmosphere 항목, P2-2 가정 문장, 대기 없는 실행에 키 없음 (REQ-059) | UF-07-01, 07-02, 07-03 | PASS |
| TURB0A·TURN0 잔류 ≤ π/8, 이동 ≤ 0.1 화소, approximation_budget.json 기록 (REQ-060) | UF-08-53, 08-04, 08-55 | PASS |
| TURN0 위상 차 최대가 해석 추정 ±20 % (REQ-060) | UF-08-53 | PASS |
| 광선 휨 차 ≤ 경사거리 화소 0.1, 닫힌 식 대 타원체 직선 차 기록 (REQ-060) | UF-08-54, 08-51 | PASS |
| 경사거리 이동의 지거리 투영 화소 환산(F-284) (REQ-060 제약) | UF-05-09, 08-04, 08-53 | PASS |
| 회귀 config의 raw·SLC·σ⁰·GEOREG0 정답 지도 해시 불변 (REQ-061) | UF-09-05와 개정 UF 18개(모두 대기 키가 없으면 경로 불변. UF-05-09는 지연 모델 선택을 기록과 비교) | PASS |
| 대기 장면 CPU/GPU ≤ 1e-4, ATM1S σ⁰ 0.01 dB, GPU 재실행 비트 동일 (REQ-061) | UF-04-15, 05-07, 06-02, 09-05 | PASS |
| p2_atmosphere.json 항목과 메모리 ≤ 8 GB (REQ-061) | UF-09-08, 09-04 | PASS |
| 수신창 먼 끝을 ΔL_max·1.01 늘림, 가까운 끝 그대로 (IF-01 제약, P22-D4) | UF-01-03, 01-04 | PASS |
| rain에 radar.polarization 필수, 높이 ≤ 100 km (IF-01 제약, P22-D6) | UF-01-14 | PASS |
| 채널 S_pq의 q 송신·p 수신 다리, 다리 기하(수신 위치 등속 외삽) (IF-04 제약, P22-D2·D6) | UF-04-25 | PASS |
| 게이트는 이득만, 열잡음에 감쇠 없음, 모든 행에 같은 식 (IF-04 제약) | UF-04-14, 04-11(변경 없음) | PASS |
| 기체 누적표 0 ~ 100 km 10 m, 표 오차 ≪ 0.001 dB (IF-04 제약, P22-D3) | UF-04-21, 04-24 | PASS |
| 독립 기준식이 사슬 대기 모듈·IF-04·IF-05·IF-06을 import하지 않음, 선 목록 두 옮김 대조 (IF-08 제약, P22-D8) | UF-08-50 ~ 08-55, 04-19 | PASS |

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

**P1-3 간선 (2026-12-05):**

| 간선 | 생산 출력 | 소비 입력 | 상태 |
|---|---|---|---|
| UF-01-03 → 03-07 | derived.density_cell_slant_m2 float64 | derived | OK |
| UF-01-03 → 05-08 / 05-11 | derived.subapertures tuple[SubapertureSpec] | subapertures | OK |
| UF-03-06 → 03-08 / 03-09 / 03-05 | FaceFrame | face / 패턴 법선 | OK |
| UF-03-07 → 03-08 / 03-03 | cell_area_m2 float64, density_rule | cell_area_m2 | OK |
| UF-03-08 / 03-03 → 03-09 | partial.sigma_m2 [N], partial.pos_m [N,3] | sigma_m2, pos_m | **FIXED** (분해 단계의 uv [N,2] 입력은 P0 형식 면이 내지 않음 → pos_m + FaceFrame으로 바꿈) |
| UF-03-08·09 / 03-02 → 03-10 | partial: Scatterers | partial | OK |
| UF-03-08·09·10 → 03-05 | partial: Scatterers | partials | OK |
| UF-03-05 → 03-11 | Scatterers | scatterers | OK |
| UF-09-01 → 03-11 | rng_epoch Generator | 같음 | OK |
| UF-05-03 → 05-11 | rc_up complex128 [k, N_up], up_axis | 같음 | OK |
| UF-05-10 → 05-11 | w float64 [k, n_pix] | 같음 | OK |
| UF-05-11 → 07-04 / 08-14 | slc_subaperture complex64 [L, Ny, Nx] | 배열 / looks | OK |
| UF-08-20 → 08-09 / 08-13 / 08-14 / 08-15 | mask bool [Ny, Nx] | mask | OK |
| UF-08-20 → 08-22 | h_m float64 [Ny, Nx] (마스크 안 1D로 추림) | h_m float64 [n] | OK |
| UF-08-18 → 08-22 | k_z_rad_per_m float64 | k_z_hint | OK |
| UF-08-23 → 08-13 | values complex128 [L, n] → 두 행 [n] | s1, s2 (1D, mask 전체 참, step (1,)) | OK |
| UF-08-16 / 17 / 19 / 21 → 08-12 | 예측·적합 값 | metrics.json 선택 키 | OK |
| UF-08-13 / 18 / 20 / 22 → 08-24 | CoherenceEstimate, 예측 dict, mask·h_m, slope | 같음 | OK |
| UF-01-05 → 07-02 | config_hash (새 키 없으면 P0와 같음) | 같음 | OK |

**P1-2 간선 (2026-12-07):**

| 간선 | 생산 출력 | 소비 입력 | 상태 |
|---|---|---|---|
| UF-03-06 → 01-08 | FaceFrame(origin, normal, u, v, uv_m) | face | OK |
| UF-01-03(공칭 궤적) / IF-02 pos_m → 01-08 | pos_m float64 [K,3] | pos_m | OK |
| UF-01-08 → 01-03 → 01-04 | (θ_min, θ_max) \| None → derived.face_incidence_rad dict | derived | OK |
| UF-01-08 → 02-05 | 실궤적 θ_loc 범위 | 재판정 | OK |
| UF-03-12 → 03-14 / 03-04 / 07-02 | MaterialRecord | material | OK |
| UF-03-13 → 03-14 | R_h, R_v complex128 [n] | Fresnel 항 | OK |
| UF-03-14 → 03-17 | σ⁰ ×3 float64 [n], u_hh·u_vv·ρ complex128 [n] | 국부 성분 | OK |
| UF-03-15 → 03-17 | θ_loc, β float64 [n], front bool [n] | 같음 | OK |
| UF-09-01 → 03-05 → 03-16 | rng_pol Generator | rng_pol | OK |
| UF-03-16 → 03-05 → Scatterers | pol_phase_rad float64 [N,2] | Scatterers.pol_phase_rad | OK |
| UF-03-17 → 03-04 | 본체 함수 | ChannelPattern.evaluate_complex | OK |
| Scatterers → 04-07 | pol_phase_rad 청크 [n_c,2], phase0_rad [n_c] | 같음 | OK |
| ChannelPattern → 04-07 | (sigma_eff, phase) [n] | [k, n_c]로 되돌림(기존 evaluate 호출과 같은 펼침·브로드캐스트 규칙) | OK |
| UF-04-07 → 04-14 | phase_rad float64 [k, n_c] | PulseContributions.phase0_rad [m](선택 쌍) | OK |
| UF-03-18 → 03-02 / 03-05 | S complex128 [2,2], gain, phase_shift | TargetRecord, 최종 점 σ·phase0 | **FIXED** (분해 단계는 UF-03-02에서 σ·phase0를 정했으나, UF-03-10 미세 군집이 미세점 위상을 새로 뽑아 기본 위상을 대체하므로 채널 위상이 사라짐 → 출력을 gain·phase_shift로 바꾸고 적용을 UF-03-05의 미세 군집 뒤로 옮김) |
| UF-09-01 → 04-11 | 채널별 rng_noise | rng_noise | OK |
| UF-08-25 → 08-26 / 08-27 | eps complex128 \| "pec" | eps | OK |
| UF-08-26 → 08-27 | σ⁰ ×3, ρ [n] | 국부 공분산 | OK |
| UF-08-20 → 08-30 | mask, h_m [Ny,Nx] | 독립 셀 위치 cells_m [n,3](격자 x·y + h) | OK |
| UF-08-05 → 08-30 | 보간 칩 complex128 | 채널 피크 복소값 | OK |
| UF-08-13 → 08-30 | CoherenceEstimate | copol·cross·noise 상관 | OK |
| UF-08-27 / 28 / 29 → 08-30 | 예측 dict, θ̂_or, Pauli [n] | pol_metrics.json | OK |
| UF-08-25 ~ 27 → 08-12 | σ⁰ 예측 | predicted_sigma0_db·predicted_beta0_db | OK |
| UF-03-12·03-18 → 07-02 | MaterialRecord, S | scene_truth TargetRecord | OK |
| UF-01-09 → 01-03 / 03-20 | MeshSource | derived.meshes / sources | OK |
| UF-01-03 → 01-10 | meshes, mesh_face_incidence_rad | 같음 | OK |
| UF-03-19 → 03-20 / 03-05 | list[FacePolygon] | faces / 다각형별 표본화 | OK |
| UF-03-08 → 03-05 | ear-clip 삼각형 번호 int32 [N] | poly_tri_map 색인 | **FIXED** (기존 UF-03-08이 번호를 돌려주지 않았음) |
| UF-03-20 → 03-05 / 10-02 | SceneMesh, poly_tri_map | 같음 | OK |
| UF-03-21 → 03-05 | partial Scatterers + tri_id | partials | OK |
| UF-03-05 → 10-10 | (Scatterers, SceneMesh) | scatterers, scene_mesh | OK |
| UF-10-01 → 10-04 / 10-09 / 10-10 | BlockPlan | 같음 | OK |
| UF-10-02 → 10-03 | BVH | 같음 | OK |
| UF-10-03 → 10-04 / 10-07 / 10-09 | hit_tri int32 [n], t float64 [n] | 교차 판정 | OK |
| UF-10-06 → 10-07 | RayTubes(dirs, cross, tube_id) | tubes | OK |
| UF-03-22 → 10-07 / 10-09 | gamma_s·gamma_p, k_out, 기준 벡터 | 반사장 갱신 | OK |
| UF-10-07 → 10-08 | Interactions(e_refl [m,3,2], path_m, cross) | hits | **FIXED** (분해의 [2,2] 누적 행렬로는 관 발자국과 벡터 기준을 낼 수 없었음) |
| UF-10-05 → 10-08 / 10-09 | p_eq float64 [n,3] | pos_m | OK |
| UF-10-08 → 10-11 → 10-10 | EquivalentScatterers kind 0 | 같음 | OK |
| UF-03-23 → 10-09 | f complex128 [n,2,2] + 기준 벡터 | 쌍정 진폭 | OK |
| UF-10-09 → 10-10 | EquivalentScatterers kind 1, families | 같음 | OK |
| UF-10-04 → 10-10 | VisibilityMask, grazing | Illumination, 경고 | OK |
| UF-10-10 → 04-07 / 04-14 / 04-15 | Illumination(row_blocks [N,2]) | 행별 계수 | **FIXED** (블록 하나짜리 row_block으로는 펄스 단위 실행의 행 수를 줄일 수 없었음) |
| UF-10-10 → 07-02 | RaytracingSummary | metadata.raytracing | OK |
| UF-07-02 → 08-34 / 08-12 | metadata.raytracing | block_center_pulses, families | OK |
| UF-08-25 / 08-26 → 08-34 | eps, 프레넬 | Γ | OK |
| UF-08-33 → 08-34 | f [n,2,2] | 가족 예측 | OK |
| UF-08-31 → 08-32 | dark_m, layover_m | 같음 | OK |
| UF-08-35 → 08-30 | line_pixels bool [Ny,Nx] | 채널 비·위상 영역 | OK |
| UF-08-32 / 08-35 → 08-37 | 위치 m | 셀 단위 차 | OK |
| UF-08-37 → 09-08 | diff_energy_db | block_vs_pulse_diff_db | OK |
| UF-11-01 → 11-04 | GeoRaster | 같음 | OK |
| UF-11-02 → 11-05 / 11-06 | GeoBuildingRow, crs | 같음 | OK |
| UF-11-03 → 11-04 / 11-06 | 측지 φ·λ float64 [n] | UF-06-04 입력 (lat, lon, h) | OK |
| UF-11-04 → 11-06 | terrain MeshSource | 지형 높이 보간 | **FIXED** (11-06이 삼각형 배열 [T, 3, 3]을 받는다고 적어 MeshSource와 달랐음. MeshSource로 통일) |
| UF-11-06 → 11-04 (지형 확장) | 포함 건물 윤곽 float64 [n, 2] | cover_xy | OK |
| UF-11-05 → 11-06 | height_m, height_source, levels, reason | 같음 | OK |
| UF-11-07 → 01-03 / 01-11 | GeoScene | derived.geo_scene | OK |
| UF-11-07 → 03-05 / 03-20 / 03-21 | GeoScene.buildings(dict), terrain(MeshSource), footprints_xy | building 표적, mesh 표적, exclude_xy | OK |
| UF-11-07 → 07-02 | GeoScene.source·region·terrain_info·records | metadata.scene_geo | OK |
| UF-11-07 → 12-04 | GeoScene | 지형 삼각형(vertices[triangles]), 각기둥, records | OK |
| UF-12-01 / 12-02 / 12-03 → 12-04 | point·n_points, blocked, layover·material_building | 같음 | OK |
| UF-12-04 → 07-02 / 07-04 | TruthMaps | metadata.truth_maps, 배열 다섯 | OK |
| UF-09-05 → 12-04 | PlatformState 처리 개구 중심 펄스 pos·vel | track_origin_m, track_dir | OK |
| UF-07-04 → 08-38 | 정답 지도 산출물 배열 | 같음(산출물로만 읽음) | OK |
| UF-11-08 → 11-07 | LandCover | GeoScene.land_cover | OK |
| UF-11-07 → 01-12 | GeoScene.land_cover.codes_in_region | water·volume 분류의 polarization 판정 | OK |
| UF-11-09 → 03-27 / 12-05 | codes uint8 [n], canopy_h_m float64 [n], source int8 [n] | 같음 | OK |
| UF-03-27 → 03-25 | h_v 함수, keep 함수, ground_z 함수 | 같음 | OK |
| UF-03-25 / 03-27 → 03-05 | partial Scatterers, dipole_u float64 [m,3], CanopyRows | Scatterers.volume_rows·dipole_u·canopy | OK |
| UF-09-01 → 03-05 / 03-25 | rng_volume Generator | 같음 | OK |
| UF-03-26 → 03-04 | m float64 [n] | VolumePattern.evaluate_complex | OK |
| UF-03-05 → 04-07 | Scatterers.canopy, dipole_u, volume_rows | 행별 감쇠·패턴 평가 | OK |
| UF-04-07 → 04-17 | depth·normal·kappa [n], los [n,3](그 펄스) | 같음 | OK |
| UF-03-24 → 03-14 | psi float64 [n] at (K_B, φ_w) | bragg σ⁰ | OK |
| UF-03-17 → 03-14 | phi_w float64 [n] | 선택 입력 | OK |
| UF-03-05 → 10-04 / 10-09 | Scatterers.volume_rows | 가시성 판정 / 혼합 경로 후보 제외 | OK |
| UF-12-05 → 12-04 → 07-04 | material, canopy_height_m, land_cover_code | TruthMaps → 배열 일곱 | **FIXED** (UF-08-42가 분류별 κ·γ⁰_v를 고르려면 화소의 분류가 필요한데 정답 지도에 없었음. truth_land_cover_code를 더함) |
| UF-07-04 → 08-42 | 정답 지도 산출물 일곱 | 같음(산출물로만 읽음) | OK |
| UF-08-39 → 08-42 | sigma0_img, tau2 | 화소별 예측 | OK |
| UF-08-40 → 08-18 / 08-24 | gamma complex128, phase_center_height_m | predicted.volume, predicted.phase_center_height_m | OK |

**P2-1 간선 (2026-12-18):**

| 간선 | 생산 출력 | 소비 입력 | 상태 |
|---|---|---|---|
| UF-09-01 → 01-03 → 02-09 | make_turbulence_rng(run.seed) → Generator | rng | OK |
| UF-02-08 → 02-09 | nominal StateVectors(자세 포함), segments, crab_rad [M] | 같음 | OK |
| UF-02-09 → 01-03 | FlightStates | derived.flight_states | OK |
| UF-01-03 → 01-13 | derived.flight_states.crab_rad, earth_curvature | 크랩·곡률 판정 | OK |
| UF-01-03 → 01-04 | 생성 궤적 기하(R_min, R_max, 속도) | PRF·단일 PRI 규칙 | OK |
| UF-02-12 → 01-03 | u_ref, BeamCentre(격자 중심) | t0·n_pulses 기본값 | OK |
| UF-02-07 → 02-03 → 02-04 | StateVectors(E, attitude_rad, frame_in) | 같음 | OK |
| UF-02-09 → 02-04 / 02-10 (UF-02-06 경유) | FlightStates.states(위치·속도·자세, 생성 표본율) | 같음 | OK |
| UF-02-10 → 02-11 | attitude_k float64 [K,3] | 같음 | OK |
| UF-02-11 → 02-06 → 04-03 / 04-15 / 06-02 | antenna_axes [K,3,3] | 선택 입력 antenna_axes | OK |
| UF-02-06 → 02-12 | along_axes [K,3](antenna_axes[:, 0] 또는 v/\|v\|) | 같음 | **FIXED** (입력을 [K,3,3] 축으로 받아 flight_plan + velocity에서 부를 수 없었음) |
| UF-02-12 → 05-05 (05-07·06-02 경유) | u_ref [3], BeamCentre.squint_rad [P] | u_ref, psi_c [n_pix] | **FIXED** (ψ_c를 IF 목록은 점으로 가는 시선, 가정 문서는 보어사이트로 정의. 점으로 가는 시선과 u = 0 선형 보간으로 통일) |
| UF-02-12 → 05-08 | psi_first_rad, psi_last_rad [P] | 덮임 비율 | OK |
| UF-03-28 → 03-05 / 05-04 / 01-03 / 02-05 | 옮긴 표적 dict 목록, points float64 [P,3] | 같음 | OK |
| UF-02-10 → 07-04 | attitude_k(출처 기준 연속 요) | platform_attitude_deg | **FIXED** (두 자세 산출물의 요 기준이 달라 360° 어긋날 수 있었음. 궤적 출처 첫 표본 기준을 공유) |
| UF-02-09 → 07-04 | FlightStates | platform_flight 배열 일곱 | OK |
| UF-07-04 → 08-44 | platform_attitude_deg float64 [K,3] | attitude_deg | **FIXED** (CRAB0·TURB0·TURB0A가 이 산출물을 요청하지 않았음. 수락 장면 products에 더함) |
| UF-07-02 → 08-49 / 08-06 | metadata.platform | 지표 선택, ψ_c 절단 축 | OK |
| UF-08-44 / 08-45 / 08-46 / 08-47 / 08-48 → 08-49 | 예측·측정 | p21 블록 | OK |

**P2-2 간선 (2026-12-21):**

| 간선 | 생산 출력 | 소비 입력 | 상태 |
|---|---|---|---|
| UF-01-02 → 01-14 | 정규화본 scene.atmosphere.*, processing.atmosphere_compensation | 같음 | OK |
| UF-01-03 → 01-14 | 수신창 경계 점 [P,3], 궤적 안테나 위치 [M,3] | 높이 범위 판정 | OK |
| UF-04-18 → 04-21 → 04-19 | T, P(전체), e → p_dry = P − e | p_dry_hPa, e_hPa, T_K | OK |
| UF-04-19 · 04-20 → 04-21 | γ_o·γ_w dB/km, k·α | 누적표, 강우 계수 | OK |
| UF-04-21 → 01-03 | AtmosphereModel | derived.atmosphere | OK |
| UF-04-22 → 04-23 · 04-24 · 04-25 | h_m [n], up [n,3] | 다리 끝 높이, 앙각 분자 | OK |
| UF-04-23 · 04-24 → 04-25 | ΔL [k,n_c], A [k,n_c] | 다리 합 | OK |
| UF-04-04 · 04-05 → 04-25 | R_m [k,n_c], τ0 진공 [k,n_c] | R_tx_m, tau_vac_s | **FIXED** (UF-04-05는 R_tx를 내지 않음. R_tx를 선택 입력으로 두고 없으면 \|p_k − x\|로 구함) |
| UF-04-25 → 04-14 | LegAtmosphere | tau0_s += Δτ, amp_sqrt_w ×= amp_factor | OK |
| UF-04-25 → 04-05 → 05-07 | τ0 + Δτ(보상 true) | BP 위상·보간 시각 | OK |
| UF-05-08 → 05-07 | 화소 높이 [n_pix], 상향 [n_pix,3] | 선택 입력 | OK |
| UF-04-25 → 06-02 | amp_factor² [k, n_tie] | K_g 펄스 항 계수 | OK |
| UF-04-25 · 05-05 → 07-02 | 진단 excess_path_m·attenuation_db, 창 가중 중심 펄스 | metadata.atmosphere.reference | OK |
| UF-07-02 → 08-52 · 08-55 | metadata.atmosphere(params, compensation), 펄스 위치·속도, grid | 예측 입력 | OK |
| UF-08-47 · 08-50 → 08-51 → 08-52 · 08-54 | 타원체 높이, γ, ΔL·A | 예측·예산 | OK |
| UF-02-09(FlightStates) · 07-04(platform_flight) → 08-53 | 생성 표본 t·pos·vel | samples | **FIXED** (처리 개구 마스크의 생산자가 없었음. 마스크가 없으면 UF-08-53이 u_ref ⟂ 면 사각으로 만듦) |
| UF-08-52 · 08-53 · 08-54 → 08-55 → 08-12 | 예측·예산 행 | metrics.atmosphere, budget p22 | OK |

**IF 간 공유 UF (복제 금지):**

| UF | 공유 위치 | 사유 |
|---|---|---|
| UF-04-03 | IF-05 UF-05-05 (u_along) | 결상 가중이 합성과 같은 안테나 좌표계를 써야 함 |
| UF-04-05 | IF-05 UF-05-07, 05-09 | 지연 함수 하나를 공유하고 모델만 인자로 바꿈 |
| UF-04-06, 04-08 | IF-06 UF-06-02 (단위 σ 수신전력 P_k) | 보정 지도가 합성과 같은 이득식을 써야 함 |
| UF-05-01 | IF-04 UF-04-10, 04-11 (fast 모드 윈도우·잡음 필터) | fast·truth가 같은 윈도우 정의를 써야 함 |
| UF-05-05 | IF-06 UF-06-02 | 보정 지도가 결상과 같은 방위 가중을 써야 함 |
| UF-05-05 | IF-05 UF-05-10 (ψ 정의) | 부개구 가중이 전체 개구와 같은 사각 정의를 써야 부개구 상관 예측과 맞음 |
| UF-05-07 | IF-05 UF-05-11 (BP 식) | 부개구 영상이 전체 개구와 같은 보간·위상 보상을 써야 함 |
| UF-03-03 | IF-03 P0 형식 면(텍스처·미세 군집 포함) | P0 표본기를 그대로 써야 회귀 비트 동일이 유지됨 |
| UF-01-08 | IF-01 UF-01-03(공칭 궤적), IF-02 UF-02-05(실궤적) | θ_loc 유효 범위 판정이 두 IF에서 같은 식이어야 함(P12-D6) |
| UF-03-06 | IF-01 UF-01-03, IF-02 UF-02-05 (FaceFrame) | 입사각 범위가 장면 구성과 같은 면 정의를 써야 함. 궤적과 무관한 함수라 IF-02 ‖ IF-03 병렬 실행에 지장 없음 |
| UF-03-17 | IF-04 UF-04-07(ChannelPattern.evaluate_complex), UF-04-15(GPU는 같은 식을 장치로 옮기고 REQ-023 등가로 묶음) | 채널 진폭 식이 하나여야 CPU·GPU·합성 방식 간 결과가 같음 |
| UF-03-13 | IF-10 UF-10-07·10-09(UF-03-22를 거쳐) | 결맞음 반사와 거친 면 산란이 같은 프레넬 식을 써야 함 |
| UF-03-17 | IF-10 UF-10-09(Oh·sigma0_db의 단상 근사) | 혼합 경로의 단상 값이 단일 산란과 같은 식이어야 함 |
| UF-10-03 | IF-10 안의 가시성·사슬·혼합 경로 | 교차 판정이 하나여야 그림자와 경로가 서로 어긋나지 않음 |
| UF-06-04 | IF-11 UF-11-03 ~ 11-06(측지 ↔ ENU) | 장면 좌표와 metadata 지오코딩(IF-06)이 같은 원점·같은 식이어야 함(P14-D3) |
| UF-12-02 | IF-12 UF-12-03 ~ 12-04 | 그림자와 layover 가림이 같은 판정을 써야 정답 지도끼리 어긋나지 않음 |
| UF-11-09 | IF-03 UF-03-27, IF-12 UF-12-05 | 장면의 분류와 정답 지도의 분류가 같은 조회여야 함(P15-D5). 자료 판독이라 정답의 독립성을 해치지 않음 |
| UF-03-26 | IF-04 UF-04-07(VolumePattern), UF-04-15(GPU는 같은 식을 장치로 옮기고 REQ-049 등가로 묶음) | 체적 채널 계수 식이 하나여야 CPU·GPU 결과가 같음 |
| UF-04-17 | IF-04 UF-04-07(CPU), UF-04-15(GPU) | 감쇠 식이 하나여야 CPU·GPU 결과가 같음 |
| UF-02-12 | IF-01 UF-01-03, IF-02 UF-02-06, IF-05 UF-05-07, IF-06 UF-06-02 | 펄스 기본값·처리 개구·보정 창이 같은 빔 중심 정의여야 함(P21-D4) |
| UF-03-28 | IF-01 UF-01-03·01-13, IF-02 UF-02-05, IF-03 UF-03-05, IF-05 UF-05-04 | 수신창 판정·장면·격자가 같은 곡률 변환이어야 함(P21-D7) |
| UF-02-11(PlatformState.antenna_axes) | IF-04 UF-04-03·04-15, IF-06 UF-06-02 | 합성과 보정이 같은 지향을 써야 함(P21-D3) |
| UF-02-08·02-09 | IF-01 UF-01-03 | 생성은 검증 중 한 번이고 IF-02는 보간만 함(P21-D2) |
| UF-06-04 | IF-02 UF-02-07·02-11, IF-03 UF-03-28, IF-06 UF-06-01 | 측지 변환이 하나여야 입력·장면·보정의 좌표가 같음 |
| UF-04-21 | IF-01 UF-01-03 | 모델은 config와 f_c만의 함수라 검증 중 한 번 만들고 소비 IF가 같은 표를 씀(P22-D1) |
| UF-04-22 ~ 04-25 | IF-04 UF-04-14·04-15, IF-05 UF-04-05·05-07·05-08, IF-06 UF-06-02, IF-07 UF-07-02 | raw와 보상이 같은 모델·같은 식이어야 함(P2-A17, P22-D1·D5) |
| UF-06-04 | IF-04 UF-04-22 | 대기 높이의 측지 변환이 장면·보정과 같아야 함 |
| UF-05-05 | IF-07 UF-07-02(기준 펄스) | metadata 기준점의 처리 개구 중심이 결상 창과 같아야 함 |

## 3. 중복 책임 검사

| 후보 | 판정 | 사유 |
|---|---|---|
| UF-04-05(결상 사슬 지연) ↔ UF-08-04(기준 지연) | INTENTIONAL | REQ-022 예산은 사슬과 독립인 구현으로 검증해야 함 |
| UF-05-01(윈도우) ↔ UF-08-01(이론 PSF 윈도우) | INTENTIONAL | 이론값이 사슬 윈도우 구현의 오류를 공유하지 않도록 함 |
| UF-06-02(보정 지도) ↔ UF-08-03(NESZ 예측) | INTENTIONAL | REQ-021의 독립 예측 요건, 서로 다른 식(Parseval vs 고전 stripmap 식) |
| UF-05-07(BP) ↔ UF-08-02(직접 BP 기준) | INTENTIONAL | 보간 없는 기준으로 보간 오차를 판정(REQ-006) |
| UF-01-04 ↔ UF-02-05(같은 규칙 이름) | NOT REDUNDANT | 공칭 기하 1차 판정과 실궤적 재판정, 입력이 다름 |
| UF-04-09 ↔ UF-04-15 | NOT REDUNDANT | 같은 플러그인 계약의 기준 방식과 기본 방식, 적합성 시험으로 묶음 |
| UF-03-08(3D 면 표본) ↔ UF-03-03(P0 표본) | NOT REDUNDANT | 3D 면과 P0 형식 면의 입력이 다름. P0 표본기를 고치면 회귀 해시가 깨지므로 따로 둠 |
| UF-05-10(부개구 가중) ↔ UF-08-16(부개구 상관 예측) | INTENTIONAL | 예측이 결상 가중 구현의 오류를 공유하지 않도록 함(REQ-015) |
| UF-03-06(FaceFrame) ↔ UF-08-20(면 투영) | INTENTIONAL | 면 방사량·위상 기울기 판정이 장면 구성 코드와 독립이어야 함(REQ-014, REQ-017) |
| UF-08-13(상관) ↔ UF-08-09(분포면 통계) | NOT REDUNDANT | 두 영상의 복소 상관과 한 영상의 강도 통계, 출력이 다름 |
| UF-03-12(유전율) ↔ UF-08-25(기준 유전율) | INTENTIONAL | 계수표 옮김 오류를 잡으려면 원문에서 따로 옮긴 독립 구현이 필요함(REQ-026, P12-D8) |
| UF-03-13·03-14(프레넬·산란 모델) ↔ UF-08-26 | INTENTIONAL | σ⁰ 예측이 사슬 식 구현의 오류를 공유하지 않도록 함(REQ-027) |
| UF-03-15·03-17(기준 회전) ↔ UF-08-27(회전·경사 두 경로) | INTENTIONAL | 방위각 예측은 Lee 경사식으로, 채널 σ⁰는 따로 구현한 기저 변환으로 냄(REQ-030) |
| UF-04-15 GPU 채널 식 ↔ UF-03-13 ~ 03-17 | NOT REDUNDANT | 같은 식의 장치 이식. 채널마다 CPU 기준과 REQ-023 등가 시험으로 묶음 |
| UF-08-27 Lee 경로 ↔ UF-08-28(추정량) | NOT REDUNDANT | 하나는 기하 예측, 하나는 영상 측정. 수락 판정이 둘을 비교함 |
| UF-08-29(Pauli) ↔ UF-08-28(원편파) | NOT REDUNDANT | 같은 입력에서 서로 다른 분해 지표를 냄 |
| UF-03-23(쌍정 SPM 닫힌 식) ↔ UF-08-33(쌍정 SPM 선형계 풀이) | INTENTIONAL | 가족별 Σ\|a\|² 판정이 사슬 식의 옮김 오류를 공유하지 않도록 다른 방법으로 구함(REQ-034) |
| UF-03-22·10-09(반사·혼합 경로) ↔ UF-08-34(이중 반사 예측) | INTENTIONAL | 선 에너지·편파 예측이 광선 추적과 독립이어야 함(REQ-034) |
| UF-03-01(정준 RCS) ↔ UF-08-36(메시 정준 예측) | INTENTIONAL | 메시 표적의 예측이 사슬 모듈을 import하지 않아야 함(REQ-033) |
| UF-01-04 ↔ UF-01-10(config 규칙) | NOT REDUNDANT | 하나는 기존 키, 하나는 메시·raytracing 키. P1-2 유효 범위 함수는 공유 |
| UF-03-08 ↔ UF-03-21(표본화) | NOT REDUNDANT | 다각형 단위와 삼각형 단위. 다각형 경로를 유지해야 P1-3 면과 비트 동일(REQ-031) |
| UF-10-08 ↔ UF-10-11 | NOT REDUNDANT | 관 하나의 진폭 계산과 관들의 합치기 |
| UF-10-03·10-04(사슬 가림) ↔ UF-12-02(정답 가림) | INTENTIONAL | 정답이 사슬의 교차 구현 오류를 공유하지 않아야 모의 영상을 판정할 수 있음(REQ-040, P14-D4) |
| UF-01-09(메시 파일) ↔ UF-11-01·11-02(지리 파일) | NOT REDUNDANT | 형식(OBJ·STL과 GeoTIFF·GeoPackage)과 좌표 처리가 다름 |
| UF-03-19(건물 다각형) ↔ UF-11-06(건물 각기둥) | NOT REDUNDANT | 11-06은 지리 윤곽을 building 표적으로 만들고, 그 표적을 다각형으로 바꾸는 일은 03-19가 그대로 함 |
| UF-08-32(그림자 단면 측정) ↔ UF-08-38(정답 대조) | NOT REDUNDANT | 하나는 상자 건물의 해석 구간 대비 측정, 하나는 정답 지도 마스크의 평균 비교 |
| UF-03-24(스펙트럼) ↔ UF-08-41(독립 스펙트럼) | INTENTIONAL | 상수 옮김 오류를 잡으려면 원문에서 따로 옮긴 독립 구현이 필요함(REQ-046, P15-D8) |
| UF-03-25·04-17(체적 행·감쇠) ↔ UF-08-39(체적 예측) | INTENTIONAL | σ⁰ 예측이 사슬의 표본화·감쇠 구현 오류를 공유하지 않도록 함(REQ-044) |
| UF-11-09(토지 피복 조회) ↔ UF-11-01 ~ 11-07 | NOT REDUNDANT | 지형·건물 판독과 분류 조회는 자료와 출력이 다름 |
| UF-01-12 ↔ UF-01-04·01-10·01-11(config 규칙) | NOT REDUNDANT | P1-5 키 전용 규칙. 겹침 판정(polygons_overlap)과 입사각 범위 함수는 공유 |
| UF-08-43(체적 그림자 구역) ↔ UF-08-32(그림자 단면) | NOT REDUNDANT | 하나는 체적 높이를 고려한 완전 그림자 구역의 평균, 하나는 지면 그림자 경계의 위치 |
| UF-08-42(식생 대조) ↔ UF-08-38(그림자 대조) | NOT REDUNDANT | 판정 화소와 예측이 다름. 부엽 누설 식은 공유 |
| UF-02-11(안테나 축) ↔ UF-08-44(독립 지향) | INTENTIONAL | 지향 예측이 사슬 회전식 구현의 오류를 공유하지 않도록 함(REQ-053) |
| UF-06-04·02-07·03-28(측지) ↔ UF-08-47 | INTENTIONAL | 측지 대조가 사슬 변환과 다른 식이어야 함(REQ-050·051·054) |
| UF-02-09(난류 생성) ↔ UF-08-48(해석 기준) | INTENTIONAL | 같은 원문 식을 따로 옮겨 상수 옮김 오류를 잡음(REQ-052, P21-D10) |
| UF-02-12(빔 중심) ↔ UF-08-44(창 예측) | INTENTIONAL | 처리 개구 중심 규칙을 따로 구현해 세기 비 예측이 사슬과 독립(REQ-053·055) |
| UF-01-03(펄스 기본값) ↔ UF-05-08(덮임 경고) | NOT REDUNDANT | 하나는 펄스 범위를 정하고 하나는 결상 때 화소별 덮임을 확인함 |
| UF-01-13 ↔ UF-01-04·01-12(config 규칙) | NOT REDUNDANT | P2-1 키 전용 규칙. 부개구 판정 식은 UF-01-04 그대로 |
| UF-02-04(Hermite) ↔ UF-02-10(SLERP) | NOT REDUNDANT | 위치·속도 보간과 자세 보간, 입력·식이 다름 |
| UF-04-18 ~ 04-20(ITU-R 식) ↔ UF-08-50 | INTENTIONAL | 선 목록·상수 옮김 오류를 잡으려면 다른 추출 경로의 독립 구현이 필요함(REQ-058, P22-D8) |
| UF-04-23 · 04-24(닫힌 식·누적표) ↔ UF-08-51(수치 적분) | INTENTIONAL | 닫힌 식과 표 보간이 맞는지는 다른 적분 방법으로만 판정됨(REQ-057·REQ-058) |
| UF-04-23(닫힌 식) ↔ UF-08-54(예산 안 닫힌 식) | INTENTIONAL | 예산이 사슬 식의 구현 오류를 공유하지 않도록 함(REQ-060) |
| UF-05-09 ↔ UF-08-04 ↔ UF-08-53(stop-and-go 예산) | NOT REDUNDANT | 하나는 격자 다섯 점의 지연 모델 선택, 하나는 극한 조건의 기준 예산, 하나는 생성 궤적의 가속도 예산 |
| UF-01-14 ↔ UF-01-02 · 01-04(config 규칙) | NOT REDUNDANT | 범위는 스키마(UF-01-02), 조합·높이는 UF-01-14, 단일 PRI는 UF-01-04 |
| UF-04-05(atmosphere 인자) ↔ UF-04-14(기여) | NOT REDUNDANT | 둘 다 UF-04-25를 부르므로 대기 식은 하나 |
| UF-08-52(대기 효과 예측) ↔ UF-08-44(지향 예측) | NOT REDUNDANT | 하나는 지연·감쇠에 따른 이동·세기, 하나는 지향에 따른 이득 |

REDUNDANT 판정은 0건입니다(P1-3 후보 4건, P1-2 후보 6건, P1-1 후보 6건, P1-4 후보 4건, P1-5 후보 6건, P2-1 후보 7건, P2-2 후보 7건 포함).

## 4. Gate G2 판정

- UNCOVERED: 0건
- REDUNDANT: 0건 (의도적 독립 중복 22건은 사유 기록: P0 4건, P1-3 2건, P1-2 3건, P1-1 3건, P1-4 1건, P1-5 2건, P2-1 4건, P2-2 3건)
- CHAIN BREAK: 16건 발견, 16건 수정(P2-2 UF-04-05 → 04-25 송신 다리 길이, UF-08-53 처리 개구 마스크, P2-1 UF-02-12 → 05-05 ψ_c 정의, UF-07-04 → 08-44 펄스 자세 산출물, UF-02-10 → 07-04 요 기준, UF-02-06 → 02-12 길이 축 입력, P1-5 UF-12-05 → 08-42 분류 코드 지도, P1-4 UF-11-04 → 11-06 지형 입력형, UF-04-04 forward 출력, UF-04-06 G0 출력, Q-14 반영 후 정합 기준을 S·H_rx로 통일, P1-3 UF-03-09 입력을 uv에서 pos_m + FaceFrame으로, P1-2 UF-03-18 출력을 gain·phase_shift로 바꾸고 적용을 미세 군집 뒤로, P1-1 UF-03-08 삼각형 번호 출력·UF-10-07 반사장 벡터 출력·Illumination 블록 구간)
- Verification Owner: `if_decomposition.md`와 188개 모두 일치(P2-2 15개 포함, 2026-12-21 재실행: UF-local 161, guard-rail+chain 17, IF-acceptance 10. 2026-12-18 P2-1 때는 UF-local 148, guard-rail+chain 15, IF-acceptance 10. `evidence_pack/validation/check_ownership.py` mismatches 0. P0부터 있던 UF-06-02 차이는 2026-12-16 3-Gate에서 고침, P1-5 14개 모두 일치).
- `validate_uf_design.py`: 통과(188 UF blocks, 2026-12-21)
- **Gate G2: PASS.** 구현(`uf-implementor`)에 들어갈 수 있습니다. REQ-024 시간 상한은 Q-06 기준 장면에서 UF-09-06이 판정합니다(2026-12-03). P1-3 UF 20개와 개정 12개도 PASS입니다(2026-12-05). 이 UF들의 시험은 아직 없으므로 구현 단계에서 먼저 써서 실패를 확인합니다. P1-2 UF 14개와 개정 19개(UF-04-11은 무변경 주석)도 PASS입니다(2026-12-07, 독립 감사 반영 2026-12-08: review_docs/261208_fresh_eyes_audit.md). 단, 유전율 UF(UF-03-12, UF-08-25)의 계수는 원문에서 옮긴 값만 쓰고 원문 대조(P1-A13) 전 수락 판정은 unvalidated로 표시하며, 편파 시험은 구현 단계에서 먼저 써서 실패를 확인합니다.
- P1-1 UF 26개와 개정 20개도 PASS입니다(2026-12-10). 시험은 아직 없으므로 구현에서 먼저 써서 실패를 확인합니다. 코드를 바꾸기 전에 기준 해시(P0 5종·P1-3 6종·P1-2 수락 장면)를 CPU로 기록합니다(REQ-031).
- P1-4 UF 13개와 개정 14개도 PASS입니다(2026-12-14). 새 시험 77건은 설계 당시 `(PLANNED P1-4)`였고, 구현(2026-12-14)에서 모두 쓰고 표시를 지웠습니다. 코드를 바꾸기 전에 P1-1 수락 장면 해시를 CPU로 기록하고(P14-D7), 시험 자료 사본을 `data/radar_scene/`에 만들어 원본과 sha256을 대조합니다(Q-45).
- P1-5 UF 14개와 개정 25개도 PASS입니다(2026-12-17). 새 시험은 uf.md에 69건(요구사항의 파일 단위 표시 11건을 더하면 표시 80개)이 `(PLANNED P1-5)`이고, 구현에서 먼저 써서 실패를 확인합니다. 코드를 바꾸기 전에 회귀 해시(P0 5종, P1-2 6종, P1-1 5종, P1-4 GEOREG0의 SLC·σ⁰·정답 지도 다섯)를 CPU로 기록합니다(REQ-049). Elfouhaily 원문 대조(P15-D8)는 UF-03-24·UF-08-41 구현 전에 합니다. 체적 모델 정규화(σ_i, 편파 비, RVoG 닫힌 식)는 설계 단계에서 수치로 확인했습니다(`evidence_pack/p1_volume/uf_design_check/`: σ⁰ 예측 대비 0.01 dB, HV/VV −4.77 dB, \|ρ_hhvv\| 0.333, RVoG 닫힌 식과 수치 적분 1e-11).
- P2-1 UF 14개와 개정 28개도 PASS입니다(2026-12-18). 새 시험은 uf.md에 108건(중복 표시 포함 113개, 감사 2026-12-19 반영 후)이 `(PLANNED P2-1)`이고, 구현에서 먼저 써서 실패를 확인합니다. 코드를 바꾸기 전에 REQ-056 회귀 해시(P1-5 회귀 16종, GEOREG0, FOREST0, WATER0, REQ-013 외부 곡선 궤적, REQ-015 부개구)를 CPU로 기록합니다. Dryden 식은 원문 대조를 마쳤습니다(P21-D10, 2026-12-19). 구현(2026-12-19)에서 표시 113개를 모두 지웠고(선언된 시험 966건 모두 존재), 회귀 해시는 코드 변경 전 c547e2d 작업 트리에서 기록해 변경 후와 같음을 확인했습니다. 구현 중 UF-05-09의 연결 누락을 찾아 고쳤습니다(`reports/impl/uf_impl_report_20261219_p21.md`).
- P2-2 UF 15개와 개정 18개도 PASS입니다(2026-12-21). 새 시험은 uf.md에 81건(중복 표시 포함 86개)이 `(PLANNED P2-2)`이고, 구현에서 먼저 써서 실패를 확인합니다. 코드를 바꾸기 전에 REQ-061 회귀 해시(REQ-056 회귀 장면 전부와 ATT0, CRAB0, TURB0A, CURV0의 raw·SLC·σ⁰, GEOREG0 정답 지도 다섯)와 장면별 결상 지연 모델 선택을 CPU로 기록합니다(UF-05-09 화소 환산 수정이 선택을 바꾸는지 판정, P22-D9). 선 목록 상수 모듈(`radarsim/itu_tables.py`)과 IF-08 옮김(`radarsim/evaluation/itu_tables_ref.py`)은 원문 PDF에서 서로 다른 추출 경로로 만들고, 수락 시험은 저장된 상수와 `source_check.json`의 검증 예제 기준값만 씁니다(원문은 `reference/`, git 제외). 구현(2026-12-21)에서 표시 86개를 모두 지웠고(새 시험 81건 존재), 코드 변경 전 57797ea에서 기록한 회귀 해시가 변경 후와 같습니다. 단위 934건, P2-2 통합·e2e 9건, CPU/GPU 등가 5건이 통과했습니다(`reports/impl/uf_impl_report_20261221_p22.md`).
