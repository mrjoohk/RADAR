# Assumptions and Constraints

> 근거: `rd/problem_statement.md`, `rd/clarification_log.md`, `review_docs/261128_sar_reference_review.md`.
> 1단계 = 항공기 SAR, L/C/X 다중 대역, 산출물 raw·SLC·σ⁰, 오프라인 배치.
> Accuracy·Sampling 수치와 거리 모호성 거부 규칙은 사용자 확정값입니다(clarification_log Q-10, Q-11, 2026-11-28).

## Constraints

- **Performance:** 오프라인 배치. 정확도 요건이 성능보다 우선하며, 같은 정확도라면 빠를수록 좋습니다. 기준 하드웨어는 CPU 8코어, 메모리 8 GB입니다(Q-05, 확장 가능). 장면당 시간 상한은 무인기 경로·임무와의 트레이드오프 실험 뒤 정합니다(Q-06, REQ-024).
- **Memory:** 기준 하드웨어의 메모리는 8 GB입니다(Q-05). 모든 병렬 작업자를 합친 피크 메모리가 8 GB를 넘지 않도록 블록 크기와 작업자 수를 정해야 합니다. raw 크기 `K × N_fast × 8 B`(complex64)가 단일 장치 메모리를 넘으면 펄스 블록 단위로 스트리밍해야 하며, 스트리밍한 결과는 일괄 처리 결과와 상대오차 ≤ 1e-6이어야 합니다.
- **Accuracy — PSF (truth 모드):**
  - IRW: 이론값(대역폭·합성개구 길이·윈도우 확폭 계수 반영) 대비 ±2%
  - PSLR / ISLR: 윈도우 이론값 대비 ±0.3 dB (uniform −13.26 dB, Hamming −42.7 dB 기준)
  - 영상 오차 에너지: 보간 없이 화소별로 직접 계산한 기준 BP 대비 ≤ −40 dB
  - BP 누적 위상 오차: ≤ π/8 rad
- **Accuracy — radiometric:**
  - 점표적 RCS 재현: 입력 σ 대비 ±0.5 dB (적분 에너지법)
  - 분포 표적 σ⁰ 재현: 입력 σ⁰ 대비 ±0.5 dB (≥ 1000 독립 해상도 셀 평균)
  - NESZ: 독립 구현한 레이더 방정식 예측 대비 ±0.5 dB
- **Accuracy — geometric:** 점표적 측위 오차 ≤ 0.1 화소 (range·azimuth 각각)
- **Numeric precision:** 플랫폼 위치, 산란체 위치, 경사거리, 위상, 누적기는 float64(complex128)를 씁니다. 저장 산출물은 complex64/float32를 허용합니다.
- **Sampling:**
  - fast-time 복소 표본화율 `f_s ≥ 1.2 · B`
  - BP 입력 range 방향 업샘플 배율 ≥ 8 (또는 동등 정확도의 보간)
  - 영상 격자 간격 ≤ 해당 방향 지상 해상도 / 2
  - PRF ≥ 1.2 × 조사 방위 빔의 도플러 대역폭 (`2v·θ_az,3dB / λ`). 미달이면 명시적 허용 플래그가 없는 한 거부합니다.
  - `2·R_max/c + tp ≤ 1/PRF`: 모든 에코가 한 PRI 안에 들어와야 합니다. 1단계는 거리 모호성(다중 펄스 비행)을 모의하지 않고 config 단계에서 거부합니다.
- **Physical parameter domain (항공기, 1단계):**

  | 항목 | 범위 |
  |---|---|
  | 대역 | L: 1–2 GHz, C: 4–8 GHz, X: 8–12 GHz |
  | 대역폭 B | `0 < B ≤ min(대역 상한, 0.15·f_c)`; 대역 상한 L 150 MHz, C 500 MHz, X 1 GHz |
  | 고도 | 0.5–15 km |
  | 속도 | 50–300 m/s |
  | look angle | 15°–75° |
  | 경사거리 | ≤ 50 km |
  | 펄스 폭 tp | `1 µs ≤ tp ≤ 0.5 / PRF` (송수신 창 겹침 금지) |

- **Traceability:** truth 모드 경로의 모든 config 키는 SI 단위의 물리량에 대응해야 합니다. 겉모습 튜닝 계수(밝기→RCS, edge/role boost, R² 이득, 영상 영역 스페클)는 truth 모드에 존재하지 않습니다.
- **Regulations / Compliance:** 해당 없음(사용자 개인 모의 환경). 재배포 시 CUDA 런타임 번들 라이선스는 별도로 확인합니다(레퍼런스 전략서 D-2).

## Boundary Conditions

- **Input minimum:** 산란체 1개(점표적), K ≥ 2 펄스, 영상 격자 2 × 2. 이 최소 장면에서도 PSF 지원 폭이 해상도 셀 단위로 보장되어야 합니다(레퍼런스 SAR-B01 결함의 재발 방지).
- **Input maximum:** 산란체 ≥ 10⁷, K ≥ 10⁴, 영상 ≥ 8192 × 8192. 정확도 요건은 동일하고 처리 시간 기준만 REQ-024를 따릅니다.
- **Extreme scenarios:**
  - 산란체 0개 → 오류 없이 잡음만 있는 raw를 생성합니다(잡음 on일 때). 잡음 off이면 raw 에너지 0과 함께 경고를 기록합니다.
  - 모든 산란체가 수신 창 밖 → 명시적 경고. 계속 진행 여부는 config로 정합니다.
  - 파라미터가 물리 범위를 벗어나거나 표본화 조건을 위반 → config 검증 단계에서 키 이름과 위반 조건을 담은 오류로 거부합니다.
  - 동일 seed 재실행 → 동일 백엔드에서 비트 단위 동일 결과
  - GPU 실패 → CPU로 폴백하되, 폴백 사실을 메타데이터 `backend_used`에 기록합니다(조용한 폴백 금지).

## Assumptions — to be validated

| # | Assumption | Validation Method | Status |
|---|-----------|-------------------|--------|
| A1 | 구현은 Python 3 + NumPy, GPU 가속은 CuPy RawKernel (레퍼런스와 동일) | 사용자 확인(Q-07) | Unvalidated |
| A2 | 항공기 1단계에서 stop-and-go 가정의 위상 오차는 π/8 rad 이하이거나, 아니라면 보정으로 해소 가능 | REQ-022 시험에서 최대 경사거리·최대 속도 조건으로 정량 | Unvalidated |
| A3 | 장면과 궤적을 원점 접평면 ENU에서 정의해도 1단계 모의는 자기 일관적임(에코와 결상이 같은 좌표계를 씀). 지리좌표 산출은 근사 없는 ENU↔WGS84 변환으로 수행 | REQ-022 왕복 변환 오차 ≤ 1 mm 시험. 실제 지형(타원체고) 입력은 2단계에서 곡률 보정과 함께 다룸 | Unvalidated |
| A4 | 대기 감쇠·지연은 1단계에서 무시. 감쇠는 레이더 방정식 손실 항 L의 상수로만 반영 | L/C/X 대역 ≤ 50 km 왕복 감쇠를 ITU-R P.676 기준으로 추정해 기록 | Unvalidated |
| A5 | 안테나는 균일 조사 직사각 개구(방위 길이 L_a, 고각 높이 H_a)의 sinc형 패턴으로 충분 | 후속 단계에서 실측·배열 패턴으로 교체 가능하도록 인터페이스만 고정 | Unvalidated |
| A6 | 산출물 컨테이너는 형식 독립 스키마 + 기본 npy/json, HDF5는 선택 | 사용자 확인(Q-08) | Unvalidated |
| A7 | 1단계 산란체는 점산란체(σ 지정)와 분포면(σ⁰ 지정)만 다룸. 형상 기반 전자기 산란(PO/SBR, 편파)은 2단계 | 범위 합의(검토 문서 §5.2 P1) | Unvalidated |
| A8 | 분포 표적의 스페클은 해상도 셀당 ≥ 10개의 부산란체를 무작위 위상으로 배치해 자연 발생시킴 | REQ-009 시험에서 단일 look 강도의 지수분포 적합(K-S p ≥ 0.05) 확인 | Unvalidated |
| A9 | 안테나 좌표계는 플랫폼 속도 벡터를 따름(broadside, 자세·크랩·요 미모의). 외부 곡선 궤적에서도 빔은 속도 방향 기준으로 지향 | IF-02·IF-04 계약에 고정. 자세 입력은 P2에서 상태벡터에 선택 필드로 추가 | Unvalidated |
| A10 | 수신기는 선형·시불변 대역 필터 H_rx(기본: 이상적 Nyquist 차단)와 이상적 ADC로 모형화. 아날로그 단의 위상 왜곡·I/Q 불균형·양자화는 1단계 범위 밖(P2 수신기 사슬) | REQ-003 방식 적합성 시험에서 대역 제한 기준(direct, os_factor 16)과 대조 | Unvalidated |
