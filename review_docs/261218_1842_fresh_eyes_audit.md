# Fresh-Eyes Audit — P2-1 요구사항(REQ-050 ~ REQ-056)과 가정·제약

- 일시: 2026-12-18 18:42 보고
- 대상: 미커밋 P2-1 문서(요구사항 단계). 커밋 204ddd2 위의 작업 트리
- 감사자: 대화 맥락이 없는 새 에이전트 2명(A, B)에게 같은 스폰 템플릿을 썼습니다. 원 보고는 `review_docs/261218_fresh_eyes_raw/worker_A.md`, `worker_B.md`입니다.
- 성격: 자문. 처분과 문서 수정은 메인이 했습니다.

## 0. 기계 검사 선행 결과 (Step 0.5)
- **graph_checks:** 미설정이라 실행하지 않았습니다(`graph/checks_config.json` 없음). KNOWN-OPEN 0 / NEW 0.
- **대신 돌린 프로젝트 검사:** `validate_requirements.py rd/requirements.md`가 PASS(REQ 56개)입니다. 감사 전과 수정 후 모두 실행했고, 감사자에게는 결과를 주지 않았습니다.

## 1. 범위
| 에이전트 | 담당 | 파일 |
|---|---|---|
| A | 문서 내부 정합성과 물리: 측지·회전 규약, 비행 계획 운동학, Dryden과 경로 유지 모델, 처리 개구 규칙, 수락 수치의 실현 가능성·판별력 | rd/requirements.md P2-1 절·REQ-056, rd/assumptions_and_constraints_p2.md, rd/clarification_log.md Q-56 ~ Q-59와 P2-1 Resolved, rd/problem_statement.md P2-1 절, evidence_pack/p2_platform/feasibility/ |
| B | 기존 REQ-001 ~ 049, 가정 A9·A10, IF 계약, 현재 코드(trajectory, geometry, bp, geodesy, schema, scenarios)와의 모순, 수락 장면 구성 가능성, 회귀 불변 성립 여부 | 위 파일 + 기존 요구사항·가정·if_list와 src/radarsim 해당 모듈 |

- **커버리지 결손:**
  - A는 A9 정의(rd/assumptions_and_constraints.md)가 매니페스트 밖이라 U-A01로 냈습니다. 메인이 `signal/geometry.py:39-42`로 해소했습니다(아래 6절).
  - 두 감사자 모두 MIL-HDBK-1797·MIL-F-8785C 원문을 열람하지 못했습니다(U-B01).

## 2. 이전 감사/대장 대조표 (필수)
| 구분 | 건수 | 목록 |
|---|---|---|
| RECURRING | 6 | F-207(표현 불가 허용치: F-181), F-213(증적 수치 오류: F-185), F-216·F-223(수락 장면 조건 미정: F-186), F-221(바뀌는 경로를 덮지 않는 회귀 집합: F-176·F-009), F-227(하위 IF 계약 확장 누락: F-179) |
| NEW | 19 | F-208 ~ F-212, F-214, F-215, F-217 ~ F-220, F-222, F-224 ~ F-226, F-228 ~ F-231 |
| RESOLVED | 0 | — |
- **재발률:** 6/25.
- **비교 범위와 한계:** `graph/edges.csv`의 다음 범위와 제목·위치로 대조했습니다. F-043 ~ F-126은 다른 하위 과제(IR 모의기)라 비교하지 않았습니다.
  - F-001 ~ F-042(P1-2)
  - F-127 ~ F-157(P1-1)
  - F-158 ~ F-180(P1-4)
  - F-181 ~ F-206(P1-5)
- **반복 패턴:** 다음 세 가지가 P1-2부터 매 단계 나옵니다.
  - 수락 장면의 구성 조건(구간·격자·펄스) 누락
  - 바뀌는 코드 경로를 덮지 않는 회귀 집합
  - 하위 IF로의 계약 확장 누락

  IF 설계에서는 장면마다 config 전체 키를 표로 적는 것이 좋습니다. 바뀌는 경로마다 회귀 장면을 짝지은 표도 먼저 두는 것이 좋습니다.

## 3. ACCEPTED (25건, 두 감사자의 중복 2쌍을 합침)

모두 인용이 파일과 일치했고(①), 문서에 해명이 없었으며(②), 고치면 판정이 실제로 달라지거나 모호함이 사라집니다(③). 수치 주장은 메인이 다시 확인했습니다. 확인한 것은 A-07(237.9 Hz), B-01(geometry.py가 frame ENU의 `_Z`를 씀), B-03·B-05·B-06(form_slc.py:88·117, calibrate.py:139-141, validate.py:515-521·605-628), B-07(scenarios.py:100-107)입니다.

| 대장 | 감사 | 심각도 | 요지 | 처분(문서 수정, 2026-12-18) |
|---|---|---|---|---|
| F-207 | A-01, B-02 | WARN | 위치 1e-6 m와 SLC 1e-6이 맞지 않고, 펄스 속도 1e-9 m/s는 Hermite 미분의 반올림 증폭(약 5e-8 m/s) 밑 | 표본점 위치 1e-8 m·속도 1e-9 m/s(변환만), 펄스 위치 1e-8 m·속도 1e-6 m/s, SLC ≤ 1e-5(X 대역 1e-8 m의 왕복 위상 4e-6 rad) |
| F-208 | A-02 | WARN | 측지선 방위가 변해 고정 크랩 기준이 깨지고 'χ0 유지'가 측지선과 모순 | 표본별 asin(W_⊥(t)/V_a) 기준, 바람은 북 기준 방향 고정, level 120 s 명시, '시작 측지선에서 벗어남 ≤ 1 mm'로 바꿈 |
| F-209 | A-03 | WARN | climb 전이가 없어 속도 불연속 | 일정 피치율(기본 1°/s, 0.1 ~ 5°/s) 진입·이탈, 판정 창 정의, 경계 조건표 추가 |
| F-210 | A-04 | WARN | turn 시간 구성과 판정 창 미정 | 진입 + 정상 + 이탈이 duration_s 안, 판정 창 = 진입 끝 ~ 이탈 시작, 초과는 ConfigError |
| F-211 | A-05 | WARN | 빔 중심 통과 정의와 기준 방향의 순환 | u_ref = 실행 전체 수평 속도 방향 평균, k_c = |u_k|가 최소인 펄스(같으면 앞), ψ_c = 그 펄스의 시선 사각 |
| F-212 | A-06, B-15 | WARN | AC1 표본 17 %가 경계 밖, L 미정 | L ∈ {30°, 45°, 60°}, 빔 중심이 지평선 아래인 표본만 |
| F-213 | A-07 | WARN | 근거 스크립트의 도플러 중심 √2배 과대 | sin L 인자를 넣어 다시 계산(237.9 Hz, 실효 스퀸트 2.12°, broadside 이득 −16.4 dB), 출력 갱신. REQ-053 Context에 실효 스퀸트 2.1° 명시 |
| F-214 | A-08 | WARN | 결상 피크 허용치 ±0.2/±0.3 불일치 | ±0.3 dB로 통일 |
| F-215 | A-09 | WARN | 예측 피크 세기 비의 식 미정 | (Σ_k w_k G_k / R_k²)²의 비, G_k 단방향 전력 이득으로 명시(REQ-053, REQ-055, Accuracy) |
| F-216 | A-10 | WARN | CURV0 격자 간격 미정 | 격자는 GEOM0 규칙(지거리 약 0.177 m), 대조는 '≥ 4 m'(예측 5.0 m) |
| F-217 | A-11 | INFO | 거리 0 표본의 Vincenty 방위 | 시작점에서 100 m 넘게 떨어진 표본만 |
| F-218 | A-12 | INFO | Dryden 길이 규약 미명시 | MIL-F-8785C 규약(L_u = L_v = L_w)과 1797 형식의 대응(L = 2L_v)을 출처에 명시, 2차 출처 기록 |
| F-219 | B-01 | WARN | A9와의 1e-12 rad 연속성이 원점 밖에서 거짓 | 비교 대상을 'A9 식의 연직축을 항공기 위치의 타원체 법선으로 바꾼 좌표계'로 바꾸고, A9 자체와의 차(거리/R)는 곡률의 결과라고 명시 |
| F-220 | B-03 | WARN | 개구 기준 방향 변경이 기존 config까지 바꿈 | flight_plan 또는 attitude.antenna ≠ velocity에만 적용, 그 밖은 지금의 펄스별 u_along |
| F-221 | B-04 | WARN | 회귀 집합에 외부 궤적·부개구 장면 없음 | REQ-013 외부 곡선 궤적 장면과 REQ-015 부개구 장면 추가(REQ-056, Regression) |
| F-222 | B-05 | WARN | 펄스 기본값 변경의 범위 미정 | 새 모드에만 적용, 기존 기본값 불변 명시 |
| F-223 | B-06 | WARN | LEVEL0 구성 미정, 직선 필수 키 처리 미정 | level 60 s, 시작 E(−1000, 5000)(빔 통과 약 10 s), 시간 원점 = 계획 시작, 펄스 기본값 규칙. flight_plan과 position_m·speed_mps·heading_deg를 함께 쓰면 conflicting_fields. 검사는 생성 궤적으로 함 |
| F-224 | B-07 | WARN | 난류 seed 출처 불일치 | run.seed에서 갈라진 난류 전용 스트림. 반복 촬영 쌍은 난류가 다름 |
| F-225 | B-08 | WARN | 고도 검사량이 입력 형식마다 다름 | E로 옮긴 뒤 ENU 속도·z로 통일(지금 검사와 같음) |
| F-226 | B-09 | WARN | attitude.antenna 기본값 미정 | {velocity, body_fixed, stabilized}, 기본 velocity(A9). velocity는 자세를 기록만 함 |
| F-227 | B-10 | WARN | IF-06 보정·부개구·정답 지도가 새 지향을 따르지 않음 | IF-06 K_cal이 같은 지향·개구를 씀(REQ-053에 σ⁰ ±0.3 dB 수락 추가). 부개구·truth_maps와 attitude.antenna ≠ velocity 조합은 conflicting_fields(이 단계 미지원). problem_statement 범위 갱신 |
| F-228 | B-11 | WARN | canonical과 building·volume 기준점 미정 | surface·volume 꼭짓점 평균, building 바닥 윤곽 평균, mesh 원점, canonical position_m(방향도 회전) |
| F-229 | B-12 | WARN | 대지 속도의 정의 미정 | 모든 속도는 비행 높이에서 잰 항공기 위치의 3차원 속도. REQ-051 AC는 '3차원 속도 크기'로 판정 |
| F-230 | B-13 | INFO | PlatformState 자세 deg | attitude_rad(내부), 산출물만 deg |
| F-231 | B-14 | INFO | P0 해소 항목 '지구 곡률 범위 밖' 미갱신 | clarification_log에 갱신 주석(Q-59, Q-56) |

## 4. REJECTED
없음.

## 5. UNVERIFIABLE
| ID | 내용 | 처리 |
|---|---|---|
| U-B01 | Dryden Φ_v,w 식과 길이 규약의 원문(MIL-HDBK-1797, MIL-F-8785C) | 2차 출처 셋과 대조했습니다(Wikipedia의 MIL-STD-1797A 식, MathWorks, NASA NTRS 20190000875). 이 대조로 문서 식이 8785C 규약이고 1797 식에 L = 2L_v를 넣은 것과 같음을 적었습니다(F-218). 원문 대조는 P2-A3로 남깁니다(구현 전, 결함으로 세지 않음). |

## 6. 메인이 해소한 감사자 질문
- **U-A01(A9 정의):** `src/radarsim/signal/geometry.py:39-42`를 확인했습니다. A9는 frame ENU의 연직축 `_Z`로 좌표계를 세우고, u_el = cross(u_bore, u_along)입니다. (2)는 B-01과 같은 결함이라 F-219로 처리했습니다. (1)의 e 부호 반전은 A9와 같은 규약이라 결함이 아니며, 패턴이 v 부호와 무관하다는 설명을 제약에 적었습니다.
- **U-A02(L-06, L-07, D-E 원문):** `review_docs/261128_sar_reference_review.md` 74–75행의 L-06·L-07과 PROJECT_RULES의 D-E가 있음을 확인했습니다.

## 7. 후속 라우팅
- 문서 수정 25건은 모두 적용했습니다. 적용한 파일은 다음과 같고, 요구사항 검사는 PASS(56 REQ)입니다. 고침 확인(독립)은 하지 않았습니다.
  - rd/requirements.md
  - rd/assumptions_and_constraints_p2.md
  - rd/clarification_log.md
  - rd/problem_statement.md
  - evidence_pack/p2_platform/feasibility/
- IF 설계에서 할 일:
  - 장면별 config 전체 키 표
  - 바뀌는 경로와 회귀 장면의 짝
  - IF-06 K_cal과 BP가 지향·개구 계산을 공유하는 방법
  - 지원하지 않는 조합의 검사 위치(IF-01)
- 구현 전에 할 일: P2-A3(Dryden 원문 대조).
