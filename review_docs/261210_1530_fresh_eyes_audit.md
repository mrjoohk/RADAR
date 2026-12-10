# Fresh-Eyes Audit — P1-1 요구사항(REQ-031 ~ REQ-036)과 가정·제약

- 일시: 2026-12-10 15:30 / 모드: A(설계 문서 자체 감사와 기존 계약 대조, P1-1 코드 없음) / 성격: 자문(advisory). 메인이 근거·필수 기준·권한·데이터 위험·범위로 처분했습니다.
- 감사자: 무맥락 서브에이전트 2기입니다. 매니페스트·루브릭·출력 형식만 전달했고, 세션 해석은 주입하지 않았습니다.
- 원 보고: `review_docs/261210_fresh_eyes_raw/worker_A.md`(물리식·출처·수치 재계산), `review_docs/261210_fresh_eyes_raw/worker_B.md`(기존 계약 대조·실현 가능성)

## 0. 기계 검사 선행 결과 (Step 0.5)
- **graph_checks:** 미설정이라 실행하지 않았습니다(`graph/checks_config.json` 없음). KNOWN-OPEN 0 / NEW 0.
- **대신 돌린 프로젝트 검사**(감사 전과 수정 후 모두 실행, 감사자에게는 결과를 주지 않음):
  - `validate_requirements.py rd/requirements.md`: PASS(REQ 36개)
  - `validate_test_paths.py --strict`: 감사 전 OK 489 / PLANNED 15 / MISSING 0, 수정 후 OK 489 / PLANNED 16 / MISSING 0

## 1. 범위
| 에이전트 | 담당 | 파일 |
|---|---|---|
| A | P1-1 절의 물리·기하 식, 외부 출처, 수치 재계산, 수락 수치의 실현 가능성 | rd/requirements.md(P1-1 절, REQ-009·026 ~ 030 참조), rd/assumptions_and_constraints_p1.md P1-1 절, rd/clarification_log.md Q-29 ~ Q-34, rd/problem_statement.md P1-1 절 |
| B | P1-1 절과 기존 REQ-001 ~ 030·P1-3·P1-2 계약·config 규칙·데이터형·metadata 스키마·합성기 계약의 모순, 실현 가능성 | 위 4개 + rd/assumptions_and_constraints.md, rd/if_list.md, src/radarsim/config/{schema,validate}.py, errors.py, types.py, scene.py, scene_structure.py, signal/contributions.py, schemas/metadata.schema.json |

- **커버리지 결손:** 외부 원문 본문(RaySAR, PO 오차 출처)은 열람하지 못했습니다. B는 if_list.md 231 ~ 279행과 validate.py 일부를 읽지 않았습니다(초점 밖).

## 2. 이전 감사/대장 대조표 (필수)
| 구분 | 건수 | 목록 |
|---|---|---|
| RECURRING | 2 | F-152(경고 코드 목록과 코드의 불일치: P1-2 감사 F-022와 같은 영역인 metadata·경고 계약 표류), F-157(정준 표적 식 참조: P1-2 F-008 계열의 수락 장면 정의 모호) |
| NEW | 29 | F-127 ~ F-151, F-153 ~ F-156 |
| RESOLVED | 0 | — |
- **재발률:** 2/31.
- **비교 범위와 한계:** `graph/edges.csv`의 F-001 ~ F-042(RADAR P1-2·IF/UF 감사)와 대조했습니다. F-043 ~ F-126은 다른 하위 과제(IR 모의기) 감사라 비교하지 않았습니다. P1-1 문서는 오늘 처음 작성했습니다.

## 3. 통계
원 발견은 A 19건, B 22건, 합계 41건입니다. 같은 결함을 두 감사자가 보고한 쌍(A-01/B-01, A-02/B-02, A-03/B-03·B-04, A-04/B-05, A-05/B-06, A-11/B-15, A-12/B-16, A-16/B-18, A-19/B-21)과 A-13·A-U01/B-08을 병합해 ACCEPTED는 31건입니다.

| 축 \ 심각도 | CRITICAL | WARN | INFO |
|---|---|---|---|
| 오류 | 0 | 12 (F-127, F-129, F-130, F-131, F-132, F-140, F-141, F-142, F-143, F-144, F-146, F-133 일부) | 4 (F-152, F-153, F-156, F-157) |
| 모호함 | 0 | 6 (F-128, F-134, F-135, F-136, F-138, F-139) | 6 (F-147, F-148, F-149, F-150, F-151, F-154) |
| 억지 | 0 | 2 (F-137, F-145) | 0 |
| 환각 | 0 | 0 | 1 (F-155) |

## 4. ACCEPTED

공통 채택 근거:
- **인용:** 모든 인용을 해당 file:line에서 직접 대조했고 모두 일치했습니다.
- **코드 주장:** 메인이 확인했습니다. `metadata.schema.json:67-70` model_assumptions는 문자열만 허용, `validate.py:943-949` θ_loc 범위 거부, `requirements.md:1098` REQ-023 지표는 ‖Δ‖/‖ref‖, `if_list.md:384` CPU·GPU 비트 동일 미요구, `echo.py:70-72` WORKERS_CAPPED 경고.
- **수치 주장:** 메인이 재계산했습니다(X 대역, θ 45°, SOIL0 ε = 9.04 − j2.61, concrete ε = 5.24 − j0.51).
  - 1 m 평판의 방위 패턴 손실(aperture_fraction 0.25): 끝 −0.71 dB(B-11 주장과 일치).
  - 지면-벽 결맞음 이면각(BOX1, L 60 m, h 15 m, aperture 0.5): 개구 평균 HH 75.3 dBsm, VV 65.3 dBsm. 같은 장면 비결맞음 가족 HH 약 17.5 dBsm, 선 영역 단일 산란 HH 약 0.7 dBsm.
  - gaussian SPM W(0)/W(2k sin 45°) = exp(k²l² sin²θ) = +8.9 dB(A-06과 일치).

| ID | 원 ID | 심각도 | 위치 | 요지 | 처분(라우팅: 같은 세션, 요구사항 문서 개정) |
|---|---|---|---|---|---|
| F-127 | A-01, B-01 | WARN | REQ-032 수락 1 | 영상의 어두운 구간은 [−15, +5] m인데 가까운 끝을 −5 m로 예측 → 올바른 구현도 실패 | 예측을 영상 좌표 [y_b − h·tan θ_i, y_f]로, layover 구간 정의 |
| F-128 | A-02, B-02 | WARN | REQ-032 수락 1 | "그림자 밖 지면"에 layover 구간 포함 여부 미정, 건물 유무 장면의 지면 난수 동일성 미정 | 어두운 구간·layover 구간 밖 4셀로 한정, 지면을 건물보다 앞에 둠 |
| F-129 | A-03, B-03, B-04 | WARN | REQ-034 | 벽도 재질 면이라 "벽 반사 → 지면" 가족이 생기는데 예측식과 "0개" 기준이 이를 뺌 | 두 가족을 예측에 포함, 반사면 자격 시험을 두 config로 |
| F-130 | A-04, B-05 | WARN | REQ-034 수락 | BOX0 지붕 뒷모서리 layover가 밑선에 겹치고 "10 dB" 근거 없음 | BOX1(h 15 m)로 바꾸고 max_order 1 기준을 단일 산란 예측 대비로 |
| F-131 | A-05, B-06 | WARN | REQ-034·036 장면 | 옆벽 θ_loc ≈ 89°로 SPM 유효 범위 검사가 config를 거부 | 메시 rough 면은 상한 초과 펄스 기여 0 + MESH_FACE_GRAZING(P1-A29) |
| F-132 | A-06 | WARN | P1-A22 | 수직 벽은 지면 반사파를 정반사 방향으로 돌려보냄. 단상 근사는 비결맞음 몫을 약 9 dB 과소, 결맞음 성분 누락 | 사용자 결정 Q-35: 재질 rough 면의 결맞음 반사를 SBR에 포함, 혼합 경로는 쌍정 SPM |
| F-133 | A-07 | WARN | REQ-034 수락 | 선 에너지 독립 표본 약 18개, ±1.5 dB 밖 확률 약 15 %, 교차항 | 결맞음 몫이 약 58 dB 지배하는 장면으로 판정, 비결맞음은 경로 진폭 합으로 결정적 비교 |
| F-134 | A-08 | WARN | REQ-034 | 적분 방위 범위·단위 미정 | 선 영역(벽 전체 ±2Δaz, 밑선 ±2셀)과 REQ-012 정규화(dBsm) |
| F-135 | A-09 | WARN | REQ-034 | −6 dB 길이의 기준 레벨·평활 미정 | 가운데 60 % 평균 기준, 3셀 이동 평균 |
| F-136 | A-10 | WARN | REQ-034 | "선 최대 셀" HH/VV·위상 정의 모호, 단일 산란 혼입 | 선 적분 에너지의 HH/VV, 에너지 가중 위상, 예측에 단일 산란 몫 포함 |
| F-137 | A-11, B-15 | WARN | REQ-035 | 기본 block_deg 정의가 수락과 동어반복 | 후보 격자 중 최대 만족값 + 한 단계 큰 후보 위반 확인 |
| F-138 | A-12, B-16 | WARN | REQ-032 | 법선 없는 산란체(tri_id −1)의 출발점 미정 | û 방향 1e-6 m 띄움, 점표적 높이 0.5 m |
| F-139 | B-08, A-13, A-U01 | WARN | REQ-031 | 메시 rough 면의 표본화 단위·다각형 복원·분할 규칙 미정 → 비트 동일 불가 | building은 다각형 단위(P1-3 경로·순서), 메시는 삼각형 단위, 비트 동일은 building만, 형상 비교는 면별 넓이·꼭짓점 |
| F-140 | B-07 | WARN | REQ-031 | max_order 기본 3이 편파를 요구해 수락 config가 거부됨 | max_order 필수(기본값 없음), 수락 config에 명시 |
| F-141 | B-09 | WARN | 가정 합성기 계약 | 블록별 가시성·등가 산란체가 들어갈 경로 없음, "계약 유지" 근거 없음 | RawSynthesizer·SynthesisRequest는 유지, PulseContributionSource·GPU 경로에 선택 필드 추가로 명시 |
| F-142 | B-10 | WARN | REQ-031·035 Outputs | metadata.model_assumptions는 문자열만 허용 | 최상위 선택 객체 metadata.raytracing(스키마 추가) |
| F-143 | B-11, A-U05 | WARN | REQ-033 수락 1 | 평판 패턴 손실 "< 0.1 dB" 틀림(끝 −0.71 dB) | 예측에 개구·창 가중 PO 패턴 손실 포함, 괄호 주장 삭제 |
| F-144 | B-12 | WARN | REQ-036 | REQ-023과 다른 지표(최대 절댓값 비) | ‖Δ‖/‖ref‖로 맞춤 |
| F-145 | B-13 | WARN | REQ-036 | 가시성 배열 CPU·GPU 완전 일치는 근거 없음 | 불일치 쌍 비율·경로 수 상대 차 ≤ 1e-4 |
| F-146 | B-14 | WARN | REQ-036 | "경고 없이"가 WORKERS_CAPPED로 성립 안 함 | 허용 목록 {WORKERS_CAPPED, MESH_FACE_GRAZING} |
| F-147 | B-17 | INFO | REQ-035 | "합친 장면"의 지면·벽·채널 미정 | REQ-034 장면(GROUND0, BOX1), HH |
| F-148 | A-16, B-18 | INFO | REQ-036 | URBAN0 간격·높이 배치 미정, 모두 skipped여도 통과 | 중심 좌표·높이식 명시, 뒷줄 그림자·앞줄 이중 반사 측정 의무 |
| F-149 | B-19 | INFO | 경계 조건 메모리 | 메모리 거부 키·규칙 없음 | 광선 묶음 분할로 거부하지 않음, 삼각형 수 상한만 |
| F-150 | B-20 | INFO | 경계 조건 OBJ | OBJ 일반 문장·f 형식·음수 인덱스 미정 | 읽는 문장, 무시(경고 없음) 목록, 경고 대상 명시 |
| F-151 | A-19, B-21 | INFO | clarification_log, problem_statement | "펄스별 시선"이 기본 블록 동작과 다름 | "블록(또는 펄스)별 시선" |
| F-152 | B-22 | INFO | if_list.md:28 | 공통 경고 목록에 OH_MV_OUTSIDE_DATA·OH_LOW_INCIDENCE 누락, P1-1 새 코드 등록 위치 미정 | if_list 목록 보강, P1-1 코드는 IF 설계 때 두 곳에 등록(REQ-031 제약) |
| F-153 | A-14 | INFO | REQ-031 수락 1 | "네 가지"인데 다섯 config | "다섯 가지" |
| F-154 | A-15 | INFO | REQ-034·036 | SPM correlation·지면 density 누락 | GROUND0·BOX1에 gaussian·density 명시 |
| F-155 | A-17 | INFO | 가정 머리말 | Ling 1989는 개구면 PO 적분인데 "마지막 면 PO"·"매 상호작용점 PO"가 혼재 | 변형임을 명시, 원문 대조 대상 |
| F-156 | A-18 | INFO | problem_statement P1-1 | REQ-028 회귀 참조 → P1-2 해시는 REQ-031에서 정의 | REQ-031로 |
| F-157 | A-U04 | INFO | REQ-033 | "P0-5 해석식" 식별자는 이 문서 밖 | REQ-009 식으로 |

## 5. REJECTED
없음. 인용 불일치, 기재된 해명, 실질성 부족 중 어느 사유로도 기각할 발견이 없었습니다.

## 6. UNVERIFIABLE
결함으로 집계하지 않았고, 구현 전 원문 대조로 라우팅합니다(가정 P1-1 절 머리말의 출처 목록).

| ID | 필요한 정보 | 걸려 있는 발견 |
|---|---|---|
| U-B01 | RaySAR(Auer 외 2010) 본문이 "첫·마지막 상호작용점 평균" 규약을 정의하는지 | P1-A20. 서지는 실재 확인됨 |
| U-B02 | 3D SBR/PO가 이면각·삼면각에서 보이는 오차 크기의 출처 | Accuracy ±1.0 dB. "제안값, 출처는 원문 대조 대상"으로 명시 |
| U-A02 | 건물 유무 장면의 지면 난수 동일성 | F-128에서 지면을 건물보다 앞에 두는 규칙으로 해소 |
| U-A03 | review_docs·전략서 원문(L-18, L-21, C-3) | B가 실재·내용 일치를 확인함 |
| U-A05 | ρ_az에 창 확장이 포함됐는지 | F-143에서 예측에 개구·창 가중 손실을 넣어 해소 |

## 7. 후속 라우팅
| 대상 스킬/담당 | 항목 | 필수 기준·권한·데이터 위험 | 처분 |
|---|---|---|---|
| 사용자 | F-132 모델 선택 | 물리 모델 범위 변경 | Q-35로 결정(결맞음 반사 + 쌍정 SPM) |
| 메인(이 세션) | F-127 ~ F-157 | 수락 기준 실현 가능성(F-127, F-129 ~ F-131, F-133, F-140, F-143, F-146)과 회귀(F-139) | 문서 개정 완료(fixed). 고침 확인(독립)은 미실시 |
| if-designer | 합성 경로 선택 필드(F-141), metadata.raytracing 스키마(F-142), 경고 코드 등록(F-152), block_deg·ray_spacing 기본값 고정(F-137) | 없음 | IF 설계에서 고정 |
| 구현 전 원문 대조 | Ling 1989, RaySAR, Woop 2013, 1차 SPM 쌍정식, U-B01·U-B02 | 쌍정 SPM은 사슬과 예측이 같은 식을 쓰므로 식 오류를 시험이 잡지 못함 | IF 설계 전에 P1-A13 방식으로 |

- **WARN:** 모두 반영했습니다. 비차단 보류는 없습니다.
- **INFO:** 이번 개정에 함께 반영했습니다.

## 8. 대장 갱신 내역
- **메인 작성:** F-127 ~ F-157을 `graph/edges.csv`에 신규 등록했습니다. 상태는 `fixed`(문서 개정, 미커밋)이고 `verified`가 아닙니다. 독립 고침 확인(D6)을 하지 않았기 때문입니다.
- **검증:** `validate_requirements.py` PASS(REQ 36개), `validate_test_paths.py --strict` MISSING 0 / PLANNED 16.

## 판단 근거
- **수락 기준 실현 가능성(F-127, F-129, F-130, F-131, F-140, F-143, F-146):** 올바른 구현도 통과할 수 없는 기준이었고, 메인이 재계산·코드 대조로 확인했습니다. 구현 전에 반드시 고쳐야 해서 모두 반영했습니다.
- **F-132(물리 모델):** 근사 오차가 허용치보다 크고(약 9 dB), 결맞음 이면각이라는 주성분이 빠졌습니다. 모델 범위를 바꾸는 결정이라 사용자에게 올렸고 Q-35로 정했습니다.
- **F-133(통계):** 결맞음 몫이 지배하도록 판정 장면을 바꾸고, 비결맞음 몫은 스페클과 무관한 경로 진폭 합으로 따로 비교해 seed 의존 실패를 없앴습니다(Q-23과 같은 실패 유형의 예방).
- **CRITICAL 0:** 존재하지 않는 근거의 인용은 없습니다. 출처 4건은 서지가 실재함을 감사자가 확인했고, 본문 대조가 필요한 부분은 UNVERIFIABLE로 분리했습니다.
