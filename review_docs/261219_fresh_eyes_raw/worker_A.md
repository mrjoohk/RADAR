### 발견
- ID: A-F-01 / 축: 오류 / 심각도: WARN
  위치: rd/uf.md:102 / 인용: "beam_centre이고 t0_s·n_pulses를 주지 않으면, 생성 표본에서 길이 축(자세 지향이면 UF-02-11 축의 a, 아니면 v/|v|)으로 UF-02-12를 격자 중심에 불러 ψ_c를 얻고" (같은 규칙: rd/assumptions_and_constraints_p2.md:63 "격자 중심의 k_c 시각을 처리 개구 중심으로 하고 그 처리 개구를 덮게 정합니다") / flight_plan 펄스 기본값은 격자 중심 한 점의 처리 개구만 덮고, legacy 규칙에 있던 "표적 방위 범위" 항(rd/assumptions_and_constraints_p2.md:60)이 없습니다. TURB0(rd/if_list.md:939 "점 표적 5개: (0, 0), (±20, 0), (0, ±20) m … grid ±30 m", 동쪽 비행이라 x가 항적 방향)에서 x = ±20 m 표적은 빔 통과가 ±0.2 s 어긋나 처리 개구(0.5·θ_az·7071 m ≈ 97 m ≈ 0.97 s)의 약 20 %가 펄스 범위 밖이 되므로, 기본 실행이 APERTURE_TRUNCATED를 내고 그 표적의 방위 IRW가 넓어집니다.
  제안: 펄스 기본값이 격자(또는 표적) 방위 범위 전체의 빔 중심 개구를 덮도록 규칙을 바꾸십시오.
  의존: 없음

- ID: A-F-02 / 축: 오류 / 심각도: WARN
  위치: rd/uf.md:102 / 인용: "ψ = asin(d̂·u_ref)가 [ψ_c − Ψ/2, ψ_c + Ψ/2]에 드는 표본 시각의 첫·끝을 덮도록 t0 = 그 중점, n_pulses = ceil((끝 − 첫)·PRF) + 1로 둡니다" / 구간 "안에 드는" 첫·끝 생성 표본은 실제 경계보다 최대 1/f_s(100 Hz에서 10 ms) 안쪽이라 펄스 범위가 Ψ보다 짧습니다. 또 IF-01은 u_ref를 생성 표본 전체로 구하는데 IF-02는 펄스로 구합니다(rd/uf.md:662 "UF-02-12를 길이 축 … 과 빈 점 목록으로 불러 u_ref를 aperture_ref에 둡니다"). 그래서 격자 중심 화소의 덮임 비율도 1보다 작을 수 있고, 이는 REQ-053 수락의 "기본 펄스 범위의 CRAB0 … 뒤의 실행에는 이 경고가 없다"(rd/requirements.md:1507-1509)와 맞지 않습니다.
  제안: 펄스 범위를 구간 밖 인접 표본(또는 보간한 경계 시각)까지 넓히고, IF-01과 IF-05/06의 u_ref 표본 집합을 같게 정의하십시오.
  의존: 없음

- ID: A-F-03 / 축: 오류 / 심각도: WARN
  위치: rd/uf.md:765 / 인용: "난수는 rng.standard_normal((M, n_x))를 한 번에 뽑고 열 순서를 위치 축 0 ~ 2의 상태, 자세 축 0 ~ 2로 고정합니다" / 공통 규약(rd/if_list.md:35)에는 "축마다 정확 이산화의 백색 잡음을 표본 수만큼 한꺼번에 뽑습니다"라고 적혀 있습니다. 행 우선 (M, n_x) 행렬로 뽑으면 표본마다 축이 섞이고, 축마다 M개씩 뽑으면 축이 차례로 이어지므로 같은 seed에서 두 실현이 다릅니다. seed 재현성 계약의 정본이 둘입니다.
  제안: 두 문서의 난수 소비 순서를 하나(행 우선 또는 축 우선)로 맞추십시오.
  의존: 없음

- ID: A-F-04 / 축: 오류 / 심각도: WARN
  위치: rd/uf.md:769 / 인용: "σ_i = 0인 축: 공정 잡음 공분산이 특이하므로 촐레스키 대신 그 축을 0으로 두고" (함께 rd/uf.md:764 "공정 잡음 공분산은 Van Loan", rd/uf.md:722 "sample_rate_hz ∈ [50, 1000]") / σ_i > 0이면 촐레스키를 쓴다는 뜻으로 읽힙니다. 그런데 v·w 축은 Dryden 2차, H_r, δp가 이어진 4상태 사슬이고 잡음은 그 가운데 한 입력으로만 들어갑니다. 이런 사슬의 이산 공분산 Q_d는 가장 작은 고유값이 대략 (Δt/τ)^6 비율로 줄어서, 1000 Hz(Δt = 1 ms)에서는 float64 정밀도 아래로 내려가 촐레스키가 실패하거나 부정확해질 수 있습니다.
  제안: 고유분해나 LDLᵀ처럼 반정치 행렬을 다루는 인수분해, 또는 입력 잡음 적분 방식으로 바꾸고, f_s 1000 Hz 시험을 더하십시오.
  의존: 없음

- ID: A-F-05 / 축: 오류 / 심각도: WARN
  위치: rd/if_decomposition.md:253 / 인용: "UF-02-03 check_state_vectors: UF-02-07로 옮긴 뒤 ENU 값으로 속도·고도를 검사하고, 자세가 있으면 롤·피치 한계를 검사합니다." / rd/uf.md:561은 "(롤·피치 한계는 펄스 시각에서 UF-02-10이 검사)"라고 해서, 한계를 표본에서 검사하는지 펄스에서 검사하는지 두 문서가 다릅니다. 펄스에서만 검사하면 REQ-050 수락 "롤 70°인 표본이 있는 npz … 그 시각을 담은 TrajectoryError"(rd/requirements.md:1408-1410)가 실패할 수 있습니다. 그 표본이 펄스 구간 밖이거나, 보간한 펄스 롤이 60° 아래로 남는 경우입니다.
  제안: 표본 단위와 펄스 단위 가운데 어디서 검사할지 하나로 정하고, REQ-050 수락 문구(표본 시각인지 펄스 시각인지)를 그에 맞추십시오.
  의존: 없음

- ID: A-F-06 / 축: 모호함 / 심각도: WARN
  위치: rd/uf.md:662 / 인용: "mode에 flight_plan을 더해 derived.flight_states.states를 UF-02-04로 보간합니다(source = flight_plan). external이면 UF-02-07로 옮긴 뒤 지금 경로입니다." / flight_plan 경로가 UF-02-03(속도 [50, 300] m/s, 고도 검사)을 지나는지 정의되어 있지 않습니다. 경계 조건표(rd/assumptions_and_constraints_p2.md:91)는 입력 형식과 무관하게 이 검사를 요구합니다. V_a 50 m/s에 맞바람 40 m/s를 주면 크랩 한계에는 걸리지 않으면서 대지 속도가 10 m/s가 되는데, 이를 어디서 거부하는지 문서에 없습니다.
  제안: flight_plan의 생성 궤적에도 UF-02-03(또는 UF-01-13)의 속도·고도 검사를 명시하십시오.
  의존: 없음

- ID: A-F-07 / 축: 모호함 / 심각도: WARN
  위치: rd/uf.md:1823 / 인용: "기준점 r(surface·volume = 꼭짓점 평균, building = 바닥 윤곽 꼭짓점 평균(바닥 높이), mesh = 메시 원점 position_m, canonical = position_m)" / mesh 표적의 키는 {vertices_m, triangles, …} 또는 {file, units_m, transform?, groups}이고(rd/if_list.md:145), translate_m은 transform 안에만 있으며 position_m 키는 없습니다. 꼭짓점을 ENU 절대 좌표로 준 inline 메시라면 "메시 원점"이 frame 원점(0, 0, 0)이 되어 R이 단위 행렬입니다. 그러면 8 km 밖 메시는 곡률 보정이 사실상 0이 됩니다(약 5 m 높이 오차가 남음).
  제안: mesh 기준점을 transform.translate_m(없으면 꼭짓점 평균)처럼 실재하는 필드로 정의하십시오.
  의존: 없음

- ID: A-F-08 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:733 / 인용: "진입 + 이탈 > duration_s, |β_c| > 30°: ConfigError(violated_rule="out_of_range", detail에 구간 번호 또는 표본 시각). UF-01-13도 같은 규칙으로 먼저 거부" / UF-01-13은 UF-02-08의 출력 "크랩 max|FlightStates.crab_rad| > 30°"(rd/uf.md:472)를 쓰고, UF-01-03·UF-02-08에 의존합니다(rd/if_decomposition.md:159). 그래서 UF-02-08보다 "먼저" 거부할 수 없습니다. 같은 규칙의 책임이 두 UF에 겹쳐 있고, 실행 순서 서술이 앞뒤가 맞지 않습니다.
  제안: 크랩·진입이탈 검사의 소유 UF를 하나로 정하고 "먼저"라는 문구를 고치십시오.
  의존: 없음

- ID: A-F-09 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:1021 / 인용: "scene_truth에 표적별 기준점의 측지 좌표를 남겨 IF-07이 metadata.platform.earth_curvature에 씁니다" / REQ-054 Outputs는 "metadata.scene.earth_curvature와 표적별 기준점의 측지 좌표"입니다(rd/requirements.md:1527). 메타데이터 경로(platform과 scene)가 두 문서에서 다릅니다.
  제안: 한 경로로 통일하십시오.
  의존: 없음

- ID: A-F-10 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:765 / 인용: "속도에는 같은 회전의 δṗ를 더합니다(축 회전율 항은 넣지 않음, P2-A4)" / P2-A4(rd/assumptions_and_constraints_p2.md:121)는 1차 응답(T_r)과 경로 유지(T_ap)에 관한 가정이라 축 회전율 항을 뺀다는 근거가 되지 않습니다. 선회 중에는 ω × δp만큼 위치와 속도가 서로 맞지 않게 되고(ψ̇ ≈ 0.036 rad/s), Hermite 보간이 그 차이를 위치 오차로 옮깁니다.
  제안: 근거 가정을 새로 두거나 해당 가정 ID를 고치고, 선회 + 난류에서 생기는 영향을 허용치와 함께 적으십시오.
  의존: 없음

- ID: A-F-11 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:730 / 인용: "sin β_c = W_⊥/(V_a cos γ), V_h = V_a cos γ cos β_c + W_∥" / 제약(rd/assumptions_and_constraints_p2.md:45 "sin β_c(t) = W_⊥(t)/V_a")과 정확도 기준(rd/assumptions_and_constraints_p2.md:79 "표본별 asin(W_⊥(t)/V_a) 대비")에는 cos γ가 없습니다. level에서는 둘이 같지만, climb에서는 크랩 식과 그 판정 기준이 문서마다 다릅니다.
  제안: 제약 문서의 크랩 식을 cos γ를 넣은 꼴로 맞추십시오.
  의존: 없음

- ID: A-F-12 / 축: 모호함 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p2.md:97 / 인용: "지원하지 않는 조합 | attitude.antenna ≠ velocity와 truth_maps 산출물(P2-3로 미룸). flight_plan과 platform.position_m·speed_mps·heading_deg | ConfigError(conflicting_fields)" / IF 설계(rd/if_list.md:166, rd/uf.md:473, P21-D9)의 "velocity와 mount_squint ≠ 0 → conflicting_fields"가 경계 조건표에 없습니다.
  제안: 경계 조건표에 이 조합을 더하십시오.
  의존: 없음

- ID: A-F-13 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:868 / 인용: "점이 펄스 위치와 겹침(‖p − pos_k‖ = 0): ImagingError(detail="point coincides with platform")" / 공통 오류표에서 ImagingError는 IF-05 하위형입니다(rd/if_list.md:26). 그런데 UF-02-12는 IF-02 소속이고 IF-01(펄스 기본값)도 부릅니다. 그래서 config 검증 중에 ImagingError가 나올 수 있고, IF-01이 부르는 UF-02-11의 TrajectoryError도 같은 문제를 가집니다.
  제안: 호출 IF별로 오류형을 어떻게 바꿔 올리는지 명시하십시오.
  의존: 없음

- ID: A-F-14 / 축: 오류 / 심각도: INFO
  위치: rd/if_list.md:185 / 인용: "validated_config: ValidatedConfig (platform.mode ∈ {straight_line, external}, PRF Hz, n_pulses K ≥ 2)" / IF-02 Input Contract에는 P2-1에서 더한 flight_plan 모드와 derived.flight_states 입력이 없습니다. Title(rd/if_list.md:181)도 직선·외부 보간만 적고 있습니다. 같은 IF의 Constraints(rd/if_list.md:200)와 맞지 않습니다.
  제안: Input Contract와 Title에 flight_plan과 FlightStates를 더하십시오.
  의존: 없음

- ID: A-F-15 / 축: 억지 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p2.md:91 / 인용: "E로 옮긴 뒤 속도 50 ~ 300 m/s, ENU z 500 ~ 15,000 m(입력 형식과 무관)" / P2-A1(rd/assumptions_and_constraints_p2.md:118 "높이는 모두 WGS84 타원체 높이")과 달리 고도 판정은 frame 접평면 기준 ENU z입니다. frame에서 50 km 떨어진 곳에서는 접평면과 타원체가 약 196 m 차이 나서, 타원체 높이 600 m의 정상 비행이 거부됩니다. ENU z를 고른 이유와 비교한 대안은 적혀 있지 않습니다.
  제안: 고도 한계를 타원체 높이로 판정하거나, ENU z를 쓰는 이유를 적으십시오.
  의존: 없음

- ID: A-F-16 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1464 / 인용: "1/3 옥타브 대역 평균이 해석 스펙트럼(S_δp, 1차 Gauss-Markov) 대비 ±1 dB(0.05 Hz ≤ f ≤ 5 Hz)" / 해석 스펙트럼은 각주파수 ω의 한쪽 밀도로만 정의되어 있습니다(rd/assumptions_and_constraints_p2.md:57). Welch(Hz) 추정과 비교할 때 쓰는 2π 환산과 한쪽·양쪽 규약은 이 범위 안에 정의되어 있지 않습니다(UF-08-48은 매니페스트 밖이라 확인하지 못함).
  제안: 판정에 쓰는 스펙트럼 단위(per Hz 또는 per rad/s)와 환산식을 요구사항 또는 제약에 적으십시오.
  의존: 없음

- ID: A-F-17 / 축: 모호함 / 심각도: INFO
  위치: rd/if_list.md:938 / 인용: "빔 자국을 덮는 400 m × 400 m 균일 거친 면(sigma0_db −10, density 10), 중심은 원점" / 방위 빔 자국(θ_az·R ≈ 0.0275·7071 ≈ 195 m)은 덮지만, 거리 방향 3 dB 빔 자국은 θ_el ≈ 0.1835 rad라 지상 약 1.8 km여서 덮지 못합니다. rd/requirements.md:1383의 "빔 자국을 덮는"이라는 말이 어느 방향을 뜻하는지 분명하지 않습니다.
  제안: "방위 빔 자국을 덮는"으로 범위를 밝히십시오.
  의존: 없음

- ID: A-F-18 / 축: 모호함 / 심각도: INFO
  위치: rd/uf.md:866 / 인용: "Σ ĥ_k의 노름 < 1e-6(왕복 비행 등으로 기준 방향 없음): TrajectoryError(detail="aperture reference undefined")" / 문턱이 펄스 수 K에 대한 상대값이 아닌 절대값입니다. 그래서 큰 선회(예: REQ-051의 약 118° 선회, 또는 270° 넘는 선회)에서는 ‖Σĥ‖/K가 작아도 통과하고, 의미가 약한 u_ref로 ψ를 정합니다. turn 구간을 포함한 flight_plan에서 u_ref를 어떻게 쓰는지 정의되어 있지 않습니다.
  제안: ‖Σĥ‖/K 같은 상대 문턱이나 최대 방위 변화 한계를 정의하십시오.
  의존: 없음

### UNVERIFIABLE
- ID: A-U-01 / 위치: rd/assumptions_and_constraints_p2.md:53 ("축(항적 앞, 항적 오른쪽, 아래)마다 돌풍 속도 w_g가 Dryden 공간 스펙트럼을 따릅니다"), rd/uf.md:765 ("f = 공칭 대지 속도의 d ⟂ 성분 단위") / 확인에 필요한 정보: MIL-F-8785C 3.7의 난류 축 정의 원문. 2차 출처(https://en.wikipedia.org/wiki/Continuous_gusts)는 고고도에서 난류 축을 바람(대기 속도) 축으로 설명합니다. 크랩이 있으면(최대 30°) u(1차)와 v(2차) 스펙트럼 축이 대지 항적 축과 어긋나지만, 대조표(evidence_pack/p2_platform/dryden_source/dryden_source_check_20261219.md:9-16)에는 축 기준 항목이 없습니다.
- ID: A-U-02 / 위치: evidence_pack/p2_platform/dryden_source/dryden_source_check_20261219.md:11-16 (절 번호 3.7.1.2 p.47, 3.7.2·3.7.2.1 p.48, 3.7.4·3.7.4.1 p.54, "per radian/foot") / 확인에 필요한 정보: MIL-F-8785C 원문 PDF. 웹 2차 출처(https://www.mathworks.com/help/aeroblks/drydenwindturbulencemodeldiscrete.html, https://ntrs.nasa.gov/api/citations/20190000875/downloads/20190000875.pdf)로는 2000 ft 위 등방·1750 ft 권장까지만 대조되고, 쪽 번호와 인용 문구는 대조하지 못했습니다. 첨부 수치 검사(dryden_check_20261219.txt)는 md의 수치(0.9999995, 0.9999993(출력 0.99999925), 6.7e-16)와 맞습니다.
- ID: A-U-03 / 위치: evidence_pack/p2_platform/dryden_source/dryden_source_check_20261219.md:4 ("3.47 MB, 95쪽"), :32 ("검색한 사본에 ITAR 고지가 있어 공개 여부를 확인하지 못했기 때문입니다") / 확인에 필요한 정보: 내려받은 원본 파일의 메타데이터와 MIL-HDBK-1797 사본의 배포 고지.

### 감사 커버리지
- 읽은 파일: rd/requirements.md:1369-1549. rd/assumptions_and_constraints_p2.md 전체. evidence_pack/p2_platform/dryden_source/dryden_source_check_20261219.md 전체와 같은 폴더의 dryden_check.py·dryden_check_20261219.txt(증적 수치 대조용). rd/if_list.md:1-281, 900-966(끝). rd/if_decomposition.md:28-36, 150-270, UF 트리 목록(P2-1 UF 14개 계수 확인). rd/uf.md:37-187, 458-497, 552-882, 1008-1065, 1808-1842. 참조 UF ID(UF-04-03, 05-04, 05-05, 06-02, 07-04, 08-06, 08-44~48, 09-01, 12-04)와 REQ-055·REQ-056이 실재함을 grep으로 확인했습니다.
- 웹 검증: MIL-F-8785C Dryden 1750 ft·등방 가정. https://www.mathworks.com/help/aeroblks/drydenwindturbulencemodeldiscrete.html, https://ntrs.nasa.gov/api/citations/20190000875/downloads/20190000875.pdf, https://en.wikipedia.org/wiki/Continuous_gusts
- 못 읽은 파일과 사유: rd/if_decomposition.md 455-470(IF-03 P2-1)은 트리 grep(459행 UF-03-28)으로만 확인했습니다. UF-08-44~49 본문, REQ-055·REQ-056 본문, rd/clarification_log.md Q-56~59는 매니페스트 밖이라 읽지 않았습니다. MIL-F-8785C·MIL-HDBK-1797 원문은 열람할 수 없었습니다.
