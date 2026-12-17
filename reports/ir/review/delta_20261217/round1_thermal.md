# Delta round 1 — 열 경로 (①+②) 보고

범위: `git diff 6f764c1 76f52e1` 중 src/irsim/render/thermal_geometry.py, thermal/{model,gpu,enclosure}.py, scene/thermal_scene.py, runner/run.py, config/schema.py, types.py (REQ-030·031·033).
탐침 폴더: `C:\Users\user\AppData\Local\Temp\claude\s\644421472886\scratchpad\review\thermal\` (아래 탐침 경로는 이 폴더 기준 파일명)

### 발견

- ID: D1-T-01 / 심각도: MEDIUM / CONFIRMED
  위치: src/irsim/thermal/enclosure.py:60 (및 :107, :115) / 인용: "hit &= z > p[:, None, 2]"
  재현: 바닥이 있는 닫힌 상자를 공간으로 적었고, 그 바닥이 z = 0에 있다(프로젝트 도우미 `tests/ir/ir_support.py::write_box_obj`의 기본값 z0 = 0). 이때 바닥 **밑**의 지면 셀 앞면 표본점(z = +1 mm)은 위로 쏜 선이 지붕만 만나서(바닥 z = 0은 점보다 아래) "안"으로 판정된다.
  · 단위(probe_enclosure.py): 6×6×3 m 닫힌 상자, 0.5 m 격자 → 바닥 z = 0에서 지면 셀 144개가 안쪽 앞면(기대 0), 바닥 z = 0.5 mm에서도 144(기대 0), 바닥 z = 5 cm에서 0.
  · P1 연결(probe_floor_box.py, CPU, concrete_wall 4×4×3 m 상자, ACH 0.5): z0 = 0 → `inside_fronts 16`, air_k 294.438 K. z0 = 0.002 m → `inside_fronts 0`, air_k 294.356 K. 형상은 2 mm만 다른데 공간 구성과 메타데이터가 달라진다.
  기대는 REQ-031 Inputs의 "바닥이 없으면 땅(z = 0)이 닫음"이다. 바닥이 있으면 그 밑의 땅은 공간 밖이어야 한다. 관찰은 바닥에 덮인 지면 셀이 h_inside·T_a·T_mrt로 공기와 열을 주고받고 `inside_fronts`에 세어지는 것이다.
  제안: 지면 셀(kind 1)의 앞면은 위로 쏜 선이 물체 삼각형을 만날 때 z ≥ 점 z − 2·SIDE_OFFSET_M 범위의 바닥 면도 세도록 판정 높이를 바꾼다. 또는 판정 점을 땅 높이(z = 0)로 두고 n_z < 0 면을 z ≥ 0에서 세게 한다. 이 경우를 단위 시험에 더한다.

- ID: D1-T-02 / 심각도: MEDIUM / CONFIRMED(측정 범위) · PLAUSIBLE(외삽)
  위치: src/irsim/thermal/enclosure.py:53-55 / 인용: "for s in range(0, points.shape[0], _CHUNK):" … "q = p[:, None, :2] + _JITTER - a[None, :, :2]                      # [m, T, 2]"
  재현(probe_inside_scale.py): 닫힌 구 메시의 모든 삼각형에 대해, locate_enclosures처럼 앞뒤 면 점을 `_inside`로 판정했다. CPU 단독이다.
  | 삼각형 T | 점 M | 시간 | 최고 메모리(tracemalloc) |
  |---|---|---|---|
  | 960 | 1 920 | 0.04 s | 0.10 GiB |
  | 3 968 | 7 936 | 0.72 s | 0.49 GiB |
  | 7 920 | 15 840 | 2.72 s | 0.96 GiB |
  | 16 128 | 32 256 | 11.85 s | 2.00 GiB |
  시간은 M·T에, 메모리는 2048·T·약 64 B에 비례한다. 외삽하면 T = 100k(상세 차량 OBJ, REQ-031이 예로 든 "차 안")에서 덩이 하나에 약 12 GiB, 약 8분이다. T = 300k에서는 약 37 GiB로 MemoryError가 예상된다. GPU 백엔드에서도 이 단계는 호스트에서 돈다. 크기 상한, 시간 감시, 메모리 예산이 없다. 기대는 run_thermal의 MEM_STATE_B처럼 예산 안에서 돌거나 미리 오류를 내는 것이다.
  제안: `_ahead_blocks`처럼 삼각형을 xy 격자에 버킷해 점-삼각형 쌍을 줄이거나, 덩이 크기를 T에 맞춰 메모리 예산(예: 256 MiB)으로 정한다. 상한을 넘으면 ConfigError나 경고를 낸다.

- ID: D1-T-03 / 심각도: LOW / CONFIRMED(열 쪽) · PLAUSIBLE(영상 쪽 비교)
  위치: src/irsim/render/thermal_geometry.py:165 (CPU), :299 (GPU) / 인용: "np.add.at(c, (k[m], g[m]), 1)", "counts[(long long)k * np_ + p] += 1;"
  재현(probe_panes.py 끝부분): τ 0.775인 판 한 장을 양면 메시(같은 자리의 삼각형 두 벌, 감는 방향 반대)로 만들고 천정 태양 아래 점의 lit를 구했다. 관찰은 0.600625(= τ²)이고, 기대는 0.775(판 한 장)이다. 6 mm 두께 판(위·아래 면)도 0.600625이다.
  영상 쪽(REQ-032)은 1/z 비 1e-5, 그림자 1 mm + 2⁻²⁰|q| 간격으로 벗기므로, 같은 자리의 두 면은 한 층으로 합쳐질 것으로 보인다(다른 검토자 범위라 실측하지 않았다). 그러면 REQ-033의 목적("영상과 같은 규칙")과 어긋난다. 실측 방법: test_glass_layers_integration의 장면에 양면 판을 넣고 sun_factor와 열 lit를 비교한다.
  제안: 같은 판 무리에서 깊이가 AHEAD_TOL 이상 1 mm 이하로 붙은 교차는 한 번만 센다. 또는 A19에 "판은 한 겹 메시(뒷면은 exposed/convective로 표현)" 조건을 적고, 같은 자리 면을 감지해 경고한다.

- ID: D1-T-04 / 심각도: LOW / CONFIRMED(동작) · PLAUSIBLE(현실 입력 빈도)
  위치: src/irsim/thermal/model.py:690, :702 / 인용: "self.ha = (np.bincount(self.fe, self.fw, self.n) + np.bincount(self.be, self.bw, self.n))"
  재현(probe_enclosure.py 끝): 마주한 면이 없는 공간(ha 0, ACH 0)은 `step_enclosure_air` 결과가 300 → 300 K 그대로이고 오류나 경고가 없다. 물체 재질 뒷면이 convective가 아니고(adiabatic·heat_flux·fixed_temp) 안에 지면·다른 물체도 없으면, 공간은 `inside_fronts 0, inward_backs 0`으로 조용히 무의미해진다. 메타데이터 수치로만 알 수 있다.
  제안: 공간마다 inside_fronts + inward_backs == 0이면 경고(예: ENCLOSURE_UNCOUPLED)를 낸다.

### 설계 메모 (결함 아님 — 그러나 처분 대상)

- ID: D1-T-N01 / 요지: 날을 건너는 일사 비율 캐시(UF-05-07, model.py:576·590)는 판·공간이 없는 실행의 결과도 바꾼다. REQ-030·031의 "없으면 이전과 같다"를 엄밀히는 깬다.
  관측(probe_litcache.py, 통합 시험의 유리 상자, CPU, spin-up 48 h): 기본 캐시와 LIT_CACHE_BYTES = 0(이전처럼 쓰던 방향만 재사용)을 비교했다. 면 온도 최대 차는 6.1e-5 K(float32 출력 단위 수준), lit_queries는 350 → 175로 반이 됐다. 재사용 오차의 상한은 이전과 같다(0.25°).
  한계: 이전 커밋을 직접 실행하지 않고 LIT_CACHE_BYTES = 0으로 흉내 냈다. 장면 하나, 하루 반만 봤다.

- ID: D1-T-N02 / 요지: 안쪽 앞면의 하늘 아닌 장파는 T_mrt(앞면 + 안을 향한 뒷면의 면적 평균)와 주고받는다. 그런데 안을 향한 뒷면(유리 안쪽)은 그 복사를 받지 않고 h·(T_a − T)만 받는다. 그래서 공간 안 복사 교환의 에너지가 닫히지 않는다.
  관련 계약: A20 "면끼리의 시야 인자는 풀지 않음", REQ-031 Constraints. 대표 입력(greenhouse_air.json enclosed, 15시): 슬래브 329.2 K, 유리 약 302.7 K. 어림 T_mrt 약 307 K에서 슬래브 36 m²의 장파 손실은 약 5 kW이고, 그중 유리 면적 몫(약 75 %)인 약 3.9 kW는 어느 면에도 흡수되지 않는다. 면별 energy_residual_rel은 이를 잡지 못한다.
  한계: 손으로 어림한 값이며 실행 중 합계를 재지 않았다. 검증 항목(A20 실측 대조)에서 다룰 사항이다.

- ID: D1-T-N03 / 요지: 바닥 없는 껍질이 땅에서 떠 있어도(z 0.5…3 m) 부피는 z = 0 기준 108 m³로 잡히고, 아래 지면 셀 144개가 안으로 판정된다(probe_enclosure.py). A20 "바닥 없는 껍질은 땅(z = 0)이 닫습니다"와 GroundModel "z = 0 plane"에 맞는 동작이다. 다만 옆이 트인 캐노피를 공간으로 적어도 경고가 없다.
  제안(선택): 공간 물체의 최저 z가 SIDE_OFFSET_M보다 크고 바닥 면(n_z < 0)이 없으면 경고한다.

- ID: D1-T-N04 / 요지: 공기와 면을 한 걸음 지연으로 결합한다(A20). 공기 단계는 (T_a, 면 평균, T_out)의 볼록 결합이라 유계이다.
  관측(probe_enclosure.py): 무작위 20 000 단계(부피 0.1…1e4 m³, ACH {0, 0.5, 30, 100}, hA {0, 1, 1e4}, dt 1…1e4 s)에서 범위 위반 0건이었다. AC 고정점(200·320 + G_v·300)/(200 + G_v)의 오차는 0.0, 부피 0·결합 0이면 ValueError이다. dt 민감도(A20, 0.7 K)는 시연 문구에 의존하며 다시 재지 않았다.

- ID: D1-T-N05 / 요지: pane_crossings는 모서리를 포함해서, 공유 모서리 위 점은 두 번 센다(docstring 명시). 열 표본점은 `_triangle_samples`·격자 셀 모두 rng 지터라 확률 0이다. 무작위 대조에서 불일치 0(아래).

### 확인한 것 (문제없음)

- 지정 시험 6개 파일: 40 passed (23.5 s).
- `pane_crossings` + `transmission`을 독립 Möller–Trumbore 전수 광선 판정과 비교했다(probe_panes.py, seed 7). 6회 × 점 400 × 삼각형 150(불투명 + τ 0.8·0.5·0.3 무리), 다중 판 점 242개 포함, 불일치 0(1e-12).
- PaneVisibility.fraction의 GPU와 CPU를 비교했다(면 300 × 표본 8, 무작위 방향 5개). 5개 모두 비트 단위로 같다(REQ-033 Constraint).
- 면별 h_c_f·t_air_f·t_back 덮어쓰기에서 CPU·GPU 스테퍼를 비교했다(probe_gpu_overrides.py). 모든 뒷면 종류, exposed 행(앞·뒤 면에 다른 덮어쓰기 값)까지 10단계에서 상대 최대 1.9e-16이다. exposed 뒷면 노드가 자기 면의 공기 변화에 반응하는 것도 확인했다. 기존 단위 시험은 convective/adiabatic만 덮으므로 이 경로는 새로 확인한 것이다.
- `_inside`·`shell_volume`: 닫힌 구(최대 16k 삼각형)에서 앞면은 모두 밖, 뒷면은 모두 안이었다. 바닥 없는 껍질 108 m³, 중첩 공간에서는 작은 공간이 이긴다(큰 공간 앞면 156 = 지면 144 + 작은 상자 바깥 면 12).
- 하루 시연 `evidence_pack/ir/glass/greenhouse_air.py`를 탐침 폴더에서 다시 실행했다(GPU, 62.8 s). 커밋된 greenhouse_air.json과 세 실행 모두 면 온도·air_k·inside_fronts(400)·inward_backs(2560)·경고가 완전히 같다(차 0.0).
- 메타데이터 `thermal.enclosures.<id>`의 키(volume_m3, air_changes_per_hour, inside_fronts, inward_backs, air_k)가 REQ-031 Outputs와 일치한다(model.py report → run.py thermal_report → build_metadata). 공간이 없으면 키가 없다(통합 시험).
- 꺼진 경로: thermal.enclosures가 비면 `enclosures=None` → `_EnclosureAir.n = 0` → `apply`가 forcing을 그대로 돌려준다. τ_s가 모두 0이면 PaneVisibility를 만들지 않고 v_sky_sw = None → 단파 가중은 v_sky이다. GPU `per_facet`는 스칼라를 채우고, 이것이 스칼라와 비트 단위로 같다는 것은 단위 시험이 덮는다.
- 실패 처리: GPU 판 커널의 예외는 BackendError/RenderError(gpu_oom)로 바뀌어 `_is_gpu_failure`의 CPU 재시도 경로를 탄다. too_many_pane_groups는 장치 실패가 아니어서 재시도하지 않는다(맞음). 설정 오류(unknown_object, duplicate_enclosure, enclosure_not_closed, missing_required, alpha + tau > 1)는 시험에서 확인했다.
- 지연 결합의 단계 순서: f_n1은 advance 전의 T_a, T_mrt로 만들어지고 enc.advance는 새 surf와 last_node를 쓴다. UF-05-07 문구("한 걸음 전 공기 온도")와 같다. lw 덮어쓰기에 쓰는 t_env는 forcing_at과 같은 값이라 (1 − v)σT_env⁴ 항이 정확히 상쇄된다.

### 커버리지

- 읽은 파일: 위 8개 파일의 diff 전부, thermal/model.py(ThermalStepper exposed/closed 경로, surface_forcing), thermal/facets.py(표본점 지터), types.py(GroundModel), rd/ir/requirements.md REQ-030~033, assumptions A19·A20, uf.md UF-05-07 문구, tests/ir/unit/test_enclosure.py, test_thermal_gpu.py(도우미), tests/ir/integration/test_enclosure_integration.py, tests/ir/ir_support.py(write_box_obj, p1_config), evidence_pack/ir/glass/greenhouse_air.py·json.
- 돌린 탐침: probe_panes.py, probe_enclosure.py, probe_gpu_overrides.py, probe_inside_scale.py, probe_litcache.py(+ litcache_out/), probe_floor_box.py(+ floor_out/), 시연 재실행 demo_air/ + demo_air.log.
- 못 본 것과 사유:
  - 전체 tests/ir(6분)는 예산 때문에 생략했다.
  - 이전 커밋(6f764c1)은 직접 실행하지 않았다(체크아웃 금지). N01은 캐시 0으로 흉내 냈다.
  - GPU `_bin_gpu`의 `_MAX_ENTRIES` 거칠게 하기 루프와 대형 장면 GPU 메모리(counts = 무리 수 × N_f × S × 4 B)는 측정하지 않았다.
  - 영상 쪽(view.py, raster.py, shadow.py, radiometry)은 범위 밖이다. D1-T-03의 영상 측 동작은 미실측이다.
  - dt 민감도(A20 0.7 K)는 다시 재지 않았다.
