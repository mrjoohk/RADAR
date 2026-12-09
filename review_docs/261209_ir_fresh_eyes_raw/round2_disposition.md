# Delta round 2 처분표 — IR 설계 고침 확인 (F-043 ~ F-108)

- 일시: 2026-12-09 / 회차: 2 / 검토: 고침 확인(비독립), 새 검토자 2기
- 보고 파일: `fixcheck_docs.md`(요구사항·IF 문서), `fixcheck_uf.md`(uf.md)
- 입력: 원 지적(`worker_A·B·C.md`), 감사 리포트, 고친 치환 목록(`fix_diff.md`)
- 앞 회차 처분표: 없음. 1회차는 `review_docs/261209_1700_ir_fresh_eyes_audit.md`의 ACCEPTED 표입니다.

## 1회차 지적 고침 판정

| 판정 | 대장 |
|---|---|
| FIXED | 나머지 전부 |
| PARTIAL → 이번 회차에 완결 | F-051(q_back 출력 없음), F-052(solar.enabled와 table 행 해석), F-055(decomposition에 depth 잔존), F-082(검사 UF에 K·J_max 없음), F-096(config 정본 표에 enabled 없음) |
| NOT FIXED | 없음 |

## 이번 회차 발견 처분

| ID | 심각도 | 요지 | 처분 | 근거 | 시험 | 대장 | 재발 |
|---|---|---|---|---|---|---|---|
| D2-D-01, D2-U-01 | WARN | uf.md config 정본 표 solar 행에 enabled 없음 → REQ-007·008 수락 config 거부 | FIXED | uf.md config 표 solar 행 `enabled (true)` | REQ-007·008 수락 시험 | F-109 | RECURRING(F-063과 같은 유형: 키 목록 누락) |
| D2-D-02 | WARN | UF-08-01 광학 방출 항에 R 없음(UF-08-07·REQ-008과 불일치) | FIXED | UF-08-01 Σ w R D B(T_optics) | test_camera_equation | F-110 | RECURRING(F-047 고침 누락분) |
| D2-U-02 | WARN | 실행당 고정 up_ref(ẑ 또는 v̂_h)가 응시점 위를 지나는 정상 비행 109/401프레임을 거부 | FIXED | 후보 ẑ → v̂_h → 옆 방향(ẑ × v̂_h) 중 모든 프레임 통과하는 첫 후보. 이 비행은 시선이 비행 수직면 안이라 옆 방향과 늘 수직(f·ŷ = 0) | test_select_up_reference_candidates_and_errors | F-111 | NEW(F-090 고침이 만듦) |
| D2-U-03 | WARN | up_ref 선택·undefined_roll 담당 UF와 시험 없음 | FIXED | UF-03-04에 select_up_reference 입력·출력·오류·시험, UF-01-05·03-08이 같은 함수 호출, IF-03 실패 모드 추가 | 같은 시험 | F-112 | NEW(F-090 고침이 만듦) |
| D2-U-04 | WARN | 면적 검사는 통과하지만 변 > 16384로 렌더에서 실패(4096 × 16, s = 4) | FIXED | UF-01-05·REQ-006·assumptions·IF-01에 Hs, Ws ≤ 16384 | test_view_above_horizon_rejected 계열 | F-113 | NEW(F-043·F-070 고침 사이 틈) |
| D2-U-05 | WARN | 에너지 잔차가 q_back을 쓰는데 UF-05-05 출력에 없음 | FIXED | UF-05-05 출력 q_back_mean(½(qⁿ + qⁿ⁺¹), 유입 +) | REQ-015 잔차 시험 | F-114 | NEW(F-051 고침이 만듦) |
| D2-U-06 | WARN | 열 메모리 검사 UF-05-01에 K·J_max 입력 없음 | FIXED | 검사를 UF-05-03(J_max를 셈)으로 옮기고 n_frames 입력 추가, if_list·REQ 문구 '층 격자 구성 직후' | test_layer_grid 계열 | F-115 | NEW(F-082 고침이 만듦) |
| D2-U-07, D2-D-N04 | WARN | solar.enabled = false + table 대기에서 θ_s '잘라' 해석이 갈림, REQ에 의미 없음 | FIXED | UF-06-04 "실제 θ_s와 무관하게 최대 θ_s 행(야간 행)", REQ-004 한 줄 | test_table_coverage_and_altitude_warning | F-116 | NEW(F-052·F-096 고침 사이 틈) |
| D2-D-03 | INFO | if_decomposition에 depth 잔존 5곳 | FIXED | key로 통일 | 구조 검사 | F-117 | RECURRING(F-055 PARTIAL) |
| D2-D-04 | INFO | decomposition UF-03-04 요약이 옛 위쪽 규칙 | FIXED | 후보 규칙으로 갱신 | — | F-118 | RECURRING(F-090) |
| D2-D-05 | INFO | UF-04-07 노드에 UF-04-06 의존 표기 없음 | FIXED | [depends on UF-04-06], 입력 방향 w | — | F-119 | RECURRING(F-103) |
| D2-D-06 | INFO | coverage review 머리말 CHAIN BREAK 3건(표는 4행) | FIXED | 4건 | — | F-120 | NEW |
| D2-D-07 | INFO | REQ-015 절점 '약 68개'는 규칙상 69개 | FIXED | n = ⌈2/0.0293⌉ = 69(메인 재계산) | — | F-121 | NEW |
| D2-D-08 | INFO | if_list 오류 표 IF-05 설명에 열 격자·메모리 누락 | FIXED | '기상 범위·열 격자·열 메모리' | — | F-122 | RECURRING(F-105) |
| D2-U-08 | INFO | 새 Edge Case '(시험)'에 대응 시험 이름 없음(UF-06-03 고고도, UF-03-07 fixed) | FIXED | test_homogeneous_high_sensor_bounded_by_column, test_fixed_geometry_replicates_first_time | 두 시험 | F-123 | NEW |
| D2-U-09 | INFO | UF-04-10이 shadow_texel_m를 쓰는데 입력에 없음 | FIXED | 입력 texel_m | — | F-124 | NEW(F-091 고침이 만듦) |
| D2-U-10 | INFO | UF-03-04 Goal·시험 이름이 옛 동작 | FIXED | Goal·시험 이름 갱신 | — | F-125 | NEW |
| D2-U-11 | INFO | 정규화 출력 '온도 K'인데 temp_c는 °C 유지 필요(굴절식) | FIXED | UF-01-02 출력에 예외 명시 | — | F-126 | NEW |

## 설계 메모 처분

| ID | 요지 | 처분 | 근거 | 대장 |
|---|---|---|---|---|
| D2-D-N01 | 열 상한(4 GB + 1 GB)과 초표본 상한(약 5.3 GB)의 합이 8 GB를 넘을 수 있음 | FIXED(규칙 추가) | if_list IF-11: 열 작업 배열은 프레임 루프 전에 해제하고 ThermalResult만 남김. 동시 최대 약 6.3 GB | N/A(설계 규칙) |
| D2-D-N02 | 640 × 512에서 s ≥ 14는 언제나 거부 | ACCEPTED-AS-DESIGN + 표기 | 의도된 보호. assumptions 경계 행에 "s ≤ 13" 명시(탐침: s = 13은 5.69e7, s = 14는 6.60e7) | N/A |
| D2-D-N03 | UF-02-11 ↔ UF-02-08 순환처럼 보임 | ACCEPTED-AS-DESIGN | uf.md UF-02-11이 색인을 먼저 정한 뒤 UF-02-08을 부르는 조립 UF라 순환이 아님 | N/A |
| D2-D-N05 | extinction_per_km 표의 value[]에 접미사 없음 | ACCEPTED-AS-DESIGN | UF-06-03 입력에 '_per_km에서 ×1e-3 변환'으로 책임이 적혀 있음 | N/A |
| D2-U-N01 | N(θ_i) 구적의 최악 오차는 넓은 엽(45°, 2.8e-5) | FIXED(시험 보강) | UF-02-06 Edge Case 시험에 45° 추가, 허용 1e-4. ρ_DHR 영향 ≤ 2e-5 < REQ-013 ±1e-4 | N/A |
| D2-U-N02 | θ_i > 89°에서 0.1° 선형 보간 오차 최대 3.4e-3 | ACCEPTED-AS-DESIGN | 수락 각도 ≤ 80°(4e-7 이하), 스치는 입사의 거울 성분만 해당. UF-02-06 Edge Case에 한계 기록 | N/A |
| D2-U-N03 | κ_eff는 다층 침투 깊이의 근사 | ACCEPTED-AS-DESIGN | THERMAL_DEPTH_SHALLOW 경고 판정에만 씀. 해에는 들어가지 않음 | N/A |
| D2-U-N04 | up_ref가 비행 방향이면 응시점을 지난 뒤 영상 방향이 뒤집힘 | ACCEPTED-AS-DESIGN | 실행 안에서 연속(C-27 의도). 새 규칙에서는 위를 지나는 비행이 옆 방향을 고름. 영상 방향은 metadata R_cam2enu로 알 수 있음 | N/A |

## 판단 근거

- 두 검토자의 인용을 모두 원문과 대조했고, 일치했습니다. 발견 18건(WARN 8, INFO 10)을 채택했고 기각은 없습니다.
- 새 결함 대부분은 1회차 고침이 다른 UF의 입출력을 따라 고치지 않아 생겼습니다. 예를 들어 q_back, K·J_max, 위쪽 기준 선택 담당이 빠졌습니다. 고친 문장 하나만 보지 않고 연결된 계약까지 확인해야 한다는 교훈입니다.
- D2-U-02의 대안 후보(옆 방향)는 수직면 안 비행에서 f·ŷ = 0이 성립하는 기하로 확인했습니다. 다른 궤적의 일반 성질은 구현 단계의 단위 시험으로 확인합니다.
- 수정 뒤 로컬에서 설계 형식 검사 셋을 다시 실행했고 PASS였습니다(REQ 20, IF 11, UF 86).
- 이번 수정은 따로 다시 확인받지 않았습니다(3회차 없음).
