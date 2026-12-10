# UF Implementation Report — irsim P0 8차 (IF-10 평가 마무리, P0 완료 현황)

Date: 2026-12-10
Design: `rd/ir/uf.md` IF-10, Gate G2 PASS
Code: `src/irsim/evaluation/{evaluate,references,solar_reference}.py`, `src/irsim/runner/run.py`(metadata에 응답 정의 기록)
Test run: `python -m pytest tests/ir -q --cov=irsim` → 139 passed(GPU 시험 실제 장치 실행, 느린 시험 포함, 189 s), irsim 라인 커버리지 96 %

시험은 구현과 같은 차례에 썼습니다. 먼저 실행해 실패를 확인하는 RED 단계는 거치지 않았습니다.

## 이번 구현

| UF-ID | Function | Status | Tests | Notes |
|---|---|:---:|---|---|
| UF-10-05 | `irsim.evaluation.references.project_points_reference`, `measure_point_centroids` | IMPLEMENTED | 합성 가우시안 점, 영상 밖·ROI 겹침·응답 없음 건너뜀 | metadata 자세로 독립 투영 |
| UF-10-06 | `irsim.evaluation.solar_reference.evaluate_solar` | IMPLEMENTED | SPA 예제·하지 판정, 80° 이상 판정 제외, 함수 예외 | 기준값 status = unvalidated(원문 대조 전) |
| UF-10-08 | `svf_analytic_reference` | IMPLEMENTED | 세 사례·오류 | P1 검증용 |
| UF-10-09 | `heat_conduction_reference` | IMPLEMENTED | 세 해석해·오류 | P1 검증용 |
| UF-10-10 | `irsim.evaluation.evaluate.evaluate_products` | IMPLEMENTED | 변조·누락 산출물 거부, import 격리, 통합 2, E2E 3 | 항목: brightness, geometry, netd, mtf_edge, solar |

## 수락 기준 결과

| 기준 | 결과 |
|---|---|
| REQ-012 평가 패키지 import 격리 | 정적(AST)·실행(sys.modules) 두 방식 모두 사슬 모듈 없음 |
| REQ-012 ROI가 영상 밖인 요청 | 해당 항목만 skipped(사유), 다른 항목 계산 |
| REQ-017 흑체 밝기온도(SW0·MW0·LW0 × 250·300·400 K, 중앙 100 × 100) | 최대 오차 약 8e-6 K(허용 0.01 K). GPU가 있으면 SENSSET 원래 FPA, 없으면 128 × 128 |
| REQ-017 표적 9개 질량 중심(s = 8, 한 변 3 × GSD) | 세 센서 최대 0.063 화소(허용 0.1). FPA는 256 × 192로 줄임 |
| REQ-010 E2E 시간 NETD(공개 API + 평가) | MW0·LW0 ±5 % 안 |
| UF-10-10 산출물 무결성 | npy 변조·삭제, HDF5 데이터 변조 모두 product_integrity |

- 밝기온도 평가는 τ_o = 1, 광학 방출 끔, cos⁴ 끔 조건에서만 판정합니다(REQ-017 조건). 그 밖은 사유와 함께 skipped입니다.
- 평가 쪽이 사슬을 import하지 않도록 metadata `sensor`에 분광 응답 표와 검출기 응답(qe 또는 흡수율)을 더 기록했습니다.
- 표적 중심 오차는 영상 가운데 행 표적에서 0.06 화소, 나머지 0.015 화소 안팎입니다. 원인은 조사하지 않았습니다(허용치 안).

## P0 완료 현황

| IF | P0 UF | 구현 | 미구현(P1) |
|---|---|---|---|
| IF-01 config | 7 | 7 | — |
| IF-02 장면 | 9 | 9 | UF-02-07, 02-10 |
| IF-03 기하 | 8 | 8 | — |
| IF-04 렌더링 | 10 | 10 | UF-04-10, 04-11 |
| IF-05 열 모델 | 0 | 0 | UF-05-01 ~ 07 |
| IF-06 대기 | 5 | 5 | — |
| IF-07 복사 | 6 | 6 | UF-07-05 |
| IF-08 센서 | 8 | 8 | — |
| IF-09 산출물 | 5 | 5 | — |
| IF-10 평가 | 10 | 10 | — |
| IF-11 실행 | 6 | 6 | — |
| 합계 | 74 | 74 | 12 |

P0 요구사항 REQ-001 ~ REQ-012와 비기능 REQ-017(P0 부분)·REQ-018·REQ-020의 수락 기준을 시험으로 확인했습니다. REQ-019(성능)는 Q-06 미정이라 측정 계약(benchmark.json)만 있고 판정하지 않습니다.

## 남은 것

- P1: IF-05 열 모델, 분광·방향 방사율 복사 경로(UF-07-05), 하늘 조망 계수·일사 비율(UF-04-10/11), 열 물성·면 세분(UF-02-07/10), REQ-016 일주기 E2E
- Q-06 성능 상한 확정(REQ-019)
- 출처 원문 대조: Michalsky·Spencer·NREL SPA 예제 값, 시험용 소재 값(`data/materials/irsim_reference.yaml`)
- CPU 복사 계산 가속(실제 크기 3프레임 약 92 s)
- 설계 문서 반영: 각 구현 보고서의 "설계와 다르게 정한 점"(REQ-002 mesh_unreadable 순서 등)
