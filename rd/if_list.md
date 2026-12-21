# Integration Function List — RADAR 고충실도 모의 모델 1단계 (항공기 SAR)

> 입력: `rd/requirements.md` (REQ 19개, Gate G1 PASS), `rd/assumptions_and_constraints.md`, `rd/clarification_log.md`
> 신호 사슬: config 검증 → 궤적 ‖ 장면 → 신호 합성(raw) → 결상(SLC) → 방사 보정(β⁰/σ⁰) → 산출물 기록. 평가(지표·독립 기준모델)는 사슬 밖에서 산출물을 소비합니다.
> REQ-024(2026-12-01 갱신): Q-05로 기준 하드웨어(CPU 8코어, 메모리 8 GB)가 정해졌습니다. 이 설계는 benchmark.json 계측, 작업자 수 sweep·비용 모델, 작업자 간 raw 비트 동일, 피크 메모리 ≤ 8 GB를 다룹니다. 2026-12-03 갱신: Q-06으로 기준 장면(X 400 m, 셀 0.35 × 2.26 m)과 처리 시간 상한(CPU 8코어 ≤ 30분, GPU ≤ 30초)이 정해져, benchmark.json에 실행별 벽시계 시간과 시간 상한 판정을 추가했습니다.
> P1-3 확장(2026-12-05): REQ-014 ~ REQ-019(원인 수준 스페클과 탈상관)를 기존 IF의 선택 필드와 새 UF로 더했습니다. 새 IF는 없습니다. 근거는 `rd/assumptions_and_constraints_p1.md`와 `rd/clarification_log.md` Q-16 ~ Q-21입니다. 새 키를 쓰지 않은 config의 동작과 산출물은 P0와 비트 동일합니다. 설계 결정은 §검토 이력 2026-12-05에 있습니다.
> P1-2 확장(2026-12-07): REQ-026 ~ REQ-030(물리 산란 모델과 편파)을 기존 IF의 선택 필드와 새 UF로 더했습니다. 새 IF는 없습니다. 근거는 `rd/assumptions_and_constraints_p1.md` P1-2 절과 `rd/clarification_log.md` Q-24 ~ Q-27입니다. P1-2 키를 쓰지 않은 config의 동작과 산출물은 P1-3과 비트 동일합니다. 설계 결정은 §검토 이력 2026-12-07에 있습니다.
> P1-1 확장(2026-12-10): REQ-031 ~ REQ-036(메시 레이트레이싱: 그림자와 다중 반사)을 새 IF-10과, 기존 IF의 선택 필드·새 UF로 더했습니다. 가시성과 경로는 비행 궤적에 따라 달라지므로, 궤적과 무관해야 하는 IF-03(REQ-017) 밖의 IF-10에 두었습니다. 근거는 `rd/assumptions_and_constraints_p1.md` P1-1 절과 `rd/clarification_log.md` Q-29 ~ Q-35입니다. 메시 표적(building·mesh)이 없는 config는 IF-10을 부르지 않으므로 P1-2와 비트 동일합니다. 설계 결정은 §검토 이력 2026-12-10에 있습니다. 이 IF 번호는 IR 모의기 문서(`rd/ir/`)의 번호와 별개입니다.
> P1-4 확장(2026-12-14): REQ-037 ~ REQ-042(장면 정답 데이터 경로)를 새 IF-11(지리 자료 → 장면 메시 표적)과 IF-12(장면 정답 지도), 기존 IF의 선택 필드·새 UF로 더했습니다. IF-11은 IF-01 검증 중에 불려 파일 오류를 ConfigError로 내고, 결과를 기존 building 표적과 지형 메시 표적으로 펼쳐 P1-1 경로(IF-03, IF-10)를 그대로 씁니다. IF-12는 IF-10과 독립으로 정답 지도를 계산합니다. 근거는 `rd/assumptions_and_constraints_p1.md` P1-4 절과 `rd/clarification_log.md` Q-38 ~ Q-45입니다. geo 표적이 없는 config는 IF-11·IF-12를 부르지 않으므로 P1-1과 비트 동일합니다. 설계 결정은 §검토 이력 2026-12-14에 있습니다.
> P1-5 확장(2026-12-17): REQ-043 ~ REQ-049(체적 산란과 수면 산란)를 기존 IF의 선택 필드와 새 UF로 더했습니다. 새 IF는 없습니다. 체적 부산란체와 수관 감쇠는 IF-03이 궤적과 무관한 행 필드로 만들고, IF-04가 펄스마다 시선으로 평가합니다(패턴과 같은 자리). 토지 피복 판독은 IF-11, 정답 지도의 식생·물은 IF-12가 맡습니다. 근거는 `rd/assumptions_and_constraints_p1.md` P1-5 절과 `rd/clarification_log.md` Q-48 ~ Q-54입니다. 체적 표적·bragg_wind 면·land_cover가 없는 config는 P1-4와 비트 동일합니다. 설계 결정은 §검토 이력 2026-12-17에 있습니다.
> P2-1 확장(2026-12-18): REQ-050 ~ REQ-056(지구 곡률, 항공기 기동·난류 궤적, 자세와 안테나 지향)을 기존 IF의 선택 필드와 새 UF로 더했습니다. 새 IF는 없습니다. 궤적·자세·안테나 축은 IF-02가 PlatformState의 선택 필드로 만들고, IF-04(이득)·IF-05(처리 개구)·IF-06(보정)이 같은 축과 같은 빔 중심 규칙을 씁니다. 비행 계획은 IF-01이 검증 중에 IF-02 생성기를 불러 만듭니다(P1-4의 IF-11과 같은 원칙). 근거는 `rd/assumptions_and_constraints_p2.md`와 `rd/clarification_log.md` Q-56 ~ Q-59입니다. 새 키가 없거나 attitude.antenna = velocity인 straight_line·external config는 P1-5와 비트 동일합니다. 설계 결정은 §검토 이력 2026-12-18에 있습니다.
> P2-2 확장(2026-12-20): REQ-057 ~ REQ-061(대류권 초과 지연, 기체·강우 감쇠, 결상·보정의 대기 보상, stop-and-go와 직선 경로 근사의 예산)을 기존 IF의 선택 필드와 새 UF로 더했습니다. 새 IF는 없습니다. 대기 모델은 IF-04의 공유 UF(`radarsim/atmosphere.py`, UF-04-18 ~ UF-04-25)이고, IF-01이 검증 중에 한 번 만들어 DerivedQuantities.atmosphere에 둡니다. IF-04(raw), IF-05(BP 보상), IF-06(보정 보상), IF-07(metadata)이 같은 모델과 같은 식을 씁니다. 근거는 `rd/assumptions_and_constraints_p2.md` P2-2 절과 `rd/clarification_log.md` Q-61 ~ Q-66입니다. scene.atmosphere가 없는 config는 P2-1과 비트 동일합니다(UF-05-09의 화소 환산 수정은 예산 기록만 바꿈). 설계 결정은 §검토 이력 2026-12-20에 있습니다.

## 공통 규약 (모든 IF에 적용)

- **단위:** SI. config의 각도는 deg로 받고 내부에서는 rad로 씁니다. 전력 W, 진폭 √W, RCS m², σ⁰·β⁰는 선형 m²/m²(산출물은 dB).
- **좌표계:** 장면 원점 접평면 ENU(x = East, y = North, z = Up), `EnuFrame(lat0_deg, lon0_deg, h0_m)`, 타원체 WGS84. 1단계의 모든 기하 계산은 이 ENU 안에서 합니다(A3). P2-1(2026-12-18): 계산 좌표는 그대로 ENU입니다. 측지·ECEF 상태 벡터(IF-02), 비행 계획(IF-02), earth_curvature 표적·격자(IF-03·IF-05)는 UF-06-04와 같은 WGS84 정확 변환으로 ENU에 옮깁니다. 자세는 항공기 위치의 측지 NED 기준입니다. P2-2(2026-12-20): 대기 모델의 높이 h는 시뮬레이션 세계의 높이입니다. earth_curvature가 없으면 h = h0 + z(ENU), 있으면 UF-06-04로 구한 측지(WGS84 타원체) 높이이고, 점의 상향 단위벡터는 각각 (0, 0, 1)과 타원체 법선입니다(UF-04-22).
- **수치 정밀도:** 위치·거리·지연·위상·누적기는 float64/complex128. 저장 산출물만 complex64/float32.
- **오류 표현(통일):** 실패는 예외로만 알립니다. 반환 코드나 None으로 실패를 알리지 않습니다. 기반형은 `RadarSimError(code: str, key: str | None, detail: str)`이고, IF별 하위형은 다음과 같습니다.

  | 하위형 | 발생 IF | 추가 필드 |
  |---|---|---|
  | `ConfigError` | IF-01, IF-02(실궤적 기반 재검증) | `value`, `violated_rule: str` (REQ-001) |
  | `TrajectoryError` | IF-02 | `t_s: float` (문제가 된 첫 시각) |
  | `SceneError` | IF-03 | `target_id: str` |
  | `SignalError` | IF-04 | `pulse_index: int` |
  | `ImagingError` | IF-05 | — |
  | `CalibrationError` | IF-06 | — |
  | `ProductError` | IF-07 | `path: str` |
  | `EvaluationError` | IF-08 | `metric: str` |
  | `BackendError` | IF-09 | `requested: str` |
  | `RaytracingError` | IF-10 (2026-12-10) | `block_index: int \| None` |
  | `TruthMapError` | IF-12 (2026-12-14) | `map: str`(어느 지도에서 난 내부 불변식 위반인지) |

- **경고(통일):** 진행 가능한 이상은 `RunLog.warn(code: str, detail: str)`로 기록하고 metadata.json의 `warnings`에 남깁니다. 표준출력에만 찍고 넘어가는 경로는 없습니다. 경고 코드: `SCATTERERS_OUTSIDE_WINDOW`, `TAYLOR_NBAR_LOW`, `GPU_FALLBACK`, `EMPTY_SCENE`, `DB_FLOOR_APPLIED`, `DELAY_MODEL_EXACT`, `GRID_SURFACE_HEIGHT_MISMATCH`, `WORKERS_CAPPED`(메모리 예산으로 작업자 수를 줄임, 2026-12-01 추가), `BASELINE_ABOVE_CRITICAL`(촬영 쌍의 B⊥가 임계 기선 이상. IF-08 쌍 평가가 pair_metrics.json의 warnings에 기록, 2026-12-05 추가), `DIELECTRIC_EXTRAPOLATED`(유전율 모델을 자료 범위 밖 주파수에 씀: 토양 f_c < 1.4 GHz, 물 f_c ≥ 8 GHz), `OH_KL_OUTSIDE_DATA`(Oh 면의 kl이 자료 범위 [2.6, 19.7] 밖, 2026-12-07 추가), `OH_MV_OUTSIDE_DATA`(Oh 면 토양 m_v가 자료 범위 [0.09, 0.31] 밖), `OH_LOW_INCIDENCE`(Oh 면 θ_loc 최솟값 20° 미만), 2026-12-08 Q-28 추가(코드 `errors.WARNING_CODES`와 맞춤, 감사 F-152). P1-1(2026-12-10) 추가: `MESH_SKIPPED_STATEMENTS`(OBJ에서 읽지 않은 문장 개수, IF-01), `MESH_NORMAL_MISMATCH`(STL 저장 법선과 감김 법선이 90° 넘게 어긋난 삼각형이 1 % 초과, IF-01), `MESH_FACE_GRAZING`(메시 rough 면의 θ_loc가 모델 상한을 넘어 기여를 0으로 둔 블록 비율과 면 id, IF-10). 코드 `errors.WARNING_CODES`에는 구현 때 함께 등록합니다. P2-1(2026-12-18) 추가: `APERTURE_TRUNCATED`(빔 중심 처리 개구가 펄스 범위에 다 들지 않은 화소가 있음. 덮이지 않은 화소 비율과 최소 덮임 비율, IF-05).
- **난수:** 모든 난수는 IF-09가 `numpy.random.SeedSequence(seed).spawn(2)`로 만든 호스트 `Generator(PCG64)` 두 개(`scene`, `noise`)에서만 뽑습니다. 장치 쪽 난수 생성은 없습니다(REQ-004, REQ-023). P1-3(2026-12-05): config에 `scene.seed`가 있으면 scene 스트림은 `SeedSequence(scene.seed).spawn(2)[0]`, noise 스트림은 `SeedSequence(run.seed).spawn(2)[1]`입니다. scene.seed가 없으면 run.seed를 쓰므로 P0와 같습니다. 촬영 간 변위는 세 번째 스트림 `epoch` = `SeedSequence(scene.epoch.seed).spawn(3)[2]`에서만 뽑습니다. spawn 키가 다르므로 seed 값이 scene·noise와 같아도 다른 스트림입니다. 텍스처와 미세 군집 난수는 scene 스트림에서 뽑습니다. 순서는 표적 목록 순서이고, 한 표적 안에서는 기본 표본(위치·위상) → 텍스처 → 미세 군집입니다. P1-2(2026-12-07): radar.polarization이 있으면 두 스트림을 더합니다. 편파 진폭 스트림 `pol` = `SeedSequence(scene.seed 또는 run.seed).spawn(4)[3]`에서 scattering 면의 최종 점(미세점 포함)마다 φ′, φ″를 뽑습니다. 순서는 표적 목록 순서이고, 표적마다 [n] φ′ → [n] φ″입니다. 채널과 무관하게 항상 둘 다 뽑으므로 polarization만 다른 실행은 같은 φ′·φ″를 씁니다. scene 스트림 소비는 바뀌지 않습니다. 잡음은 채널별 `noise` = `SeedSequence(run.seed).spawn(2)[1].spawn(4)[c]`(c = HH 0, HV 1, VH 2, VV 3)입니다. polarization이 없으면 두 스트림을 만들지 않으며 P1-3과 같습니다. P1-1(2026-12-10): 새 스트림은 없습니다. 메시 rough 면의 부산란체는 scene 스트림에서 표적 목록 순서로 뽑습니다. building은 벽(밑면 변 순서) → 지붕 다각형 순서이고, inline·파일 메시는 삼각형 순서입니다. IF-10은 난수를 쓰지 않습니다. P1-5(2026-12-17): 체적 부산란체가 있으면 스트림 `volume` = `SeedSequence(scene.seed 또는 run.seed).spawn(5)[4]`를 더합니다. 체적 표적(다각형)과 geo 표적의 volume 분류를 표적 목록 순서로 돌며, 다각형은 표적마다, geo는 지형 삼각형 순서로 [n,2] 수평 위치(다각형은 FaceFrame 면 좌표, 삼각형은 무게중심 좌표) → [n] 높이 비율 → [n,2] 쌍극자 방향(cos θ_u ~ U[−1, 1], φ_u ~ U[0, 2π)) → [n] 위상을 뽑습니다. geo에서 volume이 아닌 위치에 떨어진 점은 버리되 난수 소비는 같습니다. scene·pol 스트림 소비는 바뀌지 않으므로, 체적 표적을 같은 id·꼭짓점·ground의 다각형 표적으로 바꾼 config와 기존 행이 비트 동일합니다(REQ-047). P2-1(2026-12-18): flight_plan에 turbulence가 있으면 스트림 `turbulence` = `SeedSequence(run.seed).spawn(6)[5]`를 더합니다(장면 seed가 아니라 run.seed라 반복 촬영 쌍의 난류가 다름). 순서는 돌풍 세 축(대기 속도 앞, 오른쪽, 아래) → 자세 섭동 세 축(롤, 피치, 요)이고, 축마다 정확 이산화의 잡음을 standard_normal((M, n_i))로 한꺼번에 뽑습니다(n_i = 그 축의 상태 수, 0행은 첫 상태). IF-01이 비행 계획을 만들 때 IF-09의 같은 스트림 함수(UF-09-01)를 부릅니다. 다른 스트림 소비는 바뀌지 않습니다. P2-2(2026-12-20): 새 스트림은 없습니다. 대기 지연·감쇠는 결정적입니다.
- **백엔드:** 계산 집약 UF는 `backend: BackendHandle(kind ∈ {cpu, gpu}, xp: numpy | cupy)`를 인자로 받습니다. CPU 경로가 기준 구현입니다.
- **결정성:** 누적 순서는 펄스 인덱스 오름차순, 화소 타일 순서 고정입니다. 순서가 바뀌는 병렬 리덕션은 쓰지 않습니다. 펄스 블록 스트리밍 결과는 일괄 처리 결과와 상대오차 ≤ 1e-6입니다.
- **대용량 배열:** raw·rc·slc처럼 장치 메모리를 넘을 수 있는 배열은 IF-09의 `ArrayStore`가 `output_dir/.partial/`에 한 번만 할당합니다(np.memmap). IF-04·IF-05·IF-06은 거기에 직접 쓰고, IF-07은 복사 없이 이름 변경과 sha256 계산만 합니다.
- **산란체 청크:** 펄스별 기하·이득·진폭 계산은 산란체 축을 청크(기본 ≤ 2²⁰개)로 나눠 처리합니다. `[k, N]` 전체 중간 배열을 만들지 않습니다. GPU 경로는 같은 식을 하나의 커널로 융합하고, CPU UF가 그 기준 구현입니다(REQ-023 등가시험). 구현(2026-12-01): impulse_fft의 GPU 경로(CuPy)는 기여 계산·배치·FFT를 모두 float64로 장치에서 수행합니다. 배치는 정수 고정소수점(int64 두 워드) 원자적 덧셈이라 덧셈 순서와 무관하므로, 같은 장치·드라이버에서 GPU 실행 간 raw·slc가 비트 동일합니다(REQ-023, 2026-12-01). 작업 경계(펄스 32개, 청크 2²¹쌍)는 장치 메모리와 무관한 상수입니다.

## 공통 데이터형

| 형 | 생산 IF | 필드 (형, 단위, shape, 범위) |
|---|---|---|
| `ValidatedConfig` | IF-01 | `values: Mapping[str, ConfigValue(value, unit: str, defaulted: bool)]`(점 표기 키); `derived: DerivedQuantities`; `config_hash: str`(64자리 16진) |
| `DerivedQuantities` | IF-01 | `wavelength_m`; `theta_az_3db_rad = 0.886·λ/L_a`; `theta_el_3db_rad = 0.886·λ/H_a`; `doppler_bw_hz = 2v·θ_az/λ`; `slant_res_m`, `ground_res_range_m`, `az_res_m`(윈도우 확폭 반영); `r_min_m`, `r_max_m`(장면과 영상 격자의 합집합 외곽 + PSF 여유 ±16 해상도 셀, 공칭 궤적 전 구간 기준); `t_win_s`, `n_fast: int`, `n_rep: int`, `n_pulses: int`; `processed_aperture_rad`(방위 처리 개구 각, 기본 θ_az); `resolution_cell_area_m2` — 모두 float64 또는 int |
| `PlatformState` | IF-02 | `t_s: float64 [K]`(단조 증가); `pos_m: float64 [K,3]` ENU; `vel_mps: float64 [K,3]`; `frame: EnuFrame`; `source ∈ {straight_line, external}` |
| `Scatterers` | IF-03 | `pos_m: float64 [N,3]` ENU; `sigma_m2: float64 [N]` ≥ 0; `phase0_rad: float64 [N]` ∈ [0, 2π); `pattern_id: int32 [N]`(−1 = 등방); `patterns: tuple[AspectPattern]`; `targets: list[TargetRecord(id: str, kind ∈ {point, surface, canonical}, index: slice, nominal_pos_m: float64 [3], sigma_m2 \| sigma0_db, polygon_m \| None)]` |
| `AspectPattern` | IF-03 | `evaluate(los_unit: float64 [n,3], sigma_m2: float64 [n]) → sigma_eff_m2: float64 [n]` ≥ 0. los는 산란체 → 레이더 단위벡터 |
| `EchoData` | IF-04 | `kind ∈ {raw, rc}`; `data: complex64 [K, N]`(ndarray 또는 np.memmap, 펄스 블록 단위로 읽음), √W; `t0_s: float64`, `f_s_hz: float64`(fast-time 축 = t0 + n/f_s); `waveform: WaveformSpec \| None`(raw일 때 필수); `synthesis: SynthesisInfo \| None`(raw일 때 필수, raw 지연은 항상 exact); `receiver_filter: ReceiverFilterSpec \| None`(raw일 때 필수); `noise_enabled: bool`; `noise_power_w: float64` ≥ 0; `stats: EchoStats(n_outside_window: int, n_gated_pairs: int, pulse_peak_amp: float32 [K])`; `rc_gain: RangeGain \| None`(rc일 때 필수) |
| `RawSynthesizer` | IF-04 (플러그인 경계) | 프로토콜. `name: str`; `version: str`; `params_schema: ConfigSchema 조각`(키·단위·범위·기본값); `declared_assumptions: tuple[str]`(model_assumptions에 자동 반영); `supported_backends: frozenset ⊆ {cpu, gpu}`; `synthesize(request: SynthesisRequest, out: complex64 [K, n_fast] 쓰기 뷰) → SynthesisReport`. 불변식: 잡음 없는 raw만 씀, 난수를 뽑지 않음, CPU에서 같은 입력 → 비트 단위 같은 출력, 펄스 k의 행은 그 펄스의 기여만으로 정해짐(기록 순서·작업자 수와 무관; 2026-12-01 "펄스 오름차순 기록"에서 완화), `out` 밖 상태를 남기지 않음 |
| `SynthesisRequest` | IF-04 | `platform_state`; `scatterers`; `waveform: WaveformSpec`(해석 평가 함수 포함); `t_axis(t_win_s, f_s_hz, n_fast)`; `radar(Pt_w, L_a_m, H_a_m, loss_db, f_c_hz, look_angle_rad, look_side)`; `receiver_filter: ReceiverFilterSpec`; `gate_db: float \| None`; `params: dict`(params_schema로 검증된 값); `backend: BackendHandle`; `contributions: PulseContributionSource`(공통 도우미, 사용은 선택) |
| `PulseContributionSource` | IF-04 | `iter_blocks(pulse_block: int, chunk: int) → Iterator[PulseContributions]`; (2026-12-01 추가) `workers: int ≥ 1`, `map_blocks(fn, workers=None) → list` — 고정 8펄스 작업 단위로 fn을 최대 workers개 동시 실행, 결과·누적 계수는 펄스 오름차순으로 합침(작업 경계는 작업자 수와 무관). `PulseContributions`: `k: slice`; `scat_index: int64 [m]`; `pulse_index: int64 [m]`; `amp_sqrt_w: float64 [m]`; `tau0_s: float64 [m]`; `tau_rate: float64 [m]`; `phase0_rad: float64 [m]` — 게이트·수신창 적용 후 남은 산란체-펄스 쌍(exact 지연, 레이더 방정식 진폭) |
| `SynthesisReport` / `SynthesisInfo` | IF-04 | Report: `n_outside_window: int`; `n_gated_pairs: int`; `pulse_peak_amp: float32 [K]`; `diagnostics: dict`. Info(EchoData·메타데이터용): `method`, `version`, `params`, `gate_db`, `n_gated_pairs`, `declared_assumptions` |
| `WaveformSpec` | IF-04 | `kind = "lfm"`; `bandwidth_hz`, `pulse_width_s`, `chirp_rate_hz_per_s`, `f_s_hz`: float64; `replica: complex128 [N_rep]`; `receiver_filter: ReceiverFilterSpec(kind ∈ {ideal_nyquist, raised_cosine}, rolloff ∈ (0, 0.2] \| None)`; `spectrum(n_fft: int, oversample: int = 1) → complex128 [oversample·n_fft]` = S(f)·H_rx(f) (정합필터·fast 잡음·합성 방식이 공통으로 쓰는 대역 제한 스펙트럼) |
| `RangeGain` | IF-04(fast), IF-05(truth) | `window: WindowSpec`; `peak_gain: float64`(정합필터 정규화 규약에서 점표적 피크 진폭 이득); `noise_gain: float64`(잡음 전력 이득); `broadening: float64` ≥ 1; `loss_db: float64` ≤ 0; `convention: str` |
| `BPGrid` | IF-05 | `x_m: float64 [Nx]`, `y_m: float64 [Ny]`(등간격); `z_m: float64` 스칼라 또는 `[Ny,Nx]`; `frame: EnuFrame` |
| `SLCImage` | IF-05 | `slc: complex64 [Ny,Nx]`; `grid: BPGrid`; `range_gain: RangeGain`; `az_window: WindowSpec`; `upsample: int` ≥ 8; `processing_delay_model ∈ {stop_and_go, exact}`; `delay_budget(residual_rad, shift_px)`; `bp_backend ∈ {cpu, gpu}`(선택, 기본 cpu, 2026-12-01 추가) |
| `CalibratedImage` | IF-06 | `beta0_db: float32 [Ny,Nx]`; `sigma0_db: float32 [Ny,Nx]`; `incidence_rad: float32 [Ny,Nx]` ∈ (0, π/2); `cal_map: float64 [Ny,Nx]` > 0 (β⁰ = \|slc\|²/cal_map); `cal_derivation: dict`(식 문자열 + 항별 수치); `geo: GeoGrid(tie_step_px: int, lat_deg, lon_deg, h_m: float64 [⌈Ny/s⌉+1, ⌈Nx/s⌉+1])` — 기본 s = 32 화소 간격 결합점, 화소별 좌표는 `convert_enu_geodetic`로 정확 변환(8192² 영상에서 화소별 float64 3면은 1.6 GB라 기본 산출하지 않음) |
| `ProductBundle` | IF-07 | `output_dir: Path`; `files: list[FileEntry(name, path, shape, dtype, sha256)]`; `metadata_path: Path` |
| `RunResult` | IF-09 | `bundle: ProductBundle`; `input_hash: str`(SHA-256(config_hash ‖ state_vectors 바이트), 외부 궤적이 없으면 config_hash와 같음); `backend_used ∈ {cpu, gpu}`; `warnings: list[(code, detail)]`; `metrics_path: Path \| None`; `benchmark_path: Path \| None` |
| `FaceFrame` | IF-03 (2026-12-05) | `origin_m: float64 [3]`; `u`, `v`, `normal`: float64 [3] 단위벡터(오른손 직교); `uv_m: float64 [M,2]`(면 좌표 꼭짓점, 반시계); `area_m2: float64` > 0(참 면적); `planarity_m: float64` ∈ [0, 1e-3]. normal은 꼭짓점이 반시계로 보이는 쪽(Newell 법)이고 halfspace 패턴의 앞면입니다. P0 형식 수평 다각형은 u = East, v = North, normal = Up입니다. 3D 다각형의 u는 East를 면에 투영해 정규화한 축이고(\|normal·East\| > 0.9이면 North), v = normal × u입니다. 궤적과 무관합니다 |
| `TargetRecord` 추가 필드 | IF-03 (2026-12-05, 모두 선택) | `normal: float64 [3] \| None`; `area_true_m2: float64 \| None`; `density_rule ∈ {ground_cell_p0, slant_cell} \| None`; `n_points: int`(미세점 포함); `texture: {nu, patch_m, origin_m [3], u [3], v [3], n_patches: (int, int)} \| None`; `microstructure: {m: int, size_m: float64 [3], axes ∈ {face, enu}} \| None`; `epoch_sigma_m: float64 [3] \| None` |
| `DerivedQuantities` 추가 필드 | IF-01 (2026-12-05) | `density_cell_slant_m2 = slant_res_unit_m · az_res_unit_m`(c/2B · λ/2Ψ, 궤적과 무관한 셀 면적) float64 > 0; `subapertures: tuple[SubapertureSpec]`(없으면 빈 튜플) |
| `SubapertureSpec` | IF-01 (2026-12-05) | `center_rad: float64`(ψ 부호 규약은 UF-05-05와 같음: 화소가 플랫폼 진행 방향 앞에 있으면 +); `width_rad: float64` > 0. 부개구는 \|ψ − center\| ≤ width/2인 펄스입니다 |
| `CoherenceEstimate` | IF-08 (2026-12-05) | `abs_gamma: float64 ∈ [0, 1]`; `mean_phase_rad: float64 ∈ (−π, π]`; `n_cells: int`; `step_px: (int, int)`(해상도 단위 간격) |
| `Scatterers` 추가 필드 | IF-03 (2026-12-07, 선택) | `pol_phase_rad: float64 [N,2] \| None` — (φ′, φ″) ∈ [0, 2π). scattering 면의 점에만 의미가 있고 나머지 행은 0입니다. polarization이 없으면 None입니다 |
| `ChannelPattern` | IF-03 (2026-12-07) | `AspectPattern`을 확장한 프로토콜. `channel ∈ {HH, HV, VH, VV}`; `evaluate(los_unit, sigma_m2)`는 채널 진폭이 φ′ − φ·φ″ − φ에 의존해 위상 없이 정의되지 않으므로 SignalError로 막습니다(UF 설계 2026-12-07, 위상 없는 근사로 조용히 대체하지 않음); `evaluate_complex(los_unit float64 [n,3], sigma_m2 float64 [n], phase0_rad float64 [n], pol_phase_rad float64 [n,2]) → (sigma_eff_m2 float64 [n] ≥ 0, phase_rad float64 [n])`. 쌍마다 레이더 채널의 복소 진폭 계수 m을 구해 sigma_eff = sigma_m2·\|m\|², phase = phase0 + arg m을 냅니다. n̂·los ≤ 0이면 sigma_eff = 0입니다 |
| `MaterialRecord` | IF-03 (2026-12-07) | `name ∈ {soil, water, concrete, asphalt, metal, user}`; `eps: complex128 \| None`(ε′ − jε″, metal은 None); `pec: bool`; `model: str`(hallikainen1985, klein_swift1977, itu_p2040_4, pec, user; Q-28); `extrapolated: bool` |
| `ScatteringSpec` | IF-03 (2026-12-07) | `model ∈ {spm, oh}`; `rms_height_m: float64 > 0`; `corr_length_m: float64 > 0 \| None`(oh는 선택); `correlation ∈ {gaussian, exponential} \| None`(spm 필수); `rho_hhvv: complex128 \| None`(oh, \|ρ\| ≤ 1) |
| `TargetRecord` 추가 필드 | IF-03 (2026-12-07, 모두 선택) | `material: MaterialRecord \| None`; `scattering: ScatteringSpec \| None`; `scattering_matrix: complex128 [2,2] \| None`(점·정준 표적에 쓴 BSA 행렬); `channel: str \| None` |
| `DerivedQuantities` 추가 필드 | IF-01 (2026-12-07) | `polarization: str \| None`; `face_incidence_rad: dict[target_id, (θ_min, θ_max) \| None]`(None은 앞면 펄스 없음)(scattering 면, 공칭 궤적의 앞면 펄스 기준) |
| `PolarimetricSet` | IF-08 (2026-12-07) | `bundles: dict[channel, ProductBundle]`(같은 config에서 polarization만 다른 실행, 2 ~ 4개); `scatterers: dict[channel, Scatterers]`; `platform_state`, `validated_config`(채널별, polarization 외 동일 확인) |
| `MeshSource` | IF-01 (2026-12-10) | `kind ∈ {inline, obj, stl}`; `vertices_m: float64 [V,3]`(units_m → yaw_deg → translate_m 적용 뒤 ENU); `triangles: int32 [T,3]`(0부터, 감김 순서 그대로); `tri_group: int32 [T]`; `group_names: tuple[str]`(OBJ usemtl·inline triangle_groups, 없으면 "default"); `sha256: str \| None`(파일 바이트, inline은 None); `units_m: float64 \| None`; `transform: {translate_m float64 [3], yaw_deg float64} \| None`; `n_skipped_statements: int`; `normal_mismatch_fraction: float64 \| None`(STL만) |
| `MeshFace` | IF-03 (2026-12-10) | `face_id: str`(building `<id>:wall:<i>`·`<id>:roof`, 메시 `<id>:<group>`, 평면 분포면 `<id>`); `target_id: str`; `surface ∈ {rough, smooth}`; `sigma0_db: float64 \| None`; `scattering: ScatteringSpec \| None`; `material: MaterialRecord \| None`; `reflector: bool`(material이 있음, Q-35); `normal: float64 [3] \| None`(평면 면만) |
| `SceneMesh` | IF-03 (2026-12-10) | `vertices_m: float64 [V,3]`; `triangles: int32 [T,3]`(바깥에서 반시계); `tri_normal: float64 [T,3]`(감김 법선, 단위); `tri_area_m2: float64 [T]` ≥ 1e-6; `tri_face: int32 [T]`(faces 인덱스); `faces: tuple[MeshFace]`. 메시 표적(building·mesh)과 평면 분포면(2D·3D, ear-clip 삼각형)을 모두 담고, 점·정준 표적은 담지 않습니다. 궤적과 무관합니다(REQ-017) |
| `Scatterers` 추가 필드 | IF-03·IF-10 (2026-12-10, 선택) | `tri_id: int32 [N] \| None`(IF-03: 메시 표적의 부산란체는 SceneMesh 삼각형 번호, 나머지는 −1. 메시 표적이 없으면 None); `illumination: Illumination \| None`(IF-10이 채움, IF-03 출력은 None); `n_base: int \| None`(IF-10: 앞 n_base행이 IF-03 산란체, 뒤 행은 등가 산란체이고 어느 TargetRecord에도 속하지 않음) |
| `Illumination` | IF-10 (2026-12-10) | `block_of_pulse: int32 [K]`; `visibility: VisibilityMask`(앞 n_base행); `row_blocks: int32 [N,2]`(앞 n_base행은 (−1, −1) = visibility를 따름, 등가 산란체 행은 [시작 블록, 끝 블록)). 행 n·펄스 k의 진폭 계수 f ∈ {0, 1}은 등가 산란체 행이면 block_of_pulse[k] ∈ [row_blocks[n,0], row_blocks[n,1])이고, 아니면 visibility 비트 (n, block_of_pulse[k])입니다(UF 설계 P11-D14) |
| `BlockPlan` | IF-10 (2026-12-10) | `update ∈ {block, pulse}`; `block_deg: float64 \| None`(pulse면 None); `block_of_pulse: int32 [K]`(비감소, 0부터 연속); `center_pulse: int32 [B]`; `radar_pos_m: float64 [B,3]`(블록 중심 펄스의 위치); `ref_point_m: float64 [3]`(각도 기준점 = 영상 격자 중심) |
| `VisibilityMask` | IF-10 (2026-12-10) | `bits: uint8 [N_base, ⌈B/8⌉]`(np.packbits, bitorder little, 1 = 보임); `n_blocks: int`; `unpack(blocks: slice \| None) → uint8 [N_base, b]` ∈ {0, 1}(REQ-032의 v [N, 블록 수] 계약) |
| `EquivalentScatterers` | IF-10 (2026-12-10) | `pos_m: float64 [M,3]`(p_eq, P1-A20); `amp_m: complex128 [M]`(실행 채널의 복소 산란 진폭, \|amp\|²는 RCS m²); `order: int8 [M]` ∈ {1, 2, 3}; `kind: int8 [M]`(0 = 결맞음 사슬, 1 = 혼합 경로); `block_range: int32 [M,2]`(기여하는 블록 구간 [시작, 끝)); `path_tri: int32 [M,3]`(상호작용 삼각형, 남는 칸 −1. 여러 관을 합친 행은 진폭이 가장 큰 관); `scat_index: int64 [M]`(혼합 경로의 부산란체 행, 사슬은 −1) |
| `RaytracingSummary` | IF-10 (2026-12-10) | `shadow: bool`; `max_order: int`; `update`; `block_deg: float64 \| None`; `ray_spacing_lambda: float64`; `n_blocks: int`; `block_center_pulses: list[int]`; `rays_by_order: {1, 2, 3: int}`; `equivalents_by_order: {1, 2, 3: int}`(합친 뒤 행 수); `cell_m: float64`(합치는 칸 크기); `families: {"<반사 면 id>→<산란 면 id>": {order: int, n_paths: int, sum_abs2_m2: float64}}`((경로, 블록) 쌍마다 \|amp\|² 합); `grazing: {face_id: float64}`(기여를 0으로 둔 블록 비율); `n_occluded_pairs: int`(가려진 (산란체, 블록) 쌍); `bvh: {n_nodes: int, depth: int}`; `stage_s: {bvh, visibility, chains, mixed}` — metadata.raytracing의 원본 |
| `TracedScene` | IF-10 (2026-12-10) | `scatterers: Scatterers`(IF-03 행 그대로 + 등가 산란체 행, illumination·n_base 채움); `blocks: BlockPlan`; `equivalents: EquivalentScatterers`; `summary: RaytracingSummary` |
| `DerivedQuantities` 추가 필드 | IF-01 (2026-12-10) | `meshes: dict[target_id, MeshSource]`(inline·파일 메시, building은 없음); `raytracing_block_deg: float64 \| None`(기본값 규칙을 적용한 실제 블록 크기 deg. update = pulse나 메시 없음은 None); `mesh_face_incidence_rad: dict[face_id, (θ_min, θ_max) \| None]`(메시 rough scattering 면, 공칭 궤적) |
| `GeoRaster` | IF-11 (2026-12-14) | `heights: float32 [rows, cols]` m(정표고); `post_x: float64 [cols]`, `post_y: float64 [rows]`(정점 좌표. UTM이면 E·N m, EPSG 4326이면 경도·위도 deg. PixelIsArea면 셀 중심); `crs: int`(EPSG ∈ {4326, 326xx, 327xx}); `nodata: float \| None`; `raster_type ∈ {point, area}`; `file: str`; `sha256: str` |
| `GeoBuildingRow` | IF-11 (2026-12-14) | `fid: int`; `osm_id: str \| None`; `building: str \| None`; `height_raw: str \| None`; `levels_raw: str \| None`; `geom_type ∈ {Polygon, MultiPolygon, 그 밖}`; `parts: list[list[float64 [n, 2]]]`(조각마다 [바깥 고리, 안 고리 …], 입력 CRS 좌표) |
| `BuildingRecord` | IF-11 (2026-12-14) | `id: str`(`<geo id>:b<fid>`, 조각이면 `:b<fid>_<k>`); `osm_id`; `building`; `height_m: float64 \| None`(규칙 높이); `height_source ∈ {osm_height, levels, default} \| None`; `levels: int \| None`; `base_z_m`, `roof_z_m: float64 \| None`; `holes: int`; `included: bool`; `reason: str \| None` |
| `GeoScene` | IF-11 (2026-12-14) | `terrain: MeshSource`(kind "geo_dem", 국부 ENU 꼭짓점, 그룹 "ground" 하나) + `terrain_dem_index: int32 [V, 2]`(꼭짓점의 원천 DEM (행, 열)); `buildings: list[dict]`(포함 건물을 REQ-031 building 표적 형식으로, footprint 반시계, height_m = roof_z_m − base_z_m); `footprints_xy: list[float64 [n, 2]]`(포함 건물 윤곽, 지형 부산란체 제외용); `records: list[BuildingRecord]`(표 행 순서, 조각마다 한 항목); `source: {dem: {file, sha256, crs}, buildings: {file, sha256, crs, table}}`; `region: {center_lat_deg, center_lon_deg, size_m [2]}`; `terrain_info: {n_cells, n_triangles, height_range_m [2], dem_cells_with_buildings}`. 궤적과 무관합니다(REQ-017) |
| `DerivedQuantities` 추가 필드 | IF-01 (2026-12-14) | `geo_scene: GeoScene \| None`(geo 표적이 있을 때만) |
| `TruthMaps` | IF-12 (2026-12-14) | `terrain_height_m: float32 [Ny, Nx]`(NaN = 해당 지형점 없음); `building: int32 [Ny, Nx]`(0 또는 GeoScene.records의 1부터 센 순번); `shadow`, `layover: uint8 [Ny, Nx]` ∈ {0, 1}; `material: uint8 [Ny, Nx]` ∈ {0 없음, 1 지면, 2 지붕, 3 벽}; `legend: dict`; `track_origin_m: float64 [3]`(처리 개구 중심 펄스 위치), `track_dir: float64 [3]`(그 속도 방향의 수평 단위벡터, P1-A35); `terrain_foldover_pixels: int`; `omitted_targets: tuple[str]`(지도에 넣지 않은 다른 표적 id, 3-Gate 2026-12-16) |
| `ScatteringSpec` 추가 값 | IF-03 (2026-12-17) | `model`에 `bragg_wind`를 더함: `u10_m_s: float64 ∈ [2, 20]`, `wind_dir_deg: float64 ∈ [0, 360)`(북에서 시계 방향, 바람이 불어오는 방향). rms_height_m·corr_length_m·correlation은 None. material은 water |
| `VolumeSpec` | IF-01 (2026-12-17) | `canopy_height_m: float64 ∈ (0, 60]`; `extinction_np_per_m: float64 ∈ (0, 10/4.343]`(config는 dB/m); `gamma0_v: float64 ∈ [10⁻⁴, 1]` 선형(config는 dB); `density: int ≥ 10`. 구현 반영(3-Gate 2026-12-18): 별도 클래스가 아니라 정규화본의 표적 하위 사전이며 config 단위(extinction_db_per_m dB/m, gamma0_db dB)를 그대로 둡니다. Np/m·선형 값은 쓰는 곳에서 바꿉니다(scene_volume.kappa_np·gamma0_lin, UF-01-02 구현 반영) |
| `CanopyRows` | IF-03 (2026-12-17) | `depth_m: float64 [N] ≥ 0`(층 위까지 수직 거리 d⊥ = (h_v − z)·cos α. 0이면 감쇠 없음); `layer_normal: float64 [N,3]`(층 위 면의 단위 법선 = 지면 법선, depth 0인 행은 (0, 0, 1)); `kappa_np_per_m: float64 [N] ≥ 0`. 행 n·펄스 k의 감쇠 계수는 exp(−2κ·d⊥ / (n̂·û)), n̂·û ≤ 0이면 0입니다(P1-5 제약 "체적 예측식") |
| `Scatterers` 추가 필드 | IF-03 (2026-12-17, 선택) | `canopy: CanopyRows \| None`(체적·수관 아래 지면 행이 있을 때만); `dipole_u: float64 [N,3] \| None`(체적 행의 쌍극자 단위 벡터, 다른 행은 0); `volume_rows: slice \| None`(IF-03 행 가운데 체적 행. 모든 표적의 행 뒤에 이어 붙임. IF-10은 이 행을 혼합 경로 후보에서 뺌) |
| `TargetRecord` 추가 필드 | IF-03 (2026-12-17, 모두 선택) | `volume: {canopy_height_m, extinction_db_per_m, gamma0_db, density, n_volume: int, volume_index: slice}`(kind volume과 geo의 volume 분류. geo는 분류 코드별); `land_cover: {class_sub_scatterers {코드: int}, class_volume_scatterers {코드: int}}`(geo) |
| `LandCover` | IF-11 (2026-12-17) | `classes: uint8 [rows, cols]`(분류 코드, nodata 0); `canopy_m: uint8 [rows, cols] \| None`(nodata 255); `lon0_deg`, `lat0_deg`(왼쪽 위 화소 모서리), `step_deg: float64`(화소 크기, 두 파일 같음); `files: list[{path, sha256}]`; `class_table: dict[int, {kind ∈ {ground, volume, water}, …}]`(config 정규화본); `canopy_codes: tuple[int]`; `min_height_m: float64`; `class_pixels: dict[int, int]`(region 안, 화소 중심 기준); `codes_in_region: tuple[int]` |
| `GeoScene` 추가 필드 | IF-11 (2026-12-17) | `land_cover: LandCover \| None`(geo 표적에 land_cover가 있을 때만) |
| `TruthMaps` 추가 필드·값 | IF-12 (2026-12-17) | `material`에 4 식생·5 물 값을 더함(지형 점의 분류. 우선순위 지붕 > 벽 > 식생·물 > 지면); `canopy_height_m: float32 [Ny, Nx] \| None`(land_cover가 있을 때만, 같은 지형 점의 h_v, 식생 밖 0); `land_cover_code: uint8 [Ny, Nx] \| None`(land_cover가 있을 때만, material이 1·4·5인 화소의 지형 점 분류 코드, 그 밖 0. UF 설계 2026-12-17) |
| `PlatformState` 추가 필드 | IF-02 (2026-12-18, 모두 선택) | `source`에 `flight_plan`을 더함; `attitude_rad: float64 [K,3] \| None`(롤, 피치, 요, NED(a) 기준 ZYX, 자세 출처가 있을 때); `antenna_axes: float64 [K,3,3] \| None`(펄스별 (a 길이, e 높이, d 시선) 단위벡터 E, attitude.antenna ≠ velocity일 때만. None이면 소비 IF가 지금의 A9 식을 씀); `aperture_ref: float64 [3] \| None`(u_ref = 전체 펄스 수평 속도 방향 평균 단위벡터, flight_plan이거나 attitude.antenna ≠ velocity일 때만) |
| `StateVectors` 추가 필드 | IF-02 (2026-12-18, 선택) | `attitude_rad: float64 [M,3] \| None`(외부 npz 자세 열 또는 비행 계획 생성값); `frame_in ∈ {enu, ecef, geodetic}`(입력 형식 기록. 위치·속도는 언제나 E로 옮긴 값) |
| `FlightStates` | IF-02 → IF-01 (2026-12-18) | `states: StateVectors`(E, 표본율 간격, 자세 포함); `nominal_attitude_rad: float64 [M,3]`(난류 섭동 전); `turbulence: {delta_p_m: float64 [M,3](대기 속도 축 앞·오른쪽·아래), attitude_perturbation_rad: float64 [M,3], rms: {position_m [3], attitude_rad [3]}} \| None`; `segments: list[{kind, t_start_s, t_end_s, window_s (판정 창 시작, 끝)}]`; `crab_rad: float64 [M]`. 궤적과 장면이 정해지기 전의 생성 결과이며 run.seed에만 의존합니다 |
| `BeamCentre` | IF-02 (2026-12-18) | `pulse_index: int64 [P]`(점마다 \|d̂_k·a_k\|가 최소인 펄스 k_c, 같으면 앞 펄스); `squint_rad: float64 [P]`(그 펄스에서 그 점으로 가는 시선(안테나 보어사이트가 아님)과 u_ref에 수직인 면 사이 사각, 진행 방향 앞이면 +. u가 k_c와 이웃 펄스 사이에서 부호를 바꾸면 u = 0으로 선형 보간, UF 설계 2026-12-18); `u_min: float64 [P]`(그때의 \|u\|, 빔 밖 점 판별용); `psi_first_rad`, `psi_last_rad: float64 [P]`(첫·끝 펄스에서 그 점의 ψ, 개구 덮임 판정용) |
| `DerivedQuantities` 추가 필드 | IF-01 (2026-12-18) | `flight_states: FlightStates \| None`(flight_plan일 때만); `pulse_rule ∈ {legacy, beam_centre}`(beam_centre는 flight_plan일 때만, P21-D5); `earth_curvature: bool`; `curvature_mesh_refs: dict[target_id, float64 [3]] \| None`(earth_curvature에서 파일 메시의 기준점 = 읽은 ENU 꼭짓점 평균, 3-Gate 2026-12-19) |
| `AtmosphereModel` | IF-01(UF-04-21로 생성) → IF-04·IF-05·IF-06·IF-07 (2026-12-20) | `frame: EnuFrame`; `earth_curvature: bool`; `f_c_hz: float64`; `refractivity: {surface_n: float64 ∈ [0, 500] N-unit, scale_height_m: float64 ∈ [1000, 20000]} \| None`; `gases: {rho0_gm3: float64 ∈ [0, 30], h_m: float64 [M](0 ~ 100 km, 10 m 간격), cum_db: float64 [M](Γ_gas(h) = ∫₀^h γ_gas dh′ dB, 단조 증가), gamma_surface_db_per_m: float64 ≥ 0(h ≤ 0의 값)} \| None`; `rain: {rate_mm_h ∈ (0, 150], height_m ∈ (0, 8000], k_h, alpha_h, k_v, alpha_v: float64(P.838-3 f_c 계수)} \| None`. config와 f_c만의 결정적 함수이고 궤적·장면과 무관합니다. 결합 식(경로 앙각·편파 기울기)은 다리마다 UF-04-24가 계산합니다 |
| `DerivedQuantities` 추가 필드 | IF-01 (2026-12-20) | `atmosphere: AtmosphereModel \| None`(scene.atmosphere가 있을 때만); `atmosphere_window_m: float64 ≥ 0`(수신창 먼 끝을 늘린 거리, 굴절률이 없으면 0, P22-D4) |
| `LegAtmosphere` | IF-04 (UF-04-25, 2026-12-20, 사슬 안 공유형) | `delta_tau_s: float64 [k, n_c]` = (ΔL_tx + ΔL_rx)/c ≥ 0; `amp_factor: float64 [k, n_c]` ∈ (0, 1] = 10^{−(A_tx + A_rx)/20}; 선택 진단 `excess_path_m`, `attenuation_db`: float64 [2, k, n_c](송신, 수신 다리). UF-04-14·UF-05-07·UF-06-02·UF-07-02 사이에서만 쓰고 산출물 계약에는 노출하지 않습니다 |
| `SLCImage` 추가 필드 | IF-05 (2026-12-20, 선택) | `atmosphere_compensated: bool \| None`(대기 블록이 없으면 None) |

---

## IF-01 — 시나리오 config 검증과 파생량 산출
- IF-ID: IF-01
- Title: 사용자 config를 SI 단위 스키마로 정규화하고, 물리 범위·표본화 조건을 실행 전에 검증해 파생량과 함께 넘긴다
- Producer: 모의 환경 운용자 또는 상위 모의 모델(config YAML/JSON 또는 dict)
- Consumer: IF-02 ~ IF-09 전부 (ValidatedConfig 단일 진입점)
- Input Contract:
    config: dict 또는 YAML/JSON 파일 경로, 키마다 SI 단위 명시, 값 범위는 assumptions_and_constraints.md §Physical parameter domain
    schema: ConfigSchema (정적 레지스트리, 키별 type·unit·range·default·consumer_module)
- Output Contract:
    validated_config: ValidatedConfig (기본값을 채운 키는 defaulted=true, derived 포함)
    config_hash: str, SHA-256 64자리 16진, 정규화본의 정렬 키 JSON 직렬화에서 계산(2026-12-05: 사용자가 주지 않은 P1-3 최상위 키 scene.seed·scene.epoch·processing.subaperture는 직렬화에서 빼서 P0 config의 해시를 유지)
    (개발 도구) config_usage.json: 키별 정의 위치·읽기 위치·단위 선언 여부 (REQ-025)
- Constraints:
    `receiver.filter`는 kind ∈ {ideal_nyquist, raised_cosine}이고, raised_cosine은 rolloff ∈ (0, 0.2]와 통과 대역 (1 − rolloff)·f_s/2 ≥ B/2를 만족해야 합니다(위반 → ConfigError(key="receiver.filter", violated_rule="receiver_passband_below_band")).
    기본 방식 params는 단위가 있는 스키마로 등록합니다. direct: os_factor("1", ≥ 16), impulse_fft: engine({builtin, finufft}), taps, oversample, kaiser_beta, nufft_tol, taylor_order("1"), max_intrapulse_phase_rad(rad). engine=finufft인데 라이브러리를 import할 수 없으면 violated_rule="engine_unavailable"로 거부하고 자동 설치하지 않습니다.
    `synthesis.method`는 등록된 RawSynthesizer 이름이어야 하고, `synthesis.params`는 그 방식의 params_schema로 검증합니다(미등록 방식 → ConfigError(key="synthesis.method", violated_rule="unknown_synthesis_method"), backend가 방식의 supported_backends 밖 → violated_rule="backend_not_supported").
    미등록 키는 오류입니다. 검증 규칙은 REQ-001의 9종에 REQ-010의 `raw unavailable in fast mode`를 더한 10종이고, Taylor nbar < 2A²+0.5는 경고(TAYLOR_NBAR_LOW)입니다.
    외부 궤적처럼 실궤적이 있어야 판정되는 규칙(PRF·도플러 대역, 단일 PRI)은 여기서 공칭 기하로 1차 판정하고, IF-02가 실궤적으로 같은 규칙 이름으로 재판정합니다.
    수신창은 장면과 영상 격자의 합집합에 해상도 셀 단위의 PSF 여유(±16 셀)를 더해 정합니다(레퍼런스 SAR-B01 재발 방지). 격자 밖 장면이나 장면 밖 격자도 창 안에 들어옵니다.
    분포면 높이와 영상 격자 z가 0.1·지상 해상도 이상 다르면 GRID_SURFACE_HEIGHT_MISMATCH 경고를 남깁니다(높이 불일치는 측위 이동과 디포커스를 만듦).
    I/O 없음(파일 읽기 제외), 수 ms 이내.
    P1-3 키(2026-12-05, 모두 선택):
      `scene.seed` int ≥ 0.
      분포면 `polygon_m` [M,3] float64 m(3D 꼭짓점, M ≥ 3, 유한). 3D 형식에 `z_m`을 함께 주면 violated_rule="ambiguous_polygon_height"입니다. 동일 평면 판정(≤ 1 mm)은 IF-03이 합니다(SceneError, REQ-014).
      분포면 `texture {model: "gamma", nu ∈ [0.5, 100], patch_m > 0}`. 범위 밖은 violated_rule="out_of_range"입니다.
      분포면·점표적 `microstructure {m: int ∈ [2, 64], size_m: [D_u, D_v, D_n] ≥ 0 유한}`. 범위 밖은 out_of_range입니다. 분포면은 면 내 D_u·D_v가 각각 0.5·min(ρ_r, ρ_az) 이하, 점표적은 세 성분이 각각 max(ρ_r, ρ_az) 이하여야 합니다(ρ_r = c/2B, ρ_az = λ/2Ψ). 위반은 violated_rule="microstructure_too_large"(detail은 분포면 "microstructure larger than half a resolution unit", 점표적 "microstructure larger than a resolution unit")입니다.
      `scene.epoch {sigma_m: [σ_x, σ_y, σ_z] ≥ 0 유한, seed int ≥ 0, targets: list[str](기본 전체)}`. 범위 밖은 out_of_range, 없는 표적 id는 violated_rule="unknown_target"입니다.
      `processing.subaperture: list[{center_deg, width_deg > 0}]`(1 ~ 16개). \|center\| + width/2 > θ_az/2이면 ConfigError(key="processing.subaperture", violated_rule="outside_beam"), 처리 개구 Ψ/2를 넘으면 violated_rule="outside_processed_aperture"입니다. `output.products`의 `slc_subaperture`는 부개구가 있을 때만 허용합니다(violated_rule="missing_subaperture").
    수신창·측면 검사는 3D 꼭짓점도 씁니다. GRID_SURFACE_HEIGHT_MISMATCH는 P0 형식 면에만 적용합니다. 높이가 변하는 3D 면에서는 layover 투영이 의도한 동작이기 때문입니다.
    P1-2 키(2026-12-07, 모두 선택, 기본값 없음 — 주지 않으면 정규화본에 넣지 않아 config_hash가 그대로입니다):
      `radar.polarization` ∈ {HH, HV, VH, VV}. 밖이면 invalid_choice입니다.
      분포면 `scattering {model ∈ {spm, oh}, rms_height_m > 0, corr_length_m > 0(spm 필수, oh 선택), correlation ∈ {gaussian, exponential}(spm 필수), rho_hhvv [re, im](oh 선택, |ρ| ≤ 1)}`와 `material {name ∈ {soil, water, concrete, asphalt, metal}, soil {mv, sand_pct, clay_pct}, water {salinity_ppt, temp_c}} 또는 {eps: [ε′, ε″]}`. 이때 분포면의 sigma0_db는 필수가 아닙니다.
      정준 표적 `orientation_deg`(dihedral만), 점표적 `scattering_matrix` [[hh, hv], [vh, vv]](원소마다 [re, im]).
      복소수는 [실수부, 허수부] 두 원소 목록이고, 형식이 다르면 type_mismatch입니다. 비유한 수는 non_finite, 범위 밖(s, l ≤ 0, m_v ∉ [0, 0.5], 모래·점토 비율, 염도·온도, ε′ < 1, ε″ < 0, |ρ| > 1)은 out_of_range입니다.
      키 조합: 면에 sigma0_db와 scattering이 함께 있으면 conflicting_fields, 둘 다 없거나 scattering에 material이 없거나 material만 있으면 missing_required입니다. material은 name과 eps 중 정확히 하나를 가집니다. 둘 다 없으면 missing_required(key=…material.name), 둘 다 있으면 conflicting_fields입니다. scattering 면·scattering_matrix·orientation_deg가 있는데 radar.polarization이 없으면 missing_required(key="radar.polarization")입니다. dihedral이 아닌 정준 표적의 orientation_deg는 unknown_key입니다. scattering_matrix가 비대칭(상대 오차 > 1e-12)이면 non_reciprocal, 원소가 모두 0이면 degenerate_parameter입니다.
      모델 유효 범위(violated_rule="model_out_of_validity"): SPM ks < 0.3, gaussian이면 √2·s/l < 0.3; Oh 0.1 ≤ ks ≤ 6, 재질은 soil만; 면의 국부 입사각 범위(DerivedQuantities.face_incidence_rad, 앞면 펄스만)가 SPM [0°, 70°], Oh [10°, 70°] 안. Oh에서 corr_length_m이 있고 kl이 [2.6, 19.7] 밖이면 OH_KL_OUTSIDE_DATA, m_v가 [0.09, 0.31] 밖이면 OH_MV_OUTSIDE_DATA, 국부 입사각 최솟값이 20° 미만이면 OH_LOW_INCIDENCE 경고입니다(Oh 1992 자료 범위, Q-28).
      유전율 외삽 경고 DIELECTRIC_EXTRAPOLATED: soil이고 f_c < 1.4 GHz 또는 f_c > 10 GHz, 또는 water이고 f_c ≥ 8 GHz·0 < S < 4 ‰·S > 35 ‰·T ∉ [5, 30] °C입니다(Q-28; f_c < 1 GHz와 > 12 GHz는 frequency_out_of_band가 먼저 거부).
    P1-1 키(2026-12-10, 모두 선택. 주지 않으면 정규화본에 없어 config_hash가 그대로입니다):
      표적 `kind: building {footprint_m, base_z_m, height_m, walls, roof}`와 `kind: mesh`({vertices_m, triangles, triangle_groups?, groups} 또는 {file, units_m, transform?, groups}). surface는 `{surface: rough, sigma0_db | scattering + material, density ≥ 10, texture?}` 또는 `{surface: smooth, material}`입니다.
      `raytracing {max_order ∈ {1, 2, 3}(필수), shadow(기본 true), update ∈ {block, pulse}(기본 block), block_deg, ray_spacing_lambda ∈ (0, 2](기본 0.5)}`. block_deg를 주지 않으면 {0.8°, 0.4°, 0.2°, 0.1°, 0.05°, 0.025°} 중 처리 개구 Ψ 이하인 가장 큰 값(없으면 Ψ)을 DerivedQuantities.raytracing_block_deg에 둡니다(§검토 이력 P11-D7). 사용자가 준 block_deg는 (0, Ψ] 밖이면 out_of_range입니다.
      메시 파일은 여기서 읽습니다. 규칙과 violated_rule 이름은 `rd/assumptions_and_constraints_p1.md` P1-1 경계 조건표를 따릅니다: source_unreadable, unsupported_format, parse_error, units_m 없음 missing_required, 인덱스 범위 out_of_range, 같은 인덱스·넓이 < 1e-6 m²·자기 교차 밑면 degenerate_parameter, 비유한 non_finite, 장면 삼각형 > 2·10⁶ out_of_range, walls 길이 불일치 out_of_range, surface 없는 그룹 missing_required, smooth 면의 material 없음 missing_required, smooth 면의 sigma0_db·scattering·density conflicting_fields. OBJ에서 무시한 문장은 MESH_SKIPPED_STATEMENTS, STL 법선 불일치는 MESH_NORMAL_MISMATCH 경고입니다. 파일 바이트의 sha256은 input_hash에 들어갑니다(IF-09, P11-D4).
      키 조합: 메시 표적 없이 raytracing이 있으면 unknown_key, 메시 표적이 있는데 raytracing.max_order가 없으면 missing_required(key="raytracing.max_order"), smooth 면이 있거나 max_order ≥ 2인데 radar.polarization이 없으면 missing_required(key="radar.polarization")입니다.
      메시 rough scattering 면의 국부 입사각은 하한(Oh 10°) 위반만 model_out_of_validity입니다. 상한(70°) 초과는 오류가 아니고 IF-10이 블록 기여를 0으로 둡니다(MESH_FACE_GRAZING). 그 밖의 P1-2 모델 유효 범위(ks, √2·s/l, 재질)는 메시 면에도 그대로 적용하고, 메시가 아닌 P1-2 면의 규칙은 바꾸지 않습니다.
      수신창·측면 검사에 메시 꼭짓점을 넣습니다. max_order ≥ 2면 수신창 먼 끝을 (max_order − 1)·D/2만큼 넓힙니다(D = 메시 경계 상자 대각선, P11-D11).
    P1-4 키(2026-12-14, 모두 선택. 주지 않으면 정규화본에 없어 config_hash가 그대로입니다):
      표적 `kind: geo {id, dem {file}, buildings {file, table?}, region {center_lat_deg, center_lon_deg, size_m [w, h]}, ground, walls, roof: surface, height_rule {floor_m, default_levels}?}`. 장면에 하나까지이고, P1-1 규칙에서 메시 표적 부류입니다(raytracing.max_order 필요, 메시 표적 없이 raytracing을 쓰면 unknown_key라는 규칙에서 geo도 메시 표적으로 셈). ground는 rough만입니다(smooth면 conflicting_fields).
      geo 표적이 있으면 IF-11을 불러 GeoScene을 만들고 DerivedQuantities.geo_scene에 둡니다. IF-11의 파일·형식·CRS 오류는 ConfigError로 그대로 올립니다(violated_rule: source_unreadable, unsupported_format, unsupported_crs, out_of_range, missing_required). 파일 바이트의 sha256은 input_hash에 들어가고 config_hash에는 들어가지 않습니다(P11-D4와 같은 원칙).
      frame: geo 표적이 있으면 frame.lat0_deg·frame.lon0_deg를 config에 직접 써야 합니다(기본값이면 missing_required). region 중심은 frame 원점에서 5 km 안이어야 합니다(out_of_range).
      GeoScene의 건물과 지형은 장면 경계(수신창, 측면 검사, 삼각형 수 상한, 메시 rough 면 θ_loc 하한, 수신창 다중 반사 여유 P11-D11)에서 building·mesh 표적과 똑같이 셉니다.
      output.products의 `truth_maps`는 geo 표적이 있을 때만 허용합니다(없으면 ConfigError(key="output.products", violated_rule="missing_required", detail "truth_maps needs a geo target")).
    P1-5 키(2026-12-17, 모두 선택. 주지 않으면 정규화본에 없어 config_hash가 그대로입니다):
      표적 `kind: volume {id, vertices [[x, y], …] m(수평 다각형), base_z_m, canopy_height_m, extinction_db_per_m, gamma0_db, density?, ground: surface}`. 범위는 P1-5 경계 조건표(h_v (0, 60], κ_e (0, 10] dB/m, γ⁰_v [−40, 0] dB 밖은 out_of_range)입니다. radar.polarization이 없으면 missing_required(key="radar.polarization")입니다. ground는 rough만입니다(smooth면 conflicting_fields). 체적 표적의 다각형이 다른 다각형 표적(분포면, 다른 체적 표적의 바닥)과 겹치면 conflicting_fields입니다(P1-4의 polygons_overlap 판정). 장면 경계(수신창, 측면 검사)에는 바닥 다각형과 h_v 높이의 윗면 꼭짓점을 넣습니다.
      surface.scattering의 `{model: bragg_wind, u10_m_s, wind_dir_deg}`. material은 water여야 합니다(아니면 invalid_choice). U10·풍향 범위 밖은 out_of_range입니다. 국부 입사각 범위(face_incidence_rad, 앞면 펄스)가 [20°, 70°] 밖이면 model_out_of_validity입니다. 메시 rough 면에서는 하한만 오류이고 상한 초과는 IF-10의 MESH_FACE_GRAZING 규칙을 따릅니다(P1-1과 같음).
      geo 표적의 `land_cover {file, canopy_height {file, codes [int], min_height_m}?, classes {코드: {kind: ground} | {kind: volume, canopy_height_m, extinction_db_per_m, gamma0_db, density?} | {kind: water, u10_m_s, wind_dir_deg, material}}}`. IF-11이 파일을 읽어 GeoScene.land_cover를 만들고, 파일·CRS·격자·분류표 오류를 ConfigError로 올립니다(source_unreadable, unsupported_format, unsupported_crs, out_of_range, conflicting_fields(두 파일 격자 불일치), missing_required(영역 안 코드가 분류표에 없음)). land_cover 파일 sha256은 input_hash에 들어갑니다. water 분류가 영역에 있으면 radar.polarization이 필요합니다(volume 분류도 같음).
      체적 표적이나 land_cover의 volume 분류가 있으면 DerivedQuantities에 `volume_cell_m2`(= density_cell_slant_m2, P1-D1)을 씁니다. 체적 행의 개수 규칙은 해상도 셀 ρ_r·ρ_az의 수평 면적당 density개입니다.
    P2-1 키(2026-12-18, 모두 선택. 주지 않으면 정규화본에 없어 config_hash가 그대로입니다):
      `platform.mode`에 `flight_plan`을 더합니다. `platform.flight_plan {start {lat_deg, lon_deg, h_m} | {position_m [x, y], h_m}, course_deg, airspeed_mps ∈ [50, 300], wind {speed_mps ∈ [0, 40], from_deg}?, segments [{kind ∈ {level, turn, climb}, duration_s > 0, bank_deg(turn, 0 < |φ| ≤ 45), roll_rate_deg_s(turn, [1, 30], 기본 10), path_angle_deg(climb, |γ| ≤ 10), pitch_rate_deg_s(climb, [0.1, 5], 기본 1)}], sample_rate_hz ∈ [50, 1000](기본 100), turbulence {model "dryden", sigma_mps [3] ∈ [0, 10], length_m [3] ∈ [10, 2000](기본 533.4), response_tau_s ∈ [0.1, 10](기본 1), autopilot_tau_s ∈ [1, 100](기본 10), attitude_sigma_deg [3] ∈ [0, 5](기본 0), attitude_tau_s [3] ∈ [0.1, 100](기본 1)}?}`. 범위 밖은 out_of_range, turn·climb의 진입 + 이탈 시간 > duration_s도 out_of_range, 크랩 |β_c| > 30°(W_⊥ / V_a > sin 30°)도 out_of_range입니다.
      flight_plan이면 platform.position_m·speed_mps·heading_deg를 주지 않습니다(주면 conflicting_fields). 스키마의 필수 여부는 mode에 따라 정합니다. flight_plan이면 IF-02의 UF-02-08·UF-02-09를 불러 FlightStates를 만들고 DerivedQuantities.flight_states에 둡니다. 관측 쪽·수신창·PRF·펄스 수 검사는 공칭 직선 대신 난류가 들어간 생성 궤적으로 합니다(사용자 결정 2026-12-18, P21-D2). 그래서 경계에 가까운 config는 seed에 따라 통과 여부가 달라질 수 있으며, 이때 ConfigError의 detail에 run.seed와 모자란 여유(m 또는 표본)를 적습니다.
      `platform.attitude.antenna ∈ {velocity, body_fixed, stabilized}`(기본 velocity, 정규화본에는 사용자가 줄 때만 넣음). body_fixed·stabilized는 자세 출처가 있어야 합니다(flight_plan 또는 외부 npz 자세 열. npz는 여기서 읽어 열 유무를 확인하고, API 인자로 받은 상태 벡터는 IF-02가 확인). 없으면 missing_required입니다.
      `radar.mount_squint_deg ∈ [−45, 45]`(기본 0). attitude.antenna = velocity이면 0이 아닌 값은 conflicting_fields입니다(A9에는 장착 스퀸트가 없음).
      `scene.earth_curvature: bool`(기본 false). 표적 기준점(P2-1 제약 "타원체 장면")이 frame 원점에서 수평 50 km 밖이면 out_of_range입니다. geo 표적은 이미 정확 변환이라 건너뛰고, 같은 장면의 합성 표적과 격자만 옮깁니다(P21-D7). 수신창·측면 검사에는 UF-03-28로 옮긴 위치를 씁니다.
      지원하지 않는 조합(conflicting_fields): attitude.antenna ≠ velocity와 output.products의 truth_maps(스퀸트 정답 지도는 P2-3). 부개구는 자세 지향에서도 허용하고, center_deg를 화소별 ψ_c 기준 상대값으로 읽어 outside_beam·outside_processed_aperture를 빔 중심 기준으로 판정합니다(식 불변, P21-D9).
      output.products에 `platform_attitude`와 `platform_flight`를 더합니다. platform_attitude는 PlatformState.attitude_rad가 생길 config(flight_plan 또는 npz 자세 열)에서만, platform_flight는 flight_plan에서만 허용합니다(아니면 missing_required).
      펄스 기본값(P21-D5): pulse_rule = beam_centre(flight_plan)이면 platform.t0_s·n_pulses를 주지 않을 때 격자 네 모서리·중심과 점 표적의 빔 중심 처리 개구(UF-02-12)를 모두 덮게 정합니다(하나만 주면 나머지를 같은 규칙으로, 감사 2026-12-19). straight_line·external은 지금 규칙(legacy) 그대로입니다.
    P2-2 키(2026-12-20, 모두 선택. 주지 않으면 정규화본에 없어 config_hash가 그대로입니다):
      `scene.atmosphere {refractivity {surface_n N-unit ∈ [0, 500](기본 315), scale_height_m m ∈ [1000, 20000](기본 7350)}?, gases {rho0_gm3 g/m³ ∈ [0, 30](기본 7.5)}?, rain {rate_mm_h mm/h ∈ (0, 150], height_m m ∈ (0, 8000]}?}`. 요구사항의 N_s·H_m이 surface_n·scale_height_m입니다(P22-D7). 하위 블록을 생략하면 그 항은 없습니다(0). 하위 블록이 하나도 없으면 missing_required(key="scene.atmosphere"), rain의 키가 하나라도 없으면 missing_required(key="scene.atmosphere.rain.<키>"), 범위 밖은 out_of_range입니다. rain이 있는데 radar.polarization이 없으면 missing_required(key="radar.polarization")입니다(강우 감쇠가 편파에 따라 다름, P22-D6).
      `processing.atmosphere_compensation: bool`(기본 true). scene.atmosphere 없이 주면 conflicting_fields입니다. scene.atmosphere가 있고 사용자가 주지 않으면 정규화본에 기본값 true를 넣습니다(대기 config에만 생기므로 기존 config_hash는 그대로입니다).
      높이 범위: scene.atmosphere가 있으면 궤적(공칭 또는 생성)의 안테나 높이와 수신창 계산에 쓰는 장면·격자 경계 점의 높이가 100 km 이하여야 합니다(out_of_range, key="scene.atmosphere", P.835 정의 범위). 높이 정의는 공통 규약 "좌표계"입니다. h < 0은 오류가 아니고 대기 프로파일의 h = 0 값을 씁니다.
      검증을 통과하면 UF-04-21로 AtmosphereModel을 만들어 DerivedQuantities.atmosphere에 둡니다(P22-D1). f_c에서 기체 누적표와 강우 계수를 한 번 계산합니다(P22-D3).
      수신창(P22-D4): refractivity가 있으면 수신창 먼 끝을 ΔL_max·1.01만큼 늘립니다. ΔL_max는 수신창 계산에 쓰는 장면·격자 경계 점과 궤적의 첫·중앙·끝 펄스 위치 사이 한 다리 닫힌 식(UF-04-23)의 최댓값입니다. 가까운 끝은 그대로 둡니다(미보상 결상은 진공 시각을 씀). 단일 PRI 규칙과 n_fast는 늘린 창으로 정합니다.
      ITU-R 계수의 주파수 범위(P.676 1 ~ 1000 GHz, P.838 1 ~ 1000 GHz)는 REQ-001 대역 검사(L·C·X)가 이미 지키므로 따로 검사하지 않습니다.
- Failure Modes:
    - 규칙 위반 → ConfigError(key, value, violated_rule) 발생, 이후 IF는 실행되지 않음
    - YAML/JSON 구문 오류 → ConfigError(key=None, violated_rule="parse_error")
    - 스키마에 단위가 빠진 키 → 개발 시 정적 검사(config_usage.json)에서 실패로 보고
- Linked REQs: REQ-001, REQ-010, REQ-025, REQ-014 ~ REQ-019(P1-3 키·규칙, 2026-12-05), REQ-026 ~ REQ-030(P1-2 키·규칙, 2026-12-07), REQ-031 ~ REQ-035(P1-1 메시 입력·raytracing 키·규칙, 2026-12-10), REQ-037 ~ REQ-040(P1-4 geo 표적·frame·truth_maps 규칙, 2026-12-14), REQ-043 ~ REQ-047(P1-5 체적·수면·토지 피복 키와 규칙, 2026-12-17), REQ-050 ~ REQ-054(P2-1 비행 계획·난류·자세·장착·곡률 키와 규칙, 2026-12-18), REQ-057 ~ REQ-059(P2-2 대기 키·규칙·수신창, 2026-12-20)

---

## IF-02 — 플랫폼 궤적 생성·보간
- IF-ID: IF-02
- Title: 직선 등속 궤적을 생성하거나 외부 상태벡터·비행 계획 궤적(P2-1)을 펄스 시각으로 3차 Hermite 보간해 PlatformState를 만든다
- Producer: IF-01(ValidatedConfig.platform) + 상위 모의 모델(외부 상태벡터)
- Consumer: IF-04, IF-05, IF-06, IF-08
- Input Contract:
    validated_config: ValidatedConfig (platform.mode ∈ {straight_line, external, flight_plan(P2-1)}, PRF Hz, n_pulses K ≥ 2; flight_plan이면 derived.flight_states: FlightStates)
    state_vectors: StateVectors | None — t_s float64 [M] 단조 증가·표본율 ≥ 50 Hz, pos_m float64 [M,3] ENU, vel_mps float64 [M,3]; external 모드에서 필수. API 인자 또는 config의 npz 경로 중 하나로만 받음
- Output Contract:
    platform_state: PlatformState (K 펄스, float64)
- Constraints:
    외삽하지 않습니다. 보간 위치 오차 목표 ≤ 0.1 mm (가속도 ≤ 1 g, 저크 ≤ 1 g/s 궤적, 50 Hz 입력).
    속도 크기는 모든 펄스에서 [50, 300] m/s, 고도는 [500, 15000] m여야 합니다.
    수신창(t_win, n_fast)은 런 전체에서 고정입니다. 외부 궤적은 모든 펄스에서 장면·격자의 경사거리 범위가 수신창 안에 드는지 재검사합니다.
    안테나 좌표계는 속도 벡터를 따릅니다(자세·크랩·요 미모의, 가정 A9). 외부 궤적에서 속도 방향이 바뀌면 빔 지향도 그대로 따라 돕니다.
    P1-2(2026-12-07): scattering 면의 국부 입사각 범위를 실궤적으로 다시 구해, IF-01과 같은 규칙(model_out_of_validity)으로 재판정합니다.
    P1-1(2026-12-10): 메시 rough scattering 면은 국부 입사각 하한(Oh 10°)만 실궤적으로 재판정합니다. 상한 초과는 오류가 아니고 IF-10이 블록 기여를 0으로 둡니다. 수신창 재검사에 메시 꼭짓점과 다중 반사 여유(P11-D11)를 넣습니다.
    P1-4(2026-12-14): 실궤적 재판정(PRI·수신창, 메시 rough 면 θ_loc 하한)에 GeoScene의 건물·지형을 building·mesh 표적과 같이 넣습니다.
    P1-5(2026-12-17): bragg_wind 면의 국부 입사각 범위 [20°, 70°]를 실궤적으로 재판정합니다(IF-01과 같은 규칙 이름). 수신창 재검사에 체적 표적의 윗면 꼭짓점을 넣습니다.
    P2-1(2026-12-18):
      외부 npz의 frame(enu, ecef, geodetic)을 E로 옮기고(UF-02-07, UF-06-04와 같은 WGS84 정확 변환), 자세 열(roll_deg, pitch_deg, yaw_deg)을 읽습니다. 속도·고도 검사는 옮긴 뒤 ENU 값으로 합니다(입력 형식과 무관). frame이 없거나 enu이고 자세 열이 없으면 지금 경로와 비트 동일합니다.
      flight_plan은 IF-01이 만든 FlightStates를 같은 Hermite 보간(UF-02-04)으로 펄스 시각에 옮깁니다. 생성기(UF-02-08 비행 계획, UF-02-09 난류)는 IF-02의 UF이고 IF-01이 검증 중에 부릅니다.
      자세는 단위 사원수 SLERP로 보간합니다(UF-02-10). attitude.antenna ≠ velocity이면 펄스마다 안테나 축 (a, e, d)를 NED(a)·자세·장착 각에서 만들고(UF-02-11), 빔 중심이 지평선 아래(d의 아래 성분 ≥ sin 5°)인지 검사합니다. aperture_ref u_ref는 flight_plan이거나 attitude.antenna ≠ velocity일 때 채웁니다.
      UF-02-12 find_beam_centre는 점 목록에 대해 BeamCentre를 돌려주는 순수 함수이고, IF-01(펄스 기본값), IF-05(처리 개구 중심), IF-06(보정 창)이 같은 구현을 부릅니다.
      안테나 좌표계는 attitude.antenna = velocity이면 지금처럼 속도를 따릅니다(A9). 롤·피치 한계(|φ| ≤ 60°, |θ| ≤ 30°)는 자세가 있을 때 펄스마다 검사합니다.
- Failure Modes:
    - 펄스 시각이 입력 시간 범위 밖 → TrajectoryError(t_s = 범위를 벗어난 첫 펄스 시각), 산출물 미생성
    - 비단조 시각, 표본율 < 50 Hz, 비유한 값 → TrajectoryError
    - API 인자와 config 경로가 둘 다 주어짐 → ConfigError(key="platform.external.source", violated_rule="ambiguous_source")
    - 실궤적 기준 PRF·단일 PRI 규칙 위반 → ConfigError(IF-01과 같은 violated_rule 이름)
    - 실궤적에서 장면·격자가 수신창을 벗어나는 펄스 존재 → ConfigError(key="processing.receive_window", violated_rule="scene_outside_window", detail에 첫 펄스 번호)
    - (P2-1) 자세가 롤·피치 한계 밖이거나, 빔 중심이 지평선 위로 가는 펄스 → TrajectoryError(t_s = 첫 펄스 시각)
    - (P2-1) npz frame 값이 범위 밖 → ConfigError(key="platform.external.source", violated_rule="invalid_choice"), frame에 필요한 필드·자세 열 일부 없음 → missing_required, API 상태 벡터에 자세가 없는데 attitude.antenna ≠ velocity → ConfigError(key="platform.attitude.antenna", violated_rule="missing_required")
- Linked REQs: REQ-013, REQ-001, REQ-027(국부 입사각 재판정, 2026-12-07), REQ-031(메시 면 하한 재판정, 2026-12-10), REQ-038 ~ REQ-039(geo 장면 경계 재판정, 2026-12-14), REQ-046(bragg 입사각 재판정, 2026-12-17), REQ-050 ~ REQ-053, REQ-055(측지 입력·비행 계획·난류·자세 보간·안테나 축·빔 중심, 2026-12-18)

---

## IF-03 — 장면·표적 구성
- IF-ID: IF-03
- Title: 점표적, σ⁰ 지정 분포면(부산란체), 정준 형상 표적을 단위가 명시된 Scatterers 계약으로 만든다
- Producer: IF-01(ValidatedConfig.scene, derived.resolution_cell_area_m2) + IF-09(rng_scene)
- Consumer: IF-04, IF-08(평가 기준 진실), IF-07(scene_truth 메타데이터)
- Input Contract:
    validated_config: ValidatedConfig (scene.targets: list of {kind ∈ {point, surface, canonical}, 위치·치수 m, σ m² 또는 σ⁰ dB, density int ≥ 10 /해상도 셀, pattern spec})
    rng_scene: numpy.random.Generator (PCG64)
    rng_epoch: numpy.random.Generator (PCG64) | None (2026-12-05, scene.epoch이 있을 때만)
    validated_config.derived.meshes: dict[target_id, MeshSource] (2026-12-10, inline·파일 메시가 있을 때만)
    validated_config.derived.geo_scene: GeoScene | None (2026-12-14, geo 표적이 있을 때만)
- Output Contract:
    scatterers: Scatterers (N ≥ 0, float64)
    canonical_rcs(kind, dims_m, f_c_hz) → float64 m² (공개 계산 함수, REQ-009)
    scene_mesh: SceneMesh | None (2026-12-10, building·mesh 표적이 있을 때만)
    (2026-12-10, IF-10이 쓰는 산란 계수 도우미) coherent_reflection(material, rms_height_m, k, normal, k_in) → (Γ complex128 [n,2,2] 국부 (ŝ, p̂) 기준, k_out float64 [n,3]); bistatic_spm(scattering, material, k, normal, k_in, k_out) → 국부 쌍정 산란 행렬 complex128 [n,2,2](부산란체 위상 φ·φ′·φ″를 곱하기 전)
- Constraints:
    분포면 부산란체의 σ 합은 σ⁰ × 면적과 상대오차 ≤ 1e-12로 같고, 위치는 다각형 안 균일, 위상은 [0, 2π) 균일입니다.
    정준 형상은 광학 영역(최소 치수 ≥ 10λ)만 허용합니다. 1단계 aspect 패턴은 등방과 halfspace(법선, σ)이며, 새 패턴은 AspectPattern 인터페이스로만 추가합니다.
    N ≤ 10⁷에서 메모리 ≤ 0.5 GB.
    P1-3(2026-12-05):
      3D 평면 다각형은 FaceFrame으로 표본화합니다. 동일 평면 오차 ≤ 1 mm를 확인하고, 면 좌표에서 ear-clip 삼각분할 뒤 균일 표본화해 3D로 되돌립니다. 면 법선 halfspace 패턴(`face:<id>`)을 자동으로 붙이므로 펄스별 n̂·LOS ≤ 0이면 기여가 0입니다.
      개수 규칙: 면이 3D 다각형·texture·microstructure 중 하나를 쓰거나 config에 scene.seed가 있으면 `slant_cell` 규칙 N = ceil(density·A_true / (ρ_r·ρ_az))(DerivedQuantities.density_cell_slant_m2)을 씁니다. 해상도 셀의 면 위 면적 ρ_r·ρ_az/\|n̂·n̂_sp\|는 ρ_r·ρ_az 이상이므로, 어떤 기울기와 궤적에서도 셀당 평균 density개 이상입니다. 나머지 P0 형식 면은 P0 규칙(`ground_cell_p0`, 격자 중심 입사각 기준)을 그대로 씁니다(회귀 비트 동일).
      텍스처: 면 좌표 bbox를 patch_m 격자로 나누고, 패치마다 τ ~ Gamma(ν, 1/ν)를 행 우선 순서로 뽑아 패치 안 부산란체 σ에 곱합니다. σ 합은 기댓값으로만 보존됩니다.
      미세 군집: 부산란체 하나를 m개 점으로 바꿉니다. 위치는 축 상자 [−D/2, D/2]에서 균일(분포면은 FaceFrame 축, 점표적은 ENU 축), 위상은 점마다 독립 균일, σ는 m등분입니다. σ 합은 정확히 보존됩니다.
      촬영 간 변위: scene.epoch이 있으면 지정 표적의 모든 점(미세점 포함)에 N(0, diag σ²) 변위를 epoch 스트림에서 [n, 3] 행 순서로 더합니다. σ·위상·패턴은 바꾸지 않습니다.
      P1 키를 쓰면 장면 전체 점 수(미세점 포함) ≤ 10⁷입니다.
      부산란체 집합은 장면 정의, 레이더 설정(B, f_c, L_a, Ψ), scene.seed, epoch.seed만의 함수입니다. 궤적·run.seed·백엔드와 무관합니다(REQ-017). 단 P0 형식 면만 있고 scene.seed가 없으면 P0 규칙대로 궤적에 따라 개수가 달라질 수 있습니다.
    P1-2(2026-12-07):
      유전율은 실행마다 f_c에서 한 번 구해 MaterialRecord에 둡니다(토양 Hallikainen 1985, 물 Klein-Swift 1977, 콘크리트·아스팔트 출처 표, 금속 완전 도체, 사용자 ε).
      scattering 면의 부산란체 σ는 단위 σ⁰ 기준 A_true/N입니다(텍스처는 곱하고, 미세 군집은 그대로 나눔). 면에는 halfspace 대신 ChannelPattern을 붙입니다. 이 패턴은 펄스마다 다음을 합니다.
        θ_loc = arccos(n̂·los)에서 SPM·Oh 채널 σ⁰와 Bragg 위상을 구합니다.
        국부 입사면(n̂, k̂) 기준 산란 행렬을 레이더 h/v 기준(ẑ, k̂)으로 회전합니다.
        요청 채널의 복소 계수를 냅니다(P1-A10 ~ P1-A12).
        점마다의 확률 구조는 phase0(φ)와 pol_phase_rad(φ′, φ″)입니다.
      점·정준 표적의 산란 행렬은 채널 원소 S_pq로 조립 시점에 접습니다. 정준 표적은 BSA 이론 행렬, 점표적은 사용자 행렬이나 diag(1, 1)입니다. σ = σ_target·|S_pq|², phase0 = arg S_pq입니다. 행렬은 시선과 무관하다고 둡니다(P1-A15).
      sigma0_db 면은 polarization이 있으면 HH·VV에 같은 σ⁰, HV·VH에 0입니다(P1-A16). σ = 0인 점도 Scatterers에 남기고, IF-04의 amp > 0 선택에서 빠집니다.
      polarization이 없으면 이 경로를 모두 건너뛰고 P1-3과 같은 Scatterers를 냅니다.
    P1-1(2026-12-10, 메시 표적이 없으면 경로 불변):
      building은 벽(밑면 변 순서) → 지붕 다각형으로 바꿉니다. rough 다각형은 P1-3 3D 면과 같은 경로(FaceFrame, ear-clip, slant_cell 밀도, 텍스처, P1-2 산란 모델·패턴)로 표본화하므로, 같은 다각형을 P1-3 면으로 준 config와 부산란체·SLC가 비트 동일합니다(REQ-031 수락 2). tri_id는 표본화에서 고른 ear-clip 삼각형의 SceneMesh 번호입니다.
      inline·파일 메시의 rough 면은 삼각형마다 N = ⌈density·A_tri / 셀 넓이⌉(slant_cell)개를 무게중심 좌표 균일로 표본화합니다. 패턴은 같은 그룹에서 법선이 같은 삼각형끼리 하나(halfspace 또는 ChannelPattern)를 씁니다. smooth 면은 부산란체가 없습니다.
      SceneMesh는 메시 표적과 평면 분포면(2D·3D, ear-clip 삼각형)을 모두 담고, 점·정준 표적은 담지 않습니다. 평면 분포면의 부산란체는 tri_id = −1이고 법선은 TargetRecord.normal입니다(P11-D5). MeshFace.reflector는 material이 있는 면입니다(Q-35).
      IF-10이 쓰는 산란 계수 도우미는 결맞음 반사 Γ = diag(R_s, R_p)·exp(−2(k s cos θ)²)(P1-A21, R은 P1-2 프레넬)와 1차 SPM 쌍정 산란 행렬(P1-A22, 단상 극한 = P1-2 SPM)입니다.
      TargetRecord(메시 표적)에 n_triangles, faces(face_id 목록), source({file, sha256, units_m, transform} | "inline" | "building")를 기록합니다. SceneMesh와 부산란체는 궤적과 무관합니다(REQ-017).
    P1-4(2026-12-14, geo 표적이 없으면 경로 불변):
      geo 표적은 표적 목록의 그 자리에서 지형 메시 표적(표적 id = geo id, 면 id `<geo id>:ground`) 하나와 GeoScene.buildings의 building 표적들(표 행 순서)로 펼쳐, P1-1 경로를 그대로 탑니다(지면이 건물보다 앞, REQ-032 관례).
      지형 메시의 rough 부산란체는 UF-03-21 삼각형 표본화와 같은 난수 순서로 만든 뒤, 포함 건물 윤곽(GeoScene.footprints_xy) 안 점을 버립니다(난수 소비는 버리기 전과 같음). 지형 삼각형은 SceneMesh에 남아 가림에 쓰입니다.
      scene_truth: 펼친 building 표적은 기존 building 기록(n_triangles, faces, source "building")을, 지형은 mesh 기록(source {file: DEM 파일, sha256})을 씁니다. 건물별 높이 출처는 metadata.scene_geo.buildings(IF-07)에 있습니다.
    P1-5(2026-12-17, 체적 표적·bragg_wind 면·land_cover가 없으면 경로 불변):
      체적 표적의 바닥(ground)은 같은 id·꼭짓점·surface의 다각형 분포면과 같은 경로·같은 scene 난수 순서로 표본화합니다(행·값 비트 동일). 그 행에는 CanopyRows(d⊥ = h_v, 법선 +z, κ)를 붙입니다.
      체적 행은 모든 표적의 행을 다 만든 뒤 volume 스트림에서 표적 목록 순서로 만들어 뒤에 이어 붙이고 Scatterers.volume_rows로 표시합니다. 개수 N = ⌈density·A_h / (ρ_r·ρ_az)⌉, 수평 위치 균일, 높이 z = h_v·U[0, 1], 쌍극자 u 구면 균일, 위상 U[0, 2π), σ_i = 10·κ·h_v·γ⁰_v·A_h / N(무작위 쌍극자의 ⟨|S_vv|²⟩ = 1/5로 층 평균 동일 편파 σ⁰가 γ⁰_v·cos θ·(1 − τ²)가 되게 함), d⊥ = h_v − z(수평 바닥). 패턴은 표적마다 하나의 VolumePattern(채널 계수 m = (p̂·u)(q̂·u), BSA 기준 h·v)입니다. tri_id는 −1입니다.
      geo 표적에 land_cover가 있으면 지형 삼각형의 지면 부산란체를 만든 뒤(P1-4와 같은 난수 순서·윤곽 제외) 점마다 IF-11의 분류 조회로 모델을 정합니다. ground는 그대로, water는 그 분류의 bragg_wind surface(water 재질, 삼각형 법선별 ChannelPattern), volume은 CanopyRows(d⊥ = h_v·cos α, 법선 = 삼각형 법선)를 붙입니다. 표본 위치·위상·scene 난수 소비는 분류와 무관합니다. volume 분류의 체적 행은 지형 삼각형마다 수평 투영 면적으로 개수를 정해 volume 스트림에서 뽑고, 분류가 volume이고 건물 윤곽 밖인 점만 남깁니다(z는 그 점 지형 높이 위, d⊥ = (h_v − z)·cos α).
      bragg_wind 면은 P1-2 ChannelPattern 경로를 그대로 쓰고, 펄스마다 θ_loc와 시선 수평 방위로 φ_w(풍향과 레이더 쪽 시선의 수평 성분 사이 각)를 구해 σ⁰_pq = 16π k⁴ cos⁴θ |α_pq|² Ψ(K_B, φ_w)를 냅니다. HH·VV는 같은 φ(완전 상관), HV·VH는 0입니다.
      체적 행과 CanopyRows는 궤적과 무관합니다(감쇠는 IF-04가 펄스마다 평가). 장면 전체 점 수(체적 포함) ≤ 10⁷입니다.
    P2-1(2026-12-18): scene.earth_curvature = true이면 UF-03-28이 합성 표적을 타원체에 맞춰 옮긴 뒤 지금의 조립 경로를 탑니다. 점 표적은 수평 E 좌표를 두고 측지 높이가 h0 + z가 되는 ENU z로, 나머지 표적(surface, volume, building, mesh, canonical)은 기준점에서 국부 타원체 접평면으로 강체 변환합니다(canonical은 방향도). 장면은 여전히 궤적과 무관합니다(REQ-017). earth_curvature가 false면 변환을 부르지 않아 비트 동일합니다.
- Failure Modes:
    - 광학 영역 밖 정준 형상 → SceneError(target_id, detail="below optical region: min_dim < 10λ")
    - 자기교차 다각형, 면적 0, density < 10, σ < 0 → SceneError
    - 산란체 0개 → 오류 없이 빈 Scatterers 반환, EMPTY_SCENE 경고
    - (P1-3) 동일 평면 오차 > 1 mm → SceneError(target_id, "non-planar polygon"). 3D 다각형의 자기교차·면적 0 → SceneError("invalid polygon")
    - (P1-3) 장면 전체 점 수 > 10⁷ → SceneError("too many sub-scatterers")
    - (P1-5) 체적 density < 10 → SceneError(target_id, P1-3과 같음)
- Linked REQs: REQ-008, REQ-009, REQ-014, REQ-016, REQ-017, REQ-018, REQ-019, REQ-026 ~ REQ-030(재질·산란 모델·채널 진폭, 2026-12-07), REQ-031(메시 입력·tri_id), REQ-032 ~ REQ-034(SceneMesh·반사·쌍정 도우미, 2026-12-10), REQ-038 ~ REQ-039(geo 지형·건물 펼치기와 지형 부산란체 제외, 2026-12-14), REQ-043 ~ REQ-047(체적 행·수관 감쇠 행·bragg 면·토지 피복 배정, 2026-12-17), REQ-054(타원체를 따르는 합성 표적, 2026-12-18)

---

## IF-04 — 신호 합성 (파형 → 에코 → 잡음)
- IF-ID: IF-04
- Title: 펄스마다 산란체별 지연 파형을 레이더 방정식 진폭·2D 안테나 이득·반송파 위상으로 합성하고 열잡음을 더해 압축 전 raw를 만든다 (fast 모드는 이상적 압축 신호를 직접 만든다)
- Producer: IF-01(radar·processing), IF-02(PlatformState), IF-03(Scatterers), IF-09(rng_noise, backend), IF-10(Illumination·등가 산란체를 더한 Scatterers, 2026-12-10)
- Consumer: IF-05(EchoData), IF-07(raw 산출물·메타데이터)
- Input Contract:
    validated_config: ValidatedConfig (Pt W > 0, L_a·H_a m > 0, 손실 L dB ≥ 0, F dB ∈ [0, 15], f_c·B·f_s Hz, tp s, look angle deg(boresight off-nadir), look_side ∈ {right, left}, mode ∈ {truth, fast}, noise.enable bool, synthesis.method str(등록 이름, 기본 impulse_fft, 기준 direct), synthesis.params dict, synthesis.gate_db float ≤ 0 | null(기본 null), receiver.filter ∈ {ideal_nyquist, raised_cosine(rolloff ∈ (0, 0.2])}(기본 ideal_nyquist))
    platform_state: PlatformState
    scatterers: Scatterers
    rng_noise: numpy.random.Generator (PCG64)
    backend: BackendHandle
- Output Contract:
    echo: EchoData — truth: kind=raw, data complex64 [K, n_fast] √W, waveform·synthesis 포함; fast: kind=rc, data complex64 [K, N_rc], rc_gain 포함, raw 없음
- Constraints:
    진폭 A = √(Pt·G²·λ²·σ_eff/((4π)³·R⁴·L)), G = G0·sinc²(L_a·sinφ/λ)·sinc²(H_a·sinθ'/λ), G0 = 4π·L_a·H_a/λ². 신호 = Σ A·s(t−τ)·exp(−j2π·f_c·τ + j·phase0).
    raw는 수신기 대역 필터 H_rx를 거친 대역 제한 신호입니다(A10). 해석식을 표본 시각에서 바로 평가하면 대역 밖 chirp 성분이 접혀 약 −36 dB의 앨리어싱이 생기므로 truth로 쓰지 않습니다(review_docs/261128_raw_synthesis_acceleration_survey.md §3.2).
    시선 벡터·σ_eff·안테나 각도는 그 펄스의 실제 플랫폼 위치에서 구합니다(대표 위치 하드코딩 경로 없음).
    raw 지연은 합성 방식과 무관하게 항상 exact입니다. 왕복 중 이동(송신 시각의 위치·속도로 등속 외삽한 수신 위치, P2-A10)과 펄스 내 이동을 함께 포함하고, 지연 함수는 τ0와 τ̇를 돌려주며 에코는 s(t − τ(t)), τ(t) = τ0 + τ̇·(t − t_k − τ0)로 평가합니다. stop-and-go 선택은 IF-05에만 있습니다.
    **합성 방식 교체 경계:** raw 합성은 `RawSynthesizer` 플러그인이 수행합니다. 기본 제공 방식은 `direct`(파형 해석식을 os_factor ≥ 16배 과표본으로 직접 평가 → H_rx → 데시메이션, 기준)와 `impulse_fft`(대역 제한 분수 지연 커널로 복소 임펄스 배치 → 파형 스펙트럼 S(f)·H_rx(f) 곱, 기본값)입니다. impulse_fft의 임펄스 배치·FFT는 type-1 NUFFT와 같은 계산입니다. 내장 커널 외에 FINUFFT/cuFINUFFT를 엔진으로 고를 수 있습니다(params.engine). 둘 다 공통 `PulseContributionSource`(기하·지연·이득·aspect·진폭·게이트)를 씁니다. 새 방식(별도 연구 세션의 결과 등)은 이 도우미를 써도 되고 장면 수준에서 자체 계산해도 됩니다. 등록 조건은 레지스트리에 이름을 올리는 것과 방식 적합성 시험(`tests/conformance/test_raw_synthesizer.py`, REQ-003)을 통과하는 것입니다. 방식을 바꿔도 IF-01 스키마 골격, 잡음 주입, EchoData, IF-05 이후 계약은 바뀌지 않습니다.
    양방향 이득이 boresight 대비 gate_db 미만인 쌍은 합성에서 제외하고 개수를 synthesis.n_gated_pairs에 기록합니다. 기본 gate_db = null(게이트 없음)입니다. −60 dB 게이트는 raw 에너지의 약 −54 dB를 버려 raw 적합성 기준보다 크고, 주파수 영역 방식에서는 절감 효과도 작기 때문입니다.
    잡음 분산 = k·T0·F·f_s, 펄스 행 순서로 호스트 rng_noise에서 생성합니다. enable=false이면 raw는 잡음 없는 합성 결과와 바이트 단위로 같습니다.
    fast 모드 잡음은 같은 분산의 백색 잡음을 정합필터·윈도우 스펙트럼 |S(f)·W(f)|로 정형해 rc 영역에 바로 더합니다. NESZ가 truth 모드와 같은 규약을 갖도록 rc_gain.noise_gain을 함께 기록하고, fast/truth NESZ 차이를 reports/fast_mode/에 남깁니다.
    raw가 단일 장치 메모리를 넘으면 펄스 블록 단위로 합성해 np.memmap에 씁니다.
    P1-3(2026-12-05, 인터페이스 변경 없음): σ_eff = 0인 쌍(레이더를 등진 면의 halfspace 포함)은 기존 선택 조건 amp > 0에서 빠지므로 누적에 들어가지 않습니다. 산란체 청크는 앞에서부터 나누므로, 표적 목록 끝에 둔 등진 면은 다른 표적의 쌍 목록과 누적 순서를 바꾸지 않습니다. 그 면이 다른 표적의 거리·방위 범위 안에 있으면 수신창과 펄스 수도 같아 raw가 비트 동일합니다(REQ-014).
    P1-2(2026-12-07, RawSynthesizer·PulseContributions 계약 변경 없음): 채널 복소 계수는 기존 계약의 쌍별 필드로 들어갑니다.
      ChannelPattern이 있는 산란체는 쌍마다 sigma_eff와 phase(= phase0 + arg m)를 냅니다. PulseContributions.amp_sqrt_w는 그 sigma_eff로, phase0_rad는 쌍별 phase로 채웁니다. 다른 산란체는 지금처럼 산란체의 phase0입니다. 그래서 direct·impulse_fft(CPU)·fast 합성은 바뀌지 않습니다.
      GPU impulse_fft는 진폭을 장치에서 직접 구하므로, ChannelPattern을 CPU 기준과 같은 식으로 장치에서 평가합니다. REQ-023 등가는 채널마다 판정합니다.
      잡음은 채널별 noise 스트림에서 뽑습니다(IF-09).
    P1-1(2026-12-10, SynthesisRequest·PulseContributions 계약 불변):
      Scatterers.illumination이 있으면 행 n·펄스 k의 sigma_eff에 계수 f(n, k) ∈ {0, 1}(공통 데이터형 Illumination)을 곱합니다. f = 0인 쌍은 기존 amp > 0 선택에서 빠집니다.
      등가 산란체 행(IF-10)은 등방(pattern_id −1), σ = |amp|², phase0 = arg amp이고 자기 블록의 펄스에서만 기여합니다. 지연·안테나 이득·거리는 다른 산란체처럼 p_eq에서 펄스마다 구합니다.
      RawSynthesizer에 선택 속성 `capabilities: frozenset[str]`(기본 빈 집합)를 더합니다. illumination이 있는데 방식이 "illumination"을 선언하지 않으면 SignalError(code="synthesizer_contract")입니다(조용히 무시하지 않음). direct·impulse_fft(CPU·GPU)는 선언하고, fast(UF-04-10)는 공통 도우미를 쓰므로 그대로 적용됩니다.
      GPU impulse_fft는 가시성 비트·block_of_pulse를 장치로 올려 같은 계수를 곱합니다. 등가 산란체 행은 CPU·GPU 모두 그 펄스에서 켜지는 행만 평가합니다. illumination이 없으면 모든 경로가 P1-2와 비트 동일합니다.
    P1-5(2026-12-17, SynthesisRequest·PulseContributions 계약 불변):
      Scatterers.canopy가 있으면 행 n·펄스 k의 sigma_eff에 감쇠 계수 exp(−2κ_n·d⊥_n / (n̂_n·û_nk))(n̂·û ≤ 0이면 0)를 곱합니다. 단일 산란 진폭에만 곱하고, IF-10 등가 산란체 행에는 곱하지 않습니다(Q-54).
      체적 행의 VolumePattern은 펄스마다 BSA h·v 벡터로 m = (p̂·u)(q̂·u)를 구해 sigma_eff = σ·m², phase = phase0 + (m < 0이면 π)를 냅니다.
      GPU impulse_fft는 감쇠와 VolumePattern, bragg_wind ChannelPattern을 CPU 기준과 같은 식으로 장치에서 평가합니다(REQ-049 등가). canopy·체적·bragg가 없으면 모든 경로가 P1-4와 비트 동일합니다.
    P2-1(2026-12-18, SynthesisRequest·PulseContributions 계약 불변): PlatformState.antenna_axes가 있으면 펄스별 (a, e, d)를 안테나 좌표계로 씁니다(UF-04-03이 A9 식 대신 그 축을 돌려줌). 방향 코사인 u = d̂·a, v = d̂·e와 이득식은 그대로입니다. GPU impulse_fft는 펄스별 축을 장치로 올립니다. antenna_axes가 없으면 모든 경로가 P1-5와 비트 동일합니다.
    P2-2(2026-12-20, SynthesisRequest·PulseContributions 계약 불변, 필드 값에 대기 항이 들어감):
      DerivedQuantities.atmosphere가 있으면 UF-04-14가 쌍마다 UF-04-25로 송신·수신 다리의 초과 광경로와 감쇠를 구해 PulseContributions.tau0_s에 (ΔL_tx + ΔL_rx)/c를 더하고 amp_sqrt_w에 10^{−(A_tx + A_rx)/20}를 곱합니다. tau_rate는 진공 값입니다(P2-2 제약 "초과 지연"). 다리 기하는 P22-D2, 다리의 편파는 radar.polarization 채널 S_pq의 q(송신)와 p(수신)입니다(P22-D6). 편파가 없으면 기체·굴절률 항만 있습니다(강우는 IF-01이 편파를 요구).
      모든 행(IF-03 산란체, IF-10 등가 산란체, P1-5 체적·수관 행)에 같은 식을 씁니다. 등가 산란체는 등가 위치 p_eq를 x로 씁니다(P2-2 제약 "다중 반사·체적 행").
      direct·impulse_fft(CPU)·fast(UF-04-10)는 PulseContributions를 쓰므로 그대로 적용됩니다. GPU impulse_fft는 같은 xp 공용 함수(UF-04-22 ~ UF-04-25)를 장치 배열로 평가합니다(P22-D11).
      게이트(UF-04-13)는 안테나 이득만으로 판정하고, 수신창 판정은 대기 지연을 더한 τ0로 합니다. 열잡음에는 감쇠를 곱하지 않습니다. radar.loss_db에는 대기 손실이 없다고 봅니다(P2-2 제약 "손실 항").
      DerivedQuantities.atmosphere가 없으면 모든 경로가 P2-1과 비트 동일합니다.
- Failure Modes:
    - 수신창 밖 산란체 → 제외하고 개수를 stats와 SCATTERERS_OUTSIDE_WINDOW 경고에 기록, 전부 밖이면 config의 on_all_outside ∈ {error, continue}에 따라 SignalError 또는 계속
    - 진폭·위상에 비유한 값 → SignalError(pulse_index)
    - 합성 방식이 불변식을 어김(out shape·dtype 불일치, 비유한 표본, 보고서 필드 누락) → SignalError(code="synthesizer_contract", detail에 방식 이름·버전)
    - GPU 커널 실패 → IF-09의 백엔드 정책에 따라 CPU 재실행 또는 BackendError (조용한 폴백 없음)
- Linked REQs: REQ-002, REQ-003, REQ-004, REQ-008, REQ-010, REQ-022, REQ-023, REQ-014(등진 면, 2026-12-05), REQ-027 ~ REQ-030(채널 진폭·위상, 2026-12-07), REQ-032 ~ REQ-034(가시성 계수와 등가 산란체 합성), REQ-036(GPU 등가, 2026-12-10), REQ-044 ~ REQ-047, REQ-049(수관 감쇠·체적 채널 계수·bragg 진폭과 GPU 등가, 2026-12-17), REQ-053, REQ-056(자세 지향 이득과 GPU 등가, 2026-12-18), REQ-057, REQ-058, REQ-061(대기 지연·감쇠 합성과 GPU 등가, 2026-12-20)

---

## IF-05 — SAR 결상 (거리 압축 → 백프로젝션)
- IF-ID: IF-05
- Title: raw를 정합필터로 거리 압축하고 ≥ 8배 업샘플한 뒤 3D 격자에 시간영역 백프로젝션해 SLC를 만든다
- Producer: IF-04(EchoData), IF-02(PlatformState), IF-01(processing: grid, windows, upsample), IF-09(backend)
- Consumer: IF-06, IF-07, IF-08
- Input Contract:
    echo: EchoData (kind=raw이면 압축 수행, kind=rc이면 압축 생략)
    platform_state: PlatformState
    validated_config: ValidatedConfig (range_window·az_window ∈ {uniform, hamming, taylor(nbar, sll_db)}, upsample int ≥ 8, grid 원점·간격 m(≤ 해상도/2)·크기, z m)
    backend: BackendHandle
- Output Contract:
    slc_image: SLCImage (slc complex64 [Ny,Nx], grid, range_gain, az_window, upsample, delay_model, bp_backend ∈ {cpu, gpu}(2026-12-01 선택 필드 추가, 기본 cpu))
    slc_subaperture: complex64 [L, Ny, Nx] (2026-12-05 선택, processing.subaperture가 있을 때만. ArrayStore에 할당)
- Constraints:
    정합필터는 N_fft ≥ N_fast + N_rep − 1 영채움, 정합 기준은 raw와 같은 수신기 필터를 거친 conj(S(f)·H_rx(f))(WaveformSpec.spectrum)이며, 윈도우는 주파수 영역에서 대역 B 위에 적용합니다. f_s로 바로 표본화한 replica는 대역 밖 chirp 성분이 접혀 있어 정합 기준으로 쓰지 않습니다.
    보간 지원 폭은 해상도 셀 단위로 정의합니다(표본 수 단위 금지). 기하·위상·누적은 float64/complex128입니다.
    BP 위상 보상은 exp(+j2π·f_c·τ)이고 τ는 IF-04와 같은 지연 함수(UF-04-05)로 계산합니다. 결상 지연 모델은 IF-05가 근사 예산으로 고릅니다. 기본은 stop-and-go이고, 예산이 π/8 rad 또는 0.1 화소를 넘으면 exact로 바꾸고 DELAY_MODEL_EXACT 경고를 남깁니다. exact를 고르면 결상 지연은 raw 합성 지연과 정확히 일치합니다.
    펄스 블록·화소 타일 스트리밍 결과는 일괄 처리 대비 상대오차 ≤ 1e-6입니다.
    GPU 경로(backend.kind=gpu, 2026-12-01 구현): 거리 압축·업샘플은 cuFFT, BP는 같은 식의 float64 커널입니다. 스레드 하나가 화소 하나를 맡아 펄스 오름차순으로 자기 누산기에 더합니다(원자적 연산·스레드 간 리덕션 없음). 그래서 같은 장치·드라이버에서 실행 간 slc가 비트 동일하고, 펄스 블록 크기와도 무관합니다. CPU와는 반올림 수준(complex64 slc에서 상대오차 ≤ 1e-17 실측)으로 같습니다.
    CPU 병렬(2026-12-03): 화소 타일을 processing.workers 스레드에 나눕니다. 타일은 서로 겹치지 않고 각 타일의 펄스 누적 순서는 그대로라, slc는 스레드 수와 무관하게 비트 동일합니다.
    부개구(2026-12-05, REQ-015): 부개구 l의 방위 가중은 w_l = window((ψ − φ_c,l)/Ψ_sub,l + 1/2), \|ψ − φ_c,l\| ≤ Ψ_sub,l/2입니다. ψ는 UF-05-05와 같은 화소별 사각입니다. 전체 개구와 같은 펄스 블록·화소 타일 순회에서 부개구 누산기를 함께 갱신하므로 raw·rc를 다시 읽지 않고, 부개구 영상끼리 영상 정합이 필요 없습니다. 전체 개구 누산 순서는 바뀌지 않아 slc는 부개구 유무와 관계없이 바이트가 같습니다. GPU BP 커널은 창 중심·폭을 인자로 받고, CPU 대비 등가 기준은 slc와 같습니다(REQ-023).
    P2-1(2026-12-18):
      처리 개구(P21-D4): PlatformState.aperture_ref가 있으면 UF-05-05가 사각 ψ를 펄스별 u_along 대신 u_ref에 수직인 면에서 재고, 화소마다 UF-02-12의 빔 중심 사각 ψ_c를 창 중심으로 둡니다(w = window((ψ − ψ_c)/Ψ + 1/2)). aperture_ref가 없으면 지금 식 그대로입니다. GPU BP 커널은 화소별 창 중심 배열과 u_ref를 인자로 받습니다(부개구의 스칼라 중심 인자와 같은 자리를 배열로 일반화).
      격자(P21-D7): earth_curvature이면 UF-05-04가 grid.z_m(타원체 높이 − h0)을 UF-03-28로 화소별 ENU z 지도로 바꿉니다. geo 장면에서도 같습니다. BPGrid.z_m은 이미 [Ny, Nx] 지도를 받으므로 계약은 그대로입니다.
      개구 잘림(P21-D5): aperture_ref가 있으면 화소마다 [ψ_c − Ψ/2, ψ_c + Ψ/2]가 첫·끝 펄스의 ψ 사이에 드는지 보고, 다 들지 않는 화소가 있으면 경고 APERTURE_TRUNCATED(덮이지 않은 화소 비율, 최소 덮임 비율)를 남깁니다. 결상은 계속합니다.
      부개구(P21-D9): aperture_ref가 있으면 UF-05-10이 부개구 l의 창 중심을 ψ_c + center_l로 둡니다. 전체 개구 누적 순서는 그대로라 slc는 부개구 유무와 관계없이 같습니다.
    P2-2(2026-12-20):
      보상(P22-D5): processing.atmosphere_compensation이 true이면 BP 지연은 고른 지연 모델의 τ_vac에 같은 모델의 (ΔL_tx + ΔL_rx)/c를 더한 값입니다(UF-04-05 선택 인자 atmosphere, 화소 높이는 UF-04-22). stop_and_go이면 수신 다리를 송신 다리와 같게 둡니다. false이거나 대기 블록이 없으면 지금 그대로(진공)입니다. GPU BP 커널은 화소 높이 지도, 펄스 안테나 높이·상향 벡터, surface_n·scale_height_m를 인자로 받아 같은 닫힌 식을 장치에서 평가합니다.
      SLCImage.atmosphere_compensated에 보상 여부를 기록합니다. 격자 커버 판정은 보상이면 대기 지연을 더한 시각으로 합니다.
      예산 화소 환산(F-284, P22-D9): UF-05-09는 거리 이동(평균 지연 차)과 결합 이동을 판정 점의 처리 개구 중심 펄스 입사각 θ_i로 지거리에 투영(경사거리 이동 / sin θ_i)한 뒤 지거리 격자 간격으로 나눕니다. 방위 이동은 지금처럼 min(dx, dy)로 나눕니다. 선택 규칙(π/8 rad, 0.1 화소)은 그대로입니다. 예산은 진공 지연 차로 구합니다(대기 항은 두 지연 모델에 같게 더해짐).
- Failure Modes:
    - EchoData kind=raw인데 waveform 없음, kind=rc인데 rc_gain 없음 → ImagingError
    - 격자가 수신창 커버 범위 밖 → ImagingError(detail에 벗어난 경사거리 범위)
    - 비유한 SLC 화소 → ImagingError
    - GPU 커널 실패 → IF-04와 같은 백엔드 정책
- Linked REQs: REQ-005, REQ-006, REQ-010, REQ-020, REQ-023, REQ-015, REQ-019(부개구, 2026-12-05), REQ-053 ~ REQ-055(빔 중심 처리 개구·타원체 격자·난류 결상, 2026-12-18), REQ-059 ~ REQ-061(대기 보상 결상·예산 화소 환산·GPU 등가, 2026-12-20)

---

## IF-06 — 방사 보정과 지리좌표 부여
- IF-ID: IF-06
- Title: 처리 사슬 이득에서 해석적으로 도출한 보정 지도로 SLC를 β⁰/σ⁰(dB)로 바꾸고, 격자에 WGS84 좌표를 부여한다
- Producer: IF-05(SLCImage), IF-02(PlatformState), IF-01(radar 파라미터)
- Consumer: IF-07, IF-08
- Input Contract:
    slc_image: SLCImage
    platform_state: PlatformState
    validated_config: ValidatedConfig (Pt, L_a, H_a, L, f_c, look 기하)
    backend: BackendHandle | None (선택, 2026-12-03 추가; 없으면 CPU)
- Output Contract:
    calibrated: CalibratedImage (beta0_db·sigma0_db float32 [Ny,Nx], incidence_rad, cal_map float64 > 0, cal_derivation, geo)
- Constraints:
    cal_map은 레이더 방정식·안테나 이득·정합필터 이득·BP 누적 이득·윈도우 손실에서 해석적으로 도출합니다. 시험 결과에 맞춘 경험 상수는 금지합니다.
    cal_map은 화소 타일 단위로 계산합니다. 화소 간 변화가 완만하므로 결합점 격자에서 계산하고 보간할 수 있으나, 보간 오차는 ≤ 0.01 dB여야 하며 결합점 간격을 cal_derivation에 기록합니다.
    σ⁰ = β⁰·sin θ_i, 1단계 지면은 평면(z 상수 또는 지도)이고 θ_i는 합성개구 중심 기준입니다.
    |slc|² = 0인 화소는 −200 dB로 하한을 두고 개수를 DB_FLOOR_APPLIED 경고에 기록합니다.
    GPU 경로(2026-12-03): backend=gpu이면 입사각 지도와 K_g를 화소당 CUDA 스레드 하나가 펄스 오름차순으로 계산합니다(원자적 덧셈 없음). 같은 장치·드라이버에서 반복 실행은 비트 동일이고, CPU와는 cal_map 상대오차 ≤ 1e-9입니다. CPU 경로는 processing.workers 스레드로 점 묶음·행 타일을 나누며 결과는 스레드 수와 무관합니다. K_g는 펄스 × 점 ≤ 2²¹쌍 묶음으로 계산해 메모리가 화소 수와 무관합니다. cal_derivation.calibration_backend에 경로를 기록합니다.
    ENU↔WGS84는 근사 없는 변환이며 왕복 오차 ≤ 1 mm (수평 50 km, 고도 0~15 km).
    P1-2(2026-12-07, 변경 없음): 보정 지도는 채널과 무관합니다(P1-A9: H·V 안테나·이득 동일). 채널별 σ⁰ 산출물은 같은 cal_map을 씁니다.
    P1-3(2026-12-05, 변경 없음): slc_subaperture는 보정하지 않습니다. 부개구 상관과 다중 look ENL은 복소값과 look별 자기 평균 정규화로 판정하기 때문입니다. σ⁰ = β⁰·sin θ_i는 평지 기준이라 기울어진 면의 국부 입사각을 반영하지 않습니다. P1-3 면 방사량 수락(REQ-014)은 β⁰로 판정합니다.
    P2-1(2026-12-18): 보정 지도 K_cal의 안테나 이득은 PlatformState.antenna_axes가 있으면 그 축으로, 방위 창은 결상과 같은 UF-05-05(u_ref와 화소별 ψ_c)로 구합니다(P21-D4). 그래서 자세·크랩 장면의 σ⁰가 결상과 같은 지향·개구로 보정됩니다(REQ-053 균일 면 σ⁰ ±0.3 dB). earth_curvature이면 입사각 θ_i는 화소 위치의 타원체 법선 기준입니다. 둘 다 없으면 지금 경로와 비트 동일합니다.
    P2-2(2026-12-20): 보상이 true이면 K_g의 펄스 항 P_k에 그 결합점·펄스의 왕복 감쇠 10^{−(A_tx + A_rx)/10}를 곱합니다(UF-04-25, 다리 기하는 raw와 같은 exact, 편파는 실행 채널, P22-D5). 그래서 σ⁰가 대기 없는 실행과 같은 규약이 됩니다(REQ-059). 결합점 보간 오차 검사(≤ 0.01 dB)는 그대로입니다. cal_derivation에 atmosphere {compensated, round_trip_db_min, round_trip_db_max}를 기록합니다. GPU K_g 커널은 같은 표와 식을 장치에서 평가합니다. false이거나 대기 블록이 없으면 지금과 비트 동일합니다.
- Failure Modes:
    - cal_map ≤ 0 또는 비유한 → CalibrationError
    - 입사각이 (0, π/2) 밖인 화소 → CalibrationError(detail에 화소 범위)
- Linked REQs: REQ-007, REQ-021, REQ-022, REQ-053, REQ-054(지향을 따르는 보정, 타원체 법선 입사각, 2026-12-18), REQ-059, REQ-061(대기 감쇠 보상과 GPU 등가, 2026-12-20)

---

## IF-07 — 산출물과 메타데이터 기록
- IF-ID: IF-07
- Title: raw·rc·SLC·β⁰·σ⁰ 산출물과 실행 경로에서 자동 생성한 메타데이터를 형식 독립 스키마로 기록한다
- Producer: IF-04(EchoData), IF-05(SLCImage), IF-06(CalibratedImage), IF-03(TargetRecord), IF-02(PlatformState), IF-09(ExecutionTrace, backend_used, RunLog), IF-10(RaytracingSummary, 2026-12-10), IF-11(GeoScene 기록), IF-12(TruthMaps)(2026-12-14)
- Consumer: 모의 환경의 하위 모듈·분석 도구, IF-08
- Input Contract:
    products: {raw?, rc?, slc?, slc_subaperture?(2026-12-05), beta0_db?, sigma0_db?} — config output.products에 지정된 것만, 형은 각 공통 데이터형
    execution_trace: ExecutionTrace (실제 호출된 모듈 id 목록, mode, noise_enabled, range_window, range_compression ∈ {matched_filter, ideal_sinc}, receiver_filter, synthesis_method, synthesis_engine, processing_delay_model)
    run_info: config_hash str, input_hash str, seed int, backend_used ∈ {cpu, gpu}, code_version str, warnings list
    output_dir: Path (쓰기 가능), format ∈ {npy, hdf5}
- Output Contract:
    bundle: ProductBundle (파일 목록과 각 sha256, metadata.json 경로)
    metadata.json: JSON Schema(`schemas/metadata.schema.json`) 준수 — 레이더 파라미터, 펄스별 t_k·위치·속도, fast-time 축(t0, f_s), 윈도우, receiver_filter(kind·rolloff), synthesis(method·version·params·gate_db), cal_derivation, mode, backend_used, seed, config_hash, input_hash, code_version, model_assumptions, scene_truth(TargetRecord 요약), warnings
- Constraints:
    model_assumptions의 각 항목은 execution_trace에서 자동 생성합니다(수동 문자열 금지).
    메타데이터에 기재한 shape·dtype은 실제 파일과 일치해야 합니다. 기본 형식은 npy + json이고 HDF5는 선택입니다(A6).
    스키마 변경은 선택 필드 추가로만 합니다.
    P1-3(2026-12-05, 선택 필드 추가): metadata에 `subapertures`(center_rad·width_rad 목록, slc_subaperture 첫 축 순서), `scene_seed`, `epoch`(seed·sigma_m·targets), scene_truth의 TargetRecord 추가 필드를 기록합니다. model_assumptions는 실행 추적 플래그(density_rule·texture·microstructure·epoch·subaperture)에서 자동으로 만듭니다.
    P1-2(2026-12-07, 선택 필드 추가):
      polarization이 있으면 metadata에 `polarization {channel, basis: "BSA"}`를 기록하고, 없으면 키를 생략합니다.
      scene_truth의 TargetRecord에 material(name·eps·model·extrapolated)·scattering·scattering_matrix를 기록합니다.
      model_assumptions에는 다음 항목을 실행 추적 플래그에서 자동으로 만듭니다: 편파 기준(BSA, 상호성), 면별 산란 모델(spm·oh와 유효 범위), 유전율 모델 이름, sigma0_db 면의 편파 규칙(P1-A16).
      metadata.schema.json은 선택 속성만 더합니다.
    P1-1(2026-12-10, 선택 필드 추가):
      metadata 최상위 선택 객체 `raytracing`(RaytracingSummary)을 기록합니다. 메시 표적이 없으면 키를 생략합니다.
      scene_truth의 메시 표적에 n_triangles, faces(face_id 목록), source를 기록합니다. 등가 산란체 행은 어느 표적에도 속하지 않아 scene_truth에 나오지 않습니다.
      model_assumptions에는 P1-A18 ~ P1-A29 항목(이진 그림자, SBR/PO 변형, 등가 위치, 결맞음 반사 감쇠, 쌍정 근사와 그 한계, 상호 경로, 블록 갱신, rough 면 m = 1 PO 제외, 스침각 규칙)을 실행 추적 플래그에서 자동으로 만듭니다.
      run_info.input_hash는 메시 파일 sha256을 포함합니다(IF-09). metadata.schema.json은 선택 속성만 더합니다.
    P1-4(2026-12-14, 선택 필드 추가):
      geo 표적이 있으면 metadata 최상위 선택 객체 `scene_geo` {dem {file, sha256, crs}, buildings {file, sha256, crs, table}, origin(frame 값), region, terrain(terrain_info), buildings(BuildingRecord 목록)}를 기록합니다.
      output.products에 truth_maps가 있으면 배열 다섯(truth_terrain_height_m float32, truth_building int32, truth_shadow uint8, truth_layover uint8, truth_material uint8, 모두 [Ny, Nx])을 쓰고 sha256을 목록에 넣으며, 최상위 선택 객체 `truth_maps` {legend, track_origin_m, track_dir, terrain_foldover_pixels, omitted_targets}를 기록합니다. config의 PRODUCT_NAMES에 truth_maps를 더합니다.
      model_assumptions에는 P1-A30 ~ P1-A35(DSM 성격, 정표고 사용, 층당 높이·기본 층수, LOD1, 지면 한 재질, 개구 중심 정답 기하) 항목을 실행 추적 플래그에서 자동으로 만듭니다. metadata.schema.json은 선택 속성만 더합니다.
    P1-5(2026-12-17, 선택 필드 추가):
      scene_truth의 TargetRecord에 volume·land_cover 기록을, bragg_wind 면의 scattering에 u10_m_s·wind_dir_deg를 기록합니다.
      geo 표적에 land_cover가 있으면 scene_geo에 `land_cover` {files [{path, sha256}], class_pixels, class_sub_scatterers, canopy_height_source {data, default, clipped}, classes}를 더합니다.
      truth_maps 산출물에 land_cover가 있으면 여섯째·일곱째 배열 truth_canopy_height_m(float32 [Ny, Nx])·truth_land_cover_code(uint8 [Ny, Nx])를 쓰고, metadata.truth_maps.legend의 material에 4 식생·5 물을 더합니다. land_cover가 없으면 배열 다섯 그대로입니다.
      model_assumptions에는 P1-A38 ~ P1-A46(무작위 쌍극자 체적, 등방 소산·국부 평면 층, 균일 수직 분포, 1차 산란만, 1차 Bragg 수면, 토지 피복 자료의 시차·혼합 화소, 화소 하나로 분류) 항목을 실행 추적 플래그에서 자동으로 만듭니다. metadata.schema.json은 선택 속성만 더합니다.
    P2-1(2026-12-18, 선택 필드 추가):
      metadata 최상위 선택 객체 `platform`을 기록합니다: {mode, frame_in(외부 npz), attitude {antenna, mount_squint_deg, look_angle_deg, roll·pitch·yaw 최솟값·최댓값 deg}, flight_plan {정규화본, segments의 실제 시작·끝·판정 창 s, crab 최솟값·최댓값 deg}, turbulence {매개변수, 스트림 이름, 실현 RMS(위치 m, 자세 deg)}, aperture {u_ref, ψ_c 격자 중심값·최솟값·최댓값 deg, pulse_rule}, earth_curvature {표적별 기준점 측지 좌표}}. 해당 키가 없으면 생략합니다(attitude.antenna = velocity이고 자세 출처가 없으면 attitude도 생략).
      output.products에 platform_attitude가 있으면 배열 platform_attitude_deg(float64 [K, 3], 롤·피치·요)를 쓰고 sha256을 목록에 넣습니다. output.products에 platform_flight가 있으면(flight_plan만) FlightStates의 생성 표본율 배열 일곱(platform_flight_t_s float64 [M], platform_flight_pos_m float64 [M,3](E), platform_flight_vel_mps float64 [M,3], platform_flight_attitude_deg float64 [M,3], platform_flight_nominal_pos_m float64 [M,3](난류 전 공칭), platform_flight_delta_p_m float64 [M,3](대기 속도 축 앞·오른쪽·아래의 난류 위치 편차, 난류 없으면 0), platform_flight_attitude_perturbation_deg float64 [M,3](자세 섭동, 없으면 0))을 씁니다. 두 산출물 모두 요는 연속값입니다. 기준은 궤적 출처(비행 계획의 첫 생성 표본, 외부 npz의 첫 표본)의 요를 [0, 360)에 두는 360° 배수 하나이고, platform_attitude와 platform_flight가 같은 배수를 씁니다(UF 설계 2026-12-18). 그 뒤는 인접 값의 차가 (−180°, 180°]가 되게 펼칩니다(360°를 지나도 튀지 않음). PRODUCT_NAMES에 platform_attitude와 platform_flight를 더합니다. 펄스별 위치·속도는 지금처럼 metadata에 있습니다.
      model_assumptions에는 P2-A1 ~ P2-A8, P2-A10(타원체 높이, 질점 운동학, Dryden·Taylor 가설, 1차 응답·경로 유지, 독립 자세 섭동, 강체·레버 암 없음, 완전 안정화, 접평면 강체 변환, 일정 속도 왕복 지연) 항목을 실행 추적 플래그에서 자동으로 만듭니다. metadata.schema.json은 선택 속성만 더합니다.
    P2-2(2026-12-20, 선택 필드 추가):
      metadata 최상위 선택 객체 `atmosphere`를 기록합니다: {model {refractivity: "exponential, ITU-R P.453-14 eq. (11)", gases: "ITU-R P.676-13 Annex 1 + P.835-7 Annex 1", rain: "ITU-R P.838-3"}(있는 항만), params(정규화본), compensation, f_c_hz, reference {pixel_index [2], point_m [3], pulse_index, excess_path_m {tx, rx}, attenuation_db {channel {tx, rx, round_trip}, H {tx, rx}?, V {tx, rx}?}, elevation_deg {tx, rx}}}. reference는 격자 중심 화소와 그 화소의 처리 개구 중심 펄스 사이입니다(REQ-057·REQ-058). H·V 항은 rain이 있을 때만 씁니다. 대기 블록이 없으면 키를 생략합니다(REQ-059).
      model_assumptions에는 P2-A11 ~ P2-A17, P2-A20 문장(성층 대기, 직선 경로, 비분산, 균일 강우, 전리층 제외, 등속 왕복, 참 모델 보상, 국부 수평 편파 기울기)을 실행 추적 플래그(refractivity, gases, rain, compensation)에서 자동으로 만듭니다. metadata.schema.json은 선택 속성만 더합니다.
- Failure Modes:
    - 스키마 검증 실패 → ProductError(path=metadata.json, detail에 첫 오류 경로)
    - 디스크 쓰기 실패·공간 부족 → ProductError(path), 일부만 쓰인 파일은 삭제하고 manifest에 남기지 않음
    - fast 모드에서 raw 요청 → IF-01에서 이미 거부되므로 여기 도달하면 ProductError(내부 불변식 위반)
- Linked REQs: REQ-011, REQ-023, REQ-015, REQ-017, REQ-018(산출물·메타데이터, 2026-12-05), REQ-026, REQ-028(편파·재질 메타데이터, 2026-12-07), REQ-031, REQ-035(메시 scene_truth·metadata.raytracing, 2026-12-10), REQ-037, REQ-039, REQ-040(scene_geo·정답 지도 산출물, 2026-12-14), REQ-043, REQ-048(land_cover 기록·여섯째 정답 지도, 2026-12-17), REQ-050 ~ REQ-055(metadata.platform·platform_attitude 산출물, 2026-12-18), REQ-057 ~ REQ-059(metadata.atmosphere와 P2-2 가정 문장, 2026-12-20)

---

## IF-08 — 영상 품질 평가와 독립 기준모델
- IF-ID: IF-08
- Title: 산출물에서 PSF·방사·기하 지표를 정의된 규약으로 계산하고, 결상 사슬과 독립인 기준모델(직접 BP, NESZ 예측, 지연 근사 예산)과 비교한다
- Producer: IF-07(ProductBundle), IF-03(Scatterers·TargetRecord), IF-02(PlatformState), IF-01(ValidatedConfig)
- Consumer: 시험(tests/integration, tests/e2e), reports/, evidence_pack/
- Input Contract:
    bundle: ProductBundle (slc, sigma0_db, metadata.json 필수; reference_bp를 쓰면 raw도 필수)
    scatterers: Scatterers (진실 위치·σ·σ⁰)
    platform_state: PlatformState
    validated_config: ValidatedConfig
    eval_spec: {metrics: set ⊆ {psf, position, point_rcs, distributed, nesz, reference_bp, delay_budget}, reference_bp_limits: N ≤ 10³, grid ≤ 256×256}
    (2026-12-05) eval_spec.metrics에 {face_radiometry, speckle, texture, target_aspect}를 더합니다. speckle은 부개구 쌍 \|γ\|·다중 look ENL·강도 자기공분산, target_aspect는 미세 군집 점표적의 부개구 간 피크 상관입니다.
    (2026-12-07) 편파 묶음 평가 `evaluate_polarimetric_set`: PolarimetricSet, pol_spec {regions: list[target_id], targets: list[target_id], metrics ⊆ {channel_ratio, copol_coherence, cross_coherence, canonical, pauli, orientation}, noise_region: (x, y 범위) | None}
    (2026-12-05) 쌍 평가 `evaluate_pair`: bundle_a, bundle_b(같은 격자), 각 실행의 scatterers·platform_state·validated_config, pair_spec {regions: list[target_id], metrics ⊆ {coherence, phase_height}, snr: float | None}
    (2026-12-10) eval_spec.metrics에 {shadow, double_bounce, mesh_rcs}를 더합니다. scatterers는 IF-03의 Scatterers(등가 산란체 행 없음)입니다. 블록 갱신 비교 `evaluate_block_update`: pulse 실행 bundle 하나, block 실행 bundle 목록(block_deg별), 각 실행의 validated_config, block_spec {targets: list[target_id], stage_s: dict[block_deg, float]}
- Output Contract:
    metrics.json: 표적별 range/azimuth 축 라벨이 붙은 IRW(m), PSLR(dB), ISLR(dB), 위치 오차(px), 피크 RCS(dBsm); 분포면 σ⁰ 평균(dB)·ENL·K-S p; noise_enabled일 때만 NESZ(dB)
    comparison.json: 기준 BP 대비 영상 오차 에너지(dB), 점표적 피크 손실(dB), 이론 PSF 값, NESZ 예측값(dB)
    approximation_budget.json: 조건별 stop-and-go 잔차 위상(rad), 방위 이동(px), 평면 근사 거리 오차(m)
    (2026-12-05) metrics.json 선택 키: `faces`{target_id: beta0_mean_db, predicted_beta0_db, enl, ks_p, n_cells}, `speckle`{subaperture_coherence: [{pair: (l1, l2), abs_gamma, predicted, n_cells}], enl_multilook{n_looks, enl, n_cells}, autocovariance{lags_res, measured, predicted}}, `texture`{target_id: ks_p, nu_hat, n_patches, mean_intensity, mean_intensity_sq}(뒤 두 키는 2026-12-06 선택 추가, Q-23: 장면 간 ν̂ 합산용 ⟨I⟩·⟨I²⟩), `target_aspect`{abs_gamma, predicted, n_targets}
    (2026-12-07) metrics.json 선택 키: `distributed`·`faces` 항목에 scattering 면이면 `predicted_sigma0_db`·`predicted_beta0_db`(셀별 θ_loc 예측의 평균, 기울어진 면은 회전 후 채널 값)
    (2026-12-07) pol_metrics.json:
      channels: 실행된 채널 목록
      regions{target_id: {sigma0_db{채널}, ratio_db{hh_vv, hv_vv}, predicted_ratio_db, copol{abs_gamma, phase_deg, predicted_phase_deg, n_cells}, hh_hv_abs_gamma, orientation{theta_or_deg, predicted_deg, n_cells}?, pauli_mean{odd, even}}}
      targets{target_id: {peak{채널: [re, im]}, ratio_db(피크 세기 0이면 null), zero_peak{채널: bool}, phase_deg, pauli_db{odd_over_even, even_over_odd}}}
      noise_region{hv_vh_abs_gamma, n_cells}?, skipped
    (2026-12-05) pair_metrics.json: b_perp_m, critical_b_perp_m, k_z_rad_per_m, regions{target_id: CoherenceEstimate, predicted{geo, volume, snr, temporal, total}, phase_height_slope_rad_per_m?}, warnings
    (2026-12-10) metrics.json 선택 키:
      `shadow`[{target, predicted_dark_m [2], measured_dark_m [2], depth_db, outside_delta_db}]
      `double_bounce`[{target, predicted_line_m, measured_line_m, length_m, energy_dbsm, predicted_energy_dbsm{coherent, incoherent, single, total}, families{key: {sum_abs2_m2, predicted_sum_abs2_m2}}}]
      `mesh_rcs`[{target, shape, rcs_dbsm, predicted_dbsm, pattern_loss_db}]
      채널 비·위상(hh_vv_db, predicted_hh_vv_db, phase_hhvv_deg, predicted_phase_hhvv_deg)은 한 실행이 채널 하나이므로 pol_metrics.json의 `double_bounce`와 `targets`에 기록합니다(P11-D8).
    (2026-12-10) block_error.json: candidates[{block_deg, diff_energy_db, shadow_edge_shift_cells, line_shift_cells, scene_stage_s}], pulse_scene_stage_s, default_block_deg, default_passes, next_larger_violates
- Constraints:
    지표 규약: 점표적 칩 ±16 해상도 셀, ≥ 8배 FFT 보간, 축별 1D 절단, ISLR 주엽 경계는 첫 영점. 성립 조건이 안 되는 지표(잡음 off의 NESZ, 격자 > 해상도/2의 PSLR)는 산출하지 않습니다.
    기준모델(직접 BP, NESZ 예측, 지연 예산)은 IF-04·IF-05·IF-06 모듈을 import하지 않습니다(import 그래프 검사). 공통 데이터형, IF-03 장면, 산출물 파일만 공유합니다.
    직접 BP 기준은 산출된 raw를 입력으로 씁니다. 화소마다 압축 스펙트럼 RAW(f)·conj(S(f)·H_rx(f))·W(f)의 역 DFT를 연속 지연 τ_p에서 직접 합산해 평가합니다(무한 업샘플과 동등, 보간 없음). 해석 sinc 근사로 압축 응답을 대신하지 않습니다. LFM의 Fresnel 리플과 윈도우 영향이 −40 dB 판정을 오염시키기 때문입니다. raw 자체의 정확성은 REQ-003의 해석 대조가 따로 판정합니다.
    P1-3 독립 기준식(2026-12-05): 예측은 모두 사슬 모듈을 import하지 않고 이 IF 안에서 계산합니다.
      부개구 상관: γ = \|∫H₁H₂* dψ\| / √(∫\|H₁\|²·∫\|H₂\|²). H_l(ψ)는 왕복 방위 안테나 진폭 패턴 × 방위 윈도우 × 부개구 l 지시함수입니다.
      강도 자기공분산: C_I(Δ) = \|R_h(Δ)\|². R_h는 거리(대역 B·거리 윈도우 스펙트럼)와 방위(H(ψ) 스펙트럼) 정규화 자기상관의 곱입니다.
      쌍 coherence: γ = γ_geo·γ_vol·γ_snr·γ_tmp. γ_geo = max(0, 1 − Δf/B), Δf = f_c·B⊥/(R·tan θ_loc)(균일 거리 윈도우). γ_vol = \|sinc(k_z·D_n/2)\|. γ_snr = 1/√((1 + 1/SNR_a)(1 + 1/SNR_b)). γ_tmp = exp(−½(4π/λ)²σ_LOS²), σ_LOS² = Σ (ℓ_i σ_i)². B⊥ ≥ B⊥c이면 γ_geo = 0이고 BASELINE_ABOVE_CRITICAL 경고를 남깁니다.
      미세 군집 aspect 상관: 균일 상자 특성함수를 두 부개구 가중에 걸쳐 이중 적분합니다.
      면 투영: 직선 궤적에서 격자 화소와 방위 좌표·궤적선 거리가 같은 면 위 점을 찾아 마스크와 높이 h(화소)를 만들고, 경계에서 3 해상도 단위 안쪽만 씁니다. 외부 궤적이면 그 지표를 skipped로 기록합니다.
      표본: 상관·ENL·K-S는 마스크 안에서 해상도 단위 간격(step = ⌈ρ/Δ⌉ 화소)으로 뽑은 독립 셀로 계산합니다. K-분포는 패치마다 중심 화소 하나를 씁니다.
    P1-2 독립 기준식(2026-12-07): 사슬 모듈(IF-03의 유전율·프레넬·산란 모델)을 import하지 않고 이 IF 안에서 따로 구현합니다. 계수표도 원문에서 따로 옮깁니다.
      유전율: Hallikainen 1985(2차 출처 일치 행), Klein-Swift 1977, 대조용 Meissner·Wentz 2004, ITU-R P.2040-4 Table 3(콘크리트·아스팔트, Q-28).
      채널 σ⁰: 프레넬 R_h·R_v, SPM(gaussian·exponential, Bragg R_s·R_p, metal 극한), Oh 1992. 예측은 마스크 안 독립 셀마다 θ_loc를 구해 평균합니다.
      기울어진 면: 두 값을 독립 경로로 냅니다. 하나는 국부 산란 행렬을 벡터 회전한 레이더 기준 채널 σ⁰이고, 다른 하나는 Lee 2000의 경사 공식 tan θ_or = tan ω/(−tan η·cos φ + sin φ)에서 구한 방위각 예측입니다.
      측정:
        원편파 추정량 θ̂_or = ¼[arg⟨s_RR·s_LL*⟩ + π]를 (−π/4, π/4]로 접습니다.
        Pauli 성분은 |s_hh + s_vv|², |s_hh − s_vv|²입니다.
        정준 표적 피크는 UF-08-05 칩 보간 복소 피크입니다.
      위상 기울기: 펼침 없이, 높이 구간(폭 ≤ π/(2k_z))별 평균 복소 간섭값의 인접 구간 위상차를 구간 평균 높이 차로 나눠 추정합니다. 높이 폭이 있는 영역의 쌍 |γ|는 이 기울기로 간섭 위상을 평탄화한 뒤 구합니다(구현 반영 2026-12-05).
    P1-1 독립 기준식(2026-12-10): IF-10과 IF-03의 메시·반사·쌍정 모듈(UF-03-19 ~ UF-03-23)을 import하지 않고 이 IF 안에서 계산합니다. P1-2 독립 유전율·프레넬·SPM(UF-08-25·26)은 그대로 씁니다.
      그림자: 영상의 어두운 구간 [y_b − h·tan θ_i, y_f], layover [y_f, y_f + h·cot θ_i](REQ-032).
      이중 반사: ① 결맞음 8πL²h²|Γ_g·Γ_w|²/λ²·F(h)·sinc²(kL sin φ)의 창 가중 펄스 평균(F(h) = |∫₀¹ exp(j·c·t²)dt|², c = k·h²·sin²θ_i/R, 근거리 손실, Q-36), ② 가족별 Σ|a|²(부산란체마다 블록 중심 기하의 쌍정 SPM과 반사 계수, 경로 성립은 해석 기하), ③ 선 영역에 결상되는 단일 산란 몫. 선 위치는 앞벽 밑선의 영상 위치입니다.
      메시 정준 표적: REQ-009 해석식 × PO 방위 패턴(평판·이면각 sinc²(k a sin φ))의 창 가중 펄스 평균, 유전체 평판은 |R(0)|².
      측정: 그림자 단면은 건물 방위 가운데 60 %의 β⁰ 선형 평균이고, 경계는 밝은 쪽 평균보다 6 dB 낮은 위치(먼 끝은 바깥 지면 평균, 가까운 끝은 layover 구간 평균 기준, 그림자 한가운데에서 바깥으로 훑어 처음 만나는 곳)입니다(Q-37). 선 에너지는 선 영역 Σ|SLC|²를 REQ-012 점표적 적분 RCS 정규화로 바꾼 값입니다.
      혼합 경로 가족별 Σ|a|²는 산출물 metadata.raytracing.families와 비교합니다(사슬 결과는 산출물로만 읽음).
    P1-4(2026-12-14): metrics.json 선택 키 `truth_consistency` {shadow_mean_db, ground_mean_db, depth_db, n_shadow_pixels, n_ground_pixels, n_shadow_sidelobe_excluded(2026-12-16 개정, Q-47)}를 더합니다. β⁰와 정답 지도 산출물만 읽고(IF-12를 import하지 않음), 판정 화소는 REQ-041 정의(경계에서 방향별 2 해상도 셀 넘게 떨어진 화소, 그중 부엽 누설이 지면 평균보다 10 dB 넘게 낮은 그림자 화소(2026-12-16 개정, Q-47))를 씁니다. 모든 그림자 화소가 부엽에 덮이면 skipped입니다. 정답 지도가 없으면 skipped(reason "truth_maps product required")입니다.
    P1-5 독립 기준식(2026-12-17): IF-03의 체적·Bragg·감쇠 구현(UF-03-24 ~ UF-03-27)과 IF-04를 import하지 않고 이 IF 안에서 계산합니다. Elfouhaily 상수는 원문에서 따로 옮기고, 두 옮김의 일치(≤ 1e-12)를 시험합니다(P12-D8과 같은 원칙).
      체적 σ⁰: 경사 체적식 σ⁰_h = γ⁰_v·w_pq·(cos θ_n / cos α)·(1 − τ²) + τ²·σ⁰_ground, τ² = exp(−2κ h_v cos α / cos θ_n), 영상 격자 환산 F = sin θ_i cos α_r / sin(θ_i − α_r). 수평 장면(FOREST0)은 α = 0입니다. 지면 항 σ⁰_ground는 P1-2 독립 SPM(UF-08-26)이나 sigma0_db 값입니다.
      편파: 체적만이면 σ⁰_hv/σ⁰_vv = 1/3, σ⁰_hh/σ⁰_vv = 1, |γ_hhvv| = 1/3(pol_metrics.json의 predicted 값).
      RVoG: γ_v = ∫₀^{h_v} e^{i k_z z} e^{2κ z cos α / cos θ_n} dz / ∫₀^{h_v} e^{2κ z cos α / cos θ_n} dz, γ = (γ_v + μ)/(1 + μ), μ = τ² σ⁰_ground / σ⁰_vol. 쌍 평가의 predicted.volume으로 쓰고(체적 표적이 있는 영역), 기존 미세 군집 γ_vol 식은 체적이 없는 영역에 그대로 씁니다. 위상 중심 높이 h_c = arg γ / k_z도 냅니다.
      수면: σ⁰_pq = 16π k⁴ cos⁴θ |α_pq|² Ψ(K_B, φ_w)(독립 Elfouhaily 옮김, 독립 프레넬·Bragg 계수 UF-08-25·26).
      식생 대조(REQ-048): σ⁰ 산출물과 정답 지도(material, canopy_height_m, terrain_height_m)만 읽어 화소별 경사·국부 입사각을 정답 지형에서 구하고 위 체적식의 평균과 비교합니다. 판정 화소와 부엽 보호는 REQ-048 정의입니다.
      체적 그림자 구역(REQ-047): 상자 건물 뒤 d ≤ H − 2h_v(look 45°의 일반식 d ≤ (H − h_v/sin²θ)·tan θ)인 어두운 구역과 d ∈ [25 m, 영역 끝 − (h_v cot θ + 2 셀)]인 열린 구역의 β⁰ 평균을 냅니다.
    metrics.json 선택 키(2026-12-17): `volume`[{target, channel, sigma0_mean_db, predicted_sigma0_db, n_cells}], `water`[{target, channel, sigma0_mean_db, predicted_sigma0_db, k_bragg_rad_per_m, phi_w_deg, n_cells}], `vegetation_consistency` {measured_mean_db, predicted_mean_db, diff_db, n_pixels, n_sidelobe_excluded}, `volume_shadow`[{target, dark_mean_db, open_mean_db, n_dark, n_open}]. pair_metrics.json의 regions에 체적 영역이면 `phase_center_height_m`과 predicted.phase_center_height_m을 더합니다.
    P2-1 독립 기준식(2026-12-18): UF-08-44 ~ UF-08-49는 IF-02의 변환·생성·축 구현(UF-02-07 ~ UF-02-12), IF-03의 UF-03-28, IF-04·IF-05를 import하지 않고 이 IF 안에서 계산합니다.
      지향 예측(UF-08-44): metadata의 펄스 위치·자세와 장착 각으로 독립 회전식(측지 NED, ZYX, b_b, 안정화)을 세워 펄스별 축, 표적 방향 단방향 이득 G_k, 펄스별 거리 압축 피크 세기 예측(레이더 방정식 × 이득, 정합필터 피크 이득), 결상 피크 세기 예측 비 (Σ_k w_k G_k / R_k²)²를 냅니다.
      측정: 펄스별 거리 압축 피크(raw를 IF-08 안에서 정합 압축, 8배 업샘플, UF-08-45), ACCC 도플러 중심(UF-08-46, PRF로 접은 값).
      측지 기준(UF-08-47): Vincenty 역해, 타원체 높이, ENU 연직선 위 높이 풀이를 따로 구현합니다.
      난류 기준(UF-08-48): 해석 S_δp와 1차 Gauss-Markov 스펙트럼, 64 실현 Welch 평균의 1/3 옥타브 대역 비교.
      PSF 축(P21-D8): 빔 중심 사각 ψ_c가 0이 아니면 UF-08-06이 PSF 절단을 격자 축이 아니라 표적의 k_c 펄스 시선 수평 투영(거리)과 그 수직(방위)을 따라 합니다. ψ_c = 0이면 지금과 같습니다.
      UF-08-49가 REQ-053 ~ REQ-055 지표를 metrics.json의 선택 블록 `p21`로 모읍니다.
    P2-2 독립 기준식(2026-12-20): UF-08-50 ~ UF-08-55는 사슬의 대기 모듈(UF-04-18 ~ UF-04-25)과 IF-04·IF-05·IF-06을 import하지 않고 이 IF 안에서 계산합니다. 측지 높이는 IF-08의 UF-08-47을 씁니다.
      ITU-R 기준(UF-08-50): P.835-7 기준 대기, P.676-13 Annex 1(사슬과 다른 추출 경로로 옮긴 선 목록, P22-D8), P.838-3 식 (2) ~ (5)를 따로 구현합니다. 검증 예제 기준값(`evidence_pack/p2_atmosphere/source_check/source_check.json`의 itu_validation_examples)과 상대 10⁻⁶로 대조합니다(REQ-058).
      다리 적분(UF-08-51): 직선을 따라 적응 수치 적분으로 ΔL = 10⁻⁶∫N ds와 A = ∫γ ds를 냅니다. 높이 정의는 h0 + z(평탄)와 적분점마다의 측지 높이(곡률) 둘이고, 강우 높이 경계에서 구간을 나눕니다.
      영상 효과 예측(UF-08-52): 펄스별 위상 이력 −2π f_c (ΔL_tx + ΔL_rx)/c, 미보상 영상 이동(처리 개구 중심 펄스에서 "진공 거리 = 참 거리 + (ΔL_tx + ΔL_rx)/2"와 "진공 거리 변화율 = 참 거리 변화율 + d/dt((ΔL_tx + ΔL_rx)/2)"를 격자 면 위에서 풀어 화소로 바꿈), 채널별 피크 세기 비 −(A_tx + A_rx), 미보상 σ⁰ 편향(면 마스크 안 화소별 −(A_tx + A_rx)의 평균)을 냅니다.
      stop-and-go 궤적 예산(UF-08-53): 등속 왕복 지연 대 생성 궤적 왕복 지연(수신 위치는 생성 표본의 3차 Hermite 보간)의 펄스별 위상 차 최대, 선형 맞춤 뒤 잔류 위상, 이동 화소(지거리 투영)를 내고, 해석 추정 2π/λ·|û·½aτ²|도 냅니다(REQ-060).
      광선 휨·닫힌 식 예산(UF-08-54): 구면 성층 매질의 Snell 불변량(n r sin z = 상수)으로 두 점을 잇는 광선을 찾아 광경로를 구하고 직선 광경로와 비교합니다. 닫힌 식과 타원체 직선 적분(UF-08-51)의 차도 냅니다.
      UF-08-55가 REQ-057 ~ REQ-059 지표를 metrics.json의 선택 블록 `atmosphere` {targets [{id, measured_shift_px {range, azimuth}, predicted_shift_px, peak_offset_px}], peak_ratio_db {measured, predicted}, sigma0_bias_db {measured, predicted, n_cells}}로, REQ-060 예산을 approximation_budget.json의 선택 배열 `p22`(장면, 판정 점, 위상 차 최대 rad, 잔류 rad, 이동 화소, 해석 추정 rad, 광선 휨 차 m·화소, 닫힌 식 대 타원체 직선 차 m)로 씁니다.
      UF-08-04의 거리 이동 환산도 경사거리 이동을 sin θ로 나눠 지거리 화소로 바꿉니다(F-284와 같은 잘못, P22-D9).
- Failure Modes:
    - 표적 칩이 격자 밖으로 나감 → EvaluationError(metric="psf", detail에 target_id)
    - 기준 BP 규모 상한 초과 → EvaluationError(metric="reference_bp")
    - 지표 성립 조건 미충족 → 오류가 아니라 해당 키 생략 + metrics.json의 skipped 목록에 사유 기록
    - (2026-12-05) 쌍의 두 bundle 격자가 다름 → EvaluationError(metric="pair", detail="grid mismatch")
    - (2026-12-05) 독립 셀 < 1000 또는 K-분포 패치 < 200 → 해당 지표 skipped(수락 시험은 n_cells ≥ 10⁴, 패치 ≥ 2000을 따로 확인)
    - (2026-12-07) PolarimetricSet의 실행들이 polarization 외 config·격자·궤적이 다름 → EvaluationError(metric="polarimetric", detail="set mismatch"). 필요한 채널이 없는 지표(예: orientation에 HV 없음)는 skipped에 사유 기록
    - (2026-12-10) 예측식의 전제(수평 지면 위 상자 건물, 다른 건물·그림자와 겹치지 않음)가 깨진 표적의 shadow·double_bounce → skipped에 사유 기록(URBAN0 가운데 줄 등). block 실행과 pulse 실행의 격자·장면이 다름 → EvaluationError(metric="block_update")
- Linked REQs: REQ-010, REQ-012, REQ-020, REQ-021, REQ-022, REQ-014 ~ REQ-019(P1-3 지표·예측, 2026-12-05), REQ-026 ~ REQ-030(P1-2 독립 기준식·편파 지표, 2026-12-07), REQ-032 ~ REQ-036(P1-1 독립 기준식·그림자·이중 반사·블록 비교, 2026-12-10), REQ-041(정답 지도와 영상의 대조, 2026-12-14), REQ-044 ~ REQ-048(체적·RVoG·수면·그림자 구역·식생 대조 독립 기준식, 2026-12-17), REQ-050 ~ REQ-055(P2-1 측지·지향·도플러·난류·곡률 독립 기준식, 2026-12-18), REQ-057 ~ REQ-060(P2-2 대기 독립 기준식·영상 효과 예측·근사 예산, 2026-12-20)

---

## IF-09 — 실행 조정 (공개 API)
- IF-ID: IF-09
- Title: config 한 건을 받아 IF-01~IF-07(선택적으로 IF-08)을 순서대로 실행하고, 난수·백엔드·실행 추적·성능 계측을 관리한다
- Producer: 모의 환경(상위 모의 모델 또는 운용자 스크립트)
- Consumer: 모의 환경(RunResult), 시험·벤치마크
- Input Contract:
    config: dict 또는 파일 경로 (IF-01 입력과 같음)
    state_vectors: StateVectors | None (IF-02 입력과 같음)
    output_dir: Path
    options: {backend ∈ {auto, cpu, gpu}, gpu_fallback ∈ {allow, forbid}, evaluate: bool, profile: bool}
- Output Contract:
    result: RunResult (bundle, input_hash, backend_used, warnings, metrics_path?, benchmark_path?)
    benchmark.json (run_benchmark): 단계별 시간 s(raw·압축·BP·보정, profile=true일 때), 피크 메모리 B, backend_used, 반복 횟수, warmup 여부, HW 사양 — REQ-024 계측
    benchmark.json 선택 필드(2026-12-03 추가): total_wall_all_s·total_wall_median_s(run_scenario 실행별 벽시계 시간 s), time_limit {limit_s, total_wall_median_s, within_limit}(상한을 주지 않으면 limit_s·within_limit = null), peak_process_rss_b(프로세스 피크 working set B)
    p1_raytracing_urban0.json(run_raytracing_benchmark, 2026-12-10): backend, 측정 환경(CPU 모델·코어 수, GPU 모델, 라이브러리 버전), BVH 구축 s, 차수별 광선 수, 등가 산란체 수, 단계별 시간 s(장면·가시성·경로·합성·결상), 최대 호스트·GPU 메모리 B, 경고, 기본 블록 대 더 잘게 나눈 블록의 차 에너지 dB(pulse 실행은 메모리 8 GB를 넘어 대신함) — REQ-036 기록
- Constraints:
    같은 config·seed·CPU 백엔드 → raw·slc 비트 단위 동일. 같은 장치·드라이버의 GPU 2회 실행 → raw·slc 비트 단위 동일(비결정적 누적 금지). GPU 결과는 CPU 대비 slc 상대오차 ≤ 1e-4(GPU와 CPU 사이 비트 동일은 요구하지 않음).
    gpu_fallback=allow이면 GPU 실패 시 CPU로 재실행하고 backend_used="cpu"와 GPU_FALLBACK 경고를 남깁니다. forbid이면 BackendError입니다.
    실행 추적은 호출된 모듈 id를 모두 기록하고, truth 모드에서 금지 함수(밝기→RCS, R^n 정규화 이득, 영상 영역 곱셈 스페클)가 새 코어에 존재하지 않음을 시험이 확인할 수 있게 합니다.
    벤치마크는 warmup 1회 + 반복 ≥ 5회, 중앙값 보고. 작업자 수(processing.workers) sweep별 단계 시간·피크 메모리(모든 작업자 합)·raw sha256과 비용 모델(ns/쌍, ms/펄스, 확장 효율)을 기록합니다. 시간 상한은 실행별 run_scenario 벽시계 시간(산출물 쓰기 포함)의 중앙값으로 판정합니다. 기준 장면(Q-06, scenarios.q06_reference_config) 상한은 CPU 작업자 8 ≤ 1800 s, GPU ≤ 30 s입니다. 시간 판정 실행은 profile=false(tracemalloc 없음)로 하고, 이때 메모리 판정은 프로세스 피크 working set ≤ 예산입니다.
    P1-3(2026-12-05): 난수 스트림은 공통 규약대로 scene.seed·run.seed·scene.epoch.seed에서 만듭니다(인자가 없으면 P0 경로 그대로). 촬영 쌍은 run_scenario를 두 번 호출하고 IF-08 evaluate_pair로 평가하며, 쌍 전용 공개 API는 두지 않습니다. 텍스처·미세 군집·변위는 모두 IF-03의 부산란체에서 만들므로 영상 영역 곱셈 스페클 금지 검사(REQ-025)가 그대로 적용됩니다.
    P1-2(2026-12-07): polarization이 있으면 pol 스트림과 채널별 noise 스트림을 공통 규약대로 만듭니다. 네 채널은 run_scenario를 채널마다 호출하고 IF-08 evaluate_polarimetric_set으로 평가합니다. 편파 전용 공개 API는 두지 않고, 채널별 config는 시나리오 도우미(`scenarios.polarimetric_channel_configs`)가 만듭니다.
    P1-1(2026-12-10): 메시 표적이 있으면 IF-03 다음, IF-04 전에 IF-10을 부르고 TracedScene.scatterers를 IF-04에, summary를 IF-07에 넘깁니다. IF-08에는 IF-03의 Scatterers를 넘깁니다. 메시 표적이 없으면 IF-10을 부르지 않습니다(회귀 비트 동일). input_hash = SHA-256(config_hash ‖ state_vectors 바이트 ‖ 메시 파일 sha256(표적 순서))이고, 메시 파일이 없으면 기존 정의와 같습니다(P11-D4). profile 단계에 bvh·visibility·chains·mixed를 더하고, GPU 단계는 최대 장치 메모리도 기록합니다. URBAN0 성능 기록은 `run_raytracing_benchmark`가 하고, 기준 장면 config는 시나리오 도우미(`scenarios.box0_config` 등)가 만듭니다. 블록 크기 비교(REQ-035)는 run_scenario를 block_deg마다 부른 뒤 IF-08 evaluate_block_update로 하고, 전용 공개 API는 두지 않습니다.
    P1-4(2026-12-14): output.products에 truth_maps가 있으면 IF-05 다음에 IF-12를 CPU에서 부르고(BPGrid, 처리 개구 중심 펄스 위치, GeoScene) 결과를 IF-07에 넘깁니다. 백엔드와 무관하게 같은 지도가 나옵니다. input_hash = SHA-256(config_hash ‖ state_vectors 바이트 ‖ 메시 파일 sha256 ‖ geo 파일 sha256(DEM, 건물, 표적 순서))이고, geo 표적이 없으면 기존 정의와 같습니다. profile 단계에 geo(IF-11)와 truth_maps(IF-12)를 더합니다. 성능 기록 p1_geo_georeg0.json은 UF-09-08과 같은 백엔드별 별도 프로세스 방식으로 남깁니다(REQ-042).
    P1-5(2026-12-17): 체적 행이 있으면 volume 스트림을 공통 규약대로 만듭니다(UF-09-01). input_hash에 land_cover 파일 sha256(분류, 수관 높이, 표적 순서)을 더하고, 없으면 기존 정의와 같습니다. profile 단계에 land_cover(IF-11 판독·조회)와 volume(IF-03 체적 행)을 더합니다. 성능 기록 p1_volume_georeg0.json은 UF-09-08과 같은 백엔드별 별도 프로세스 방식으로 남깁니다. 회귀 기록(P0 5종, P1-2 6종, P1-1 5종, P1-4 GEOREG0의 SLC·σ⁰·정답 지도 다섯 sha256)은 P1-5 코드 변경 전에 CPU로 남깁니다(REQ-049).
    P2-1(2026-12-18): turbulence가 있으면 turbulence 스트림을 공통 규약대로 만들고(UF-09-01), IF-01에 그 스트림 함수를 넘깁니다. 비행 계획은 config에 있으므로 config_hash에 들어가고, input_hash 정의는 그대로입니다(외부 npz 바이트는 지금처럼 state_vectors 바이트로 들어감). profile 단계에 trajectory(생성·변환·보간)와 attitude(자세 보간·축·빔 중심)를 더합니다. 성능 기록 reports/performance/p2_platform.json은 UF-09-08과 같은 백엔드별 별도 프로세스 방식으로 남깁니다. 회귀 기록은 P1-5 회귀 16종, GEOREG0(max_order 1), FOREST0, WATER0, REQ-013 외부 곡선 궤적 장면, REQ-015 부개구 장면의 해시이고, P2-1 코드 변경 전에 기록합니다(REQ-056).
    P2-2(2026-12-20): 새 난수 스트림은 없습니다. 대기 블록이 있으면 DerivedQuantities.atmosphere를 IF-04·IF-05·IF-06·IF-07에 넘기고, 보상 키는 IF-05·IF-06만 읽습니다. profile 단계에 atmosphere(모델 생성과 기여·BP·K_g의 대기 항 계산)를 더합니다. 성능 기록 reports/performance/p2_atmosphere.json은 UF-09-08과 같은 백엔드별 별도 프로세스 방식으로 남깁니다(장면, backend, 측정 환경, 단계별 시간 s(대기 경로 계산·합성·결상·보정), 최대 호스트·GPU 메모리 B). 회귀 기록은 REQ-056 회귀 장면 전부와 ATT0, CRAB0, TURB0A, CURV0의 raw·SLC·σ⁰ sha256과 GEOREG0 정답 지도 다섯의 sha256이고, P2-2 코드 변경 전에 CPU로 남깁니다(REQ-061). input_hash 정의는 그대로입니다.
- Failure Modes:
    - 하위 IF의 RadarSimError → 그대로 전파(재포장하지 않음), 그때까지 쓰인 부분 산출물은 삭제
    - backend=gpu인데 GPU 없음, gpu_fallback=forbid → BackendError(requested="gpu")
    - 예상하지 못한 예외 → RadarSimError(code="internal")로 감싸 원인 예외를 연결
- Linked REQs: REQ-004, REQ-023, REQ-024, REQ-025, REQ-017, REQ-018(난수 스트림, 2026-12-05), REQ-028(채널 스트림, 2026-12-07), REQ-031(회귀·input_hash), REQ-036(URBAN0 기록·CPU/GPU 등가, 2026-12-10), REQ-037(input_hash·회귀), REQ-040, REQ-042(IF-12 호출·GEOREG0 기록, 2026-12-14), REQ-048, REQ-049(volume 스트림·input_hash·회귀·성능 기록, 2026-12-17), REQ-052, REQ-056(turbulence 스트림·회귀·성능 기록, 2026-12-18), REQ-061(P2-2 회귀·성능 기록, 2026-12-20)

---

## IF-10 — 메시 가시성과 다중 반사 경로 (레이트레이싱, 2026-12-10)
- IF-ID: IF-10
- Title: 블록(또는 펄스)별 레이더 위치에서 메시로 산란체의 그림자를 판정하고, 재질 면의 결맞음 정반사 사슬과 혼합 경로를 등가 산란체로 만들어 합성 입력에 더한다
- Producer: IF-01(raytracing 설정, raytracing_block_deg), IF-02(PlatformState), IF-03(Scatterers·SceneMesh·MaterialRecord, 산란 계수 도우미), IF-09(backend, memory_budget_gb, workers)
- Consumer: IF-04(Illumination·등가 산란체를 더한 Scatterers), IF-07(RaytracingSummary → metadata.raytracing, 경고), IF-08(산출물을 통해서만)
- Input Contract:
    validated_config: ValidatedConfig (raytracing {max_order ∈ {1, 2, 3}, shadow bool, update ∈ {block, pulse}, ray_spacing_lambda ∈ (0, 2]}, derived.raytracing_block_deg float64 deg ∈ (0, Ψ] | None, radar.polarization | None, f_c Hz, grid 중심 m, processing.memory_budget_gb, processing.workers)
    platform_state: PlatformState (K 펄스)
    scatterers: Scatterers (N ≥ 0, tri_id int32 [N])
    scene_mesh: SceneMesh (T ≥ 1)
    backend: BackendHandle
- Output Contract:
    traced: TracedScene — scatterers(앞 N행은 입력과 바이트 동일, 뒤 M행은 등가 산란체, illumination·n_base = N 채움), blocks: BlockPlan, equivalents: EquivalentScatterers (M ≥ 0), summary: RaytracingSummary
    warnings: MESH_FACE_GRAZING(face_id, 블록 비율)
- Constraints:
    블록(REQ-035, P11-D9): 펄스 k의 각도 ψ_k는 영상 격자 중심에서 펄스 위치로의 시선이 정지 도플러 면과 이루는 각(UF-05-05 부호)입니다. 누적 각 a_k = Σ_{j≤k} |ψ_j − ψ_{j−1}|로 block_of_pulse = ⌊a_k / block_deg⌋를 정하고(마지막 블록은 남은 펄스), 블록 중심 펄스는 블록 펄스 번호의 가운데 값입니다. update = pulse는 펄스마다 블록 하나이고 같은 판정 함수를 씁니다.
    가시성(REQ-032, P1-A18): 출발점은 tri_id ≥ 0이면 p + 1e-6 m·n̂, tri_id = −1이면 p + 1e-6 m·û입니다. 블록 중심 레이더 위치까지의 선분이 자기 삼각형(과 점이 속한 평면 면, P11-D15)이 아닌 삼각형과 1e-6 m < t < |R − p|에서 만나면 0입니다. 교차는 watertight 판정(Woop 2013)이라 공유 모서리 틈으로 빠지지 않습니다. 모서리 위 교차는 두 삼각형이 모두 보고할 수 있지만 any 판정 결과는 같고, closest는 작은 삼각형 번호를 씁니다. shadow = false면 이 판정만 끄고 모두 1입니다. 메시 rough scattering 면에서 θ_loc가 모델 상한 70°를 넘는 블록은 shadow와 무관하게 0이고 MESH_FACE_GRAZING에 남깁니다(P11-D6). 등지는 면(P1-3) 규칙은 IF-04의 패턴이 그대로 맡습니다.
    결맞음 사슬(REQ-033): 블록 중심 레이더 위치에서 reflector 삼각형 쪽으로 간격 ray_spacing_lambda·λ의 광선관을 쏩니다. 광선관을 정반사로 따라가며 면마다 Γ(P1-A21)를 곱하고, 상호작용점마다 레이더 방향 PO 기여를 등가 산란체 하나(p_eq = R_c + (L_tot/2)·unit((p₁ + p_m)/2 − R_c), P1-A20, P11-D12)로 냅니다. L_tot은 추적한 실제 전체 경로 길이입니다. 한 블록에서 p_eq가 같은 칸(0.4·min(c/2B, λ/2Ψ))에 드는 관은 블록 중심 위상을 맞춰 한 행으로 합칩니다(P11-D13). rough 면의 m = 1 PO는 내지 않습니다(P1-A28). sigma0_db 면에 닿으면 반사하지 않고 멈춥니다. 레이더로 가는 다리가 막히면 그 기여는 없고, m이 max_order에 이르면 멈춥니다. 광선관 발사는 결과를 바꾸지 않는 범위에서만 줄입니다(smooth 면은 전부, rough reflector는 정반사 방향으로 다른 삼각형이 보이는 영역만).
    혼합 경로(REQ-034): 앞 N행 중 면 부산란체 s마다 reflector 면 법선별로 û를 거울 반사한 방향의 광선으로 반사면을 찾고, 두 다리가 막히지 않으면 2차 2Γ·a_s, 3차 Γ²·a_s 등가 산란체를 냅니다(P1-A23). a_s는 SPM 면이면 쌍정 SPM(IF-03 도우미), Oh·sigma0_db 면이면 들어오는 다리 θ_loc의 단상 값입니다(P1-A22). 부산란체의 φ·φ′·φ″와 σ는 단일 산란과 같은 값을 씁니다. 블록 안의 진폭은 블록 중심 값입니다. update = pulse에서는 경로 성립을 펄스마다 보되, 진폭은 0.1° 묶음의 중심 값을 씁니다(P11-D14). 경로 다리의 막힘 검사는 shadow 값과 무관하게 항상 합니다(P11-D6).
    등가 산란체 진폭은 실행 채널(radar.polarization)의 복소 산란 진폭이고 BSA 기준을 씁니다(P1-2). polarization이 없는 config(max_order 1이고 smooth 면 없음)는 등가 산란체가 0개입니다.
    엔진(Q-32, P11-D10): BVH는 호스트에서 결정적으로 한 번 만들고 두 백엔드가 같은 트리를 순회합니다. CPU는 NumPy, GPU는 CuPy 커널이고 같은 식·같은 판정 순서를 씁니다. 새 패키지는 쓰지 않습니다.
    결정성: 같은 입력·백엔드면 출력 바이트가 같습니다. 등가 산란체 순서는 (블록, 종류, 광선관 또는 부산란체 번호, 차수)입니다. GPU 결과 압축은 접두합 순서로 하고 원자적 추가 순서에 기대지 않습니다. CPU 작업자 수와 결과는 무관합니다.
    메모리: 광선과 (산란체, 블록) 쌍은 memory_budget_gb 안의 묶음으로 처리하고, 가시성은 비트로 저장합니다(N·B/8 바이트, P11-D3). 메모리 때문에 config를 거부하지 않습니다(REQ-036).
    CPU/GPU 등가(REQ-036): 가시성이 다른 (산란체, 블록) 쌍 비율 ≤ 1e-4, 등가 산란체 수 상대 차 ≤ 1e-4, 최종 slc 상대오차 ≤ 1e-4입니다.
    P1-5(2026-12-17, Q-54): 체적 행(Scatterers.volume_rows)은 단일 산란 가시성 판정을 받습니다(tri_id = −1 규칙: 출발점 p + 1e-6 m·û, 속한 면 없음). 혼합 경로 후보에서는 빼고, 체적 행은 메시가 아니므로 다른 경로를 가리지 않습니다. 수관 감쇠(CanopyRows)는 등가 산란체 진폭에 곱하지 않습니다. 그래서 체적 표적을 같은 id·꼭짓점·ground의 다각형 표적으로 바꾼 config와 EquivalentScatterers가 비트 동일합니다(REQ-047).
- Failure Modes:
    - 비유한 교차 거리·진폭·p_eq → RaytracingError(block_index)
    - GPU 커널 실패 → IF-04와 같은 백엔드 정책(조용한 폴백 없음)
    - scene_mesh 없이 호출(IF-09가 부르지 않으므로 내부 불변식 위반) → RaytracingError(block_index=None)
- Linked REQs: REQ-032, REQ-033, REQ-034, REQ-035, REQ-036, REQ-047(체적 행의 가림과 경로 불변, 2026-12-17)


## IF-11 — 지리 자료 → 장면 메시 표적 (2026-12-14)
- IF-ID: IF-11
- Title: GeoTIFF DEM과 GeoPackage 건물 윤곽을 읽고 frame에 접하는 국부 ENU로 옮겨, 지형 메시와 LOD1 건물(높이 출처 포함)로 된 GeoScene을 만든다
- Producer: IF-01(정규화한 geo 표적, frame.lat0_deg·lon0_deg·h0_m, config 파일 폴더)
- Consumer: IF-01(DerivedQuantities.geo_scene, 장면 경계), IF-02(실궤적 재판정), IF-03(펼친 표적), IF-07(scene_geo 기록), IF-12(정답 지도 기하), IF-09(input_hash용 sha256)
- Input Contract:
    geo: dict, 정규화한 geo 표적 {id, dem {file}, buildings {file, table | None}, region {center_lat_deg ∈ [−80, 84], center_lon_deg ∈ [−180, 180], size_m [w > 0, h > 0]}, ground·walls·roof: surface(REQ-031), height_rule {floor_m > 0 (기본 2.8), default_levels {str: int ≥ 1}(기본 house 2, apartments 15, other 3)}}
    frame: EnuFrame(lat0_deg, lon0_deg, h0_m)
    base_dir: Path | None(상대 경로 기준)
- Output Contract:
    geo_scene: GeoScene(공통 데이터형)
- Constraints:
    읽기(REQ-037, Q-40): GeoTIFF는 PIL로 단일 밴드 float32와 ModelTiepoint·ModelPixelScale·GeoKeyDirectory 태그를 읽습니다(회전 항 ModelTransformation은 거부). GeoPackage는 sqlite3로 gpkg_contents·gpkg_spatial_ref_sys와 GPKG 바이너리 머리 + WKB(Polygon·MultiPolygon, 2D)를 직접 해석합니다. 새 패키지를 쓰지 않습니다.
    좌표: UTM ↔ 측지는 Krüger 6차 급수(Karney 2011), 측지 → ECEF → ENU는 IF-06과 같은 정확 변환(WGS84)입니다. DEM 정표고를 타원체 높이로 씁니다(P1-A31).
    지형(REQ-038): region 사각형이나 포함 건물 윤곽과 겹치는 DEM 셀의 네 정점을 ENU로 옮기고, 대각선 (i, j)–(i+1, j+1)로 삼각형 둘을 만듭니다. 그런 셀에 nodata가 있으면 ConfigError(out_of_range, detail에 셀).
    건물(REQ-039): 윤곽 중심(바깥 고리를 ENU로 옮겨 정리한 뒤의 넓이 중심, 자기 교차 고리는 꼭짓점 평균. 3-Gate 2026-12-16)이 region 안인 행만 다룹니다. 조각마다 바깥 고리를 정리(닫는 꼭짓점·1 cm 미만 간격 제거, 반시계)하고, 자기 교차·꼭짓점 부족·DEM 밖 꼭짓점·다른 도형형은 빼고 reason을 남깁니다. 높이 규칙은 REQ-039, base_z_m = 윤곽 변 위 지형 최솟값(지형 삼각형 모서리 교점 포함), roof_z_m = max(중심 지형, base_z_m) + 규칙 높이입니다.
    결정성: 같은 파일·config면 GeoScene이 비트 동일합니다. 궤적·seed와 무관합니다.
    P1-5 토지 피복(2026-12-17, REQ-043): land_cover가 있으면 분류 파일과 수관 높이 파일을 PIL로 읽습니다(단일 밴드 uint8, EPSG 4326, 회전 없음, ModelTiepoint·ModelPixelScale). 두 파일의 원점·화소 크기·행열 수가 다르면 conflicting_fields, 영역(사각형을 측지로 옮긴 범위)을 다 덮지 못하면 out_of_range입니다. 영역 안 분류별 화소 수(화소 중심을 frame ENU로 옮겨 region 사각형 안)를 세고, 그 코드가 모두 분류표에 있는지 봅니다(없으면 missing_required, detail에 코드). 조회 함수는 ENU 점을 측지로 옮겨 든 화소의 코드를 돌려주고, canopy_codes 분류이면 수관 높이(nodata 255나 min_height_m 미만이면 분류 기본값, 60 m 초과는 60 m로 자름)와 출처(data, default, clipped)를 돌려줍니다. 영역 안 지면 부산란체 위치에 nodata(0) 분류가 있으면 out_of_range입니다.
- Failure Modes:
    - 파일 없음·읽기 실패 → ConfigError(source_unreadable); 형식·밴드·회전 변환 → ConfigError(unsupported_format); CRS → ConfigError(unsupported_crs); region이 DEM 밖·nodata 셀·frame에서 5 km 밖 → ConfigError(out_of_range); features 표가 여럿인데 table 없음 → ConfigError(missing_required)
    - 건물 단위의 문제(도형형, 윤곽, DEM 밖) → 오류가 아니라 BuildingRecord.reason
- Linked REQs: REQ-037, REQ-038, REQ-039, REQ-043(토지 피복 판독·조회, 2026-12-17)

---

## IF-12 — 장면 정답 지도 (2026-12-14)
- IF-ID: IF-12
- Title: GeoScene의 지형 메시·건물 각기둥과 직선 궤적선으로, SLC 격자의 지형 높이·건물·그림자·layover·재질 정답 지도를 모의 사슬과 독립적으로 계산한다
- Producer: IF-11(GeoScene), IF-05(BPGrid), IF-02(PlatformState), IF-01(처리 개구)
- Consumer: IF-07(산출물 truth_maps, metadata.truth_maps), IF-08(truth_consistency)
- Input Contract:
    geo_scene: GeoScene
    grid: BPGrid (x_m [Nx], y_m [Ny], z_m 스칼라)
    track_origin_m: float64 [3] m(처리 개구 중심 펄스 위치), track_dir: float64 [3] 단위벡터(그 펄스의 속도 방향을 수평으로 투영, P1-A35). 둘이 직선 궤적선을 정함
- Output Contract:
    truth: TruthMaps(공통 데이터형)
- Constraints:
    화소에 결상되는 점(REQ-040): 화소 중심(x_p, y_p, grid.z_m)의 영 도플러면(track_dir에 수직이고 화소 중심을 지나는 면)에서, 궤적선까지 거리가 화소 중심과 같은(r_p) 점입니다. 가림·향함은 그 점의 영 도플러 레이더 위치(궤적선과 그 면의 교점)에서 판정합니다. 지형점은 그 원호와 지형 면의 교점이고, 여럿이면 높이가 가장 큰 점을 지도에 쓰고 terrain_foldover_pixels를 셉니다.
    그림자: 윤곽 밖 지형점에서 레이더까지의 선분이 건물 각기둥(윤곽 × [base_z, roof_z])이나 다른 지형 삼각형과 만나면 1입니다. 윤곽 안 지형점은 building에만 나타냅니다.
    layover: 레이더를 향하는(n̂·û > 0) 벽·지붕 면 위 점을 한 걸음이 영상에서 0.5 화소 이하가 되는 간격으로 표본화해(구현 개정 2026-12-16 3-Gate), 다른 건물 각기둥·지형에 가리지 않은 점이 결상되는 화소를 1로 둡니다. material은 지붕 > 벽 > 지면 우선입니다.
    독립성: IF-10과 IF-03의 산란 경로를 import하지 않고, 기하 판정(선분-각기둥, 원호-지형)을 이 IF 안에서 구현합니다. CPU NumPy로 계산하고 결과는 백엔드와 무관합니다.
    지도는 GeoScene의 지형·건물만 다룹니다. 같은 장면의 다른 표적(점, 면, building·mesh)은 지도에 넣지 않고 metadata.truth_maps에 그 사실을 적습니다.
    P1-5(2026-12-17, REQ-048): GeoScene.land_cover가 있으면 지형 점(위 원호-지형 교점)마다 IF-11 조회로 분류를 구해 volume이면 material 4, water면 5를 둡니다(지붕·벽이 있는 화소는 그대로, 우선순위 지붕 > 벽 > 식생·물 > 지면). 같은 지형 점의 h_v를 canopy_height_m에, 분류 코드를 land_cover_code에 씁니다(식생 밖 h_v 0, 지붕·벽·지형 점 없음 코드 0). 조회는 IF-11의 순수 함수만 쓰고 IF-03을 import하지 않습니다. 체적 표적(다각형)은 다른 표적처럼 지도에 넣지 않습니다.
    P2-1(2026-12-18): flight_plan이면 track_dir은 개구 중심 펄스의 순간 속도가 아니라 PlatformState.aperture_ref(u_ref)의 수평 방향입니다(난류 속도 흔들림 제외). 자세 지향(attitude.antenna ≠ velocity)과 truth_maps는 IF-01이 거부합니다(영 도플러 기하라 스퀸트에서 위치가 어긋남, P2-3로 미룸).
- Failure Modes:
    - 비유한 레이더 위치·격자 → TruthMapError(map="geometry")
    - geo_scene 없이 호출(IF-01이 막으므로 내부 불변식 위반) → TruthMapError(map="input")
- Linked REQs: REQ-040, REQ-041, REQ-048(식생·물 재질과 수관 높이 지도, 2026-12-17), REQ-051(flight_plan 궤적 방향, 2026-12-18)

---

## REQ→IF Coverage Matrix

| REQ ID | IF Coverage | Status |
|--------|-------------|--------|
| REQ-001 | IF-01, IF-02 | ✅ Covered |
| REQ-002 | IF-04 | ✅ Covered |
| REQ-003 | IF-04 | ✅ Covered |
| REQ-004 | IF-04, IF-09 | ✅ Covered |
| REQ-005 | IF-05 | ✅ Covered |
| REQ-006 | IF-05 | ✅ Covered |
| REQ-007 | IF-06 | ✅ Covered |
| REQ-008 | IF-03, IF-04 | ✅ Covered |
| REQ-009 | IF-03 | ✅ Covered |
| REQ-010 | IF-01, IF-04, IF-05, IF-08 | ✅ Covered |
| REQ-011 | IF-07 | ✅ Covered |
| REQ-012 | IF-08 | ✅ Covered |
| REQ-013 | IF-02 | ✅ Covered |
| REQ-014 | IF-01, IF-03, IF-04, IF-08 | ✅ Covered (2026-12-05) |
| REQ-015 | IF-01, IF-05, IF-07, IF-08 | ✅ Covered (2026-12-05) |
| REQ-016 | IF-01, IF-03, IF-08 | ✅ Covered (2026-12-05) |
| REQ-017 | IF-01, IF-03, IF-07, IF-08, IF-09 | ✅ Covered (2026-12-05) |
| REQ-018 | IF-01, IF-03, IF-07, IF-08, IF-09 | ✅ Covered (2026-12-05) |
| REQ-019 | IF-01, IF-03, IF-05, IF-08 | ✅ Covered (2026-12-05) |
| REQ-020 | IF-05, IF-08 | ✅ Covered |
| REQ-021 | IF-06, IF-08 | ✅ Covered |
| REQ-022 | IF-04, IF-06, IF-08 | ✅ Covered |
| REQ-023 | IF-04, IF-05, IF-07, IF-09 | ✅ Covered |
| REQ-024 | IF-04, IF-09 | ✅ Covered (병렬 raw 합성은 IF-04, 계측과 기준 장면 시간 상한은 IF-09) |
| REQ-025 | IF-01, IF-09 | ✅ Covered |
| REQ-026 | IF-01, IF-03, IF-07, IF-08 | ✅ Covered (2026-12-07) |
| REQ-027 | IF-01, IF-02, IF-03, IF-04, IF-08 | ✅ Covered (2026-12-07) |
| REQ-028 | IF-01, IF-03, IF-04, IF-07, IF-08, IF-09 | ✅ Covered (2026-12-07) |
| REQ-029 | IF-01, IF-03, IF-08 | ✅ Covered (2026-12-07) |
| REQ-030 | IF-03, IF-04, IF-08 | ✅ Covered (2026-12-07) |
| REQ-031 | IF-01, IF-02, IF-03, IF-07, IF-09 | ✅ Covered (2026-12-10) |
| REQ-032 | IF-03, IF-04, IF-08, IF-10 | ✅ Covered (2026-12-10) |
| REQ-033 | IF-01, IF-03, IF-04, IF-08, IF-10 | ✅ Covered (2026-12-10) |
| REQ-034 | IF-01, IF-03, IF-04, IF-08, IF-10 | ✅ Covered (2026-12-10) |
| REQ-035 | IF-01, IF-07, IF-08, IF-09, IF-10 | ✅ Covered (2026-12-10) |
| REQ-036 | IF-04, IF-08, IF-09, IF-10 | ✅ Covered (2026-12-10) |
| REQ-037 | IF-01, IF-07, IF-09, IF-11 | ✅ Covered (2026-12-14) |
| REQ-038 | IF-01, IF-02, IF-03, IF-11 | ✅ Covered (2026-12-14) |
| REQ-039 | IF-01, IF-02, IF-03, IF-07, IF-11 | ✅ Covered (2026-12-14) |
| REQ-040 | IF-01, IF-07, IF-09, IF-12 | ✅ Covered (2026-12-14) |
| REQ-041 | IF-08, IF-12, IF-10(기존 경로) | ✅ Covered (2026-12-14) |
| REQ-042 | IF-09 | ✅ Covered (2026-12-14) |
| REQ-043 | IF-01, IF-03, IF-07, IF-09, IF-11 | ✅ Covered (2026-12-17) |
| REQ-044 | IF-01, IF-03, IF-04, IF-08 | ✅ Covered (2026-12-17) |
| REQ-045 | IF-03, IF-04, IF-08, IF-09 | ✅ Covered (2026-12-17) |
| REQ-046 | IF-01, IF-02, IF-03, IF-04, IF-08 | ✅ Covered (2026-12-17) |
| REQ-047 | IF-01, IF-03, IF-04, IF-08, IF-10 | ✅ Covered (2026-12-17) |
| REQ-048 | IF-07, IF-08, IF-09, IF-11, IF-12 | ✅ Covered (2026-12-17) |
| REQ-049 | IF-04, IF-09 | ✅ Covered (2026-12-17) |
| REQ-050 | IF-01, IF-02, IF-07, IF-08 | ✅ Covered (2026-12-18) |
| REQ-051 | IF-01, IF-02, IF-07, IF-08, IF-12 | ✅ Covered (2026-12-18) |
| REQ-052 | IF-01, IF-02, IF-07, IF-08, IF-09 | ✅ Covered (2026-12-18) |
| REQ-053 | IF-01, IF-02, IF-04, IF-05, IF-06, IF-07, IF-08 | ✅ Covered (2026-12-18, 부개구 포함) |
| REQ-054 | IF-01, IF-03, IF-05, IF-06, IF-07, IF-08 | ✅ Covered (2026-12-18) |
| REQ-055 | IF-02, IF-05, IF-07, IF-08 | ✅ Covered (2026-12-18) |
| REQ-056 | IF-04, IF-09 | ✅ Covered (2026-12-18) |
| REQ-057 | IF-01, IF-04, IF-07, IF-08 | ✅ Covered (2026-12-20) |
| REQ-058 | IF-01, IF-04, IF-07, IF-08 | ✅ Covered (2026-12-20) |
| REQ-059 | IF-05, IF-06, IF-07, IF-08 | ✅ Covered (2026-12-20) |
| REQ-060 | IF-05, IF-08 | ✅ Covered (2026-12-20, UF-05-09·UF-08-04 화소 환산 수정 포함) |
| REQ-061 | IF-04, IF-05, IF-06, IF-09 | ✅ Covered (2026-12-20) |

**IF→REQ 역방향:** 모든 IF가 REQ를 하나 이상 가집니다(ORPHAN 없음).
**책임 중복 검사:** IF-04(신호 생성)와 IF-05(신호 처리)는 지연 모델 함수 하나를 공유하지만 책임은 다릅니다. IF-06(사슬 내 보정)과 IF-08(사슬 밖 검증)은 레이더 방정식을 각각 독립 구현합니다. 이 중복은 REQ-021의 독립 예측 요건 때문에 의도한 것입니다. P1-1(2026-12-10): IF-10(사슬 안 경로 계산)과 IF-08(사슬 밖 예측)은 결맞음 반사·쌍정 SPM·그림자 기하를 각각 구현합니다. 같은 이유의 의도한 중복입니다. IF-10은 IF-03의 산란 계수 도우미를 부르고, IF-08은 부르지 않습니다. P1-4(2026-12-14): IF-12(정답 지도)와 IF-10(모의 사슬의 가림)은 선분-기하 교차를 각각 구현합니다. 정답이 사슬과 독립이어야 모의 영상을 판정할 수 있으므로(REQ-040) 의도한 중복입니다. IF-11의 좌표 변환은 IF-06과 같은 ECEF·ENU 식을 공유하고, UTM 변환만 새로 둡니다. P1-5(2026-12-17): IF-03(사슬 안 체적·Bragg·감쇠)과 IF-08(사슬 밖 예측)은 체적식·Elfouhaily 스펙트럼을 각각 구현합니다. 같은 이유의 의도한 중복입니다. IF-12는 IF-11의 토지 피복 조회 함수를 공유합니다(자료 판독이지 모의 경로가 아니므로 정답의 독립성을 해치지 않음).

---

## 검토 이력

### 2026-11-28 — IF 1차 검토

**고친 결함**

| # | 위치 | 문제 | 수정 |
|---|---|---|---|
| R-01 | IF-08 직접 BP 기준 | 산란체에서 해석 sinc 압축 응답으로 기준 영상을 만들면, LFM Fresnel 리플과 윈도우 효과 때문에 기준 자체가 −40 dB 판정을 만족하지 못할 수 있음 | 기준 입력을 산출된 raw로 바꾸고, 연속 지연에서 압축 스펙트럼의 역 DFT를 직접 합산(무한 업샘플과 동등) |
| R-02 | IF-04 exact 지연 모델 | 왕복 중 이동만 있고 REQ-022가 요구한 펄스 내 이동이 없었음 | 지연 함수가 τ0와 τ̇를 반환, 에코는 s(t − τ(t))로 평가, BP는 거리-도플러 결합 이동 보상 |
| R-03 | IF-04 UF-04-03~08 | `[k, N]` 중간 배열(N = 10⁷이면 R만 펄스당 80 MB, los는 240 MB)을 전제함 | 산란체 청크(≤ 2²⁰) 처리, GPU는 융합 커널 + CPU 기준 등가시험으로 명시 |
| R-04 | IF-04 fast 모드 | rc 영역 잡음 생성 규칙이 없어 fast 모드 NESZ가 정의되지 않음 | 백색 잡음을 \|S(f)·W(f)\|로 정형, noise_gain 기록, fast/truth NESZ 차이 보고 |
| R-05 | IF-01·IF-02 수신창 | 수신창을 장면 외곽만으로 정함. 격자가 장면보다 넓거나 외부 궤적의 고도·거리가 바뀌면 창 밖으로 벗어남 | 장면 ∪ 격자 기준으로 창 결정, 외부 궤적은 모든 펄스에서 재검사(scene_outside_window) |
| R-06 | IF-09 재현성 식별자 | 외부 상태벡터가 config_hash에 들어가지 않아 같은 해시가 다른 입력을 가리킬 수 있음 | input_hash = SHA-256(config_hash ‖ state_vectors) 추가 |
| R-07 | IF-06 지리좌표 | 화소별 lat/lon/h float64는 8192² 영상에서 1.6 GB | 32 화소 간격 결합점 + 정확 변환 함수 |
| R-08 | IF-04→IF-07 대용량 배열 | IF-04가 memmap에 쓴 raw를 IF-07이 다시 복사함(수 GB 중복 쓰기) | IF-09 ArrayStore(.partial)에 1회 할당, IF-07은 이름 변경만 함 |
| R-09 | IF-02 안테나 지향 | 속도 벡터 기준 지향이 암묵적 가정이었음 | 가정 A9로 기록 |
| R-10 | IF-01 높이 불일치 | 분포면 z와 격자 z가 다르면 조용히 측위 이동·디포커스가 생김 | GRID_SURFACE_HEIGHT_MISMATCH 경고, DerivedQuantities에 processed_aperture_rad 추가 |

**사용자 결정 (2026-11-28, Q-12·Q-13으로 확정)**

- **D-1 truth 모드 raw 합성 비용.** REQ-002는 지연 평가를 해석식 직접 평가로 정했습니다. 이 경우 비용은 펄스 × 조사 산란체 × N_rep에 비례합니다. 예로 X-band GEOM0(R ≈ 7.1 km, L_a = 1 m 가정), 500 m × 500 m 분포면이면 해상도 셀이 약 0.35 m × 0.5 m라 셀당 10개 기준 약 1.4×10⁷ 부산란체가 됩니다. 산란체당 조사 펄스가 약 550(빔 자국 220 m, PRF 250 Hz), N_rep가 7200(10 µs × 720 MHz)이면 약 5.5×10¹³ 항입니다. 항마다 chirp 위상 sincos가 필요하므로 GPU로 10분 이상, CPU로는 수십 시간 규모입니다. 제안은 두 가지입니다.
  (a) 합성 방식 `synthesis.method ∈ {direct, impulse_fft}`를 둡니다. direct는 기준 경로로 남기고, impulse_fft(대역 제한 분수 지연 커널로 복소 임펄스 배치 → 파형 스펙트럼 곱)는 direct 대비 raw 오차 에너지 ≤ −60 dB를 수락 기준으로 합니다. 비용은 약 100배 줄어듭니다.
  (b) 조사 게이팅을 둡니다. 양방향 안테나 이득이 boresight 대비 `gate_db`(제안 당시 기본 −60 dB, Q-14에서 기본값 없음으로 변경) 미만인 산란체-펄스 쌍은 제외하고, 그 문턱값을 metadata에 기록합니다.
  둘 다 REQ-002·REQ-003 제약을 바꾸는 사항입니다.
- **D-2 raw의 지연 모델.** 현재는 합성과 결상이 같은 지연 모델을 씁니다(기본 stop-and-go). 이렇게 하면 영상은 자기 일관적이지만, 모의 환경에 넘기는 raw 자체에 stop-and-go 근사가 남습니다. 제안: raw 합성은 항상 exact로 합니다(추가 비용은 산란체·펄스당 고정점 반복 2~3회로 작음). 근사 예산에 따른 stop-and-go/exact 선택은 결상(IF-05)에만 둡니다. 이렇게 바꾸면 REQ-003 제약의 "stop-and-go 가정" 문구를 고쳐야 합니다.

**결정 반영 결과:** D-1은 (a)·(b) 모두 반영했습니다. 합성 방식은 `RawSynthesizer` 플러그인 경계 뒤에 두었습니다. 별도 세션에서 연구 중인 비용 절감 방법은 같은 인터페이스로 등록하고, 적합성 시험을 통과하면 기본값으로 바꿀 수 있습니다. D-2도 반영했습니다. raw는 항상 exact 지연으로 합성하고, 지연 모델 선택은 IF-05로 옮겼습니다(REQ-002·003·011·022 개정).

### 2026-11-28 — D-1 연구 결과 반영 (Q-14)

근거: `review_docs/261128_raw_synthesis_acceleration_survey.md`, `review_docs/261128_raw_synthesis_evidence/results.txt`.

| # | 변경 | 이유 |
|---|---|---|
| R-11 | 수신기 대역 필터 H_rx를 IF-04 입력에 추가하고, truth raw를 H_rx를 거친 대역 제한 신호로 정의 | 필터 없는 직접 평가는 대역 밖 chirp 성분이 접혀 raw −36 dB, 대역 내 −51 dB 앨리어싱. 주파수 영역 합성은 대역 제한 수신기 출력으로 수렴 |
| R-12 | 기준 direct = os_factor ≥ 16 과표본 해석 평가 → H_rx → 데시메이션 | 기존 direct를 기준으로 두면 −60 dB 적합성 기준을 어떤 주파수 영역 방식도 통과할 수 없음. os 16에서 차이가 raw −64.5 dB, 대역 내 −75.4 dB |
| R-13 | 적합성 기준에 대역 내(정합필터 후 \|f\| ≤ B/2) ≤ −70 dB 추가 | raw 기준만으로는 대역 밖 처리 차이와 영상에 보이는 오차가 구분되지 않음 |
| R-14 | 조사 게이트 기본값 −60 dB → 없음 | −60 dB 게이트는 raw 에너지 −54 dB를 버림. NUFFT형 방식에서 쌍당 비용이 작아 절감 효과도 작음 |
| R-15 | impulse_fft를 type-1 NUFFT와 같은 계산으로 명시하고 FINUFFT/cuFINUFFT 엔진 선택지 추가 | 실험에서 Gaussian gridding NUFFT 오차 −235 dB, 직접 평가 대비 315~1131배 빠름 |

### 2026-11-28 — Q-14 반영 후 정합성 점검

| # | 위치 | 어긋난 점 | 수정 |
|---|---|---|---|
| R-16 | 공통 데이터형 | WaveformSpec·SynthesisRequest·EchoData에 수신기 필터와 S·H_rx 스펙트럼이 없었음 | `ReceiverFilterSpec`, `spectrum()` 추가, EchoData에 receiver_filter 추가 |
| R-17 | IF-01 | `receiver.filter`와 기본 방식 params(os_factor·engine·nufft_tol 등)의 검증·단위가 없었음 | 통과 대역 ≥ B/2 규칙(receiver_passband_below_band), params 스키마 단위, engine_unavailable 규칙 추가 |
| R-18 | IF-05·IF-04 fast·IF-08 | 정합 기준이 f_s 직접 표본 replica의 FFT라 대역 제한 raw와 맞지 않음(앨리어싱 성분 포함) | 정합 기준·fast 잡음 필터·기준 BP를 conj(S(f)·H_rx(f))로 통일(REQ-005 문구 보강) |
| R-19 | IF-07 | metadata·model_assumptions에 수신기 필터·합성 엔진 항목이 없었음 | metadata·ExecutionTrace flags에 receiver_filter·synthesis_engine 추가(REQ-011 개정) |
| R-20 | 커버리지 검토 | 게이트 기본값 −60 dB, 적합성 기준에 대역 내 −70 dB가 빠짐 | uf_if_coverage_review.md 갱신 |

FINUFFT/cuFINUFFT는 선택 엔진으로만 정의했습니다. 2026-12-05 사용자 승인으로 FINUFFT 2.6.0(CPU)을 설치했고, builtin 엔진과의 일치 시험(−100 dB 이하)이 통과했습니다. cuFINUFFT(GPU)는 설치하지 않았습니다.

### 2026-12-05 — P1-3 IF 설계 (REQ-014 ~ REQ-019)

새 IF 없이 기존 IF에 선택 필드와 새 UF 20개를 더했습니다(`rd/if_decomposition.md` §P1-3 추가). 기존 필드는 바꾸거나 지우지 않았습니다.

**설계 결정**

| # | 결정 | 이유 |
|---|---|---|
| P1-D1 | 부산란체 개수 규칙을 둘로 나눔. P0 형식 면은 P0 규칙을 유지하고, 3D·texture·microstructure 면이나 scene.seed가 있는 config는 궤적과 무관한 slant_cell 규칙(셀 = c/2B · λ/2Ψ)을 씀 | P0 규칙의 셀 면적은 격자 중심 입사각, 곧 궤적에 따라 달라집니다. B⊥ = 110 m면 두 궤적의 입사각이 달라 개수가 달라지고 REQ-017의 "Scatterers 비트 동일"을 어깁니다. P0 규칙을 바꾸면 회귀 해시가 깨집니다. slant_cell 셀은 면 위 실제 셀 면적 이하라서 REQ-014의 "셀당 density개 이상"도 만족합니다(수평면 θ = 45°에서 P0 대비 부산란체 1.41배). |
| P1-D2 | 미세 군집 크기 상한: 분포면은 면 내 성분 ≤ 0.5·min(ρ_r, ρ_az), 점표적은 각 성분 ≤ max(ρ_r, ρ_az)(2026-12-05 Q-22로 0.5·max에서 개정) | REQ-019 수락 1은 점표적 방위 크기 D = 1 m입니다. min 규칙(GEOM0에서 0.125 m)을 점표적에 적용하면 그 시험 config가 거부됩니다. 경계 조건의 "면 내"를 분포면으로 한정하고 점표적 상한을 따로 정했습니다(REQ-019 제약과 assumptions_and_constraints_p1.md 경계 표를 함께 보강). 구현 후 0.5·max는 D·Ψ ≤ λ/4라 D = 1 m가 처리 개구 0.25 빔(예측 약 0.92)에서만 허용되어 "약 0.7"을 시험할 수 없었습니다. 한계를 max(ρ)로 넓혀 처리 개구 0.5 빔에서 판정합니다(Q-22). |
| P1-D3 | 등진 면 비트 동일 시험의 전제: 면을 표적 목록 끝에, 다른 표적의 거리·방위 범위 안에 둠 | 면이 범위를 넓히면 수신창(n_fast)과 펄스 수가 바뀌어 raw shape부터 달라집니다. 목록 중간에 두면 scene 난수 소비 순서가 바뀝니다. REQ-014 수락 2의 Given에 이 조건을 적었습니다. |
| P1-D4 | 미세 군집·텍스처 축은 궤적과 무관: 분포면은 FaceFrame(East 투영), 점표적은 ENU | 축이 궤적에 따라 달라지면 REQ-017의 장면 동일성이 깨집니다. GEOM0는 heading 0(East 방향 비행)이라 점표적의 D_u가 방위 크기입니다. |
| P1-D5 | 부개구 영상은 한 실행 안에서 같은 raw로 만든 산출물 `slc_subaperture` [L, Ny, Nx] | 실행을 나누면 raw 합성을 L번 반복하고, 장면·잡음이 같다는 것을 실행 사이에서 다시 증명해야 합니다. |
| P1-D6 | 촬영 쌍은 run_scenario 2회 + IF-08 evaluate_pair. IF-09에 쌍 API를 두지 않음 | 공개 API를 늘리지 않습니다(노출 최소화). 쌍 config의 B⊥ 배치는 시나리오 도우미(`scenarios.insar_pair_configs`)가 만듭니다. |

**사용자 확인(2026-12-05):** P1-D1 ~ P1-D6 모두 설계안대로 승인되었습니다. 검토한 대안은 다음과 같습니다. P1-D1은 명시 키 `scene.density_rule`과 P0 규칙 일괄 교체(회귀 해시 재기록), P1-D2는 점표적 상한 없음과 시험 크기 축소(예측 상관 ≈ 0.995로 효과가 보이지 않음), P1-D3은 수신창 제외 + 표적별 난수 스트림(P0 해시 깨짐), P1-D5·D6은 부개구 별도 실행과 쌍 공개 API입니다.

**자체 점검**

- 새 키가 없는 config의 경로(IF-01 규칙·기존 DerivedQuantities, IF-03 P0 규칙, 난수 스트림, IF-05 전체 개구 BP)는 바뀌지 않습니다. P1-3 작업 전 기준 해시(`evidence_pack/p1_speckle/p0_regression_hashes_20261205.json`)로 확인합니다.
- 독립성: 새 예측식(UF-08-16 ~ UF-08-19)과 면 투영(UF-08-20)은 IF-08 안에 구현하고 import 그래프 검사 대상에 넣습니다.
- 메모리: P1 장면 점 수 상한은 10⁷(미세점 포함)입니다. REQ-016 수락 장면(패치 ≥ 2000개, 한 변 ≥ 4ρ_az ≈ 9 m)은 약 1.6×10⁵ m²라 slant_cell 규칙에서 약 2.9×10⁶점입니다.
- 남은 위험: REQ-015·REQ-016 수락 장면은 수백 m 규모라 CPU 시험 시간이 깁니다. UF 설계에서 시험 크기와 백엔드(GPU 가용 시 GPU)를 정합니다.


### 2026-12-07 — P1-2 IF 설계 (REQ-026 ~ REQ-030)

새 IF 없이 기존 IF에 선택 필드와 새 UF 14개를 더했습니다(`rd/if_decomposition.md` §P1-2 추가). 기존 필드는 바꾸거나 지우지 않았습니다.

**설계 결정 (사용자 확인 대기)**

| # | 결정 | 이유 | 검토한 대안 |
|---|---|---|---|
| P12-D1 | 채널 복소 계수를 기존 PulseContributions의 쌍별 필드에 접어 넣음. amp_sqrt_w = √(… σ_eff), phase0_rad = phase0 + arg m. RawSynthesizer·PulseContributions 계약은 그대로 | 합성기 셋(direct, impulse_fft CPU, fast)이 이미 쌍별 phase0_rad를 씁니다. 계약을 바꾸면 적합성 시험과 등록 방식 전체를 다시 검증해야 합니다. 바뀌는 곳은 쌍을 만드는 UF-04-07·UF-04-14와, 진폭을 장치에서 직접 만드는 GPU impulse_fft뿐입니다. | PulseContributions에 복소 진폭 필드 추가(모든 합성기 수정) |
| P12-D2 | 면의 채널 진폭은 펄스마다 평가하는 ChannelPattern(AspectPattern 확장)으로 냄 | REQ-027·REQ-030은 펄스별 θ_loc와 시선별 기준 회전을 요구합니다. 기존 패턴 경로(펄스별 los 평가)를 그대로 타면 등진 면 처리(P1-3)도 함께 유지됩니다. | 조립 시점에 개구 중심 기하로 σ·위상을 고정(REQ-008의 펄스별 원칙 위반, 기울어진 면의 개구 내 회전 누락) |
| P12-D3 | 점·정준 표적의 산란 행렬은 조립 시점에 채널 원소로 접음(σ·\|S_pq\|², phase0 = arg S_pq) | 이론 행렬이 시선과 무관하므로(P1-A15) 펄스별 계산이 필요 없습니다. 합성 경로에 아무것도 더하지 않습니다. | 점표적에도 ChannelPattern(불필요한 펄스별 비용) |
| P12-D4 | scattering 면의 부산란체 σ는 단위 σ⁰(A_true/N)로 두고, 채널 σ⁰는 패턴이 곱함 | σ⁰가 θ_loc의 함수라 조립 시점에 정할 수 없습니다. 텍스처와 미세 군집 분할은 σ에 곱하는 기존 규칙 그대로 모든 채널에 같게 적용됩니다(P1-A10). | 면 σ를 개구 중심 σ⁰로 두고 패턴이 비율만 곱함(두 경로가 섞여 검증이 어려움) |
| P12-D5 | φ′·φ″는 별도 pol 스트림(spawn(4)[3])에서 채널과 무관한 순서로 뽑음. 잡음은 noise 스트림을 spawn(4)로 다시 나눠 채널별로 씀 | scene 스트림 소비를 바꾸지 않으므로 HH 실행의 φ가 편파 무관 실행의 phase0와 같습니다(P1-3 장면 공유와 같은 원리). epoch 스트림(spawn(3)[2])과 spawn 키가 달라 seed가 같아도 겹치지 않습니다. 채널별 잡음이 HV·VH 잡음 독립(REQ-028)을 만듭니다. | scene 스트림에 이어 뽑기(채널 키가 없는 실행과 난수 순서가 달라짐), 잡음 seed에 채널 해시 더하기(규약이 암묵적) |
| P12-D6 | 국부 입사각 유효 범위는 IF-01이 공칭 궤적으로 1차 판정하고 IF-02가 실궤적으로 재판정(같은 규칙 이름) | PRF·단일 PRI 규칙과 같은 2단계 구조입니다. IF-03은 궤적과 무관해야 하므로(REQ-017) 여기서 판정하지 않습니다. | IF-03에서 판정(장면 동일성 원칙과 충돌), 실행 중 경고만(REQ-027 수락 3은 ConfigError를 요구) |
| P12-D7 | 편파 묶음 평가는 run_scenario를 채널마다 호출한 뒤 IF-08 evaluate_polarimetric_set으로 함. 공개 API는 늘리지 않음 | P1-D6(촬영 쌍)과 같은 원칙입니다(노출 최소화). 채널 config는 시나리오 도우미가 만듭니다. | run_scenario에 채널 목록 인자(산출물 계약 변경) |
| P12-D8 | IF-08 독립 기준식은 유전율 계수표까지 IF-08이 원문에서 따로 옮김 | 같은 표를 공유하면 옮김 오류를 잡지 못합니다(감사 F-005, U-A04). 시험 대조는 두 옮김의 일치(≤ 1e-12)입니다. | IF-03 표를 IF-08이 import(독립성 규칙 위반) |

**자체 점검**

- **회귀:** P1-2 키가 없는 config의 경로는 바뀌지 않습니다. IF-01 정규화본·해시, scene 스트림, IF-03 패턴(halfspace), IF-04 쌍별 phase(산란체 phase0), noise 스트림이 모두 그대로입니다. 판정 기준은 P0 기준 해시와, 코드 변경 전에 기록할 P1-3 수락 장면 해시(REQ-028)입니다.
- **독립성:** UF-08-25 ~ UF-08-29는 IF-08 안에 구현하고 import 그래프 검사 대상에 넣습니다.
- **비용:** ChannelPattern은 쌍마다 프레넬·SPM/Oh·회전을 계산합니다. 쌍당 비용이 halfspace보다 크지만, 편파 실행에만 듭니다. REQ-024 기준 장면(편파 키 없음)은 ChannelPattern이 없어 쌍별 phase 배열도 만들지 않으므로(UF-04-07) 계산 경로가 그대로이고, 구현 뒤 REQ-024 재측정으로 확인합니다. 편파 실행의 시간은 측정만 기록합니다.
- **남은 위험:**
  - GPU impulse_fft에 ChannelPattern을 장치 식으로 옮기는 일이 이 확장에서 가장 큰 코드 변경입니다.
  - 원문 대조(P1-A13)가 끝나기 전에는 유전율 계수를 확정할 수 없습니다. 구현 순서는 원문 확보 → UF-03-12와 UF-08-25입니다.

### 2026-12-10 — P1-1 IF 설계 (REQ-031 ~ REQ-036)

새 IF-10 하나와 기존 IF의 선택 필드, 새 UF 26개를 더했습니다(`rd/if_decomposition.md` §P1-1 추가). 기존 필드는 바꾸거나 지우지 않았습니다.

**설계 결정 (사용자 확인 2026-12-10, P11-D7 개정과 P11-D12는 Q-36. P11-D13 ~ D16은 UF 설계에서 더했고, 사용자가 이 설계로 구현을 지시해 확정)**

| # | 결정 | 이유 | 검토한 대안 |
|---|---|---|---|
| P11-D1 | 가시성·경로 계산을 새 IF-10에 둠(IF-03 다음, IF-04 앞) | 가시성과 경로는 블록(펄스)별 레이더 위치의 함수입니다. IF-03은 궤적과 무관해야 하고(REQ-017), IF-04는 합성 방식 교체 경계라 기하 가속 구조를 넣으면 모든 방식이 그 코드를 떠안습니다. BVH·광선 교차·경로는 자료형(SceneMesh, BlockPlan, VisibilityMask, EquivalentScatterers)과 백엔드 커널이 따로인 처리 영역입니다. | IF-03에 넣기(궤적 의존, REQ-017 충돌), IF-04의 UF로 넣기(합성 경계 오염) |
| P11-D2 | 등가 산란체를 Scatterers 뒤 행으로 덧붙이고, 펄스별 계수는 Scatterers.illumination(가시성 비트 + row_block)으로 넘김. SynthesisRequest·PulseContributions 계약은 그대로이고 RawSynthesizer에 선택 속성 capabilities를 더함 | 기존 합성기는 모두 Scatterers 행마다 진폭·위상·지연을 펄스별로 구하므로, 등가 산란체(등방, σ = \|amp\|²)를 행으로 넣으면 합성 식이 그대로 적용됩니다. 계수를 모르는 방식이 조용히 무시하지 않도록 capabilities에 "illumination"이 없으면 SignalError로 막습니다. | SynthesisRequest에 가시성·등가 산란체 인자 추가(모든 방식과 적합성 시험 수정), IF-04 안에서 경로 계산 |
| P11-D3 | 가시성은 비트 묶음 VisibilityMask [N, ⌈B/8⌉]로 저장하고, REQ-032의 uint8 [N, B]는 unpack 보기로 제공 | pulse 갱신(REQ-035)에서는 B = K입니다. REQ-035 장면(부산란체 약 9×10⁵개, 펄스 약 10³개)에서 uint8이면 약 0.9 GB, 비트면 약 0.11 GB입니다. | uint8 그대로(8 GB 예산 압박), 희소 행렬(가려진 쌍이 많은 도심 장면에서 이득 없음) |
| P11-D4 | 메시 파일은 IF-01이 읽고(ConfigError 유지) 결과를 DerivedQuantities.meshes에 둠. 파일 내용은 config_hash가 아니라 input_hash에 넣음 | REQ-031은 파일 오류를 ConfigError로 요구합니다. 외부 궤적(R-06)과 같은 원칙으로, config_hash는 정규화한 config만 대표하고 외부 입력 바이트는 input_hash가 덮습니다. | IF-03에서 읽기(SceneError가 되어 REQ-031 위반), 파일 sha256을 정규화본에 넣기(사용자가 주지 않은 키가 해시에 섞임) |
| P11-D5 | SceneMesh에 평면 분포면(2D·3D)도 삼각형으로 넣되, 그 부산란체는 tri_id = −1이고 법선은 TargetRecord.normal에서 가져옴 | 제약(평면 분포면도 가림·반사에 참여)과 REQ-031 출력(메시가 아닌 면은 −1)을 함께 만족합니다. GROUND0가 지면-벽 이중 반사의 반사면이 됩니다. | 평면 분포면을 메시 표적으로 바꿈(P1-2 회귀 장면의 산란체가 바뀜) |
| P11-D6 | 스침각 규칙(θ_loc > 70°)을 가시성 마스크에 넣되 shadow 플래그와 분리. shadow = false는 단일 산란의 가림 판정만 끄고, 경로 다리의 막힘 검사는 항상 함 | 스침각 규칙은 모델 유효성이라 그림자 유무와 무관합니다. 막힌 경로는 존재하지 않는 경로이므로 다리 검사는 경로 정의의 일부입니다. REQ-032 수락 3은 max_order 1 장면이라 영향이 없습니다. | shadow = false면 경로 막힘도 끔(물리적으로 없는 경로를 만듦) |
| P11-D7 | 기본값: update block, shadow true, ray_spacing_lambda 0.5, block_deg = {0.8°, 0.4°, 0.2°, 0.1°, 0.05°, 0.025°} 중 처리 개구 Ψ 이하인 가장 큰 값(없으면 Ψ). 둘 다 잠정값이고, REQ-033·REQ-035 시험이 다른 값을 가리키면 이 표·스키마·P1-A27을 함께 고침 | **block_deg:** 최대 0.8°입니다(Q-36). BOX1 이중 반사 선을 직접 계산하면 펄스 단위 기준과의 차 에너지가 0.8°에서 −45.9 dB, 0.4°에서 −49.4 dB라 −30 dB 기준을 통과합니다(`evidence_pack/p1_raytracing/source_check/` 발견 2, 그림자와 거친 면 성분은 이 계산에 없음). 처음 정한 0.4°는 틀린 추정에서 나온 값이었습니다. 0.8°가 후보 중 가장 커서, 그대로 확정되면 REQ-035의 "한 단계 큰 후보는 위반" 조건은 해당 사항이 없습니다. Ψ 이하로 낮추는 규칙은 좁은 개구 config(X GEOM0 aperture_fraction 0.25의 Ψ ≈ 0.39°)가 기본값 때문에 거부되지 않게 합니다. **ray_spacing:** 광선관 중심이 면에 닿으면 관 단면 전체를 세므로, 1 m 평판의 한 변 칸 수는 ⌊a/s⌋ 또는 ⌈a/s⌉입니다. s = 0.5λ(1.55 cm)면 넓이 오차 ≤ 2 %(RCS ≤ 0.17 dB), s = 1λ면 ≤ 5 %(≤ 0.43 dB)입니다. 평판 ±0.5 dB 기준에 이면각·삼면각의 관 잘림 오차가 더해지므로 0.5λ를 둡니다. | 시험 전에는 보류(REQ-031·P1-A27이 IF 설계에서 수치 고정을 요구) |
| P11-D8 | 이중 반사와 메시 정준 표적의 채널 비·위상은 pol_metrics.json에 기록(REQ-034 출력 문구를 함께 고침) | 한 실행은 채널 하나이므로 단일 실행 metrics.json은 채널 비를 계산할 수 없습니다(P12-D7과 같은 원칙). | evaluate_run에 다른 채널 bundle 인자 추가(공개 API 확대) |
| P11-D9 | 블록 각도 ψ는 영상 격자 중심 기준 정지 도플러 면과의 각(UF-05-05 부호)이고, 누적 각을 block_deg로 나눔. 블록 중심은 가운데 펄스 | 각도 기준을 장면의 고정점에 두면 블록 경계가 산란체와 무관하게 정해져 실행 간·백엔드 간 같습니다. 누적 각은 외부 궤적에서 ψ가 단조가 아니어도 블록 번호가 비감소입니다. | 산란체별 각도(블록이 산란체마다 달라 가시성 행렬이 정의되지 않음) |
| P11-D10 | BVH는 호스트에서 결정적으로 한 번 만들고 두 백엔드가 같은 트리를 순회. GPU 결과 압축은 접두합 순서 | 트리 구성까지 백엔드마다 다르면 경계 판정 차이가 커집니다. 원자적 추가 순서는 실행마다 바뀌어 GPU 반복 비트 동일(REQ-036)을 깹니다. | 장치에서 BVH 구성(LBVH, 실행 간 순서 차이) |
| P11-D11 | max_order ≥ 2면 수신창 먼 끝을 (max_order − 1)·D/2만큼 넓힘(D = 메시 경계 상자 대각선) | p_eq는 상호작용점의 중점에서 레이더 반대쪽으로 약 d_int/2 밀리고, d_int ≤ (m − 1)·D입니다. 넓히지 않으면 긴 경로의 등가 산란체가 수신창 밖으로 빠져 SCATTERERS_OUTSIDE_WINDOW 경고가 나고 REQ-036의 허용 경고 목록을 어깁니다. URBAN0에서 약 284 m(빠른 시간 표본 약 1,400개)입니다. | 창 밖 등가 산란체를 경고와 함께 버림(REQ-036 위반) |
| P11-D12 | 등가 위치를 블록 중심의 실제 경로 길이로 정함: p_eq = R_c + (L_tot/2)·unit((p₁ + p_m)/2 − R_c), L_tot = \|R_c − p₁\| + d_int + \|p_m − R_c\|. 광선관은 레이더 위치에서 점광원처럼 쏨 | 처음 식 (p₁ + p_m)/2 − (d_int/2)·û는 평면파 근사라, GEOM0(R ≈ 7.07 km)에서 15 m 벽의 이중 반사를 4.2 dB, 30 m 벽을 12.8 dB 과대평가했습니다. 새 식은 블록 중심에서 정확하고 비용이 같습니다(Q-36, `evidence_pack/p1_raytracing/source_check/` 발견 1). | 예측식만 보정(사슬이 틀린 채 남음), 벽을 높이 방향으로 나눠 근사(관마다 이미 정확한 길이를 앎) |
| P11-D13 | (UF 설계) 관별 기여를 칸 단위로 합치는 UF-10-11을 더함. 칸 = 0.4·min(c/2B, λ/2Ψ)(X 대역 0.1 m) | 관마다 등가 산란체를 두면 BOX1에서 블록당 약 5×10⁶행(추정)이고, 펄스 단위 기준 실행(776펄스)에서는 수십억 행이 됩니다. 합치면 블록당 약 10³행입니다. 블록 중심에서는 정확하고, 0.8° 블록 가장자리에서 진폭 손실이 약 0.3 %입니다. | 광선 간격을 넓힘(평판·이면각 오차 증가), 합성기에 관 진폭을 직접 넘김(합성기 계약 변경) |
| P11-D14 | (UF 설계) 등가 산란체 행에 블록 하나 대신 블록 구간을 두고, 합성기는 그 펄스에서 켜지는 행만 평가. 펄스 단위 실행의 혼합 경로는 성립을 펄스마다 보되 진폭은 0.1° 묶음의 중심 값 | 혼합 경로 등가 산란체는 부산란체를 반사면에 내린 점이라 위치가 펄스마다 거의 같고 진폭도 천천히 변합니다. 펄스마다 새 행을 만들면 BOX1에서 약 10⁸행(추정 6 GB)이 됩니다. 이 몫은 결맞음 선보다 약 54 dB 작습니다. | 펄스마다 행 생성(메모리 8 GB 초과 위험), 디스크에 저장 |
| P11-D15 | (UF 설계) 가림 판정에서 점이 속한 평면 면 전체를 제외 | 미세 군집이나 촬영 간 변위로 면 아래로 내려간 점은 자기 면에 가려져 절반이 사라집니다. 평면은 자기 점을 가릴 수 없으므로 제외해도 다른 판정은 바뀌지 않습니다. | 변위 전 위치로 판정(위치를 따로 저장해야 함) |
| P11-D16 | (UF 설계) 사슬의 전기장을 3차원 벡터로 따라가고, 채널 값은 레이더 h·v 벡터(BSA)와의 내적. 관 진폭은 (2√π/λ)·A·w·(e_p·E_r) | 면마다 기준을 바꾸는 2 × 2 행렬보다 부호 실수가 적습니다. 평판·이면각·삼면각 RCS가 해석식과 0.1 dB 안, 이면각 HH−VV 180°, 쌍정 SPM 단상 극한이 P1-2 코드와 일치함을 수치로 확인했습니다(`evidence_pack/p1_raytracing/uf_design_check/`). | 국부 기준 2 × 2 행렬의 곱 |

**자체 점검**

- **회귀:** 메시 표적이 없으면 IF-01(정규화·해시), IF-03, IF-04(illumination None), IF-07(raytracing 키 생략), IF-09(IF-10 미호출)가 모두 기존 경로입니다. 판정은 P1-1 코드 변경 전에 CPU로 기록할 P0 5종·P1-3 6종·P1-2 수락 장면 해시입니다(REQ-031 수락 3).
- **독립성:** UF-08-31 ~ UF-08-36은 IF-10과 UF-03-19 ~ UF-03-23을 import하지 않고, import 그래프 검사 대상에 넣습니다. 혼합 경로의 쌍정 근사(P1-A22)는 예측과 사슬이 같은 근사를 따로 구현하므로, 근사 자체의 오차는 잡지 못합니다.
- **메모리:** 가시성은 비트로 저장하고(P11-D3), 광선은 memory_budget_gb 안의 묶음으로 처리합니다.
- **남은 위험:**
  - 비용: 0.5λ 간격이면 광선이 면적당 약 4.2×10³개/m²입니다. URBAN0에서 앞벽 앞 반사 띠·앞벽·금속 지붕(약 7,600 m²)만 쏴도 블록당 약 3×10⁷개라 CPU 시간이 깁니다. 시간 상한은 없고(Q-34) 측정만 기록합니다.
  - inline·파일 메시의 rough 면은 법선이 같은 삼각형끼리 패턴을 공유합니다. 법선이 모두 다른 곡면 메시는 패턴 수가 삼각형 수만큼 늘어 IF-04 패턴 평가가 느려집니다(정확성 영향 없음).
  - 원문 대조 결과(2026-12-10, `evidence_pack/p1_raytracing/source_check/`): 쌍정 SPM식과 PO 정규화는 유도·수치로 확인했습니다. Ling 1989 본문, RaySAR 규약, Woop 2013 논문, ±1 dB 허용치 근거는 확인하지 못했습니다.
  - **등가 위치 식:** 원문 대조가 찾은 평면파 근사 결함은 P11-D12로 고쳤습니다(Q-36).
  - P11-D7의 두 기본값은 구현 시험으로 확정했습니다(2026-12-10): block_deg 0.8°는 REQ-035에서 pulse 대비 −48.0 dB(기준 −30 dB), ray_spacing_lambda 0.5는 REQ-033에서 RCS 오차 0.17 dB 이하입니다.

### 2026-12-14 — P1-4 IF 설계 (REQ-037 ~ REQ-042)

새 IF-11·IF-12와 기존 IF의 선택 필드, 새 UF 후보를 더했습니다(`rd/if_decomposition.md` §P1-4 추가). 기존 필드는 바꾸거나 지우지 않았습니다.

**설계 결정 (사용자 확인 2026-12-14)**

| # | 결정 | 이유 | 검토한 대안 |
|---|---|---|---|
| P14-D1 | 지리 자료 변환을 새 IF-11에 두고 IF-01이 검증 중에 부름. 결과 GeoScene은 DerivedQuantities.geo_scene에만 두고, 정규화본과 config_hash에는 펼친 표적을 넣지 않음(파일 바이트는 input_hash) | REQ-037은 파일·CRS 오류를 ConfigError로 요구하고, 수신창·측면 검사·삼각형 상한이 건물과 지형을 알아야 하므로 검증 단계에서 읽어야 합니다. P11-D4(메시 파일)와 같은 원칙입니다. 읽기·좌표 변환·지형·건물 규칙은 자료형이 따로인 처리 영역이라 IF-01의 UF로 넣으면 IF-01이 지나치게 커집니다. | IF-03에서 읽기(오류가 SceneError가 되어 REQ-037 위반), 정규화본에 펼친 표적을 넣기(사용자가 주지 않은 값이 config_hash에 섞임) |
| P14-D2 | GeoScene을 기존 building 표적과 지형 메시 표적(그룹 ground 하나)으로 펼쳐 IF-03·IF-10을 그대로 씀. IF-03의 변경은 지형 부산란체의 윤곽 안 제외뿐 | P1-1 경로(그림자, 다중 반사, 합성)를 다시 만들 필요가 없고, 검증된 경로를 그대로 씁니다. 지형이 메시라 국부 입사각·가림·반사가 자동으로 들어갑니다. | geo 전용 표본화·패턴(중복 구현), 지형을 평면 분포면 여러 개로(삼각형마다 표적이 생겨 기록이 커짐) |
| P14-D3 | 국부 원점은 기존 frame. geo 표적이 있으면 frame.lat0_deg·lon0_deg를 직접 써야 하고 region은 frame에서 5 km 안. UTM 변환만 새로 구현하고 ECEF·ENU는 IF-06과 같은 식 | 원점이 둘이면 metadata.geo 지오코딩과 scene_geo가 모순됩니다(감사 F-175). 5 km 안에서는 국부 평면 근사가 다른 IF의 기하 계산과 어긋나지 않습니다. | region 중심을 원점으로 자동 설정(사용자가 준 frame과 충돌 가능), 두 원점 병존 |
| P14-D4 | 정답 지도를 새 IF-12에 두고 IF-09가 IF-05 다음에 CPU에서 부름. IF-10을 import하지 않고 기하 판정을 따로 구현 | 정답은 모의 사슬과 독립이어야 영상 판정에 쓸 수 있습니다(REQ-040). 결상 격자(BPGrid)가 있어야 계산할 수 있으므로 IF-05 뒤입니다. CPU 계산이면 백엔드와 무관하게 같은 지도가 나와 REQ-042의 "정답 지도 비트 동일"을 만족합니다. | IF-10 가시성 결과를 재사용(독립성 상실), IF-08에서 계산(평가는 산출물 소비자라 정답을 산출물로 쓸 수 없음) |
| P14-D5 | GEOREG0 수락 실행 매개변수: X 대역 GEOM0, aperture_fraction 0.1, grid는 영역 ±250 m + 여유(약 209 × 2862 화소, 방위 2.82 m × 지거리 0.18 m 간격), 펄스 1,822개, 기본 block_deg 0.1°, max_order 1(Q-46), grid.z_m = 0(frame.h0 = 중심 DEM 높이 38.145 m) | 산란체 추정(density 10, 단위 셀 1.41 m²): 벽 2.02·10⁶, 지붕 0.21·10⁶, 지면 1.58·10⁶, 합 3.8·10⁶개라 상한 10⁷ 안입니다(구현 측정 4.01·10⁶개). aperture_fraction 0.25면 9.5·10⁶개로 상한에 닿습니다. 구현 개정(2026-12-15): 블록은 설계 추정 2개가 아니라 50개입니다. 블록 수는 처리 개구가 아니라 영역 양 끝 사이의 순간 사각 변화(607 m 궤적, 거리 7,071 m에서 4.9°)를 block_deg로 나눈 값이기 때문입니다. 그래서 max_order 2는 GPU 4.2시간, 최대 호스트 메모리 20.6 GB로 REQ-042의 8 GB를 넘었고, 사용자 결정으로 max_order 1로 바꿨습니다. | 0.25(상한·메모리 여유 없음), 0.05(방위 해상도가 11 m로 건물 그림자 판정이 거칢), max_order 2(측정 호스트 20.6 GB) |
| P14-D6 | 산출물 이름 truth_maps 하나가 배열 다섯을 씀. metadata 최상위 선택 객체 scene_geo·truth_maps 추가 | 다섯 지도는 늘 함께 쓰이고 하나만 원하는 경우가 없습니다. 스키마는 선택 속성만 더합니다(IF-07 규칙). | 지도마다 산출물 이름(PRODUCT_NAMES 다섯 개 추가) |
| P14-D7 | P1-1 수락 장면(REQ-031 ~ REQ-035마다 수락 시험의 첫 장면)의 산출물 해시를 P1-4 코드 변경 전에 CPU로 기록하고, P0 5종·P1-2 6종과 함께 회귀 집합으로 씀 | P1-4는 P1-1 메시 경로(IF-03 지형 제외, IF-01 경계 계산)를 건드립니다(감사 F-176). | P0·P1-2만(메시 경로 회귀를 못 잡음) |
| P14-D8 | 정답과 영상의 대조 지표 truth_consistency를 IF-08에 두고 β⁰·정답 지도 산출물만 읽음 | 평가는 산출물 소비자라는 기존 원칙과 같습니다. | IF-12가 지표까지 계산(정답과 판정이 섞임) |

**자체 점검**

- **회귀:** geo 표적이 없으면 IF-01(정규화·해시), IF-02, IF-03, IF-07(scene_geo·truth_maps 키 생략), IF-09(IF-11·IF-12 미호출)가 모두 기존 경로입니다. 판정은 P0 5종·P1-2 6종 기록과, P1-4 코드 변경 전에 기록할 P1-1 장면 해시입니다(P14-D7).
- **독립성:** IF-12는 IF-10·IF-03 산란 경로를, UF-08-38은 IF-12를 import하지 않습니다. import 그래프 검사 대상에 넣습니다.
- **남은 위험:**
  - 메모리(구현에서 측정, 2026-12-15): 블록이 50개라 max_order 2 GPU 실행은 등가 산란체 7.9·10⁷개, 최대 호스트 메모리 20.6 GB로 8 GB를 넘었습니다. 사용자 결정(Q-46)으로 max_order 1로 바꿨고, 그 GPU 측정은 호스트 2.2 GB입니다.
  - COP30이 DSM 성격이라 건물 아래 지형이 높을 수 있습니다(P1-A30). 기록만 하고 보정하지 않습니다.
  - fid 289는 꼭짓점이 DEM 밖이라 빠집니다(포함 88동).

### 2026-12-17 — P1-5 IF 설계 (REQ-043 ~ REQ-049)

새 IF 없이 기존 IF의 선택 필드와 새 UF 14개를 더했습니다(`rd/if_decomposition.md` §P1-5 추가). 기존 필드는 바꾸거나 지우지 않았습니다.

**설계 결정 (사용자 확인 2026-12-17)**

| # | 결정 | 이유 | 검토한 대안 |
|---|---|---|---|
| P15-D1 | 체적 행과 수관 감쇠를 IF-03이 궤적과 무관한 Scatterers 행 필드(CanopyRows, dipole_u, volume_rows)로 만들고, IF-04가 펄스마다 시선으로 감쇠 exp(−2κ d⊥ / (n̂·û))와 쌍극자 채널 계수를 평가함. 새 IF 없음 | 감쇠 경로 길이와 쌍극자 계수는 펄스별 시선의 함수라 패턴(P12-D2)과 같은 자리에서 평가해야 REQ-008의 펄스별 원칙과 REQ-017의 장면 동일성을 함께 지킵니다. 합성기 계약(SynthesisRequest·PulseContributions)은 그대로입니다. | IF-03에서 개구 중심 감쇠를 굳힘(펄스별 원칙 위반, 궤적 의존), 체적 전용 IF(IF-03·IF-04와 자료형이 같아 경계만 늘어남), IF-10에서 감쇠(메시 없는 체적 장면에서도 IF-10을 불러야 함) |
| P15-D2 | 체적 행은 모든 표적의 행 뒤에 표적 순서로 이어 붙이고, 새 volume 스트림(spawn(5)[4])에서만 뽑음. 체적 표적의 바닥은 같은 id·꼭짓점·surface의 다각형 분포면과 같은 경로·같은 scene 난수 순서 | 기존 행의 번호와 값이 바뀌지 않아, 체적 표적을 다각형 표적으로 바꾼 config와 기존 행·등가 산란체가 비트 동일합니다(REQ-047 수락 3). scene·pol 스트림 소비가 그대로라 P1-5 키가 없는 config의 회귀(REQ-049)도 지켜집니다. | 표적 안에 체적 행을 끼움(뒤 표적의 행 번호와 혼합 경로 순서가 바뀜), scene 스트림에 이어 뽑기(뒤 표적 값이 바뀜) |
| P15-D3 | IF-10은 체적 행을 단일 산란 가시성에만 넣고 혼합 경로 후보에서 뺌. 감쇠는 등가 산란체 진폭에 곱하지 않음 | Q-54(식생은 가려지기만 하고 다른 경로를 바꾸지 않음)의 직접 구현입니다. 혼합 경로의 a_s는 IF-10이 부산란체 σ·위상으로 따로 구하므로 감쇠가 자연히 빠집니다. | 체적 행을 혼합 경로에 넣음(Q-54 위반, 등가 산란체 수 증가) |
| P15-D4 | 수면은 ScatteringSpec의 새 모델 bragg_wind로 P1-2 ChannelPattern 경로를 그대로 씀. φ_w는 펄스마다 시선 수평 방위로 구함. 스펙트럼은 IF-03의 새 UF, IF-08은 원문에서 따로 옮김 | P1-2의 프레넬·Bragg 계수, 국부 기준 회전, GPU 장치 식이 그대로 재사용됩니다. 가우스 스펙트럼을 넣으면 P1-2 SPM과 같아야 하는 규약 시험(REQ-046 수락 1)이 두 경로의 연결을 확인합니다. | 수면 전용 패턴(중복 구현), 개구 중심 φ_w로 고정(펄스별 원칙 위반) |
| P15-D5 | 토지 피복 판독·조회는 IF-11(GeoScene.land_cover)에 두고, IF-03의 분류 배정과 IF-12의 정답 지도가 같은 순수 조회 함수를 공유 | 파일·CRS·격자·분류표 오류를 ConfigError로 내려면 검증 단계(IF-11)에서 읽어야 합니다(P14-D1과 같은 원칙). 조회는 자료 판독이라 IF-12가 공유해도 정답이 모의 경로에 기대지 않습니다. | IF-03에서 읽기(SceneError가 되어 REQ-043 수락 4 위반), IF-12가 따로 조회 구현(같은 자료 판독의 중복) |
| P15-D6 | GEOREG0 P1-5 수락 실행은 P14-D5의 매개변수(X 대역, aperture_fraction 0.1, max_order 1) + land_cover. 체적 행 추정 약 3.1·10⁵개(volume 분류 약 4.4·10⁴ m², 셀 1.41 m², density 10)라 장면 합계 약 4.3·10⁶개 | 상한 10⁷과 메모리 8 GB 안입니다. 식생 판정 화소는 여백(거리 h_v,max cot θ + 2 셀 = 25 m, 방위 2 셀 = 12 m)을 뺀 뒤 약 7.0·10³ SLC 화소(독립 셀 약 1.7·10³)로 REQ-048의 10³개를 넘습니다(`evidence_pack/p1_volume/if_design_check/georeg0_vegetation_pixels_20261217.txt`, 그림자·layover 제외 전 값). | aperture_fraction 0.25(P14-D5에서 이미 상한에 닿음) |
| P15-D7 | 정답 지도의 4·5와 여섯째·일곱째 배열 truth_canopy_height_m·truth_land_cover_code(일곱째는 UF 설계 2026-12-17에 더함: 분류별 κ·γ⁰_v 예측에 화소 분류가 필요)는 land_cover가 있을 때만. 산출물 이름은 truth_maps 그대로 | P14-D6과 같은 원칙(함께 쓰이는 지도는 한 산출물)입니다. land_cover가 없으면 배열 다섯과 값이 그대로라 P1-4 회귀가 유지됩니다. | 새 산출물 이름 truth_canopy(PRODUCT_NAMES 추가) |
| P15-D8 | Elfouhaily·RVoG·water-cloud 식은 원문 대조(P1-A43)를 끝낸 뒤 UF-03-24와 UF-08-41을 구현하고, 두 옮김의 일치를 시험 | P12-D8과 같은 원칙입니다. 지금 식은 기억에서 옮긴 것이라 상수 오류를 잡으려면 원문이 필요합니다. 원문 PDF를 받는 것은 사용자 승인이 필요합니다. | 기억 값으로 구현(상수 오류를 잡지 못함) |

**자체 점검**

- **회귀:** 체적 표적·bragg_wind 면·land_cover가 없으면 IF-01(정규화·해시), IF-03(volume 스트림 미생성, canopy·dipole_u·volume_rows None), IF-04(감쇠·VolumePattern 없음), IF-07(새 키 생략, 정답 지도 다섯), IF-09(input_hash 기존 정의), IF-10(체적 행 없음), IF-11·IF-12(land_cover None)가 모두 P1-4 경로입니다. 판정은 P1-5 코드 변경 전에 기록할 해시입니다(REQ-049).
- **독립성:** UF-08-39 ~ UF-08-43은 IF-03의 체적·Bragg 구현과 IF-04를 import하지 않습니다. import 그래프 검사 대상에 넣습니다. IF-12는 IF-11의 조회 함수만 씁니다.
- **메모리:** 체적 행도 가시성 비트(N·B/8)에 들어갑니다. GEOREG0 약 4.3·10⁶행 × 50 블록이면 약 27 MB입니다.
- **남은 위험:**
  - 원문 대조(P15-D8)가 끝나기 전에는 Elfouhaily 상수를 확정할 수 없습니다. 구현 순서는 원문 확보 → UF-03-24와 UF-08-41입니다.
  - GPU impulse_fft에 감쇠·VolumePattern·bragg를 장치 식으로 옮기는 일이 이 확장에서 가장 큰 코드 변경입니다.
  - FOREST1(L 대역 300 m × 300 m)은 CPU 시험 시간이 깁니다. UF 설계에서 시험 크기와 백엔드를 정합니다.
  - 숲 가장자리에서 시선이 층 옆면으로 드나드는 경로는 다루지 않습니다(P1-A39). REQ-048의 판정 화소 여백이 그 영향을 줄입니다.


### 2026-12-18 — P2-1 IF 설계 (REQ-050 ~ REQ-056)

새 IF 없이 기존 IF의 선택 필드와 새 UF 14개를 더했습니다(`rd/if_decomposition.md` §P2-1 추가). 기존 필드는 바꾸거나 지우지 않았습니다. 요구사항 감사(2026-12-18)에서 넘어온 네 가지(장면별 config 표, 바뀌는 경로마다 회귀 장면, IF-06과 BP의 지향·개구 공유, 미지원 조합 검사 위치)를 아래 표와 결정에 담았습니다.

**설계 결정 (사용자 확인 2026-12-18 ~ 2026-12-19: D7·D9, D5, D11, D2, D10은 논의해 정했고, D1·D3·D4·D6·D8은 설계안대로 승인)**

| # | 결정 | 이유 | 검토한 대안 |
|---|---|---|---|
| P21-D1 | 새 IF 없음. IF-02가 측지 입력 변환, 비행 계획, 난류, 자세 보간, 안테나 축, 빔 중심을 맡고 PlatformState 선택 필드(attitude_rad, antenna_axes, aperture_ref)로 넘김 | 궤적과 자세는 같은 시간축의 플랫폼 상태라 한 생산자가 맡아야 소비 IF(IF-04·05·06·08)가 같은 값을 씁니다. | 비행 모델 전용 IF(같은 궤적의 생산자가 둘), 안테나 축을 IF-04에서 계산(IF-05·IF-06이 다시 계산해 감사 B-10의 불일치가 재발) |
| P21-D2 | flight_plan이면 IF-01이 검증 중에 IF-02의 생성기(UF-02-08·UF-02-09)를 불러 FlightStates를 DerivedQuantities에 둠. 수신창 등 검사와 펄스 기본값(D5)은 난류가 들어간 실제 궤적 기준이고, seed에 따른 실패는 오류에 run.seed와 모자란 여유를 적음(사용자 확인 2026-12-18) | 수신창·PRF·관측 쪽·펄스 수는 실제 비행으로 정해야 합니다. 생성은 run.seed만의 결정적 함수이고 싸므로 한 번 만들어 IF-02가 보간만 합니다(P1-4의 IF-11 호출과 같은 원칙). | 난류 없는 공칭 경로로 IF-01 판정 후 IF-02 재판정(펄스 기본값이 실제 빔 통과와 달라지고, 난류 편차로 재판정이 실패할 수 있음) |
| P21-D3 | 안테나 축은 IF-02가 한 번 만들고, UF-04-03·GPU 합성·UF-05-05·UF-06-02는 PlatformState.antenna_axes가 있으면 그것을, 없으면 지금의 A9 식을 씀 | 축을 만드는 곳이 하나라 합성·결상·보정이 같은 지향을 씁니다. velocity 모드는 None이라 기존 경로가 비트 동일합니다. 메모리는 K × 9 float64입니다. | 소비 IF마다 자세에서 축을 다시 계산(구현 셋, 반올림 차) |
| P21-D4 | 빔 중심 처리 개구: u_ref와 화소별 ψ_c를 순수 함수 UF-02-12가 구하고, IF-05(UF-05-05 창)와 IF-06(UF-06-02 K_cal 창)이 같은 함수를 부름. aperture_ref가 있을 때만 | 감사 B-03·B-10·A-05의 직접 구현입니다. UF-05-05는 이미 IF-06이 재사용하는 공유 UF라 창 정의가 한 곳입니다. | IF-05가 구하고 IF-06이 따로 구함(불일치 위험), 실행 전체에 한 ψ_c(요 흔들림이 있으면 화소마다 다름) |
| P21-D5 | 펄스 기본값의 빔 중심 규칙은 flight_plan에만 적용. external(+ 자세 지향)은 지금 규칙(t = 0 중심, platform.position_m 공칭 직선) 그대로이고, ATT0 npz는 시간 원점을 원점 표적의 빔 중심 통과 시각에 둠. 대신 aperture_ref가 있는 실행은 화소의 처리 개구가 펄스 범위에 다 들지 않으면 경고 APERTURE_TRUNCATED를 남김(사용자 결정 2026-12-18) | IF-01은 API로 받은 상태 벡터를 보지 못합니다. external의 펄스 규칙을 하나로 두어야 같은 npz를 API와 파일로 줄 때 결과가 같습니다. 잘림 경고는 시간 원점을 잘못 맞춘 외부 궤적과, 요 흔들림으로 화소마다 빔 통과 시각이 다른 난류 비행을 함께 알립니다(UF-02-12의 첫·끝 펄스 ψ로 계산, 추가 비용 작음). 요구사항의 해당 문구를 함께 고쳤습니다(REQ-053 ATT0와 잘림 경고 수락, P2-1 제약 "처리 개구와 펄스 범위"). | external에도 빔 중심 규칙(npz 경로는 되지만 API 경로는 IF-02에서만 판정 가능해 두 경로가 갈림), external + 자세 지향이면 t0·n_pulses 필수(매번 계산 부담), IF-02가 t0·n_pulses를 다시 정함(IF-01 파생량을 뒤집는 흐름) |
| P21-D6 | 난류 스트림은 SeedSequence(run.seed).spawn(6)[5](spawn(6)의 앞 다섯 스트림은 spawn(5)와 같아 기존 난수가 비트 그대로임을 확인, 2026-12-19). IF-09(UF-09-01)가 함수로 제공하고 IF-01이 그것을 부름 | 감사 B-07(반복 촬영 쌍의 난류가 달라야 함)과 공통 규약(모든 난수는 IF-09 스트림)을 함께 지킵니다. spawn 키가 달라 다른 스트림과 독립입니다. | scene seed(쌍이 같은 난류), IF-01 자체 생성기(난수 규약 위반) |
| P21-D7 | earth_curvature 변환은 순수 함수 UF-03-28 하나. IF-01(수신창·측면 검사), IF-03(표적), IF-05(격자 z 지도)가 부름. geo 장면에서도 허용하되 geo 표적은 건너뛰고 합성 표적과 격자만 옮김(사용자 결정 2026-12-18). IF-06의 θ_i는 타원체 법선 기준 | 같은 점이 검사·장면·격자에서 같은 위치를 가집니다. geo는 이미 정확 변환이라 건너뛰면 이중 변환이 없고, frame에서 먼 geo 영역의 평면 격자 오차(5 km에서 약 2 m)를 없앨 수 있습니다. | IF-03에서만 변환(IF-01 수신창이 평면 위치로 계산됨), geo와 함께 거부(처음 안, 막을 이유가 약함), geo에도 적용(이중 변환) |
| P21-D8 | ψ_c ≠ 0이면 IF-08 PSF 절단을 표적의 k_c 펄스 시선 수평 투영과 그 수직을 따라 함(UF-08-06 개정) | 스퀸트 2.1°에서 격자 x 절단은 방위 IRW를 약 0.53 % 좁혀 ±2 % 판정 여유를 그만큼 줄입니다(분리형 sinc², 지거리 0.353 m, 방위 1.129 m, `evidence_pack/p2_platform/feasibility/psf_cut_angle_20261219.txt`. 처음 적은 1.4 %는 근거가 없어 감사 2026-12-19에 고침). | 격자 축 절단 유지(판정 여유가 줄어듦) |
| P21-D9 | 미지원 조합은 IF-01(UF-01-13)에서 conflicting_fields: attitude.antenna ≠ velocity와 truth_maps, velocity와 mount_squint_deg ≠ 0, flight_plan과 position_m·speed_mps·heading_deg. 부개구는 자세 지향에서도 지원하고 중심을 ψ_c 기준 상대값으로 읽음. 스퀸트 정답 지도는 P2-3. flight_plan의 정답 지도 track_dir은 u_ref(사용자 결정 2026-12-18) | 실행 전에 거부해야 부분 산출물이 남지 않습니다(공통 오류 규약). 부개구는 D4의 화소별 창 중심에 오프셋만 더하면 되어 작은 변경입니다. 스퀸트 정답 지도는 영 도플러 면을 빔 중심 도플러 원뿔로 바꾸고 GEOREG0 크랩 실행이 필요해 범위가 큽니다. | 부개구도 거부(처음 안), 스퀸트 정답 지도까지 지원(IF-12·UF-08-38 개정과 새 수락, GEOREG0 실행 수 시간) |
| P21-D10 | Dryden 식은 MIL-F-8785C 원문 대조(P2-A3)를 끝낸 뒤 UF-02-09와 UF-08-48을 구현. 2026-12-19 대조 완료: 3.7.1.2 식, 3.7.2.1 L = 1750 ft와 일치(`evidence_pack/p2_platform/dryden_source/dryden_source_check_20261219.md`). MIL-HDBK-1797은 공개 여부를 확인하지 못해 대조하지 않음(사용자 승인 2026-12-19) | P15-D8과 같은 원칙입니다. 지금 식은 2차 출처 셋과만 대조했습니다. 원문을 내려받으려면 사용자 승인이 필요합니다. | 2차 출처로 구현(원문의 L 규약·상수 오류를 잡지 못함) |
| P21-D11 | 펄스별 자세는 선택 산출물 platform_attitude(platform_attitude_deg float64 [K, 3]), flight_plan의 생성 표본율 연속 궤적은 선택 산출물 platform_flight(시각, 위치·속도, 자세, 공칭 위치, 난류 위치 편차, 자세 섭동), metadata.platform에는 요약. 산출물의 요는 연속값(첫 값 [0, 360), 뒤는 펼침)(사용자 결정 2026-12-18) | 펄스 위치·속도는 이미 metadata에 있고, 자세와 연속 궤적은 P2-5(항법 오차·MoCo) 시험의 정답입니다. 공칭과 난류 성분이 나뉘어 있으면 "난류 성분만 보상" 같은 시험을 만들 수 있습니다. 배열은 FlightStates에 이미 있어 비용이 작습니다. 요를 접으면 360°에서 값이 튀어 하위 도구의 미분·보간이 틀리기 쉽습니다. | 펄스별 자세만(연속 궤적은 P2-5에서 추가), metadata에 자세 배열(큰 K에서 JSON이 커짐), 요를 [0, 360)으로 접음 |

**수락 장면 config 표**

공통: radar는 `scenarios.geom0_config("X")`의 radar 블록(f_c 9.65 GHz, B 600 MHz, f_s 720 MHz, L_a 1 m, H_a 0.15 m, PRF 300 Hz, look 45°, right)이고, frame은 {lat0 37.5°, lon0 127.0°, h0 0 m}입니다. noise.enable는 false이고, grid는 GEOM0 규칙(해상도 단위 / 2)입니다.

| 장면 | platform | 자세·장착 | scene·grid | processing·산출물 |
|---|---|---|---|---|
| LEVEL0 | mode flight_plan; start {position_m [−1000, 5000], h_m 5000}; course_deg 90; airspeed_mps 100; segments [{level, 60}] | attitude.antenna body_fixed, mount_squint_deg 0 | 원점 점 표적 σ 1 m² | aperture_fraction 0.25(기본), t0·n_pulses 기본(빔 중심 규칙) |
| ATT0 | mode external; external.source = LEVEL0 궤적의 측지 npz(100 Hz) + 자세 열(롤 3° + 2° sin(2π·0.2 t), 피치 0.5°, 요 90° + 0.5° sin(2π·0.1 t), 50 Hz). npz의 t = 0은 원점 표적의 빔 중심 통과 시각. position_m [0, 5000, 4998], speed_mps 100, heading_deg 0(external 공칭 직선) | body_fixed | 원점 점 표적 | n_pulses 900, t0 기본(t = 0 중심); products [raw, slc, platform_attitude] |
| ATT0S | ATT0과 같음 | stabilized | 원점 점 표적 | ATT0과 같음 |
| CRAB0 | LEVEL0 + wind {speed_mps 5.234, from_deg 0}(크랩 3.0°, 실효 스퀸트 +2.1°) | body_fixed | 원점 점 표적 | processed_aperture = 0.5·θ_az; products [raw, slc, sigma0_db, platform_attitude](IF-08 지향 예측이 펄스 자세를 이 산출물에서 읽음, UF 설계 2026-12-18). 부개구 판정은 processing.subaperture [{−0.25·Ψ, 0.5·Ψ}, {+0.25·Ψ, 0.5·Ψ}]와 slc_subaperture를 더한 실행 |
| CRAB0-D | CRAB0과 같음 | body_fixed | 방위 빔 자국을 덮는 400 m × 400 m 균일 거친 면(sigma0_db −10, density 10), 중심은 원점 | CRAB0과 같음. 도플러 중심·σ⁰ 판정용. 무풍 짝은 wind만 뺀 것 |
| TURB0 | LEVEL0 + turbulence {dryden, sigma_mps [1.5, 1.5, 1.5], length_m 기본, response_tau_s 1, autopilot_tau_s 10}; run.seed 1 | body_fixed | 점 표적 5개: (0, 0), (±20, 0), (0, ±20) m | processed_aperture = 0.5·θ_az; grid ±30 m; products [raw, slc, platform_attitude] |
| TURB0A | TURB0 + attitude_sigma_deg [1, 0.5, 0.3], attitude_tau_s [2, 2, 2] | body_fixed | TURB0과 같음 | TURB0과 같음 |
| LEVEL0-5 | TURB0에서 turbulence만 뺀 것(REQ-055 세기 비 기준, 감사 2026-12-19) | body_fixed | TURB0과 같음 | TURB0과 같음 |
| CURV0 | LEVEL0과 같되 start {position_m [−1000, 13000], h_m 5000} | body_fixed | scene.earth_curvature true; 점 표적 (0, 8000, 0); grid 표적 둘레 z_m 0(타원체 높이 h0) | 대조: 같은 raw를 earth_curvature 없는 격자(z = 0 접평면)에 결상 |

**바뀌는 경로와 회귀 장면의 짝 (REQ-056)**

| 바뀌는 경로(새 키 없을 때 그대로여야 함) | 확인하는 회귀 장면 |
|---|---|
| IF-01 스키마·정규화·config_hash(새 키 생략) | 회귀 전체(P1-5 16종, GEOREG0, FOREST0, WATER0, 외부 곡선 궤적, 부개구) |
| IF-02 npz 판독(frame 없음, 자세 열 없음)과 Hermite 보간 | REQ-013 외부 곡선 궤적 장면 |
| UF-04-03 안테나 좌표계 선택(antenna_axes None)과 GPU 합성 | P0 기준 5종(CPU), P0·P1-3 GPU 회귀 기록 |
| UF-05-05 방위 창(aperture_ref None)과 GPU BP 창 인자, UF-05-10 부개구 창 | P0 기준 5종, REQ-015 부개구 장면 |
| UF-12-04 정답 지도 궤적 방향(flight_plan 아님) | GEOREG0 정답 지도 다섯 |
| UF-06-02 K_cal(antenna_axes·aperture_ref None) | P0 기준 5종의 σ⁰ |
| UF-03-05 조립(earth_curvature false) | P1-2 6종, P1-1 5종, FOREST0, WATER0, GEOREG0 |
| UF-09-01 난수 스트림(turbulence 없음) | 회귀 전체 |

**자체 점검**

- **회귀:** 새 키가 없으면 IF-01(정규화·해시), IF-02(antenna_axes·aperture_ref None, frame enu), IF-03(곡률 변환 없음), IF-04·IF-05·IF-06(A9 식, 지금 창), IF-07(새 키 생략), IF-09(turbulence 스트림 없음)가 모두 P1-5 경로입니다. external + attitude.antenna = velocity도 자세 열을 기록만 하므로 SLC가 그대로입니다.
- **독립성:** UF-08-44 ~ UF-08-49는 IF-02(UF-02-07 ~ UF-02-12), IF-03의 UF-03-28, IF-04·IF-05를 import하지 않습니다. import 그래프 검사 대상에 넣습니다.
- **메모리:** antenna_axes는 K × 9 float64(900 펄스에서 65 kB)입니다. 화소별 ψ_c는 Ny × Nx float64(격자 한 장 크기)입니다. 빔 중심 탐색은 펄스 × 화소 비교라 화소 타일 × 펄스 블록 단위로 나눕니다(CPU), GPU는 화소당 스레드입니다.
- **남은 위험:**
  - Dryden 원문 대조(P21-D10)는 2026-12-19에 끝났습니다. UF-02-09의 v·w 축 길이 규약은 MIL-F-8785C의 L_u = L_v = L_w로 확정합니다.
  - GPU BP 커널에 화소별 창 중심 배열을 넣는 일이 이 확장에서 가장 큰 코드 변경입니다.
  - ACCC 도플러 중심은 장면 대비·빔 모양의 비대칭에 치우칠 수 있습니다. CRAB0-D는 균일 면이고 패턴이 대칭이라 ±0.02 PRF 안으로 봅니다. 수치는 UF 설계에서 확인합니다.
  - 빔 중심 탐색의 펄스 × 화소 비용은 큰 격자(예: GEOREG0 53만 화소 × 수천 펄스)에서 큽니다. GEOREG0는 자세 지향을 쓰지 않으므로 수락에는 영향이 없습니다.


### 2026-12-20 — P2-2 IF 설계 (REQ-057 ~ REQ-061)

새 IF 없이 기존 IF의 선택 필드와 새 UF 15개를 더했습니다(`rd/if_decomposition.md` §P2-2 추가). 기존 필드는 바꾸거나 지우지 않았습니다. 요구사항 감사(2026-12-20)와 원문 대조(Q-65, Q-66)에서 넘어온 두 가지를 아래 결정에 담았습니다. 하나는 F-284(UF-05-09가 경사거리 이동을 지면 격자 간격으로 나눔)이고, 다른 하나는 IF-08의 독립 P.676 구현과 검증 예제 기준값입니다.

**설계 결정 (사용자 승인 2026-12-20: P22-D6·D7·D10을 확인했고, 나머지도 설계안대로 승인)**

| # | 결정 | 이유 | 검토한 대안 |
|---|---|---|---|
| P22-D1 | 새 IF 없음. 대기 모델은 IF-04의 공유 UF(UF-04-18 ~ UF-04-25, `radarsim/atmosphere.py`, xp 공용)이고, IF-01이 검증 중에 UF-04-21로 AtmosphereModel을 한 번 만들어 DerivedQuantities.atmosphere에 둠. IF-04·IF-05·IF-06·IF-07이 같은 모델을 씀 | raw와 보상이 같은 모델·매개변수여야 합니다(P2-A17). 지연·감쇠는 쌍(펄스 × 산란체·화소)마다 기여 계산과 BP 커널 안에서 구하므로 IF 경계로 떼어 낼 수 없습니다. 모델 생성(기체 누적표)은 config와 f_c만의 함수라 검증 단계에서 한 번 만듭니다(P2-1의 FlightStates와 같은 원칙). | 대기 전용 새 IF(쌍별 계산이 기여·BP 안에 있어 경계가 형식뿐), 소비 IF마다 모델 생성(누적표가 넷, 반올림 차) |
| P22-D2 | 다리 기하: 송신 다리 = 송신 위치 p_k ↔ x, 수신 다리 = 등속 외삽 수신 위치 p_k + v_k τ_vac ↔ x, 길이 R_rx = cτ_vac − R_tx(지금 exact 지연의 닫힌 해). 수신 안테나 높이는 h_k + (v_k·up_k)τ_vac. stop_and_go 결상은 수신 다리 = 송신 다리. 경로 앙각은 sin θ = (p − x)·up_x / R | 쌍마다 측지 변환을 하지 않아도 됩니다. 높이 근사의 오차는 (\|v\|τ)²/(2R_e) ≈ 10⁻¹⁰ m입니다. 대기 지연을 수신 위치에 되먹이지 않는 오차는 v·ΔL/c ≈ 10⁻⁶ m(X 대역 위상 약 2·10⁻⁴ rad)입니다. | 쌍마다 수신 위치의 측지 높이(큰 장면에서 비용 큼), 두 다리를 같게 둠(exact raw와 다리 길이가 다름) |
| P22-D3 | 감쇠는 높이 누적표: Γ_gas(h) = ∫₀^h γ_gas dh′를 0 ~ 100 km, 10 m 간격으로 만들고(노드 사이 Simpson 누적, 노드 사이 선형 보간), 다리 감쇠 A = R·(Γ(h_a) − Γ(h_x))/(h_a − h_x). h < 0은 γ(0)으로 선형 연장, \|h_a − h_x\| < 1 mm면 γ(h̄)·R. 굴절률도 같은 꼴(F(h) = N_s H(1 − e^{−h/H}), h < 0은 N_s·h)이고 expm1로 상쇄를 피함. 강우는 닫힌 식 γ_R(θ, τ)·R·(min(h_a, h_R) − min(h_x, h_R))/(h_a − h_x) | 직선 위 높이가 선형이라(평탄 세계) 이 식이 정확합니다(곡률은 Q-62대로 같은 식, 처짐 오차는 REQ-060 예산). 표 보간 오차는 Δh²/8·\|γ′\| ≈ 10⁻⁷ dB로 0.001 dB 허용치보다 훨씬 작습니다. 표 계산은 10⁴ 높이 × 79 선이라 수 ms입니다. | 쌍마다 수치 적분(비용 수십 배), 기체 감쇠를 지수 함수로 근사(P.835 프로파일이 지수가 아니어서 0.001 dB를 보장할 수 없음) |
| P22-D4 | 수신창: refractivity가 있으면 IF-01이 먼 끝만 ΔL_max·1.01만큼 늘림(장면·격자 경계 점과 궤적 첫·중앙·끝 펄스의 한 다리 닫힌 식 최댓값). 가까운 끝은 그대로 | 에코는 거리 R + (ΔL_tx + ΔL_rx)/2에 옵니다. ATM0F의 ΔL 약 7.2 m는 PSF 여유(±16 해상도 셀, 약 4 m)보다 큽니다. 미보상 결상은 진공 시각을 쓰므로 가까운 끝을 옮기면 격자 가까운 끝이 창 밖으로 나갑니다. | 양 끝 이동(미보상 결상에서 ImagingError), PSF 여유에 맡김(ATM0F 원거리 에코가 잘림) |
| P22-D5 | 보상: true면 IF-05 BP 지연 = 고른 지연 모델의 τ_vac + Δτ(UF-04-05 선택 인자), IF-06 K_g의 펄스 항 P_k × 10^{−(A_tx + A_rx)/10}(결합점·펄스마다). false면 둘 다 진공. UF-05-09 예산은 진공 지연 차 | K_g가 펄스별 합이므로 감쇠를 펄스 항에 넣으면 결상 이득과 같은 규약이 됩니다. 감쇠를 BP 진폭에서 되돌리면 잡음도 커지고 보정 IF와 책임이 겹칩니다. | σ⁰에 개구 중심 감쇠 하나를 더함(개구 안 변화는 작지만 BP·K_g와 규약이 다름), BP에서 진폭 보상 |
| P22-D6 | 편파 다리: 채널 S_pq의 q가 송신 다리, p가 수신 다리(BSA 관례). rain이 있는데 radar.polarization이 없으면 missing_required(key="radar.polarization"). gases·refractivity만이면 편파가 필요 없음 | 강우 감쇠가 H·V에서 다르므로(ATM1 HH 1.60, VV 1.47 dB) 단일 채널 실행에도 편파가 정해져야 합니다. P1-2의 scattering 면과 같은 규칙입니다. HV·VH는 두 다리의 기하가 거의 같아 할당에 따른 차가 무시할 만합니다. | 편파가 없으면 HH로 계산(사용자가 모르는 채 H 감쇠를 받음), H·V 평균(물리 근거 없음) |
| P22-D7 | config 키: scene.atmosphere {refractivity {surface_n, scale_height_m}, gases {rho0_gm3}, rain {rate_mm_h, height_m}}, processing.atmosphere_compensation. 요구사항 기호 N_s·H_m이 surface_n·scale_height_m | 기존 키의 소문자·단위 접미사 관례(sigma0_db, u10_m_s, canopy_height_m)를 따릅니다. N_s는 N-unit라 접미사가 없습니다. | n_s·h_m(기호를 그대로 씀, H_m이 높이로 읽힘), 단위를 접미사로 쓰지 않는 이름 |
| P22-D8 | P.676 선 목록과 P.838 상수의 두 옮김: 사슬(UF-04-19·UF-04-20)은 원문 PDF에서 생성 스크립트로 만든 상수 모듈(원문 sha256·쪽·표 번호 기록), IF-08(UF-08-50)은 다른 추출 경로(글자 위치 기반)로 따로 옮긴 표. 두 표의 일치(완전 동일), IF-08 구현 대 검증 예제(상대 10⁻⁶), 사슬 대 IF-08(γ 1 %, REQ-058)을 시험 | 한 표를 공유하면 순환 판정입니다(F-276). 손으로 옮기면 오류 위험이 크고, 검증 예제가 오류를 걸러도 원인을 찾기 어렵습니다. 원문은 `reference/`(git 제외)에 있어 수락 시험은 저장된 상수와 기준값만 씁니다. | 한 표 공유(순환), 손 옮김 |
| P22-D9 | F-284 수정 범위: UF-05-09의 거리 이동과 결합 이동을 판정 점의 개구 중심 입사각으로 지거리에 투영(/ sin θ_i)한 뒤 지거리 격자 간격으로 나눔. 방위는 그대로. IF-08 UF-08-04의 거리 이동 dr도 같은 잘못이라 함께 고침(결합 이동은 이미 sin으로 나눔). 코드 변경 전에 회귀 해시를 기록하고, UF-05-09가 고른 지연 모델이 바뀌는 회귀 장면이 있으면 보고 | 경사거리 이동을 지면 간격으로 바로 나누면 sin θ_i배(look 45°에서 0.71배) 작게 잡힙니다. 수정은 더 보수적이라 stop_and_go가 exact로 바뀌는 장면이 생길 수 있고, 그 장면은 SLC가 바뀝니다. | UF-05-09만 고침(IF-08 기준 예산이 같은 잘못을 남김), 경사거리 화소로 판정(격자는 지면 좌표라 화소의 뜻이 달라짐) |
| P22-D10 | metadata.atmosphere의 기준점은 격자 중심 화소와 그 처리 개구 중심 펄스. IF-12 정답 지도는 진공 기하(참 위치) 그대로. 화소별 지연·감쇠 지도 산출물은 두지 않음 | 보상 영상은 정답 지도와 맞고, 미보상 영상의 어긋남은 metadata와 IF-08 예측으로 알 수 있습니다. 지도 산출물은 REQ 범위 밖입니다. | atmosphere_maps 선택 산출물(P2-5 대기 보정 시험에 쓸 수 있음. 필요하면 그때 선택 산출물로 더함) |
| P22-D11 | GPU: 합성(UF-04-15 GPU)은 같은 xp 공용 함수(UF-04-22 ~ UF-04-25)를 cupy 배열로, BP·K_g CUDA 커널은 같은 닫힌 식과 누적표 선형 보간을 장치에서 평가. 곡률 장면의 산란체·화소 측지 높이와 상향 벡터는 호스트에서 한 번 구해 올림 | 합성 GPU 경로는 이미 [P, C] cupy 배열 식이라 같은 함수를 쓰면 CPU와 식이 하나입니다. BP·K_g는 화소당 스레드 커널이라 쌍별 배열을 만들 수 없습니다. 높이는 화소·산란체마다 한 번이라 호스트 계산이 쌉니다. | 쌍별 대기 항을 호스트에서 만들어 올림(K × 화소 배열, 메모리 초과), 커널 안 측지 변환(코드 중복) |

**수락 장면 config 표**

공통: radar는 `scenarios.geom0_config("X")`의 radar 블록(f_c 9.65 GHz, B 600 MHz, PRF 300 Hz, look 45°, right)이고, frame은 {lat0 37.5°, lon0 127.0°, h0 0 m}입니다. noise.enable는 false이고, grid는 GEOM0 규칙(해상도 단위 / 2)입니다. 대기 블록 없는 짝 실행은 같은 config에서 scene.atmosphere와 보상 키만 뺀 것입니다. 정확한 좌표는 UF 설계의 시나리오 도우미(`scenarios.atm0_config` 등)에서 정합니다.

| 장면 | platform | scene·대기 | grid | processing·실행 |
|---|---|---|---|---|
| ATM0 | GEOM0 직선(고도 5 km, 100 m/s) | scene.atmosphere {refractivity {}, gases {}}; 점 표적 σ 1 m² 셋(지거리 −400, 0, +400 m, 방위 0, z 0); earth_curvature 없음 | 세 표적과 미보상 예측 위치(지거리 약 +2.3 m)를 ±16 해상도 셀 여유로 덮음: 지거리 −410 ~ +410 m × 방위 ±45 m(구현 반영 2026-12-21: 방위 ±16 셀 칩이 ±36 m라 ±20 m에서 넓힘) | 보상 true·false 두 실행. 위상 이력 대조(REQ-057)는 raw의 원점 표적 응답 대 짝 실행 raw |
| ATM0F | 직선, 고도 12 km, 100 m/s, look 75° | scene.earth_curvature true; 대기 ATM0와 같음; 점 표적 하나(빔 중심 지면점, 측지 높이 0, 수평 약 44.8 km) | 참 위치와 미보상 예측 위치(지거리 약 +7.4 m)를 ±16 해상도 셀 여유로 덮음(지거리 약 −6 ~ +14 m × 방위 ±45 m, 구현 반영 2026-12-21: 방위 칩 여유), z = 타원체 높이 h0 | 보상 true·false. 미보상 측정의 칩 중심은 IF-08 예측 위치 |
| ATM1 | GEOM0 | scene.atmosphere {gases {}, rain {rate_mm_h 10, height_m 3000}}; 원점 점 표적 scattering_matrix [[[1, 0], [0.5, 0]], [[0.5, 0], [1, 0]]] | GEOM0 격자(원점 칩) | radar.polarization HH, HV, VH, VV 네 실행, 보상 false. 짝: 대기 없는 네 실행 |
| ATM1S | GEOM0 | ATM1 대기; 원점 중심 400 m × 400 m 균일 거친 면(sigma0_db −10 dB, density 10) | 면을 덮음(면 마스크는 IF-08: 경계에서 3 해상도 단위 안쪽) | HH, VV; 보상 true·false. 짝: 대기 없는 같은 장면 |
| TURN0 | flight_plan: LEVEL0의 start·course·airspeed, segments [{level, 10}, {turn, 10, bank_deg 30, roll_rate_deg_s 10}, {level, 10}] | attitude.antenna stabilized; 점 표적 없음(예산만) | 판정 점 다섯: t = 15 s 빔 중심 지면점을 중심으로 한 200 m × 200 m 격자의 네 모서리·중심 | platform.t0_s를 15 s 개구 중심이 되게 둠. 결상 없이 UF-08-53 예산만(REQ-060). TURB0A는 P2-1 표 그대로 |

**바뀌는 경로와 회귀 장면의 짝 (REQ-061)**

| 바뀌는 경로(대기 키가 없을 때 그대로여야 함) | 확인하는 회귀 장면 |
|---|---|
| IF-01 스키마·정규화·config_hash(대기 키 생략), 수신창(굴절률 없음 → 늘리지 않음) | 회귀 전체(REQ-056 회귀 장면, ATT0, CRAB0, TURB0A, CURV0) |
| UF-04-14 기여(atmosphere None)와 GPU 합성 | P0 기준 5종(CPU), P0·P1-3 GPU 회귀 기록 |
| UF-04-05 지연 함수(atmosphere 인자 None)와 UF-05-07 BP CPU·GPU 커널 | P0 기준 5종, REQ-013 외부 곡선 궤적, REQ-015 부개구 장면 |
| UF-05-09 화소 환산 수정(F-284) | 회귀 전체. 장면마다 고른 지연 모델을 변경 전 기록과 비교하고, 바뀐 장면은 보고(SLC가 바뀜) |
| UF-06-02 K_g(보상 없음) CPU·GPU | P0 기준 5종의 σ⁰, GEOREG0 σ⁰ |
| IF-07 metadata(atmosphere 생략) | 회귀 전체(산출물 sha256) |

**자체 점검**

- **회귀:** scene.atmosphere가 없으면 IF-01(정규화·해시·창), IF-04(UF-04-25를 부르지 않음), IF-05(atmosphere None), IF-06, IF-07(키 생략), IF-09(스트림 그대로)가 모두 P2-1 경로입니다. 산출물을 바꿀 수 있는 곳은 UF-05-09의 화소 환산 수정 하나이고, 지연 모델 선택이 바뀔 때만입니다(P22-D9).
- **독립성:** UF-08-50 ~ UF-08-55는 사슬의 대기 모듈과 IF-04·IF-05·IF-06을 import하지 않습니다. import 그래프 검사 대상에 넣습니다. 선 목록은 두 추출 경로로 옮기고 서로 대조합니다(P22-D8).
- **메모리:** 기여 청크(≤ 2²⁰ 쌍)마다 float64 [k, n_c] 배열 여섯 개 정도(높이 둘, 수신 다리 길이, 앙각, 결과 둘), 약 50 MB가 더해집니다. GPU도 같습니다. 기체 누적표는 10⁴ float64입니다. BP 보상은 화소 높이 지도 Ny × Nx float64(격자 한 장 크기)를 더합니다.
- **계산량:** 쌍마다 지수 둘, 표 보간 둘, 강우 식 하나입니다. 합성·BP 시간이 늘지만 REQ-061은 상한 없이 기록만 합니다.
- **남은 위험:**
  - GPU BP 커널과 K_g 커널에 대기 항을 넣는 일이 가장 큰 코드 변경입니다.
  - ATM0F의 미보상 이동은 약 57 화소라 격자가 참·예측 위치를 모두 덮어야 합니다. 격자 크기는 UF 설계에서 IF-08 예측으로 확인합니다.
  - ATM0F는 직선 궤적과 earth_curvature를 함께 씁니다. P2-1 수락(CURV0)은 flight_plan이었으므로 직선 + 곡률 경로를 UF 설계에서 확인합니다.
  - P22-D9의 수정으로 stop_and_go가 exact로 바뀌는 회귀 장면이 있으면 REQ-061 회귀 판정에서 그 장면을 따로 다룹니다(사용자 보고).
