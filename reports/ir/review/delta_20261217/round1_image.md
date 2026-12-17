# Delta round 1 — 영상 경로 (①+②) 보고

검토 범위: `git diff 6f764c1 76f52e1` 중 src/irsim/render/{view,raster,shadow}.py, radiometry/radiance.py, scene/materials.py, runner/run.py, config/schema.py, types.py, errors.py. 계약: REQ-029, REQ-032, UF-04-12/13, UF-07-07/08, A19.
탐침 폴더: `C:\Users\user\AppData\Local\Temp\claude\s\644421472886\scratchpad\review\image` (아래 탐침 경로는 이 폴더 기준 파일명이며, 출력은 같은 이름의 `.out`에 저장됨). 실행: `PYTHONIOENCODING=utf-8 PYTHONPATH=<repo>/src python <probe>.py` (탐침 폴더에서).

### 발견

- ID: D1-I-01 / 심각도: MEDIUM / CONFIRMED
  위치: src/irsim/render/view.py:206-207, :299, :222 / 인용: "PEEL_REL = 1e-5        # a deeper pane must have 1/z this much smaller (relative) than the one in front (REQ-032)", "SUN_PEEL_M = 1e-3      # and lie this much farther from the sun"
  요지: 시선 쪽 깊이 벗기기는 1/z의 상대 간격(1e-5)이라 거리 R에서 약 1e-5·R 안의 판을 한 장으로 합치는데, 햇빛 쪽은 절대 1 mm로 벗긴다. 같은 기하가 영상에서는 판 1장(τ), 햇빛에서는 2장(τ²)으로 세어지고, 시선 쪽 합침은 잘림으로도 세어지지 않아 경고가 없다. GEOM-IR0(중앙 거리 4242 m)에서 합침 간격은 약 4.2 cm → 복층 유리(12–20 mm 간격)나 두께가 있는 닫힌 판(앞·뒷면 6 mm)이 해당한다.
  재현: 같은 소재(τ_sw 0.7) 판 두 장을 z 3과 z 3+d에 두고 SW 정오 렌더링 → d = 500/50 mm: view layers=2, 판 아래 판 sun_factor 0.49; d = 12/6/2 mm: view layers=1, glass_deeper_samples=0, glass_layers_truncated 없음, 그러나 판 sun_factor는 여전히 0.49(77 %). 기대: 시선·햇빛이 같은 판 수를 세거나(같은 규칙), 합쳐진 판을 진단으로 남김. (탐침: p1_close_panes.py)
  제안: 시선 쪽 간격도 거리 기반 절대값(예: 1 mm를 1/z로 환산, Δq ≈ Δz·q²)으로 맞추거나, 반대로 햇빛 쪽을 같은 상대 규칙으로 맞춘다; 최소한 A19에 "간격 1e-5·R 미만의 판은 영상에서 한 장"을 적고 진단으로 센다.

- ID: D1-I-02 / 심각도: MEDIUM / CONFIRMED
  위치: src/irsim/render/view.py:216-224 (햇빛 쪽 벗기기), :293 (시선 쪽만 잘림 계수), src/irsim/runner/run.py:366 / 인용: "for _ in range(max_layers):", "diag[\"glass_layers_truncated\"] = int(gl.mask.sum())"
  요지: max_glass_layers는 햇빛 쪽 판 그림자 지도 벗기기도 자르지만, 그 잘림은 세지도 경고하지도 않는다. A19는 "시선과 햇빛 모두 … render.max_glass_layers장까지 … 더 깊은 판은 빠지고 경고 GLASS_LAYERS_TRUNCATED가 납니다"라고 적어 설계-코드 불일치. 잘린 표본은 햇빛이 많게(τ^L 대신 τ^(L−1) 등) 나온다.
  재현: 판 A(z 3, 반폭 7)와 높이 떠서 시야 밖으로 투영되는 판 B(z 20, 반폭 6), 같은 τ 0.7, SW 정오, max_glass_layers = 1 → 태양 쪽으로 두 판을 지나는 판 위 표본 9901개의 sun_factor = 0.7(기대 0.49), glass_layers_truncated = 0 → 경고 없음. max = 4이면 0.49. (탐침: p3b_sun_truncation_silent.py; 시선도 겹치는 장면 p3_sun_truncation.py에서는 시선 쪽 잘림 7171 때문에 우연히 경고가 남)
  제안: _pane_shadow_maps에서 max_layers장째 뒤에 비지 않은 지도가 남는지 한 장 더 벗겨 보고, 남으면 표본 수(또는 텍셀 수)를 별도 진단(예: glass_sun_layers_truncated)으로 세어 같은 경고에 합친다.

- ID: D1-I-03 / 심각도: MEDIUM / CONFIRMED
  위치: src/irsim/runner/run.py:160, src/irsim/render/view.py:278, src/irsim/radiometry/radiance.py:92 (+ src/irsim/interop/texture.py:161) / 인용: "return lut[np.asarray(ctx.mesh.material_idx, dtype=np.int64)]", "pane = tau_face > 0", "rho = 1.0 - eps - (0.0 if tau_band is None else …[mat_idx.reshape(-1)])"
  요지: 판 여부는 면 소재(재질 지도 면은 중앙 텍셀 소재)로 정하고, 복사의 ρ = 1 − ε − τ는 표본 텍셀 소재로 정한다. 재질 지도(REQ-023)가 면의 일부 텍셀에 유리 소재를 주면 그 표본은 불투명으로 그려지면서 ρ가 τ만큼 줄어 에너지가 사라진다(뒤는 보이지 않음). 반대로 중앙 텍셀이 유리인 면은 불투명 텍셀 부분까지 불투명 그림자 지도에서 빠져 τ 그림자만 드리운다. 진실 소재는 "유리"인데 glass 층이 없는 상태가 된다. REQ-029 Inputs는 "면 소재"만 정의해 재질 지도 경우가 설계 공백.
  재현: MW 밤, 판 면의 material_idx를 불투명(hot_test)으로 두고 텍셀 소재만 판(ε 0.25, τ 0.5)으로 주는 가짜 재질 지도 → 중앙 표본 L = 3.1468e-01 = ε_g·B̄(300)만(유리 합성 기대 3.0489e+00), glass layer 없음, 진실 소재 = 판. (탐침: p5_texture_glass.py) 실제 지도 파일에서의 빈도는 재지 않음(중앙 텍셀 기준이라 창 영역 경계 면에서 주로 발생할 것으로 봄 — PLAUSIBLE).
  제안: 재질 지도 LUT가 τ > 0 소재를 낼 수 있으면 ConfigError로 막거나(가장 단순), 판 판정을 지도 전체 소재 집합으로 하여 혼합 면에 경고를 낸다.

- ID: D1-I-04 / 심각도: LOW / CONFIRMED
  위치: src/irsim/render/view.py:234, src/irsim/render/shadow.py:112 / 인용: "factor = np.where(lit == 0, factor * tau, factor)", "lit = (k <= q + bias) & (c > 0)"
  요지: lit_by_shadow_map은 n·s ≤ 0이면 가림과 무관하게 0을 돌려주므로, 태양을 등진 표본은 태양 쪽에 판이 없어도 sun_factor가 τ^(층 수)가 된다. REQ-032 출력 정의("태양 쪽으로 지나는 판마다 τ를 곱한 값")와 다르다. 현재 소비자는 cos_i(= 0)뿐이라 복사휘도는 영향 없음.
  재현: 판 지도(τ 0.7, 2층)에서 판과 먼 점 (35, 35, 0): 법선 = ŝ → 1.0, 법선 = −ŝ → 0.49, 법선 = +z → 1.0. 기대: 셋 다 1. (탐침: p4_backfacing_factor.py)
  제안: _sun_through_glass에서 c > 0 조건을 빼고 가림만 보는 비교(k ≤ q + bias)를 쓰거나, 등진 표본은 factor 1로 둔다.

- ID: D1-I-05 / 심각도: LOW / CONFIRMED
  위치: tests/ir/integration/test_glass_layers_integration.py:191-200 / 인용: docstring "Then every layer's mask, faces and sun factors are identical." vs 본문 "assert np.array_equal(a.sample.sun_factor, b.sample.sun_factor)"
  요지: REQ-032 수용 기준 "CPU·GPU의 판 층과 sun_factor가 같다"를 맡은 시험이 불투명 표본 sun_factor만 비교하고 .behind 층의 mask·face는 보지 않는다(첫 층은 test_glass_integration이 봄). 
  재현: 탐침으로 직접 비교한 결과 현재는 모든 층 mask·face_idx·range_m·sun_factor와 diag가 CPU = GPU(REQ-032 장면, 50 mm 간격 장면 모두) → 결함은 없고 시험 빈틈만. (탐침: p7_cpu_gpu_layers.py)
  제안: 시험 본문에 .behind 체인을 따라 mask·face_idx·sun_factor 비교를 추가한다.

- ID: D1-I-06 / 심각도: LOW / CONFIRMED
  위치: src/irsim/render/view.py:193 / 인용: "Panes behind the first one are not seen (A19)."
  요지: REQ-032 이후 render_view가 below로 더 깊은 판을 다시 glass_layer에 넣으므로 docstring이 낡았다(UF-04-13 설계 문구는 갱신됨). 사문.
  제안: "더 깊은 판은 render_view가 below로 벗겨 다시 부른다"로 고친다.

- ID: D1-I-07 / 심각도: LOW / PLAUSIBLE
  위치: src/irsim/render/view.py:216-224 (모든 τ 무리의 모든 층 ShadowMap을 리스트에 보관) / 인용: "maps.append(smap)", "out.append((float(tau), maps))"
  요지: 판 그림자 지도는 τ 무리 수 × 층 수만큼 프레임마다 새로 만들고 동시에 보관한다(key float32 + tri_id int32). 지도 한 장이 MAX_TEXELS_SIDE 8192²이면 512 MiB라, τ 무리 3–4개 × 2–3층이면 프레임당 수 GB 호스트 메모리와 그만큼의 래스터 시간. 시선 쪽에는 서로 다른 τ 수 상한도 없다(열 쪽 REQ-033만 ≤ 8).
  재현(소규모 실측): 88×88 FPA·지도 약 900×1000, 서로 다른 τ 4장 → 그림자 지도 9장, render_view CPU 0.06 → 0.24 s, GPU 0.03 → 0.14–0.15 s(max 4와 16 같음). 8192² 경우는 계산값(512 MiB/장)이고 실측 안 함. 실측 방법: 330 m 이상 범위의 장면에 판 무리 3개를 두고 tracemalloc/RSS로 render_view 피크를 잰다. (탐침: p6_timing.py)
  제안: 지도마다 바로 계수를 누적(불투명 표본 + 각 판 층 표본을 한 번에 모아 lookup)하고 지도를 버리거나, tri_id를 보관하지 않는다.

### 설계 메모 (결함 아님 — 그러나 처분 대상)

- ID: D1-I-N01 / 햇빛 쪽 벗기기 간격(1 mm)보다 lit 판정 편향(1.5·texel·min(tanθ_i, 10))이 커서, 앞 판에서 편향 거리 안에 있는 뒤 판·물체는 벗겨진 지도가 있어도 τ를 받지 않는다 / 관측: p1 장면(텍셀 0.04 m, tanθ_i 0.26)에서 편향 ≈ 0.015 m — 12 mm 복층 유리의 안쪽 판은 sun_factor 1이 될 것으로 계산됨(이 장면에서는 그 판이 영상에 안 보여 직접 측정 못 함). 불투명 접촉 그림자도 같은 편향을 쓰는 기존 설계 / 한계: 안쪽 판이 보이는 가까운 거리 장면으로 측정하지 않음(PLAUSIBLE). D1-I-01과 함께 "얇은 간격 판"의 규칙을 한 곳에 정리할 것을 권함.
- ID: D1-I-N02 / ε + τ ≤ 1 검사는 실행 대역 하나에만 한다(materials.py:174-178). 다른 대역의 잘못된 값은 그 대역을 실행할 때 비로소 ConfigError / 근거: REQ-029 "ε + τ ≤ 1"은 대역별 값이라 실행 대역 검사로 계약 위반은 아님 / 한계: 소재 DB 검증 도구가 따로 있는지 보지 않음.
- ID: D1-I-N03 / 같은 판 무리 안에서 상대 1e-5 이내 두 판(동시 겹침, 동일 면 중복)은 한 장으로 합쳐짐 — 두 면으로 된 단면 판(양면 복제)을 τ²로 세지 않게 하는 의도로 보이며 그 자체는 타당. 다만 D1-I-01처럼 간격 기준이 거리에 따라 변한다는 점은 문서화 필요.
- ID: D1-I-N04 / 합성은 앞 판의 시선 천정각으로 L_path를 빼는데(radiance.py composite_glass), 같은 광선의 두 표본은 (o_z − p_z)/t = −d_z로 θ가 같다(땅 표본도 z=0 교점이라 동일). 대기 모델이 θ만의 함수인 한 정확 — REQ-029 수용 기준 3(1e-12)이 이를 시험함.

### 확인한 것 (문제없음)

- 지정 시험 5개 파일 실행: 42 passed (18 s), GPU 표시 시험 포함 skip 없음.
- 판이 없을 때 이전과 같음: pane = None이면 keep 전부 True, faces=None, sun_factor None → `_sun_factor`=1.0, ρ = 1 − ε − 0.0(부동소수 동일) — 코드로 확인.
- 래스터 below: CPU `_eval`이 q를 float32로 돌려 `q < lim`(float32)과 GPU `f < below`(float32)가 같은 비교 — CPU/GPU 동치(p7: 모든 층 mask·face·range·sun_factor·diag 비트 동일).
- 시선 벗기기 불변식: 층 k의 래스터는 층 k−1 mask 밖에서 below = −inf라 mask(k) ⊂ mask(k−1)(GlassLayer.behind 계약) 성립; 첫 판이 불투명 면 뒤이면 더 깊은 층도 없음.
- 합성 순서: compute_radiometry가 panes를 앞→뒤로 모아 reversed로 뒤부터 L ← L_k + τ_k(L − L_path) 적용, 온도·V_sky는 최종적으로 첫 판 값 — REQ-032 해석식 시험(1e-9)과 일치.
- 잘림 진단: depth == max에서 한 층 더 래스터해 mask 수를 세고, run_frame이 프레임 합산, _run_once가 GLASS_LAYERS_TRUNCATED 경고(WARNING_CODES 등록) — 시선 쪽은 맞음(D1-I-02는 햇빛 쪽).
- 그림자 지도 격자 공유: 범위가 선택 면이 아닌 메시 전체 + 표본 상자라 같은 τ 무리의 벗긴 지도들이 같은 격자(below 모양 검사 bad_below도 있음).
- composite_glass 입력 검사(길이 불일치, τ ∉ [0,1]), L_behind ≥ L_path라 합성 결과 음수 불가.
- 설정 경로: schema render.max_glass_layers int [1, 16] 기본 4 → run_frame이 int로 넘김, render_view가 < 1을 RenderError로 막음.
- P1 경로: host·device 모두 ρ = 1 − ε − τ(gray는 tau_scalar, lobe BRDF는 rho_dhr가 τ를 뺌)로 일관.
- 백페이스 진단 분리: 유리 너머 표본은 glass_back_face_samples로 따로 세고 FACES_SEEN_FROM_BEHIND 집계에서 빠짐.

### 커버리지

- 읽은 파일: 위 9개 소스의 diff 전체, view.py(resolve_visibility·truth_layers·render_view 전체), shadow.py lit_by_shadow_map, raster.py _prepare/_eval, interop/texture.py(재질 지도), run.py 진단 집계·경고부, rd/ir/requirements.md REQ-029·REQ-032, rd/ir/uf.md UF-04-12/13·UF-07-07/08, A19, tests/ir/integration/test_glass_layers_integration.py 전체, 관련 단위 시험 요지(test_rasterizer below 2개, test_shadow_map below, test_glass_integration CPU/GPU).
- 돌린 탐침: p1_close_panes.py, p3_sun_truncation.py, p3b_sun_truncation_silent.py, p4_backfacing_factor.py, p5_texture_glass.py, p6_timing.py, p7_cpu_gpu_layers.py (모두 결정적 기하 장면; 무작위 표본 탐침은 하지 않음 — 입력 공간이 판 간격·층 수·τ 무리 수로 작고, 경계는 위 장면들로 직접 찍음).
- 못 본 것: 전체 tests/ir(6분) 미실행; 8192² 지도 크기의 실제 메모리·시간(계산만, D1-I-07); 실제 재질 지도 파일에서 유리 텍셀이 섞이는 빈도(D1-I-03); P1 열 결합 경로(thermal_geometry.py, thermal/*) — 다른 검토자 범위; evidence_pack/ir/glass 재실행; 대기 모델의 θ 의존성 세부(D1-I-N04는 코드 읽기 근거).
