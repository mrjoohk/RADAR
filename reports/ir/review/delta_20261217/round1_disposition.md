# Delta round 1 처분표 — 창유리 투과·실내 공기·판 뒤의 판 (REQ-029 ~ REQ-033)

- 일시: 2026-12-17 / 회차: 1 / 검토: 관점 ①+② 2기(영상 경로, 열 경로), 각자 독립(대화 맥락 없음)
- 대상: `git diff 6f764c1 76f52e1`의 IR 유리·공기 코드
- 보고 파일: `round1_image.md`, `round1_thermal.md`
- 앞 회차 처분표: 없음 — 첫 회차. 대장은 쓰지 않음(N/A).
- 처분 확인: 받아들인 지적은 모두 메인이 인용을 원문과 대조했고, 고친 뒤 새 시험을 두고 고친 곳을 되돌려 그 시험이 실패함(음성 대조)을 확인함.

| ID | 심각도 | 요지 | 처분 | 근거 | 시험·변이 | 재발 |
|---|---|---|---|---|---|---|
| D1-I-01 | MEDIUM | 시선 벗기기(1/z 상대 1e-5)와 햇빛 벗기기(1 mm)가 달라, 4.2 km에서 4 cm 안의 두 판을 시선은 한 장, 햇빛은 두 장으로 셈 | FIXED | view.py `_peel_below`: 시선 간격 max(1 mm, z·2⁻²⁰)(4.2 km에서 4 mm) | `test_panes_a_centimetre_apart_peel_in_view_and_sun`; 상대 1e-5로 되돌리면 실패 | NEW |
| D1-I-02 | MEDIUM | 햇빛 쪽 잘림을 세지 않고 경고도 없음(A19와 불일치) | FIXED | view.py `_sun_through_glass`가 한 층 더 만들어 세고 `glass_sun_layers_truncated`; run.py 경고에 합침 | `test_sun_layers_beyond_the_limit_are_counted` | NEW |
| D1-I-03 | MEDIUM | 재질 지도로만 칠한 유리: 불투명으로 그리면서 ρ = 1 − ε − τ라 τ만큼 빛이 사라짐 | FIXED | radiance.py: 불투명 패스는 τ = 0(p0·p1·GPU), `mapped_glass` 집계, 경고 MAPPED_GLASS_OPAQUE. 투명하게 그리는 것은 하지 않음(면 소재로만 판 판정, 한계로 남김) | `test_mapped_glass_on_an_opaque_face_is_drawn_opaque`; opaque 무시로 되돌리면 실패 | NEW |
| D1-I-04 | LOW | 태양을 등진 표본의 sun_factor가 τ^층수 | FIXED | `_sun_through_glass`: n·w > 0인 점만 곱함 | `test_points_facing_away_from_the_sun_keep_factor_one`; 되돌리면 실패 | NEW |
| D1-I-05 | LOW | GPU 시험이 뒤 층을 보지 않음 | REJECTED-MISQUOTE | `test_glass_layers_cpu_gpu_identical` 203–207행의 while 루프가 `.behind`를 따라 mask·face_idx·sun_factor를 비교하고 depth == 2를 확인함 | N/A(결함 아님) | — |
| D1-I-06 | LOW | glass_layer docstring이 REQ-032와 어긋남 | FIXED | view.py docstring 고침 | N/A(문구) | NEW |
| D1-I-07 | LOW(PLAUSIBLE) | 판 그림자 지도를 τ 무리 × 층 수만큼 동시에 보관 | FIXED | 지도를 한 장씩 만들어 모든 표본 묶음에 쓰고 버림 | 기존 햇빛 시험 전부 통과(동작 같음) | NEW |
| D1-I-N01 | 메모 | 햇빛 판정 편향이 1 mm 간격보다 커서 앞 판에 아주 가까운 면은 τ를 받지 않을 수 있음 | FIXED(후속, 커밋 8c7672b 뒤) | 측정: 텍셀 4 cm·정오에서 안쪽 판 표본 중 τ를 받는 몫이 틈 6 mm 0 %, 12 mm 20 %. view.py `_dimmed_by`: 판 지도는 텍셀 중심 깊이 대신 가림 판 평면까지의 실제 거리(> 0.5 mm)로 판정, 같은 평면은 자연히 제외. 고친 뒤 6·12·30·100 mm 모두 99.7 % | `test_inner_pane_of_close_double_glazing_gets_the_outer_tau`; 기울기 편향 판정으로 되돌리면 실패 | NEW |
| D1-I-N02 | 메모 | ε + τ ≤ 1 검사가 실행 대역에만 | ACCEPTED-AS-DESIGN | 계약(REQ-029)이 대역별 값. 소재는 실행 대역으로만 읽음 | N/A | — |
| D1-I-N03 | 메모 | 같은 자리 두 면을 한 장으로 합침 | ACCEPTED-AS-DESIGN | 양면 판을 τ²로 세지 않으려는 의도. 열 쪽도 같은 규칙으로 맞춤(D1-T-03) | `test_pane_modelled_on_both_sides_counts_once` | — |
| D1-I-N04 | 메모 | 합성에서 앞 판 천정각으로 L_path를 뺌 | ACCEPTED-AS-DESIGN | 같은 광선이라 θ가 같음(검토자 확인), REQ-029 수용 기준 1e-12 시험 | 기존 시험 | — |
| D1-T-01 | MEDIUM | 땅(z 0)에 놓인 바닥 밑 지면 셀이 안쪽 앞면으로 잡힘 | FIXED | enclosure.py: n_z < 0이고 z ≤ 2 mm인 바닥 밑 지면 셀은 밖 | `test_floor_on_the_ground_hides_the_cells_below` | NEW |
| D1-T-02 | MEDIUM | 안 판정이 점 × 삼각형(16k 삼각형 11.9 s, 2 GiB) | FIXED | 열 가림의 격자 탐색(`pane_crossings`)으로 셈 | `test_inside_test_scales_with_many_triangles`(1.9만 삼각형·4만 점 0.06 s, 상한 5 s) | NEW |
| D1-T-03 | LOW | 같은 자리 양면 판을 열 가림이 두 번 셈(τ²) | FIXED | thermal_geometry.py `_coincident_duplicates`: 꼭짓점이 1 µm 안에서 같은 판 면은 건너뜀(CPU·GPU) | `test_pane_modelled_on_both_sides_counts_once` | NEW |
| D1-T-04 | LOW | 마주한 면이 없는 공간이 경고 없이 돎 | FIXED | Enclosures.notes → ENCLOSURE_NO_SURFACES | `test_floor_on_the_ground_hides_the_cells_below`(notes 확인) | NEW |
| D1-T-N01 | 메모 | 날을 건너는 일사 캐시가 판·공간 없는 실행도 6.1e-5 K 바꿈 | ACCEPTED-AS-DESIGN | 0.25° 재사용 규칙 안의 변화. 커밋 8645b15의 의도된 변경이고 보고서(thermal_gpu.md)에 적혀 있음 | N/A | — |
| D1-T-N02 | 메모 | 안쪽 장파가 닫히지 않음(바닥 → 유리 몫이 어디에도 흡수 안 됨, 15시 약 3.9 kW 어림) | FIXED | model.py `_EnclosureAir`: 유리 뒷면 계수를 대류 min(h_inside, h)·복사 나머지로 나누고, 뒤쪽 온도는 작용 온도, T_mrt는 복사 전도 가중 평균. 공기 시연: 정오 공기 305.9 → 313.0 K | `test_enclosure_air_overrides_inside_forcing_and_tracks_surface_means`(새 식 1e-12), 통합 시험 | NEW |
| D1-T-N03 | 메모 | 떠 있는 바닥 없는 껍질을 땅이 닫음, 경고 없음 | FIXED | notes → ENCLOSURE_OPEN_ABOVE_GROUND | `test_open_shell_above_ground_is_noted` | NEW |
| D1-T-N04 | 메모 | 한 걸음 지연 결합, 공기 단계 유계 | ACCEPTED-AS-DESIGN | 검토자 무작위 2만 단계 범위 위반 0. dt 60/900 s 차 0.8 K(새 모델로 다시 잼) | 기존 시험 | — |
| D1-T-N05 | 메모 | 공유 모서리 위 점은 두 번 셈 | ACCEPTED-AS-DESIGN | 표본점이 지터라 확률 0, 무작위 대조 불일치 0. 공간 판정은 질의점을 수 µm 옮김 | 기존 시험 | — |

## 판단 근거
- MEDIUM 5건은 모두 현실적인 입력(복층 유리, 땅에 놓인 바닥 있는 건물, 상세 차량 메시, 재질 지도 유리)에서 값이나 시간이 틀어지는 경우라 이번에 고쳤다.
- D1-T-N02는 설계 메모로 올라왔지만, 에너지가 사라져 시연 공기 온도가 약 7 K 낮게 나오는 정확도 문제라 고쳤다. 이에 따라 보고서의 "밤에 공기가 바깥보다 낮다" 문장은 근거가 사라져 지웠다.
- D1-I-03은 에너지 손실만 고쳤다. 재질 지도 유리를 투명하게 그리는 것은 판 판정을 텍셀 단위로 바꿔야 해서 범위 밖으로 두고 경고로 알린다.
