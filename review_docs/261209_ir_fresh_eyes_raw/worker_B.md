### 발견
- ID: B-01 / 축: 오류 / 심각도: WARN
  위치: rd/ir/if_list.md:283 / 인용: "배열 쓰기는 `radarsim.products.metadata.write_arrays`와 `sha256_file`을 재사용합니다." / 설명: 실제 `write_arrays`는 이름이 radarsim `ARRAY_NAMES = ("raw", "rc", "slc", "beta0_db", "sigma0_db", "slc_subaperture", "platform_state")`(src/radarsim/products/metadata.py:26)에 없으면 `ProductError("unknown product ...")`를 냅니다(metadata.py:391-392, hdf5 경로 :342-343). 그래서 irsim 배열(dn, signal_ideal, … truth_v_sky, if_list.md:280)은 npy·hdf5 둘 다 거부됩니다. 반환 FileEntry(types.py:514-519)에는 IrProductBundle이 요구하는 `unit` 필드도 없습니다. / 제안: write_arrays를 그대로 재사용할 수 없다는 점을 설계에 반영해 irsim 전용 기록 함수를 두거나, 재사용 범위를 sha256_file·ArrayStore로 줄이세요.
  의존: 없음

- ID: B-02 / 축: 오류 / 심각도: WARN
  위치: rd/ir/if_list.md:93 / 인용: "preset 값은 개별 키가 없을 때만 채우고 defaulted = true, source = \"preset:<이름>\"으로 표시합니다." / 설명: 재사용한다고 적은 radarsim `ConfigValue`(if_list.md:57)는 `value, unit, defaulted` 세 필드뿐인 frozen dataclass입니다(src/radarsim/types.py:27-31). `source` 표시를 담을 곳이 없습니다. / 제안: irsim 자체 ConfigValue를 정의하거나, preset 출처를 담을 별도 필드·자료형을 명시하세요.
  의존: 없음

- ID: B-03 / 축: 오류 / 심각도: WARN
  위치: rd/ir/if_list.md:141 / 인용: "times_utc가 주어지면 플랫폼 시각은 첫 times_utc를 기준으로 상대 초입니다." / 설명: 직선 궤적은 `start + speed·(t − t[0])`이고 속도는 50~300 m/s로 강제됩니다(src/radarsim/trajectory.py:33-39). REQ-016 수락의 "정오와 자정 두 시각"(requirements.md:586)에서는 둘째 프레임 플랫폼이 응시점에서 2160~12960 km 떨어지므로, UF-01-05의 "시선 천정각이 89.9°를 넘는 광선" 거부(uf.md:157)에 걸려 일주기 영상열 실행 자체가 막힙니다. Q-06 P1 기준 장면(1 h 간격 24장)도 같습니다. / 제안: 일주기 영상열용 플랫폼 정의를 추가하세요. 예를 들어 프레임마다 같은 위치에 두는 정지·프레임별 기하 모드나, 프레임 시각과 궤적 시각을 분리하는 규칙입니다.
  의존: 없음

- ID: B-04 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf_if_coverage_review.md:60 / 인용: "| IF-07 | 플랑크·대역 적분(REQ-008 1e-6) | UF-07-01, 07-04 | PASS |" / 설명: REQ-008 수락(requirements.md:284, "scipy.integrate.quad로 구한 독립 기준 ... 대비 상대 오차 ≤ 1e-6이다(기본 L = 200)")을 사다리꼴 L = 200·평탄 응답으로 재계산했습니다. 상대 오차는 SW0이 200 K 6.9e-4·300 K 2.7e-4·1000 K 8.7e-6, MW0이 200 K 1.3e-5·300 K 2.8e-6, LW0이 200 K 1.2e-6·300 K 1.6e-6·1000 K 4.2e-6입니다. 설계한 적분 방식(if_list.md:59 사다리꼴 가중)으로는 이 수락 기준을 만족하지 못하는데, 덮음 판정은 PASS입니다. / 제안: 허용치를 사다리꼴 오차에 맞추거나, 적분 방식(고차 구적·L 증가)이나 비교 기준(같은 격자의 기준값)을 바꾸고 덮음 판정을 다시 하세요.
  의존: 없음(재계산: numpy 2.4.3·scipy 1.17.1, 상수는 assumptions_and_constraints.md:9-11)

- ID: B-05 / 축: 오류 / 심각도: WARN
  위치: rd/ir/requirements.md:38 / 인용: "응시점 시선 천정각 85°(시야 위쪽이 수평선 위)" / 설명: SENSSET 시야로 계산하면 응시 천정각 85°에서도 시야 위 모서리(여유 4화소 포함)의 천정각은 LW0 ≈ 88.6°(IFOV 240 μrad × 256 화소), SW0·MW0 ≈ 86.1°입니다. UF-01-05의 거부 조건 "dir_z ≥ 0"과 "89.9°를 넘는 광선"(uf.md:154, 157)에 걸리지 않으므로, REQ-001이 기대하는 view_above_horizon이 나지 않습니다. 이 사례는 IF-01 실패 모드(if_list.md:98)의 수락 근거입니다. / 제안: 위반 사례의 응시 천정각을 시야 반각 + 여유보다 수평선에 가깝게(예: ≥ 89°) 바꾸거나, 그 사례에 쓸 센서를 명시하세요.
  의존: 없음

- ID: B-06 / 축: 오류 / 심각도: WARN
  위치: rd/ir/if_list.md:166 / 인용: "`RasterEngine.raster(tris_proj float64 [F,3,3], width, height) → (depth float64 [H,W], tri_id int32 [H,W])` ... GPU(CuPy RawKernel, 원자적 최소 깊이 + 같은 깊이는 작은 tri_id)" / 설명: IF 계약과 if_decomposition.md:176·181("depth float64", "원자적 최솟값")은 float64 깊이의 최솟값을 남깁니다. UF 정본은 "key: float32 [H,W](빈 표본 −inf)"·"q가 가장 큰 삼각형"·"atomicMax"(uf.md:711, 720, 751)이므로, 반환 형식과 비교 방향이 문서마다 다릅니다. / 제안: IF-04 계약과 if_decomposition을 uf.md의 (float32 q, 최대) 규약으로 맞추세요.
  의존: 없음

- ID: B-07 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:729 / 인용: "W·H > 16384: RenderError(\"raster_too_large\")" / 설명: I/O 계약은 "표본 격자 크기 ≤ 16384"(uf.md:718, 변별 상한으로 읽힘)입니다. 그런데 면적 W·H > 16384(128 × 128)를 거부하면, 기준 장면 640 × 512, s = 4의 표본 격자(약 2592 × 2080)가 모든 프레임에서 RenderError가 됩니다. / 제안: 조건을 "W > 16384 또는 H > 16384"로 고치세요(면적 상한은 UF-04-04의 6×10⁷과 맞추세요).
  의존: 없음

- ID: B-08 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:1912 / 인용: "pose 기록값(metadata: origin, R, focal, pitch, nx, ny)" / 설명: IF-10 투영 오차 측정은 metadata의 자세 회전 R을 입력으로 받습니다. 그러나 metadata를 만드는 UF-09-03은 "프레임마다 t_utc·pos_m·태양"만 기록하고(uf.md:1746), REQ-011 metadata 목록도 "frames[t_utc, pos_m, sun]"뿐입니다(requirements.md:391). 생산 쪽에 R이 없어 IF-09 → IF-10 사슬이 끊기는데, 커버리지 검토(uf_if_coverage_review.md:114)는 IF 안 사슬만 확인했습니다. / 제안: metadata frames에 R_cam2enu(또는 aim_point_m)와 focal·pitch를 기록 항목으로 명시하세요.
  의존: 없음

- ID: B-09 / 축: 오류 / 심각도: WARN
  위치: rd/ir/if_list.md:306 / 인용: "`irsim.evaluation`은 irsim.scene·render·thermal·atmosphere·radiometry·sensor를 import하지 않습니다." / 설명: 금지 목록에 irsim.geometry(UF-03-01 태양 위치, UF-03-05 투영, if_decomposition.md:6 모듈 배치)가 없습니다. 그래서 커버리지 검토가 내세우는 의도된 독립 중복 "UF-03-05 ↔ UF-10-05"(uf_if_coverage_review.md:126)와 태양 기준(UF-10-06)의 독립성을 import 검사 시험이 지키지 못합니다. / 제안: import 금지 목록에 irsim.geometry(필요하면 irsim.config도)를 더하세요.
  의존: 없음

- ID: B-10 / 축: 오류 / 심각도: WARN
  위치: rd/ir/if_list.md:118 / 인용: "소재 모델 객체는 순수 함수(상태 없음)이고, CPU/GPU 배열 모두 받습니다(xp 인자)." / 설명: UF-02-05는 방사율 평가 중 θ > θ_max일 때 "경고 EMISSIVITY_ANGLE_CLAMPED를 1회 남깁니다"(uf.md:335)라고 합니다. 1회 여부를 기억하는 상태와 IrRunLog 접근이 필요하므로 '순수 함수' 계약과 모순됩니다. 이 경고는 IF-02·IF-07 Failure Modes 어디에도 없습니다. / 제안: 클램프 발생을 반환값(플래그·개수)으로 돌려주고, 호출 IF(IF-07)가 경고를 남기도록 계약을 고치세요.
  의존: 없음

- ID: B-11 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf_if_coverage_review.md:114 / 인용: "수정 뒤 각 IF 안의 UF 출력 → 입력 형식이 이어지는 것을 확인했습니다." / 설명: CB-1·CB-3 수정이 uf.md에만 반영되었습니다. if_decomposition.md는 여전히 UF-01-07을 "[depends on UF-01-01 ~ 06]"(:45)로 두어 UF-03-03·03-07 의존이 없습니다. UF-07-03 출력도 "T [Hs,Ws], (P1) v_sky [Hs,Ws]"(:332)로 mat_idx가 없고, UF-02-08의 "material index"(:95)도 생산 UF가 없습니다. / 제안: CB-1~3 수정을 if_decomposition.md에도 반영하세요.
  의존: 없음

- ID: B-12 / 축: 오류 / 심각도: WARN
  위치: rd/ir/if_list.md:235 / 인용: "radiance_ap: float32 [ny,nx](화소 안 s × s 표본 l_band 평균)" / 설명: D-IR1 중심 정렬 격자에서 s가 짝수일 때 s × s 블록 평균은 화소 중심에서 1/(2s) 화소 치우칩니다. 그래서 UF 정본은 "(s + 1) × (s + 1) 블록에 사다리꼴 가중"(uf.md:1449)을 씁니다. IF 계약과 if_decomposition.md:348("화소 s × s 블록 평균")이 UF와 다릅니다. / 제안: IF-07 출력 계약과 if_decomposition의 평균 정의를 uf.md 규칙으로 맞추세요.
  의존: 없음

- ID: B-13 / 축: 오류 / 심각도: WARN
  위치: rd/ir/if_list.md:86 / 인용: "config: dict | pathlib.Path(.yaml/.yml/.json, UTF-8), 키 집합은 IrConfigSchema(키별 type·unit·range·default·consumers)" / 설명: UF-01-07은 "config: dict | Path | str, has_state_vectors: bool, state_vectors: StateVectors | None"을 입력으로 받습니다(uf.md:198). 또 UF-03-07의 GeometryError를 전파합니다(uf.md:206). IF-01 Input Contract에는 state_vectors가 없고, Failure Modes(if_list.md:96-99)와 오류 표(:26-28)에는 IF-01의 GeometryError가 없습니다. / 제안: IF-01 입력에 state_vectors를, 실패 모드에 GeometryError(degenerate_pointing·궤적 범위)를 더하세요.
  의존: 없음

- ID: B-14 / 축: 오류 / 심각도: WARN
  위치: rd/ir/if_list.md:196 / 인용: "격자 셀 수 > 4×10⁶ → ConfigError(thermal_grid_too_large)" / 설명: 허용 경계에서도 선언한 호스트 메모리 ≤ 8 GB(assumptions_and_constraints.md:60)를 넘을 수 있습니다. 셀 4×10⁶ × 층 50 × 절점 ≥ 3 × 8 B이면 온도 배열 하나가 약 4.8 GB이고, `ThermalResult.t_frames_k: float32 [K, N_f]`(if_list.md:74)는 K = 10000이면 160 GB입니다. 그런데 사전 메모리 검사가 없습니다. 프레임 결과를 쌓지 않는다는 IF-11 원칙(if_list.md:329)과도 어긋납니다. / 제안: N_f·J·K 기반 메모리 추정 상한 검사를 IF-01/IF-05 실패 모드에 넣고, t_frames_k를 프레임별로 내보내거나 상한을 정하세요.
  의존: 없음

- ID: B-15 / 축: 환각 / 심각도: WARN
  위치: rd/ir/if_list.md:142 / 인용: "태양 위치는 Michalsky(1988) + 굴절 보정입니다(A10)." / 설명: 공개 구현 문서에 따르면 원 Michalsky 알고리즘은 남반구에서 동작하지 않아 Spencer(1989) 보정이 필요합니다. 설계는 위도 [−89, 89]°를 허용하면서(assumptions_and_constraints.md:85) 이 보정을 언급하지 않습니다. 검증 URL: https://solposx.readthedocs.io/en/stable/generated/solposx.solarposition.michalsky.html / 제안: A10·UF-03-01에 Spencer(1989) 방위 보정을 넣고 남반구 기준 사례를 시험에 더하세요.
  의존: 원문(Michalsky 1988, Spencer 1989) 미열람. 웹 2차 자료로 판정

- ID: B-16 / 축: 오류 / 심각도: INFO
  위치: rd/ir/if_list.md:58 / 인용: "`gsd_aim_m: float64`" / 설명: UF-01-05는 "gsd_aim_m: (float64, float64)"(uf.md:148)를 내고, config 정본은 "min(gsd_aim)"(uf.md:20)을 씁니다. 공유 자료형 정본(if_list)과 형식이 다릅니다. / 제안: IrDerived의 gsd_aim_m을 튜플로 고치세요.
  의존: 없음

- ID: B-17 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/if_list.md:37 / 인용: "같은 code·key·detail로 위 하위형에 옮기고, 원 예외는 `__cause__`로 둡니다. 대응은 radarsim ConfigError → ConfigError, TrajectoryError → GeometryError, BackendError → BackendError입니다" / 설명: radarsim ConfigError의 code는 항상 "config_error"이고 규칙은 별도 속성 violated_rule입니다(errors.py:47-52). 그런데 이 규약은 violated_rule 이전을 말하지 않습니다(UF-01-01은 "같은 key·violated_rule·detail", uf.md:39). 재사용 함수 write_arrays·validate_metadata·allocate_array_store가 내는 radarsim ProductError와 trace_context의 기반형 RadarSimError("nested_trace")(trace.py:44)는 대응표에 없습니다. / 제안: 대응표에 violated_rule 이전과 ProductError → ProductError, 기타 RadarSimError 처리를 더하세요.
  의존: 없음

- ID: B-18 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/if_list.md:13 / 인용: "분광 복사휘도는 내부에서 W/(m²·sr·m)이고, 산출물·표는 W/(m²·sr·μm)입니다. 변환은 IF-06(표 입력)과 IF-09(기록)에서만 합니다." / 설명: IF-09 산출물에는 분광 배열이 없어(if_list.md:280) 기록 시 변환이 사문입니다. 태양 분광 조도 표 변환은 IF-03에서 합니다(if_decomposition.md:132 "μm → m 변환"). 분광 조도(W/(m²·μm))의 변환 위치 규칙도 없습니다. / 제안: 변환 위치를 IF-03(태양 표)·IF-06(대기 표)·IF-02(소재 표)로 실제에 맞게 적으세요.
  의존: 없음

- ID: B-19 / 축: 오류 / 심각도: INFO
  위치: rd/ir/if_list.md:94 / 인용: "수식의 정본은 uf.md UF-03-04입니다." / 설명: 시야 검사에 쓰는 핀홀 광선 식은 UF-03-06 pixel_rays(uf.md:647)에 있습니다. UF-03-04는 자세 행렬 계산이고, if_decomposition.md:37도 "UF-03-04 ~ 06"으로 적습니다. / 제안: 정본 참조를 UF-03-04(자세)·UF-03-06(광선)으로 고치세요.
  의존: 없음

- ID: B-20 / 축: 오류 / 심각도: INFO
  위치: rd/ir/if_decomposition.md:172 / 인용: "[→ sequential] (UF-04-04 ‖ UF-04-07) → UF-04-03 → UF-04-01/02 → UF-04-05 → UF-04-06 → UF-04-08 → UF-04-09 → UF-04-12" / 설명: 그림자 지도 범위는 "렌더링된 표본 점들의 경계 상자 + 객체 경계 상자"(if_list.md:169)입니다. 그래서 UF-04-07은 UF-04-06 뒤여야 하고, uf.md:987도 그 순서입니다. 이 줄은 UF-04-07을 맨 앞에 둡니다. / 제안: 순서를 UF-04-06 → UF-04-07 → UF-04-08로 고치세요.
  의존: 없음

- ID: B-21 / 축: 오류 / 심각도: INFO
  위치: rd/ir/if_decomposition.md:402 / 인용: "Note: 조립, 경고(SUPERSAMPLING_LOW, PIXELS_SATURATED)" / 설명: 커버리지 검토는 두 경고의 발생 UF를 UF-08-03과 UF-08-05·08-06으로 적습니다(uf_if_coverage_review.md:95-96, uf.md:1552·1603). 발생 책임 UF가 문서마다 다릅니다. / 제안: if_decomposition의 경고 발생 위치를 uf.md에 맞추세요.
  의존: 없음

- ID: B-22 / 축: 오류 / 심각도: INFO
  위치: rd/ir/if_list.md:26 / 인용: "| `ConfigError` | IF-01, IF-02(소재·매핑), IF-06(표 범위), IF-05(기상 범위) | `violated_rule: str`, `value` |" / 설명: IF-03(:144, :147), IF-04(:173), IF-11(:335)의 Failure Modes도 ConfigError를 내는데, 발생 IF 열에 빠져 있습니다. / 제안: 발생 IF 목록에 IF-03, IF-04, IF-11을 더하세요.
  의존: 없음

- ID: B-23 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/if_decomposition.md:48 / 인용: "Verification Owner: guard-rail + IF-chain" / 설명: uf.md는 같은 노드를 "Ownership: guard-rail+chain"(uf.md:208 등 13곳)으로 적습니다. 검증 책임 라벨이 문서마다 다르며, 개수(13/2/71)는 일치합니다. / 제안: 라벨 하나로 통일하세요.
  의존: 없음

- ID: B-24 / 축: 오류 / 심각도: INFO
  위치: rd/ir/if_list.md:304 / 인용: "독립 기준 함수: planck_band_ref, brightness_inverse_ref, mtf_ref, project_ref, sun_position_reference_cases, dhr_quadrature_ref(BRDF), svf_analytic_ref, heat_conduction_ref(해석해 3종)" / 설명: UF 이름은 planck_band_reference, mtf_reference, sun_position_reference, dhr_quadrature_reference, svf_analytic_reference, heat_conduction_reference입니다(if_decomposition.md:448-488). brightness_inverse_ref·project_ref에 대응하는 별도 UF는 없습니다(각각 UF-10-01·UF-10-05에 포함). / 제안: IF-10 출력 계약의 함수 이름을 UF 이름으로 맞추세요.
  의존: 없음

### UNVERIFIABLE
- ID: BU-01 / 위치: rd/ir/uf_if_coverage_review.md:9 ("문서 간 대조 스크립트(검증 책임 일치, 시험 파일 경로 일치)도 통과했습니다") / 확인에 필요한 정보: 스크립트 이름·경로·실행 로그. 참고로 validate_requirements.py(20 REQ)·validate_if_design.py(11 IF, 86 UF)·validate_uf_design.py(86 UF)는 ai_skills 사본으로 다시 실행해 PASS를 확인했고, 시험 파일 경로 집합 일치와 ownership 개수(71/13/2)도 독립 대조해 일치했습니다.
- ID: BU-02 / 위치: rd/ir/requirements.md:133 (NREL SPA 예제 "보고값 천정각 50.11162°, 방위각 194.34024°") / 확인에 필요한 정보: NREL/TP-560-34302 원문 예제 표. 웹 검색으로는 보고서 실재(Reda & Andreas, 2008 개정)만 확인했고 수치는 확인하지 못했습니다(https://midcdmz.nrel.gov/spa). 문서 스스로 "원문 대조 후 확정"으로 표시합니다.
- ID: BU-03 / 위치: rd/ir/assumptions_and_constraints.md:121 (McAdams형 h = 5.7 + 3.8·v, Swinbank L↓ = 5.31e-13·T_air⁶) / 확인에 필요한 정보: McAdams(1954) 원문. Swinbank(1963, QJRMS 89:339-348)의 T⁶ 형태와 계수는 2차 자료로 확인했으나 원문은 못 봤습니다(https://repository.rothamsted.ac.uk/id/eprint/23729).

### 감사 커버리지
- 읽은 파일: rd/ir/if_list.md(전체), rd/ir/if_decomposition.md(전체), rd/ir/uf_if_coverage_review.md(전체), rd/ir/requirements.md(전체), rd/ir/assumptions_and_constraints.md(전체), rd/ir/clarification_log.md(전체), rd/ir/uf.md(1-219, 320-359, 485-500, 560-842, 858-872, 977-991, 1363-1380, 1440-1462, 1688-1807, 1907-1921, 기타 grep 검색).
- src/radarsim 재사용 대상: config/validate.py(load_config_source), types.py(ConfigValue, EnuFrame, StateVectors, BackendHandle, FileEntry), errors.py(전체), runner/core.py(select_backend), trace.py(전체), trajectory.py(straight_line_trajectory, check_state_vectors, hermite_interpolate), products/metadata.py(ARRAY_NAMES, validate_metadata, sha256_file, write_arrays), runner/array_store.py(전체), calibration/geodesy.py(함수 목록).
- 수치 재계산: 사다리꼴 대역 적분 대 quad(B-04), 흑체 TSI 1361.16 W/m²(REQ-004와 일치), SENSSET 시야 반각(B-05), 카메라 기저 오른손성(이상 없음).
- 못 읽은 파일: rd/ir/uf.md의 나머지 구간은 필요한 부분만 교차 확인하라는 지시에 따라 읽지 않았습니다. rd/ir/problem_statement.md는 매니페스트 밖이라 읽지 않았습니다. 외부 원문(Michalsky 1988, NREL SPA 보고서, McAdams, Spencer 1971/1989)은 열람하지 못했습니다.
