### 발견

- ID: B-F-01 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:63 (함께: rd/uf.md:102, rd/uf.md:2620, rd/requirements.md:1384, rd/requirements.md:1509) / 인용: "platform.t0_s·n_pulses를 주지 않으면, 격자 중심의 k_c 시각을 처리 개구 중심으로 하고 그 처리 개구를 덮게 정합니다" / 설명: 빔 중심 기본 펄스 범위는 격자 중심 하나의 처리 개구만 덮습니다. legacy 규칙에 있던 "방위 장면 길이" 항이 빠졌으므로, 방위로 떨어진 화소는 처리 개구가 잘립니다. TURB0의 (±20, 0) m 표적(항적 = x)은 R ≈ 7071 m, Ψ ≈ 0.79°에서 개구 길이 약 97 m 가운데 약 20 m(≈ 21 %)를 잃습니다. 그러면 REQ-055의 방위 IRW ±2 %를 맞출 수 없고, 격자 폭이 1 화소(0.56 m ≈ 0.0045°, 펄스 간격 0.0027°보다 큼)만 넘어도 UF-05-08 화소별 검사가 APERTURE_TRUNCATED를 냅니다. 이것은 REQ-053의 "뒤의 실행에는 이 경고가 없다"와 UF-05-08의 "(P2-1) 기본 펄스 범위의 CRAB0: 경고 없음"에 어긋납니다. / 제안: 빔 중심 기본값이 격자(또는 장면∪격자)의 방위 양 끝 화소의 처리 개구까지 덮도록 규칙을 정의합니다. / 의존: 없음

- ID: B-F-02 / 축: 오류 / 심각도: WARN
  위치: rd/uf.md:4530, rd/uf.md:4533 / 인용: "Welch(Hann, 길이 2¹² 표본, 50 % 겹침)" / "실현 길이 < 0.05 Hz 대역을 덮는 Welch 길이(81.92 s)" / 설명: 4096 표본 = 81.92 s는 f_s = 50 Hz일 때만 성립합니다. REQ-052 수락(requirements.md의 "V_a 100 m/s, 100 Hz, seed 1 ~ 64로 각 600 s")은 100 Hz라 세그먼트가 40.96 s(Δf = 0.0244 Hz)입니다. 그러면 0.063 Hz 1/3 옥타브 대역 [0.0561, 0.0707] Hz에 Welch 빈이 하나도 없고(수치 확인), 0.05·0.08·0.1·0.126 Hz 대역은 빈이 하나뿐이라 대역 평균이 정의되지 않거나 불안정합니다. / 제안: Welch 길이를 표본 수가 아니라 시간(예: 81.92 s 이상)으로 정의하고, 대역마다 최소 빈 수를 명시합니다. / 의존: 없음

- ID: B-F-03 / 축: 억지 / 심각도: WARN
  위치: rd/if_list.md:923, rd/uf.md:3221 / 인용: "스퀸트 2.1°에서 격자 x 절단은 방위 IRW를 약 1.4 % 바꿔 ±2 % 판정에 가깝습니다(거리 셀 0.35 m, 방위 1.13 m)" / "(P2-1) ψ_c = 2.1°의 점 표적: 회전한 축 절단의 방위 IRW가 이론값 ±2 %(격자 축 절단은 약 1.4 % 큼)" / 설명: 1.4 %라는 값과 "큼"이라는 방향 모두 유도나 증적이 없습니다(evidence_pack/p2_platform/feasibility/p21_numbers_20261218.txt에도 해당 수치 없음). 문서가 준 값(ρ_a 1.129 m, 지거리 ρ_r 0.353 m)으로 2.1° 회전한 분리형 sinc² PSF를 x 축으로 자르면 −3 dB 폭이 주축 대비 0.995배(약 0.5 % 작음)로, 부호와 크기가 모두 다릅니다. / 제안: 수치 근거(PSF 모델과 계산)를 증적으로 남기고, 맞지 않으면 시험 기대값 "약 1.4 % 큼"을 고칩니다. / 의존: 없음

- ID: B-F-04 / 축: 오류 / 심각도: WARN
  위치: rd/uf_if_coverage_review.md:279 (함께: rd/requirements.md:1504-1506, rd/uf.md:4415, rd/uf.md:4553) / 인용: "| CRAB0 부개구 둘의 피크 위치와 세기 비 (REQ-053) | UF-05-10, 01-04(ψ_c 상대 판정), 08-44 | PASS |" / 설명: REQ-053의 부개구 수락(두 부개구 영상 피크 ≤ 0.1 화소, 예측 비 ±0.3 dB)을 판정하는 통합·E2E 시험이 uf.md의 PLANNED P2-1 목록에 없습니다(UF-05-10 단위 시험만 있음). 담당으로 적힌 UF-08-44는 입력이 az_window·processed_aperture_rad뿐이라 부개구 창(center, width) 예측을 낼 수 없고, UF-08-49의 p21 하위 지표 {pulse_profile, doppler, peaks, curvature}에도 부개구 항목이 없습니다. / 제안: UF-08-44에 부개구 창 입력을, UF-08-49에 부개구 지표를 더하고, 이 수락 항목의 통합 시험을 명시합니다. / 의존: 없음

- ID: B-F-05 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1563 (함께: rd/uf_if_coverage_review.md:286, rd/if_list.md:917) / 인용: "같은 raw를 공칭 궤적(난류 없는 비행 계획)으로 결상하면 피크 세기가 3 dB 넘게 떨어진다" / 설명: 공칭 궤적으로 PlatformState를 만들어 같은 raw를 다시 결상하는 경로가 어떤 UF에도 정의되어 있지 않습니다. P21-D2에 따라 TURB0의 t0·n_pulses는 난류 궤적으로 정해지므로, 난류 없는 config로 IF-02를 돌리면 펄스 범위(K)가 raw와 달라질 수 있습니다. 커버리지 표 286행은 이 대조를 PASS로 판정했지만, 담당 UF(02-09, 02-04, 05-05, 05-07, 08-06, 08-44, 08-49) 중 이 일을 맡는 것이 없습니다. / 제안: 공칭 PlatformState를 같은 t_k로 만드는 방법(예: FlightStates.nominal 보간)과 담당 UF·시험을 명시합니다. / 의존: 없음

- ID: B-F-06 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1556 (함께: rd/if_list.md:934, rd/if_list.md:939) / 인용: "TURB0, TURB0A, 비교용 LEVEL0(난류 없음)의 같은 점 표적 5개 장면" / 설명: 수락 장면 config 표의 LEVEL0은 "원점 점 표적 σ 1 m²"과 "aperture_fraction 0.25(기본)"인데, TURB0은 점 표적 5개, processed_aperture = 0.5·θ_az, grid ±30 m입니다. REQ-055가 세기 비 기준으로 쓰는 "점 표적 5개 LEVEL0" config는 어디에도 정의되어 있지 않습니다. / 제안: 표에 TURB0에서 turbulence만 뺀 비교 config(예: LEVEL0-5)를 한 행으로 더합니다. / 의존: 없음

- ID: B-F-07 / 축: 모호함 / 심각도: WARN
  위치: rd/uf.md:4415, rd/uf.md:4450 (함께: rd/requirements.md:1500) / 인용: "radar: {wavelength_m, L_a_m, H_a_m, pt_w, g0, losses_db, pulse_energy_gain}(정합필터 피크 이득 포함)" / "LFM 기준 신호를 이 UF 안에서 만들어 FFT 정합 압축(창 없음)하고" / 설명: REQ-053은 펄스 피크의 절대 비교(예측 대비 ±0.2 dB)를 요구합니다. 그런데 UF-08-45 기준 신호의 진폭 정규화와 수신 필터 H_rx 반영 여부가 정의되어 있지 않고, UF-08-44의 pulse_energy_gain을 어디서 어떤 규약으로 가져오는지도 없습니다. 두 UF의 정규화가 어긋나면 절대 비교가 고정 dB만큼 치우칩니다. / 제안: UF-08-45 기준 신호 정규화와 UF-08-44 정합필터 피크 이득을 같은 식으로 명시합니다(또는 비교를 프로파일 상대값으로 정의). / 의존: 없음

- ID: B-F-08 / 축: 오류 / 심각도: WARN
  위치: rd/uf.md:2049 (함께: rd/uf.md:2039-2042, rd/uf_if_coverage_review.md:277) / 인용: "P2-1 개정(2026-12-18): 안테나 좌표계를 UF-04-03에서 받으며, PlatformState.antenna_axes가 있으면 그 펄스 축을 넘깁니다." / 설명: UF-04-07은 aspect 의존 RCS UF입니다. I/O Contract 입력은 scatterers·los_unit·phase0·pol_phase뿐이고 안테나 좌표계나 antenna_axes가 없으므로, 개정 문장과 "(P2-1) antenna_axes가 None" 경계 사례가 계약과 맞지 않습니다. 커버리지 277행은 이 UF를 ATT0 펄스 피크 판정의 담당 UF로 적었고, P2-1 간선 466행에도 04-07은 없습니다. / 제안: antenna_axes를 UF-04-03에 넘기는 실제 호출 UF(펄스 기여 생성 경로)에 개정을 옮기고 계약을 고칩니다. / 의존: 없음

- ID: B-F-09 / 축: 모호함 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:63 (함께: rd/requirements.md:1507, rd/if_list.md:170) / 인용: "platform.t0_s·n_pulses를 주지 않으면" / 설명: 빔 중심 기본값은 둘 다 없을 때만 정의되어 있습니다. REQ-053 잘림 경고 수락은 "CRAB0에서 platform.t0_s를 옮겨"처럼 t0_s 하나만 주는 config라서, 이때 n_pulses를 legacy 식과 빔 중심 식 중 무엇으로 정하는지 정해져 있지 않습니다. 시험 결과(덮임 비율)가 이 선택에 따라 달라집니다. / 제안: t0_s·n_pulses 가운데 하나만 준 경우의 규칙을 명시합니다. / 의존: 없음

- ID: B-F-10 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:2671-2675, rd/uf.md:2680 / 인용: "P2-1 개정(2026-12-18): aperture_ref가 있으면 부개구 l의 창 중심을 화소별 ψ_c + center_l로 둡니다(ψ는 u_ref 기준)." / 설명: UF-05-10의 I/O Contract 입력에 u_ref·psi_c가 없습니다(UF-05-05에는 "(P2-1) u_ref ... psi_c" 줄이 있음). / 제안: UF-05-05와 같은 선택 입력 두 줄을 계약에 더합니다. / 의존: 없음

- ID: B-F-11 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:2979 / 인용: "(P2-1) platform.aperture.pulse_rule이 열거 밖: 스키마 오류(MetadataError)" / 설명: UF-07-03은 실패를 ProductError로 냅니다. MetadataError는 uf.md·if_list.md 어디에도 정의되지 않은 오류 형입니다. / 제안: ProductError(detail=필드 경로)로 고칩니다. / 의존: 없음

- ID: B-F-12 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:4828, rd/uf.md:4833 / 인용: "GPU 없음: gpu 항목을 사유와 함께 생략(CPU로 대신하지 않음)" / "(P2-1) GPU 없음: gpu 항목은 null, CPU 항목만 기록" / 설명: GPU가 없을 때의 기록 방식(생략 대 null)이 같은 UF 안에서 서로 다릅니다. / 제안: 한 가지 규칙으로 통일합니다. / 의존: 없음

- ID: B-F-13 / 축: 오류 / 심각도: INFO
  위치: rd/if_list.md:959 (함께: rd/uf.md:4404, rd/if_list.md:510) / 인용: "UF-08-44 ~ UF-08-48은 IF-02(UF-02-07 ~ UF-02-12)와 IF-04·IF-05를 import하지 않습니다" / 설명: uf.md 머리말은 독립 범위를 "UF-08-44 ~ UF-08-49"와 "IF-03의 UF-03-28"까지로 적었는데, if_list의 두 곳에는 UF-08-49와 UF-03-28이 빠져 있습니다. / 제안: 세 문장의 범위를 같게 맞춥니다. / 의존: 없음

- ID: B-F-14 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1500 (함께: rd/uf.md:4555) / 인용: "또 ATT0S의 측정이 롤·피치를 넣은 body_fixed 예측과 다른 펄스(차 ≥ 1 dB)가 있다" / 설명: UF-08-49의 pulse_profile 출력은 실행 자신의 모드 예측과의 max_abs_diff_db뿐입니다. 다른 모드(body_fixed) 예측과 대조한 값을 내는 필드나 절차가 없습니다. / 제안: pulse_profile에 대조 모드 예측과의 차 항목을 더하거나 시험에서 계산한다고 명시합니다. / 의존: 없음

- ID: B-F-15 / 축: 오류 / 심각도: INFO
  위치: rd/if_list.md:938 (함께: rd/requirements.md:1383) / 인용: "빔 자국을 덮는 400 m × 400 m 균일 거친 면" / 설명: 같은 표의 H_a 0.15 m(if_list.md:930)로 계산하면 고각 빔폭이 약 10.5°라, 경사거리 약 7.07 km·입사 45°에서 지거리 빔 자국은 약 1.8 km입니다. 400 m 면은 방위로만 빔 자국을 덮습니다. / 제안: "방위 빔 자국을 덮는"으로 고치거나 면 크기를 다시 정합니다. / 의존: 없음

- ID: B-F-16 / 축: 오류 / 심각도: INFO
  위치: rd/uf_if_coverage_review.md:13, rd/uf_if_coverage_review.md:4 / 인용: "새 간선 18개" / "의도적 독립 중복 12건은 사유를 기록했습니다. 연결 간선 검사에서 CHAIN BREAK 8건을 찾았고" / 설명: P2-1 간선 표(457–475행)는 19행입니다. 머리말 4행의 12건·8건은 §4(555–556행)의 19건·14건과 맞지 않습니다. / 제안: 개수를 표와 §4에 맞춥니다. / 의존: 없음

- ID: B-F-17 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:3001 / 인용: "arrays: dict[str, ndarray | ArrayStore handle], 이름 ∈ {raw, rc, slc, beta0_db, sigma0_db, platform_state}" / 설명: P2-1 개정(3008행)이 platform_attitude_deg와 platform_flight_* 일곱 배열을 더했는데, 계약의 이름 집합은 그대로입니다. / 제안: 이름 집합에 새 산출물 이름을 더합니다. / 의존: 없음

- ID: B-F-18 / 축: 모호함 / 심각도: INFO
  위치: rd/uf.md:2620 / 인용: "t0_s를 옮겨 처리 개구 일부가 펄스 밖: 경고 1회, detail 비율 ∈ (0, 1]" / 설명: REQ-053(requirements.md:1509)은 두 값, 즉 덮이지 않은 화소 비율(> 0)과 최소 덮임 비율(< 1)을 요구합니다. 경계 사례는 하나의 "비율 ∈ (0, 1]"로 적어, 최소 덮임 비율이 1이어도 통과하는 기준이 됩니다. / 제안: 두 비율의 범위를 따로 적습니다. / 의존: 없음

- ID: B-F-19 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:4411 / 인용: "pulse_pos_m: ndarray float64 m [K,3](metadata의 펄스 위치 E)" / 설명: UF-07-02(2926행)는 펄스별 위치·속도를 platform_state.npy에 쓰고 metadata에는 파일 참조와 sha256만 둡니다. 따라서 "metadata의 펄스 위치"는 출처 표기가 틀립니다. / 제안: 출처를 platform_state 산출물로 적습니다. / 의존: 없음

### UNVERIFIABLE

- ID: B-U-01 / 위치: rd/assumptions_and_constraints_p2.md:17 (근거 파일 evidence_pack/p2_platform/dryden_source/dryden_source_check_20261219.md:11-15) / 확인에 필요한 정보: MIL-F-8785C 원문의 3.7.1.2(p.47), 3.7.2.1(p.48, L = 1750 ft), 3.7.4.1(p.54) 쪽·절 번호. 웹 검색으로는 사용자 안내서 목차의 "3.7.1 Form of the disturbance models", "3.7.2 Medium/high-altitude model" 제목만 확인했습니다(https://apps.dtic.mil/sti/pdfs/ADA119421.pdf, https://everyspec.com/MIL-SPECS/MIL-SPECS-MIL-F/MIL-F-8785C_5295/). 식 형태와 1750 ft = 533.4 m 환산, Φ_v,w 적분 = σ², 1797 형식에 L = 2L_v를 넣은 등가식은 계산으로 맞음을 확인했습니다.
- ID: B-U-02 / 위치: rd/uf_if_coverage_review.md:263-276 / 확인에 필요한 정보: 담당 UF로 적힌 UF-02-07 ~ UF-02-12, UF-01-13, UF-03-28 블록 본문이 매니페스트 범위 밖이라, 담당 UF와 블록 내용이 맞는지 대조하지 못했습니다(UF-01-03 101–166행은 모순 확인용으로만 읽음).

### 감사 커버리지

- 읽은 파일:
  - rd/requirements.md 1365–1389, 1480–1579, 1845–1876
  - rd/assumptions_and_constraints_p2.md 전체
  - rd/if_list.md 36–106, 170, 282–300·346–360·426–445·505–524(P2-1 줄 발췌), 905–965
  - rd/uf.md 101–168(참고), 1910–1962, 2035–2079, 2290–2331, 2480–2704, 2735–2799, 2879–3065, 3200–3239, 3355–3420, 4400–4621, 4703–4760, 4813–4849, 5636–5675
  - rd/uf_if_coverage_review.md 1–16, 255–296, 450–563
  - 참조 실재 확인: evidence_pack/p2_platform/ 목록, dryden_source_check_20261219.md 일부, feasibility/p21_numbers_20261218.txt 일부
  - 수치 재계산(anaconda python, scratchpad 밖 파일 생성 없음): 빔폭 1.577°, 실효 스퀸트 2.12°, 바람 5.234 m/s, 접평면 낙차(8 km 5.02 m, 5 km 1.96 m, 2 km 0.314 m), 7.84e-4 rad, 회전 PSF 절단 폭, Welch 빈 분포
- 못 읽은 파일과 사유:
  - rd/uf.md의 UF-02-07 ~ UF-02-12, UF-01-13, UF-03-28 블록: 매니페스트 범위 밖(B-U-02)
  - rd/if_list.md 600–660(IF-12)은 638행 P2-1 문장만 확인
  - MIL-F-8785C 원문 PDF: 내려받기 권한이 없음(B-U-01)
