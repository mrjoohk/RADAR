# Stage 7.5 UF→IF Coverage Review — IR 센서 모의기 (irsim)

> 입력: `rd/ir/uf.md`(UF 86개), `rd/ir/if_list.md`(IF-01 ~ IF-11), `rd/ir/requirements.md`(REQ-001 ~ REQ-020)
> 일시: 2026-12-09
> 결과: **Gate G2 PASS**
> - UNCOVERED 0건, REDUNDANT 0건
> - CHAIN BREAK 4건 발견 → 모두 수정(CB-4는 감사 뒤 추가)
> - 의도된 독립 중복 3쌍(평가 기준모델)
> 검사 도구: `validate_requirements.py` PASS(REQ 20), `validate_if_design.py` PASS(IF 11, UF 후보 86), `validate_uf_design.py` PASS(UF 86). 문서 간 대조(검증 책임 일치, 시험 파일 경로 일치)는 일회성 셸 명령으로 확인했고, 그 스크립트는 저장하지 않았습니다.
> 개정 2026-12-09: 무맥락 감사 3기의 지적 66건을 문서에 반영했습니다(`review_docs/261209_1700_ir_fresh_eyes_audit.md`, 대장 F-043 ~). 그중 이 검토와 관련된 것은 REQ-008 적분 허용치 미달(사다리꼴 → Simpson), IF 사이 사슬 끊김 CB-4, if_decomposition에 CB-1 ~ 3 수정이 빠진 것입니다.

## 1. IF 계약 항목 → UF 덮음

| IF | 계약 항목(출력·실패 모드·연결 REQ 수락) | 덮는 UF | 판정 |
|---|---|---|---|
| IF-01 | 정규화본·단위 변환·preset | UF-01-01, 01-02 | PASS |
| IF-01 | 키 조합·phase | UF-01-03 | PASS |
| IF-01 | SpectralGrid·대역 라벨·band_out_of_range | UF-01-04 | PASS |
| IF-01 | IFOV·GSD·θ_v 범위·여유 M·view_above_horizon | UF-01-05 | PASS |
| IF-01 | config_hash(순서 무관, 참조 파일 내용 포함) | UF-01-06 | PASS |
| IF-01 | REQ-001 수락(유효 3종, 위반 10종) | UF-01-07 + 통합·E2E 시험 | PASS |
| IF-02 | OBJ 적재·삼각분할·색인 오류 | UF-02-01 | PASS |
| IF-02 | 축 규약·배율·자세·위치 | UF-02-02 | PASS |
| IF-02 | 법선·면적·퇴화 제거 경고 | UF-02-03 | PASS |
| IF-02 | 소재 DB(출처·중복·microwave 보존) | UF-02-04 | PASS |
| IF-02 | 방사율 모델(band_gray, spectral, spectral_directional, nk) | UF-02-05 | PASS |
| IF-02 | BRDF(lambert, lobe, ρ_DHR = 1 − ε) | UF-02-06 | PASS |
| IF-02 | 열 소재(P1) | UF-02-07 | PASS |
| IF-02 | 면 속성·온도 우선순위·unmapped_part·missing_temperature | UF-02-08 | PASS |
| IF-02 | 지면 영역·배경 | UF-02-09 | PASS |
| IF-02 | P1 세분 | UF-02-10 | PASS |
| IF-02 | 조립·EMPTY_SCENE | UF-02-11 | PASS |
| IF-03 | 태양 위치·굴절·일-지 거리(REQ-004) | UF-03-01 | PASS |
| IF-03 | 태양 분광 조도(blackbody·table) | UF-03-02 | PASS |
| IF-03 | 프레임 시각(등간격·times_utc) | UF-03-03 | PASS |
| IF-03 | 카메라 자세·투영·광선(REQ-005) | UF-03-04, 03-05, 03-06 | PASS |
| IF-03 | 궤적 재사용·오류 변환(REQ-005 0.1 mm) | UF-03-07 | PASS |
| IF-03 | FrameSet 조립 | UF-03-08 | PASS |
| IF-04 | 래스터 엔진 계약(CPU·GPU 결정적 동일 규칙) | UF-04-01, 04-02 | PASS |
| IF-04 | 근평면 | UF-04-03 | PASS |
| IF-04 | 표본 격자(D-IR1) | UF-04-04 | PASS |
| IF-04 | 지면 해석 교차·영역(D-IR2) | UF-04-05 | PASS |
| IF-04 | SampleField 필드 전부 | UF-04-06 | PASS |
| IF-04 | 그림자 지도·sunlit(REQ-006 기둥 그림자) | UF-04-07, 04-08 | PASS |
| IF-04 | 진실 레이어(기하) | UF-04-09 | PASS |
| IF-04 | V_sky(REQ-014 해석 3종) | UF-04-10 | PASS |
| IF-04 | lit_fraction(REQ-014 셀) | UF-04-11 | PASS |
| IF-04 | 프레임 렌더 조립·unknown_engine | UF-04-12 | PASS |
| IF-05 | 열 면·facet_of(D-IR6) | UF-05-01 | PASS |
| IF-05 | 기상 입력·weather_coverage | UF-05-02 | PASS |
| IF-05 | 층 격자·THERMAL_DEPTH_SHALLOW | UF-05-03 | PASS |
| IF-05 | 표면 강제·SKY_LW_ESTIMATED | UF-05-04 | PASS |
| IF-05 | CN 전도(REQ-015 해석해 3종) | UF-05-05 | PASS |
| IF-05 | T_env | UF-05-06 | PASS |
| IF-05 | 시간 적분·수렴 탐침·에너지 잔차·프레임 보간 | UF-05-07 | PASS |
| IF-06 | 표 적재·단위·검증 | UF-06-01 | PASS |
| IF-06 | 분광 재표본 | UF-06-02 | PASS |
| IF-06 | homogeneous(REQ-007 등온 항등식) | UF-06-03 | PASS |
| IF-06 | table 보간(REQ-007 격자점·이중 선형) | UF-06-04 | PASS |
| IF-06 | 분기·피복·고도 경고·source | UF-06-05 | PASS |
| IF-07 | 플랑크·대역 적분(REQ-008 1e-6) | UF-07-01, 07-04 | PASS(복합 Simpson L = 201에서 계산상 ≤ 3e-7. 처음 설계한 사다리꼴 L = 200은 SW0 200 K에서 6.8e-4라 미달이었음, 감사 B-04) |
| IF-07 | 밝기온도 역산(REQ-008 1 mK) | UF-07-02 | PASS |
| IF-07 | 표본 소재·온도 조회(P0·P1) | UF-07-03 | PASS |
| IF-07 | P1 식(REQ-016) | UF-07-05 | PASS |
| IF-07 | radiance_ap·brightness_temp_k | UF-07-06 | PASS |
| IF-07 | mode 분기·진실 온도(D-IR8) | UF-07-07 | PASS |
| IF-08 | 카메라 방정식·cos⁴·광학 방출(REQ-009) | UF-08-01 | PASS |
| IF-08 | 시스템 MTF(REQ-009) | UF-08-02 | PASS |
| IF-08 | FFT 적용·표본화·SUPERSAMPLING_LOW | UF-08-03 | PASS |
| IF-08 | FPN·불량 화소(REQ-010 프레임 수 무관) | UF-08-04 | PASS |
| IF-08 | photon 검출기·포화(REQ-010) | UF-08-05 | PASS |
| IF-08 | bolometer 검출기·기준(REQ-010) | UF-08-06, 08-07 | PASS |
| IF-08 | 센서 조립 | UF-08-08 | PASS |
| IF-09 | .partial·output_exists | UF-09-01 | PASS |
| IF-09 | 프레임 기록 | UF-09-02 | PASS |
| IF-09 | metadata·추적성·UNVALIDATED_MATERIAL(REQ-020) | UF-09-03 | PASS |
| IF-09 | 스키마 검증 | UF-09-04 | PASS |
| IF-09 | 최종 기록·sha256·실패 정리(REQ-011) | UF-09-05 | PASS |
| IF-10 | 독립 기준(플랑크, MTF, 투영, 태양, DHR, SVF, 열) | UF-10-01, 04, 05, 06, 07, 08, 09 | PASS |
| IF-10 | 측정(NETD, MTF) | UF-10-02, 10-03 | PASS |
| IF-10 | metrics.json·무결성·skipped·import 격리(REQ-012, REQ-017) | UF-10-10 | PASS |
| IF-11 | 난수 흐름(REQ-018) | UF-11-01 | PASS |
| IF-11 | 백엔드·GPU_FALLBACK | UF-11-02 | PASS |
| IF-11 | input_hash·버전 | UF-11-03 | PASS |
| IF-11 | 프레임 처리 | UF-11-04 | PASS |
| IF-11 | 공개 API·전체 CPU 재실행·.partial 정리(REQ-016 영상열, REQ-018) | UF-11-05 | PASS |
| IF-11 | 벤치마크 계측과 판정(REQ-019, 상한 Q-06) | UF-11-06 | PASS |
| IF-12 | USD 적재(단위·축·변환·결합 소재·태그) | UF-12-01 | PASS |
| IF-12 | glTF 적재(GLB·버퍼·노드 변환·TRIANGLES) | UF-12-02 | PASS |
| IF-12 | 매핑 파일·우선순위·모호·미매핑·별칭(REQ-021) | UF-12-03, 12-04 | PASS |
| IF-12 | 부품 두께·뒷면 덮어쓰기(파생 소재) | UF-12-05 | PASS |
| IF-12 | 면 온도 산출물·내보내기(REQ-022) | UF-12-06, 12-07, 12-08 | PASS |
| IF-12 | 모델 해시(의존 파일 포함)·매핑 초안·점검·미리보기(REQ-021) | UF-12-09, 12-10, 12-11 | PASS |
| IF-05 | 양면이 드러난 얇은 판(back = exposed, REQ-015) | UF-05-08, UF-05-05 | PASS |
| IF-12 | 텍스처 소재 맵(REQ-023, 표본 소재는 UF-07-03·UF-04-09가 TextureMaps로 조회) | UF-12-12, 12-13 | PASS |
| IF-12 | 게임 엔진 자산 변환·결과 되돌리기(REQ-024, Blender 경유) | UF-12-14, 12-15 | PASS |
| IF-12 | Blender 태그 도구·소재 목록·평면 태그 키(REQ-025) | UF-12-16, 12-17, 12-02 | PASS |
| IF-12 | 엔진 장면 소재(DB 자료)·이름 힌트(REQ-026) | UF-12-18, UF-02-04(소재 읽기), 12-10 | PASS |
| IF-01, 05, 07 | 기온을 따르는 고정 온도(REQ-027) | UF-01-08, UF-05-07, UF-07-03 | PASS |
| IF-12 | 인계 자산 배치·흩뿌리기·겹침 검사·땅 범위(REQ-028) | UF-12-19 | PASS |
| IF-02, 04, 07 | 판 투과율·판 층·햇빛 투과·대역 합성·첫 면 진실(REQ-029) | UF-02-05, UF-04-12, 04-13, UF-07-04, 07-07, 07-08 | PASS |
| IF-02, 04, 05 | 태양 투과율·판 너머 일사와 산란 단파(REQ-030) | UF-02-07, UF-04-14, UF-04-11, UF-04-10, UF-05-04 | PASS |
| IF-01, 05 | 닫힌 공간 공기 노드·안쪽 대류·안쪽 장파·환기(REQ-031) | UF-01-02, UF-05-09, 05-10, 05-05, 05-07 | PASS |
| IF-01, 04, 07 | 판 뒤의 판: 깊이 벗기기 래스터·판 층 사슬·벗긴 판 그림자 지도·뒤에서부터 합성(REQ-032) | UF-01-02, UF-04-01, 04-02, 04-07, 04-12, 04-13, UF-07-07 | PASS |
| IF-04 | 열 판 가림: 표본점마다 판 수를 세어 τ 곱(REQ-033) | UF-04-14, UF-04-10, UF-04-11 | PASS |
| IF-02, 04, 07 | 판의 입사각 의존 ε·τ·ρ(시선·햇빛, REQ-034) | UF-02-05, UF-04-12, UF-07-05, UF-07-07 | PASS |
| IF-02, 04 | 열 태양 투과율의 입사각 의존(REQ-035) | UF-02-07, UF-04-14 | PASS |
| IF-02, 07 | 유리 거울 반사: Fresnel 반사율을 엽 BRDF로(REQ-036) | UF-02-06, UF-07-05 | PASS |
| IF-01, 05, 12 | 공간 부품 선택, 배치 도구의 enclosure(REQ-037) | UF-01-02, UF-05-09, UF-12-19 | PASS |
| IF-05 | 미수렴 면의 부품별 묶음과 예열 어림(REQ-038) | UF-05-07 | PASS |
| IF-01, 05 | 예열 중 깊은 층 평균 분포 리셋(REQ-039) | UF-01-02, UF-05-07 | PASS |
| IF-05 | 탐침의 공기 노드, 시작 오차로 키운 수렴 판정(REQ-040) | UF-05-07, UF-05-10 | PASS |
| IF-01, 06 | 균질 대기 하늘의 산란 햇빛(REQ-041) | UF-01-02, UF-06-03, UF-06-05 | PASS |
| IF-01, 06 | 프레임 습도를 따르는 균질 대기 소광계수(REQ-042) | UF-01-02, UF-05-02, UF-06-05 | PASS |
| IF-01, 06 | 고루 섞인 기체(CO₂)의 따로 둔 고도 척도(REQ-043) | UF-01-02, UF-06-03, UF-06-05 | PASS |
| IF-01, 06 | 균질 대기 하늘의 구름 몫(REQ-044) | UF-01-02, UF-05-02, UF-06-03, UF-06-05 | PASS |

## 2. 경고 코드 → 발생 UF

| 경고 | UF |
|---|---|
| DEGENERATE_FACES_REMOVED | UF-02-03 |
| EMPTY_SCENE | UF-02-11 |
| ATMOSPHERE_ALTITUDE_MISMATCH | UF-06-05 |
| SUPERSAMPLING_LOW | UF-08-03 |
| PIXELS_SATURATED | UF-08-05, UF-08-06 |
| GPU_FALLBACK | UF-11-02, UF-11-05 |
| EMISSIVITY_ANGLE_CLAMPED | UF-02-05 |
| SKY_LW_ESTIMATED | UF-05-04 |
| THERMAL_NOT_CONVERGED | UF-05-07 |
| THERMAL_DEPTH_SHALLOW | UF-05-03 |
| UNVALIDATED_MATERIAL | UF-09-03 |
| BACK_FACES_THROUGH_GLASS(REQ-029) | UF-11-04(실행 조립, 판 층 mask로 FACES_SEEN_FROM_BEHIND와 나눠 셈) |
| GLASS_LAYERS_TRUNCATED(REQ-032) | UF-04-12(진단 glass_layers_truncated, glass_sun_layers_truncated) → UF-11-04(경고) |
| MAPPED_GLASS_OPAQUE(REQ-029) | UF-07-07(FrameRadiometry.mapped_glass) → UF-11-04(경고) |
| ENCLOSURE_OPEN_ABOVE_GROUND, ENCLOSURE_NO_SURFACES(REQ-031) | UF-05-09(Enclosures.notes) → UF-11-05(경고) |

if_list 공통 규약의 경고 코드 11개가 모두 발생 UF를 가집니다.

## 3. 사슬 연속성 (CHAIN BREAK)

| # | 위치 | 문제 | 조치 |
|---|---|---|---|
| CB-1 | UF-01-07 → UF-01-05 | UF-01-05가 첫·끝 프레임 위치를 받는데, 그 위치를 구하는 UF-03-07에는 프레임 시각이 필요합니다. 조립 순서에 UF-03-03이 빠져 있었습니다. | UF-01-07 순서에 UF-03-03(프레임 시각)을 넣음 |
| CB-2 | UF-02-11 → UF-02-08 | UF-02-08이 material_index를 받는데, 색인을 만드는 단계가 없었습니다. | UF-02-11이 config에서 쓰인 소재 이름을 먼저 모아 색인을 정하도록 명시 |
| CB-3 | UF-07-03 → UF-07-04 | UF-07-04가 표본 소재 색인을 입력으로 받는데 생산 UF가 없었습니다. UF-07-03은 V_sky를 ThermalFacets에서 읽는다고 적혀 있었지만 V_sky는 ThermalResult에 있습니다. | UF-07-03 출력에 mat_idx를 더하고, V_sky 출처를 thermal.v_sky로 고침 |

| CB-4 | UF-09-03 → UF-10-05(IF 사이) | 투영 오차 측정이 metadata의 R_cam2enu·초점거리·피치를 입력으로 받는데, metadata 기록 항목에 없었습니다(감사 B-08). | UF-09-03·REQ-011 metadata frames에 R_cam2enu와 투영 재현값을 더함 |

수정 뒤 각 IF 안의 UF 출력 → 입력 형식이 이어지는 것을 확인했습니다. 처음 검토는 IF 안 사슬만 보았고, IF 사이 사슬(CB-4)은 감사가 찾았습니다. CB-1 ~ 3 수정은 감사 뒤 if_decomposition.md에도 반영했습니다.

## 4. 중복 책임 검토

- **REDUNDANT 0건:**
  - 래스터는 UF-04-01·02에만 있습니다.
  - 분광 적분은 UF-07-04·05에만 있습니다.
  - 파일 쓰기는 IF-09에만 있습니다.
  - 난수 생성은 UF-11-01에만 있습니다.
- **의도된 독립 중복(평가 기준모델, 격리 규칙):** 다음 쌍은 같은 물리식을 다른 코드로 구현합니다. 사슬 결과를 사슬과 독립인 기준으로 판정하기 위해서입니다(RADAR IF-08과 같은 원칙).
  - UF-07-01/02 ↔ UF-10-01
  - UF-08-02 ↔ UF-10-04
  - UF-03-05 ↔ UF-10-05

## 5. 남은 사항 (Gate를 막지 않음)

- 2026-12-14 IF-12(UF-12-01 ~ 08)를 더했습니다. UF 94개. 경고 코드 MATERIAL_FROM_ALIAS, MAPPING_MODEL_CHANGED, UNMAPPED_PARTS_DEFAULTED, DOUBLE_SIDED_SOLVED는 UF-12-03·12-04·12-01/02에서 납니다.

- REQ-019 상한값: Q-06에서 정함(2026-12-18). 상한은 evidence_pack/ir/performance/benchmark.py가 UF-11-06에 넘깁니다.
- 출처 대조(2026-12-19, reports/ir/sources/source_check.md, evidence_pack/ir/source_check/). 원문 서버가 열리지 않아 대부분 2차 자료와 대조했습니다.
  - Michalsky 1988 상수: sunae.f와 일치. 방위각 꼴(atan2)은 sunae.f와 수치로 같음(1e-10°), 남반구 문제 해당 없음 확인
  - Sæmundsson 굴절식: Meeus 인용 2차 자료와 일치
  - NREL SPA 예제 값: pvlib 사본과 일치(방위각 194.340241°)
  - Spencer 1971: 재수록본과 계수 일치. 하루 기준을 1월 1일 0시로 고침(UF-10-06)
  - McAdams 대류 계수 5.7 + 3.8·V: 복사를 포함한 합계 계수(Palyvos 2008 표가 2.8 + 3.0·V를 같은 자료에서 복사를 뺀 개정값으로 적음, 검색 요약). 열 모델은 장파를 따로 세므로 기본값을 2.8 + 3.0·V로 바꿈(2026-12-19, 사용자 결정, A14). 코드의 열수지가 복사·대류를 한 번씩만 세는지는 tests/ir/unit/test_surface_energy_balance.py::test_steady_plate_counts_long_wave_and_convection_once로 고정. Swinbank 식: 검색 요약으로만 확인
  - 2026-12-20 원문 대조: NREL 보고서 표 A5.1(예제 입력·천정각 50.11162°·방위각 194.34024° 일치, 기준 상태 validated), Swinbank 초록(5.31×10⁻¹⁴·T⁶ mW/cm² 일치)
  - 남은 원문 대조: Michalsky 본문·정오표, Meeus 16장, McAdams(또는 Duffie & Beckman 3.15절)
- 설계 결정 D-IR1 ~ D-IR8과 감사에서 생긴 설계 선택(`rd/ir/if_list.md` 설계 결정 절)은 2026-12-09 사용자가 승인했습니다.
