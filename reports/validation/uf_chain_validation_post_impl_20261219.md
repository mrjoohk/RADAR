# UF Chain Validation Report — P2-1 구현 후 3-Gate 검증

- Project:   RADAR 고충실도 모의 모델 (항공기 SAR, P0 + P1-3 + P1-2 + P1-1 + P1-4 + P1-5 + P2-1 플랫폼 운동·지구 곡률)
- Date:      2026-12-19 ~ 20
- Commit:    기준 커밋 92fbd77(IR 세션 커밋, P2-1 설계 c547e2d 포함) 뒤의 작업 트리입니다. P2-1 구현과 이 검증에서 고친 것은 아직 커밋하지 않았습니다.
- Validator: uf-chain-validator(공유 스킬)와 프로젝트 검사 스크립트(`evidence_pack/validation/`)
- Scope:     UF 173개(P2-1 신규 14, 개정 29 포함), IF-01 .. IF-12, REQ 56개. `tests/ir`, `src/irsim`은 다른 세션의 작업이라 뺐습니다.
- 이전 판정: `uf_chain_validation_post_impl_20261218.md`(P1-5 범위 159 UF, PASS). P2-1 구현 뒤 첫 검증입니다.

## Summary

| Gate | Result | Issues |
|---|---|---|
| Gate 1 — Implementation / Runtime | **PASS** | 검토 지적 26건: FAIL 7건과 WARN·INFO 14건을 코드·시험으로 고침(A11은 일부), 2건은 설계로 수락(A13 실측, B8 문서화), 1건은 문서만 고침(B9), 1건은 후속으로 남김(B11) |
| Gate 2 — Document-to-Test-Plan    | **PASS** | 0. 선언 989건 모두 존재. 전체 실행에서 89 %였던 `curvature.py`(UF-03-28)는 분기 시험 4개를 더해 100 % |
| Gate 3 — Evidence Pack            | **PASS** | 0. 건너뛴 시험 없음, 실패 없음 |

Overall: **PASS**. 남은 설계 질문과 후속 항목은 "남은 사항"에 적었습니다.

## 실행한 검사

| 검사 | 결과 | 증적 (`evidence_pack/validation/`) |
|---|---|---|
| `validate_requirements.py` / `validate_if_design.py` / `validate_uf_design.py` | REQ 56 / IF 12·UF 173 / UF 173 통과 | — |
| `validate_test_paths.py --root . --strict` | 선언 989건: OK 989 / PLANNED 0 / MISSING 0 / GHOST_FUNC 0 | `test_paths_strict_20261219.txt` |
| `validate_uf_views.py --root .` | SKIP(선택 보기 없음, 요구되지 않음) | — |
| 공통 데이터형 필드 검사 | 56행, 실패 0(BeamCentre 5/5, DerivedQuantities 3/3). 첫 실행이 PlatformState의 `flight_plan`을 필드로 잘못 잡았습니다. 이것은 필드가 아니라 `frame_in`의 열거 값이라 검사기의 제외 목록에 넣었습니다(주석 포함) | `check_contract_fields.py`, `contract_fields_20261219.txt` |
| UF → 코드 대응(P2-1 신규 14, 개정 29) | 43/43 존재 | `check_p21_uf_code_map.py`, `p21_uf_code_map_20261219.txt` |
| 소유자 선언 대조 | 173/173 일치. UF-local 148 / guard-rail+chain 15 / IF-acceptance 10 | `check_ownership.py`, `ownership_20261219.txt` |
| 런타임 스모크 P2-1(이번에 추가, 아래) | CPU, GPU×2 PASS(장면 A·B) | `runtime_smoke_p21.py`, `runtime_smoke_p21_20261219.txt` |
| 전체 시험 a: GEOREG0·P2-1 회귀 네 파일을 뺀 전부(`coverage run`, 별도 프로세스 포함) | **973 passed, 0 skipped, 0 failed**, 2시간 33분 | `pytest_3gate_20261219a.log`, `junit_3gate_20261219a.xml` |
| 전체 시험 b: 토지 피복 E2E, P1-5 회귀, geo 장면 E2E, P2-1 회귀 | **15 passed, 0 skipped, 0 failed**, 5시간 27분 | `pytest_3gate_20261219b.log`, `junit_3gate_20261219b.xml` |
| 보충 시험 c: `test_earth_curvature.py` 전체(새 분기 시험 4개 포함), `test_backprojection.py` 전체 | **24 passed, 0 skipped, 0 failed** | `pytest_3gate_20261219c.log`, `junit_3gate_20261219c.xml` |
| 라인 커버리지(a + b + c 합침) | 96 %(14,861줄 중 563줄 미실행). 90 % 미만 모듈 없음(최저 `evaluation/evaluate.py` 90 %) | `coverage_full_20261219.json`, `coverage_by_module_20261219.txt` |
| UF별 증적 대응(a + b + c junit 합침, 992건) | **173 PASS**(UF-local 148, guard-rail+chain 15, IF-acceptance 10) | `uf_evidence_20261219.txt` |
| REQ별 증적 대응 | 56/56 PASS | `req_evidence_20261219.txt` |
| 검토 지적 처분표 | 26항목 처분. 고친 것마다 고치기 전 코드에서 실패하고 지금 통과하는 시험 | `p21_review_disposition_20261219.md` |

증적 스크립트는 junit 파일 하나를 받으므로 a, b, c를 합친 파일(세션 임시 폴더)로 돌렸습니다. c가 다시 돌린 시험은 c의 기록을 썼습니다. 세 원본 junit은 위 경로에 있습니다.

## Gate 1 Findings

uf.md의 P2-1 블록(신규 14, 개정 29)을 코드와 대조했습니다. 무맥락 검토자 두 명(읽기 전용)이 나눠 보았습니다.
- A는 config·궤적·자세·곡률(UF-01-02/03/04/13, UF-02-03 ~ 12, UF-03-05, UF-03-28)을 맡았습니다.
- B는 신호·결상·보정·산출물·실행기·평가(IF-04, 05, 06, 07, UF-08-06/12/44 ~ 49, IF-09, UF-12-04)를 맡았습니다.

탐침이 있는 지적은 이 세션에서 다시 돌려 재현한 뒤에만 채택했습니다. 고친 것마다 시험을 먼저 썼고, 고치기 전 코드에서 실패함을 확인했습니다(A 11개, B 5개). 시험만 강화한 A10, A11, B6은 지금 코드에서 처음부터 통과합니다. 전체 처분은 `evidence_pack/validation/p21_review_disposition_20261219.md`에 있고, 검토 보고와 탐침은 `p21_review_20261219/`에 있습니다.

| 위치 | Status | 문제 | 수정 (적용함) |
|---|:---:|---|---|
| `evaluation/metrics.py`, `evaluation/pol_eval.py` (UF-08-06, P1-2 편파 평가) | FAIL→FIXED (B1) | UF-08-06에 더한 칩 복조가 칩을 자기 반송파로 복조한 채 돌려주어, P1-2 채널 위상이 깨졌습니다(이면각 HH−VV 112°, 예측 180°). | 복조는 새 `interpolate_chip` 안에서만 합니다. 복조, 보간, 그다음 세밀 격자에서 반송파를 되돌립니다. `pol_eval._peak_values`의 대체 경로도 같은 함수를 씁니다. 탐침: 180.000°, \|VV/HH\| 1.000 |
| `config/platform.py`, `config/validate.py` (UF-01-04, UF-01-03) | FAIL→FIXED (A1, A2) | flight_plan 모드에 계획이 없으면 KeyError가 났습니다. 빔 중심 단계의 TrajectoryError가 ConfigError로 바뀌지 않았습니다. | missing_required(platform.flight_plan)를 냅니다. TrajectoryError는 ConfigError(platform.flight_plan, out_of_range)로 감싸고 detail에 원 메시지, t_s, run.seed를 적습니다 |
| `curvature.py`, `config/platform.py`, `types.py`, `products/platform_meta.py`, `config/geo.py` (UF-03-28, UF-01-03) | FAIL→FIXED (A3) | 파일 메시의 기준점이 늘 [0, 0, 0]이었습니다. 그래서 8 km 밖의 파일 메시가 내려가지 않았고, 60 km 밖도 받아들였습니다. | 기준점은 읽은 ENU 꼭짓점의 평균입니다. IF-01이 구해(`file_mesh_refs`) `DerivedQuantities.curvature_mesh_refs`로 IF-03과 metadata에 넘깁니다. 50 km 규칙도 같은 점을 씁니다 |
| `curvature.py` (UF-03-28) | FAIL→FIXED (A4) | frame 원점의 2D 면도 회전된 3D 다각형으로 바뀌어 표본화 경로가 달라졌습니다. | R = I이면 2D 형식을 그대로 둡니다. R ≠ I이면 명세대로 회전한 3D 다각형입니다 |
| `trajectory.py` (UF-02-03) | FAIL(낮음)→FIXED (A5) | 객체 필드가 더 있는 P1-5 npz를 읽지 못했습니다. | t_s, pos_m, vel_mps와 P2-1 필드만 읽습니다 |
| `pulse_profile`, `p21_eval.py` (UF-08-44 ~ 49) | FAIL(모서리)→FIXED (B2) | 선택된 펄스가 없는 표적에서 빈 배열에 `np.max`를 불렀습니다. | 그 표적을 건너뛰고 사유를 기록합니다 |
| `config/validate.py`, `config/platform.py` (UF-01-03) | WARN→FIXED (A6, A7, A8) | 곡률 격자가 수신창 영역에 빠졌습니다. 생성 궤적 기하 오류에 run.seed와 모자란 양이 없었습니다. 관측 쪽을 개구 중심에서만 판정했습니다. | 9 × 9 격자를 옮긴 최저·최고 평면을 영역에 더합니다(`curvature_grid_view`). 오류에 run.seed와 "short by N samples"를 적습니다. 관측 쪽은 모든 펄스에서 판정합니다(`check_side_per_pulse`) |
| `flight.py`, `attitude.py` (UF-02-08, 02-09, 02-11) | WARN·INFO→FIXED (A9, A14, A15) | 극 위도 오류와 비유한 자세 오류에 시각이 없었습니다. 수평 속도 0에서 NaN이 나왔습니다. | 오류에 적분 단계의 시작 시각을 적습니다. `aperture_reference`가 TrajectoryError를 냅니다 |
| `p21_eval.py` (UF-08-44 ~ 49) | WARN·INFO→FIXED (B3, B4, B5, B7, B10) | 빔 밖 표적에서 inf가 나왔습니다. 칩 Skipped가 평가 전체를 멈췄습니다. 곡률 참값이 체인의 기록에서 나왔습니다. 부개구가 행 하나였습니다. 건너뜀 이름이 요청과 달랐습니다. | "target outside beam"으로 건너뜁니다. 표적마다 `skipped`에 기록하고 계속합니다. 참값은 config 표적에서 UF-08-47 `height_above`로 풀고, 기록과의 거리는 `record_error_m`입니다. 부개구는 (표적, l)마다 한 행입니다. 건너뜀 이름은 요청 항목(peaks 또는 psf)을 따릅니다 |
| 시험(A10, A11, A12, B6) | WARN(시험)→FIXED | 경계값 시험, 수신창 위치 시험, Vincenty 기준 시험이 약했습니다. 인라인 메시 transform 분기는 도달할 수 없었습니다. | 시험을 더했습니다(A11은 일부, 남은 사항 참조). 죽은 분기는 지우고 해당 시험은 인라인 메시만 봅니다 |

**설계로 수락:**
- A13: IF-01은 여백을 넣기 전 구간에서, IF-02는 모든 펄스에서 u_ref를 구합니다. 실측 차는 최대 4.0·10⁻⁵ rad(Ψ의 0.29 %)이고, 펄스 여백 0.01 Ψ 안에 듭니다. TURB0 3.0·10⁻⁵, CRAB0 2.2·10⁻¹², 개구 중 선회 1.7·10⁻⁶, 스모크 A 4.0·10⁻⁵ rad입니다. UF-01-03에 적었습니다.
- B8: 칩 복조는 P0 실행에도 적용됩니다. 그 영향은 Gate 3 아래에 적었습니다.

**문서 정리(모두 "3-Gate(2026-12-19)" 표시):** UF-01-03(오류 사례를 echo_exceeds_pri로 고침), UF-01-13, UF-02-06, UF-02-08, UF-02-09, UF-02-12, UF-03-28, UF-08-05, UF-08-06, UF-08-47, UF-08-49(B9: p21 기록이 없으면 skipped에 적는다), UF-06-02(B11 후속 메모). `rd/if_list.md`의 DerivedQuantities 행에 `curvature_mesh_refs`를 더했습니다.

**런타임 스모크 P2-1(`runtime_smoke_p21.py`):**
- 장면 A는 지구 곡률을 켠 복합 장면입니다.
  - 비행: 바람 크랩을 받는 수평 계획에 난류와 자세 섭동을 넣었습니다.
  - 안테나: 안정화 모드, 장착 squint 3°.
  - 표적과 산출물: 점 표적 셋과 분포면, 산출물 raw·slc·sigma0_db·platform_attitude·platform_flight.
  - 결과:
    - CPU 대비 GPU 최대 |ΔSLC|/max|SLC| = 2.20·10⁻⁹이고, GPU 두 실행은 비트 동일합니다.
    - 경고는 없습니다. 점 표적 정점은 0.1 화소 안에 있습니다(최악 0.024).
    - ψ_c는 4.47° ~ 4.63°, 크랩은 −3.0002°입니다.
    - p21 항목 셋(doppler, psf, curvature)을 모두 측정했습니다.
- 장면 B는 수평 5 s, 선회 30 s(뱅크 2°, 롤 속도 4°/s), 수평 25 s이고, 펄스가 모두 선회 중(15.9 ~ 18.1 s)에 있습니다.
  - CPU 대비 GPU 4.99·10⁻¹⁰이고, GPU 두 실행은 비트 동일합니다.
  - 경고가 없고, 정점은 최악 0.009 화소입니다.
  - 선회 중에는 u_ref가 돌아 격자 방위 간격을 0.8배로 좁혔습니다. 첫 시도는 검증기가 grid_undersampled로 막았는데, 올바른 동작입니다.
- 두 장면 모두 플랫폼 산출물이 모든 실행에서 비트 동일합니다.

**사슬 연속성:** 통합·E2E 시험이 모두 통과했습니다. 경계 변경은 다음뿐입니다.
- 선택 필드 `DerivedQuantities.curvature_mesh_refs`와 `grid.z_span_m`(내부 config 보기)이 추가되었습니다.
- 오류 키·사유 문구가 바뀌었습니다.
- p21 평가 기록의 행 형식(부개구 (표적, l)마다)과 `record_error_m`이 바뀌거나 추가되었습니다.

수정 파일의 줄바꿈 형식은 모두 그대로입니다(CRLF 파일은 줄바꿈 보존 도구로만 고쳤습니다).

## Gate 2 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| 소유자 선언 | PASS | 173/173 선언, uf.md와 if_decomposition.md 불일치 0 |
| 시험 경로 존재 | PASS | 989/989. 검토 수정 시험과 분기 시험 4개를 해당 UF의 Verification Plan에 선언 |
| UF-local 커버리지 ≥ 90 % | PASS | P2-1 모듈: `curvature.py` 100 %(분기 시험 추가 전 89 %), `flight.py` 98 %, `attitude.py` 95 %, `config/platform.py` 93 %, `evaluation/p21_eval.py` 93 %, `evaluation/platform_ref.py` 98 %, `products/platform_meta.py` 96 %, `trajectory.py` 94 %, `imaging/form_slc.py` 98 %, `evaluation/metrics.py` 98 %, `config/validate.py` 95 %. 전체 최저는 `evaluation/evaluate.py` 90 % |
| 분기 시험 추가 | 보충 | 전체 실행에서 `curvature.py`가 89 %였습니다. 체적 표적(2D·3D), 3D 다각형 기준점, 기준점 없는 파일 메시, 빈 법선 입력, 수렴하지 않는 Newton 풀이를 보는 시험 4개를 더했습니다. 이미 구현된 분기라 코드는 바꾸지 않았고, 시험은 처음부터 통과했습니다(실패 우선 대상이 아님) |
| Beyonce 규칙 | PASS | 지운 시험은 없습니다. A12에서 도달할 수 없는 인라인 메시 transform 분기를 지우며, 그 분기를 보던 시험 하나를 인라인 메시만 보도록 고쳤습니다. 파일 메시 경로는 A3 시험이 새로 봅니다. `test_tile_uses_per_pixel_beam_centre`는 같은 10 dB 조건을 나눗셈 없이(a > 10^(10/20)·b) 쓰도록 바꿨습니다. b = 0에서 나던 0으로 나누기 경고를 없앤 것이고, 판정은 같습니다 |
| 시험 이름 품질 | PASS | 새 시험은 동작과 조건을 이름에 씁니다(예: `test_side_check_on_every_pulse`, `test_file_mesh_without_loaded_reference_is_refused`) |

## Gate 3 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| UF-local·사슬 증적 | PASS | **173 PASS**(UF-local 148, guard-rail+chain 15, IF-acceptance 10), junit에 통과 기록이 있습니다 |
| REQ 증적 | PASS | 56/56 PASS. REQ-050 ~ 056 수락 실측값은 `reports/impl/uf_impl_report_20261219_p21.md`와 `evidence_pack/p2_platform/`에 있습니다. REQ-055의 TURB0 방위 PSLR은 LEVEL0-5 대비로 판정합니다(Q-60) |
| 건너뛴 시험 | PASS | 0건(a 973, b 15, c 24) |
| 증적 시점 | PASS | `src/radarsim`의 마지막 수정(12-19 16:26) 뒤에 스모크와 실행 a를 시작했습니다(16:32). 그 뒤 바뀐 시험 파일 둘(`test_earth_curvature.py`, `test_backprojection.py`)은 c에서 다시 돌렸습니다 |
| 선택 보기(uf_split) | SKIP | 없음, 요구되지 않음 |

**경고 4건(실패 아님):**
- `test_backprojection.py:176`의 0으로 나누기는 위에서 고쳤습니다.
- `test_sbr_tracing::test_non_finite_field_is_refused`의 fresnel.py RuntimeWarning 셋은 P1-1 시험이 일부러 NaN 유전율을 넣어 생깁니다. 그 시험은 RaytracingError를 기대하고, P2-1과 무관합니다.

**B1·B8 칩 복조의 수치 영향(HEAD 대비, 전체 실행 기록):**
- `reports/psf_bandset/summary.json`:
  - IRW 변화는 ≤ 0.0083 %입니다.
  - PSLR·ISLR 변화는 ≤ 0.052 dB입니다. 가장 큰 것은 L 대역 Hamming 거리 PSLR로, −40.171에서 −40.119 dB가 되어 이론값 −40.086 dB 쪽으로 움직였습니다.
- `reports/fast_mode/*.json`: 빠른 모드 차이가 ≤ 0.0032 dB 바뀌었습니다.
- `evidence_pack/p1_raytracing/canonical/order3.json`(P1-1 정준 표적 기록)은 B1의 편파 정점 판독 때문에 바뀌었습니다.
  - 이면각 HH 진폭: 28.278 → 28.318.
  - 동편파 위상: 그대로 180.0° ± 0.003°.
  - 교차 편파: −85.9 → −94.2 dB.
  - 다시 돌리면 바이트 단위로 같으므로, 코드에서 나온 변화입니다.
- 이 세 기록은 P2-1과 함께 남깁니다.
- 처분표의 B8 문장은 처음에 "≤ 0.01 %"라고 적었는데, 이는 IRW에만 맞습니다. 이 수치로 고쳤습니다.

**되돌린 파일과 손대지 않은 파일:**
- 시간 필드만 바뀐 `block_error.json`(p1_raytracing), `georeg0_class_shares.json`, `p1_geo_georeg0.json`, `p1_volume_georeg0.json`은 되돌렸습니다.
- `evidence_pack/p1_scattering/canonical_polarimetry/*.json`, `evidence_pack/p1_raytracing/urban0/equivalence.json`, `reports/performance/p1_raytracing_urban0.json`은 이 검증 전부터 바뀐 채였으므로 손대지 않았습니다.

## 남은 사항

- **A11(일부만 고침):** 수신창이 생성 펄스 위치에서 나옴은 시험했습니다. 다만 직선에서는 통과하고 선회에서만 실패하는 PRF 장면은 시험으로 만들지 않았습니다. 생성 궤적의 PRF 규칙 자체는 `test_prf_rules_use_generated_flight`가 봅니다.
- **B11(후속):** P2-1 축이나 aperture_ref가 있으면 K_g를 GPU 백엔드에서도 CPU로 계산합니다. 값은 같고 느려질 뿐인데, 그 사실을 기록하지 않습니다. `calib_gpu`에 펄스별 축과 화소별 ψ_c를 넣는 일은 UF-06-02에 후속으로 적었습니다.
- **검토자가 하지 않은 것:**
  - 두 검토자는 E2E와 긴 통합 시험을 돌리지 않았습니다. 이 시험들은 전체 실행 a·b에서 돌았습니다.
  - B는 UF-07-01 가정 문장을 `rd/assumptions_and_constraints_p2.md`와 한 단어씩 대조하지 않았습니다.
  - 원시 에코의 진폭·부호 규약은 독립적으로 유도하지 않았습니다. ATT0 펄스 프로파일(±0.2 dB)과 CRAB0 도플러 수락 시험이 간접적으로 봅니다.
- P2-1 가정 P2-A1 ~ P2-A10은 Unvalidated입니다.
