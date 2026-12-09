# Fresh-Eyes Audit — IR 센서 모의기(irsim) 설계 문서 `rd/ir/` 첫 감사

- 일시: 2026-12-09 16:34 ~ 17:00 / 모드: A(설계 문서 자체 감사, 구현 코드 없음) / 성격: 자문. 메인이 근거·필수 기준·범위로 처분
- 감사자: 무맥락 서브에이전트 3기. 파일 매니페스트·루브릭·출력 형식만 전달했고, 세션 해석·기계 검사 결과는 주지 않음
- 원 보고: `review_docs/261209_ir_fresh_eyes_raw/worker_{A,B,C}.md`

## 0. 기계 검사 선행 결과 (Step 0.5)

- graph_checks: 이 저장소에는 `graph/checks_config.json`이 없습니다(템플릿만 있음). 그래서 실행하지 않았습니다.
- 대신 설계 형식 검사 셋을 감사 전에 다시 돌렸고, 모두 PASS였습니다.
  - `validate_requirements.py`: REQ 20
  - `validate_if_design.py`: IF 11, UF 후보 86
  - `validate_uf_design.py`: UF 86
- 이 결과는 감사자에게 주지 않았습니다.

## 1. 범위

| 에이전트 | 담당 | 파일 |
|---|---|---|
| A | 문제 정의·확인 기록·가정·요구사항 | problem_statement, clarification_log, assumptions_and_constraints, requirements(+ if_list 교차) |
| B | IF 설계와 재사용하는 radarsim 함수 | if_list, if_decomposition, uf_if_coverage_review(+ requirements, assumptions, uf 일부, src/radarsim 재사용 함수) |
| C | UF 블록 86개 | uf(+ if_list, assumptions, requirements 일부) |

- 커버리지 결손: 외부 원문(NREL SPA 보고서 표, McAdams, Michalsky·Spencer 원문, ASTM E-490)은 아무도 열람하지 못했습니다.

## 2. 이전 감사/대장 대조표 (필수)

| 구분 | 건수 | 목록 |
|---|---|---|
| RECURRING | 0 | — |
| NEW | 66 | F-043 ~ F-108 |
| RESOLVED | 0 | — |

- 재발률: N/A. `rd/ir/`의 첫 감사라서 비교할 IR 기록이 없습니다.
- 동계 패턴 참고(재발로 세지 않음): RADAR 대장의 결함 유형이 IR 설계에서 다시 나타났습니다.
  - 수락 허용치가 이산화 오차보다 엄격한 유형(F-001, F-002) → F-076 적분 허용치, F-064 45° 판정
  - 개정 뒤 문서 간 표류 유형(F-029, F-032, F-042) → F-053 ~ F-059, F-080
  - 메모리 추정 누락 유형(F-036) → F-070, F-082

## 3. 통계 (중복 병합 뒤)

| 축 \ 심각도 | CRITICAL | WARN | INFO |
|---|---|---|---|
| 모호함 | 0 | 6 | 14 |
| 억지 | 0 | 3 | 3 |
| 오류 | 0 | 30 | 10 |
| 환각 | 0 | 0 | 0 |
| 합계 | 0 | 39 | 27 |

- 원 발견은 76건입니다(A 22, B 24, C 30).
- 인용 대조에서 지어낸 인용은 0건이었습니다.
- 기각은 1건입니다(B-15).
- 겹치는 지적 9건은 병합했습니다: C-01/B-07, C-02/A-07, C-03/A-17, C-13/B-06, C-14/A-20, C-16/B-16, C-17/A-11/B-12, A-04/B-03, A-06/B-09.
- UNVERIFIABLE BU-01은 문서 표현 결함으로 채택했습니다(F-108).
- A-12는 기능 결함이 아니라 판단 근거 미기록이라 WARN에서 INFO로 바로잡았습니다.

## 4. ACCEPTED (66건, 모두 NEW, 모두 문서 수정 완료)

### 실제로 틀린 결과를 낼 결함 (우선순위 높음)

| 대장 | 감사 ID | 심각도 | 위치 | 결함 | 수정 |
|---|---|---|---|---|---|
| F-043 | C-01, B-07 | WARN | uf.md UF-04-01 | 넓이 W·H > 16384를 거부해, 기준 격자(약 2592 × 2080)가 모든 프레임에서 실패 | 변마다 상한 W > 16384 또는 H > 16384 |
| F-044 | C-02, A-07 | WARN | requirements REQ-007, uf UF-06-03 | homogeneous 대기에서 시선 경로는 센서 고도 전체, 태양 경로는 H_s만 써서 3000 m 시선 광학 두께가 전층보다 큼 | 소광계수 β·e^{−z/H_s} 하나에서 τ_v = exp(−βH_s(1 − e^{−h/H_s})/cos θ) |
| F-045 | C-03, A-17 | WARN | uf UF-01-02, REQ-001 | _mk·_pct·_per_km 변환 규칙 없음 → NETD 1000배, FPN 100배, 소광 1000배 오차 가능 | 접미사 변환표 정본을 UF-01-02에 두고 REQ-001 목록을 맞춤 |
| F-046 | C-04 | WARN | uf UF-08-02, A8 | MTF 가중이 A8(흑체 × 응답)과 UF(흑체 × D)에서 다름 | B × R × D로 통일 |
| F-047 | C-05 | WARN | uf IF-07 머리말, REQ-008 | 검출기 신호 l_det에 필터 응답 R이 빠져 DN이 필터 형상을 무시 | l_det = Σ w R D L, 볼로미터 기준 P(T)도 R·α |
| F-048 | C-06 | WARN | uf UF-01-05 | 시야 검사를 첫·끝 프레임에서만 해 응시점 위를 지나는 궤적의 중간 프레임을 놓침 | 모든 프레임 위치에서 검사 |
| F-049 | C-07 | WARN | uf UF-04-08 | float32 키인데 정면 입사(θ_i = 0)에서 bias = 0 → 자기 그림자 | bias에 2⁻²¹·max(\|K\|, 1 m) 항 추가 |
| F-050 | C-08 | WARN | uf UF-02-06 | σ_l = 0.5° 엽을 θ_r·φ_r 고정 격자로 적분해 ρ_DHR ±1e-4를 못 지킬 수 있음 | 거울 방향 극좌표, ψ ≤ 8σ_l에서 적분, 고밀도 대조 시험 |
| F-051 | C-09 | WARN | uf UF-05-07 | 에너지 잔차에서 J/m²와 W/m²를 더함 | Σ(q_surf + q_back)·dt − ΣCΔT, 부호 규약 |
| F-052 | C-10 | WARN | uf UF-06-04·05 | 야간 프레임에서 대기 표가 θ_s ≥ 90°를 덮지 않을 때의 동작 미정, 검사 누락 | 야간 행(≥ 90°) 필수 검사, θ_s를 최대 행으로 자름 |
| F-061 | C-19 | WARN | uf UF-05-01 | 제곱수 아닌 S에서 앞 S개만 써 층화 표본이 한쪽에 몰림 | S는 제곱수만 허용(UF-01-03) |
| F-062 | A-01 | WARN | REQ-015 | 수락 시험의 층 100개가 경계(1 ~ 50층)에 걸림 | 단일층, 절점은 자동(약 68개) |
| F-063 | A-02 | WARN | REQ-001 | 최상위 키에 render가 없어 render 설정이 unknown_key로 거부됨 | render 추가 |
| F-064 | A-03 | WARN | REQ-005, GEOM-IR0 | 움직이는 3프레임 모두에 45° ± 1e-9°를 요구, 시작 위치 미정 | 첫 프레임 위치 (−3000, 0, 3000) m, 판정은 첫 프레임 |
| F-065 | A-04, B-03 | WARN | REQ-016, if_list IF-03 | 정오·자정 영상열에서 플랫폼이 2160 km 이상 이동해 시야 검사에서 거부됨 | sensor.frame.geometry ∈ {track, fixed} 추가 |
| F-066 | A-05 | WARN | REQ-018, if_list 난수 | 열 표본점이 run.seed에 묶여 seed만 다른 실행의 signal_ideal이 달라짐(AC 불성립) | thermal.sample_seed(기본 0)로 분리 |
| F-067 | A-06, B-09 | WARN | REQ-012, if_list IF-10 | 평가 격리 목록에 geometry(투영·태양)·thermal·atmosphere 누락 | 7개 모듈로 통일 |
| F-068 | A-08 | WARN | REQ-017 | 0.2 m 표적이 초표본 간격보다 작아 0.1 화소 질량 중심을 보장할 수 없음 | 한 변 = GSD × 3, s = 8 |
| F-069 | A-09 | WARN | REQ-016 | temperature_map 비교 장면(세분·지면 셀)을 P0로 표현할 수 없음 | 세분 없는 평판, 고정 온도 지면, 평판 화소만 비교 |
| F-070 | A-10 | WARN | assumptions, REQ-006, UF-01-05 | s = 16, 640 × 512에서 SampleField가 약 7.6 GB인데 사전 거부 없음 | Hs·Ws ≤ 6×10⁷ ConfigError(sample_grid_too_large) |
| F-072 | A-13 | WARN | REQ-010 | 시간 NETD 화소 집계 방식 미정 | 전 화소 RMS(UF-10-02와 같은 규칙) |
| F-073 | A-14 | WARN | REQ-004 | 적위 기준식·남중 시각 미정, 0.05°가 기준식 오차와 같은 크기 | Spencer(1971), 천정각 최솟값 탐색, ≤ 0.1° |
| F-074 | B-01 | WARN | if_list IF-09, REQ-011, UF-09-05 | radarsim write_arrays는 ARRAY_NAMES 밖 이름을 거부해 irsim 배열을 쓸 수 없음 | irsim 전용 write_ir_arrays, sha256_file·ArrayStore만 재사용 |
| F-075 | B-02 | WARN | if_list 공유 자료형 | radarsim ConfigValue에 source 필드가 없음 | irsim IrConfigValue(value, unit, defaulted, source) |
| F-076 | B-04 | WARN | REQ-008, uf UF-01-04 | 사다리꼴 L = 200은 SW0 200 K에서 상대 6.8e-4로 1e-6 기준 미달(재계산 확인) | 복합 Simpson, L 홀수 201(계산상 ≤ 3e-7) |
| F-077 | B-05 | WARN | REQ-001 | 위반 사례 '천정각 85°'가 SENSSET 시야에서 실제로는 거부되지 않음(시야 위 끝 86 ~ 88.6°) | 89.5° |
| F-078 | B-08 | WARN | REQ-011, UF-09-03, UF-10-05 | 투영 측정이 metadata의 R을 쓰는데 기록 항목에 없음(IF 사이 사슬 끊김) | frames에 R_cam2enu와 투영 재현값 기록, CB-4 |
| F-079 | B-10 | WARN | if_list IF-02, UF-02-05 | '순수 함수' 소재 모델이 경고를 1회 남기는 상태를 가짐 | clamp_count 반환, 경고는 IF-07 |
| F-081 | B-13 | WARN | if_list IF-01 | 입력에 state_vectors, 실패 모드에 GeometryError 없음 | 추가 |
| F-082 | B-14 | WARN | if_list IF-05, REQ-014 | 열 격자 4×10⁶ 경계에서도 8 GB를 넘을 수 있고, t_frames_k [K, N_f] 상한 없음 | 열 면 구성 직후 메모리 추정 검사(thermal_memory_too_large) |

### 문서 간 표류(정본 하나로 맞춤)

| 대장 | 감사 ID | 심각도 | 내용 | 맞춘 정본 |
|---|---|---|---|---|
| F-053 | C-11 | WARN | 분광 묶음 기본 2¹⁸(if_list) vs 2¹⁶(uf) | 2¹⁶ |
| F-054 | C-12 | WARN | 밝기온도 표 0.01 K + Newton 2회(if_list) vs 1 K + Newton 3회(uf) | 1 K + 3회 |
| F-055 | C-13, B-06 | WARN | 래스터 계약 float64 최소 깊이(if_list·decomposition) vs float32 q 최대(uf) | uf 래스터 공통 규약 |
| F-056 | C-14, A-20 | WARN | 반구 방향 '코사인 가중'(if_list·REQ) vs 균등 입체각 Fibonacci(uf) → cos 이중 곱 위험 | 균등 입체각 + max(0, n·ω) |
| F-057 | C-15 | WARN | 원거리 지면 '소재별'(if_list·D-IR6·REQ) vs '영역별 + 배경'(uf) | 영역마다 1개 + 배경 1개 |
| F-058 | C-16, B-16 | WARN | gsd_aim_m 스칼라(if_list) vs 튜플(uf) | 튜플 |
| F-059 | C-17, A-11, B-12 | WARN | radiance_ap s × s 평균(if_list·decomposition·REQ, 짝수 s에서 1/(2s) 화소 치우침) vs 사다리꼴 대칭 평균(uf) | uf UF-07-06 |
| F-060 | C-20 | WARN | 행렬-벡터 곱(BLAS)으로는 합 순서를 고정할 수 없어 묶음 크기 비트 동일 주장에 근거 없음 | λ 고정 순서 누적 루프, CPU·GPU는 허용 오차 |
| F-080 | B-11 | WARN | CB-1 ~ 3 수정이 if_decomposition에 빠짐 | decomposition 반영 |

### INFO (27건)

| 대장 | 감사 ID | 내용 → 수정 |
|---|---|---|
| F-071 | A-12 | BANDS가 사용자 대역보다 넓은 근거 없음 → 근거 기록(실제 센서 끝단, 라벨 선택용) |
| F-083 | C-18 | 소재·태양 모델 서명(lam_m 인자) 표류 → 격자를 생성 때 묶는 서명으로 통일 |
| F-084 | C-21 | T_ref가 가리키는 키 불명 → weight_t_ref_k·netd_ref_k 명시 |
| F-085 | C-22 | 열 모델 본 해 초기 조건 없음 → 모든 절점 t_start의 T_air |
| F-086 | C-23 | κ_eff 정의 없음 → 직렬 k, 두께 가중 ρc |
| F-087 | C-24 | 굴절 적용 조건이 겉보기 고도(순환) → 참고도 h > −1° |
| F-088 | C-25 | ESF bin 보정 sinc(1/4) 상수 표기 → sinc(νΔ)·sinc(2νΔ) |
| F-089 | C-26 | K = 1 동작 미정 → radarsim 두 함수가 길이 1을 받음을 소스로 확인 |
| F-090 | C-27 | 위쪽 기준이 영상열 중간에 바뀌어 roll 불연속 → 실행당 한 번 고정 |
| F-091 | C-28 | SVF가 UF-04-07에 SunState를 넘기는 방법·텍셀 불명 → 방향 벡터 입력, shadow_texel_m |
| F-092 | C-29 | time_utc `+00:00` 허용 여부 표류 → `Z` 또는 `+00:00`으로 통일 |
| F-093 | C-30 | times_utc일 때 t_int 상한 기준 없음 → 최소 간격 |
| F-094 | A-15 | SW0 점검값 4e5 e⁻(조건 없음) → 4.9e5(82 %), 조건 명시(재계산 일치) |
| F-095 | A-16 | heading·yaw 규약이 REQ 층에 없음 → assumptions 각도 규약 절 |
| F-096 | A-18 | '태양 끔' 키 없음 → solar.enabled |
| F-097 | A-19 | 전도 해석해 시험의 앞면 경계 입력 경로 없음 → front_bc(시험용 인자) |
| F-098 | A-21 | model_assumptions 비교가 자기 참조 → 시나리오별 기대 목록 고정값 |
| F-099 | A-22 | A12에 P0의 V_sky = 1 없음 → 명시 |
| F-100 | B-17 | radarsim violated_rule·ProductError·기타 RadarSimError 대응 없음 → 대응표 보완 |
| F-101 | B-18 | 분광 단위 변환 위치가 실제와 다름 → IF-02·03·06 |
| F-102 | B-19 | 시야 수식 정본 참조 UF-03-04만 → UF-03-04(자세)·03-06(광선) |
| F-103 | B-20 | IF-04 실행 순서에서 그림자 지도가 렌더보다 앞 → UF-04-06 뒤 |
| F-104 | B-21 | 경고 발생 UF 표류 → UF-08-03·05·06 |
| F-105 | B-22 | ConfigError 발생 IF 목록 누락 → IF-03·04·11 추가 |
| F-106 | B-23 | 검증 책임 라벨 표기 차이 → 동치 주석(두 검사 도구가 각자 표기를 요구) |
| F-107 | B-24 | IF-10 기준 함수 이름 표류 → UF 이름으로 |
| F-108 | BU-01 | 커버리지 검토가 '대조 스크립트 통과'라 적었지만 스크립트가 없음 → 일회성 명령이었음을 기록 |

## 5. REJECTED

| 감사 ID | 분류 | 근거 |
|---|---|---|
| B-15 | REJECTED-JUSTIFIED | Michalsky 원식이 남반구에서 방위를 잘못 내는 것은 arcsin 방위식 때문입니다(2차 자료). uf.md UF-03-01은 "방위각은 atan2(−sin H, tan δ·cos φ − sin φ·cos H)로 사분면을 정합니다"라고 적어 해당하지 않습니다. 원문 대조 때 확인 항목으로만 coverage review §5에 남겼습니다. |

## 6. UNVERIFIABLE (결함 아님)

| ID | 필요한 정보 | 상태 |
|---|---|---|
| AU-01, BU-02, CU-03 | NREL/TP-560-34302 예제 표 값(천정각 50.11162°, 방위각 194.34024°) | 문서가 이미 '원문 대조 후 확정'으로 표시함. 구현 전 원문 대조 |
| AU-02, BU-03 | McAdams 대류 계수 원문. Swinbank 계수는 2차 자료로 일치 | A14 '출처 대조 필요' 유지 |
| AU-03 | ASTM E-490 대비 SW 흑체 근사 차이 | A11 추정값 유지, 표 입력으로 비교 예정 |
| CU-01 | radarsim 재사용 API 실재·서명 | 해소: 감사자 B가 소스로 확인. 결함 둘(F-074, F-075)이 나옴 |
| CU-02 | RADAR REQ-026의 부호 규약 | 해소: rd/requirements.md:649 "ε′ − jε″ (e^{jωt} 규약)"로 A18의 (n − jk)²와 일치 |

웹 대조(감사자, 결함 아님):
- Michalsky 1988 서지와 Swinbank 5.31e-13·T⁶ 일치
- Sæmundsson 식 형태 일치
- 1361.16 W/m² 일치
- 사다리꼴 적분 오차(B-04)는 메인이 numpy·scipy로 다시 계산해 같은 값을 얻었습니다(SW0 200 K 6.8e-4, Simpson L = 201에서 2.9e-7).

## 7. 후속 라우팅

| 대상 | 항목 | 필수 기준·권한·데이터 위험 | 처분 |
|---|---|---|---|
| 메인(이 세션) | ACCEPTED 66건 | 설계 문서 안의 수정, 승인 범위 안 | 모두 반영함 |
| 사용자 | 설계 결정 D-IR1 ~ D-IR8 승인 + 감사로 생긴 설계 선택 | 사용자 승인 사항 | 승인 대기(아래 목록) |
| 사용자 | Q-06 성능 상한 | REQ-019 GATE-BLOCKED | 대기 |
| 구현 전 | 원문 대조 6건(§6과 coverage review §5) | 수락 기준값의 근거 | 구현 1단계 전에 evidence_pack/ir/에 기록 |

감사로 생긴 설계 선택(승인 대상에 포함):
- sensor.frame.geometry ∈ {track, fixed}
- solar.enabled
- thermal.sample_seed
- 분광 적분 Simpson(L 홀수, 기본 201)
- irsim 전용 IrConfigValue·IrFileEntry·write_ir_arrays
- homogeneous 대기의 지수 연직 분포
- 위쪽 기준 실행당 고정
- 원거리 지면 영역별
- GEOM-IR0 첫 프레임 위치 (−3000, 0, 3000) m
- 적위 기준 허용치 0.1°

## 8. 대장 갱신 내역

- 메인 작성: `graph/edges.csv`에 F-043 ~ F-108(66건)을 신규 등록했습니다. 상태는 fixed입니다(문서 개정, 미커밋).
- 검증:
  - 수정 뒤 로컬에서 설계 형식 검사 셋을 다시 실행했고 PASS였습니다(REQ 20, IF 11, UF 86).
  - 낡은 표현을 grep으로 확인했고 0건이었습니다(w_trap, 2¹⁸, 0.01 K 간격, 코사인 가중 반구, 소재별 원거리, 기본 L = 200, 첫·마지막 프레임 등).
  - 고침 확인(D6, 비독립)은 아래 §9에 있습니다.

## 9. 고침 확인 round 2 (비독립, 2026-12-09)

- 새 검토자 2기에게 원 지적, 이 리포트, 정확 치환 목록(`261209_ir_fresh_eyes_raw/fix_diff.md`)을 주었습니다. 보고는 `fixcheck_docs.md`, `fixcheck_uf.md`, 처분표는 `round2_disposition.md`입니다.
- 1회차 66건 판정
  - FIXED: 61건
  - PARTIAL: 5건(F-051, F-052, F-055, F-082, F-096)
  - NOT FIXED: 없음
- 고침이 새로 만들거나 남긴 문제는 18건(WARN 8, INFO 10)이었고, 모두 고쳤습니다(대장 F-109 ~ F-126). PARTIAL 5건도 이 수정으로 완결했습니다.
- 가장 큰 것은 1회차의 '위쪽 기준 실행당 고정' 규칙이었습니다. 이 규칙이 응시점 위를 지나는 정상 비행을 거부했습니다(401프레임 중 109). 후보 ẑ → 비행 수평 방향 → 옆 방향 중 모든 프레임을 통과하는 첫 후보로 바꿨습니다.
- 새로 넣은 수식은 검토자가 탐침으로 다시 계산해 맞았습니다: 대기 시선 광학 두께, 그림자 bias, BRDF 정규화, Simpson, ESF 보정, 에너지 잔차.
- 설계 메모 8건 가운데 2건은 규칙·시험을 보강했고, 6건은 설계대로 받아들였습니다.
- 재발: RECURRING 6건(1회차 고침 누락·PARTIAL), NEW 12건입니다. 대부분 고친 문장과 연결된 다른 UF의 입출력을 같이 고치지 않아 생겼습니다.
- round 2 수정 뒤 설계 형식 검사 셋은 PASS입니다. round 2 수정 자체는 다시 확인받지 않았습니다.

## 판단 근거

- 채택 기준은 인용 실재와 실질성입니다. 76건 모두 인용이 원문과 일치했습니다.
- 지적이 파일 안에서 이미 해명된 경우는 B-15 하나였습니다.
- A-11은 uf.md UF-07-06이 이미 짝수 s를 사다리꼴로 처리했지만, if_list·REQ 정의가 틀린 채 남아 있어 표류(F-059)로 병합했습니다.
- 수치 주장은 메인이 다시 계산했습니다(B-04 적분 오차, A-15 SW0 신호 4.9e5 e⁻, B-05 시야 각).
- 감사자 계산과 일치해 채택했습니다.
