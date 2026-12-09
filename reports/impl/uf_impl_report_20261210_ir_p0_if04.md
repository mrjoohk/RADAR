# UF Implementation Report — irsim P0 4차 (IF-04 가시성 렌더링)

Date: 2026-12-10
Design: `rd/ir/uf.md` IF-04, Gate G2 PASS
Code: `src/irsim/render/{raster,shadow,view}.py`, `src/irsim/types.py`(TruthGeom, SampleField.sunlit_set)
Test run: `python -m pytest tests/ir -q --cov=irsim` → 86 passed(GPU 시험 2개 포함, 느린 시험 1개 포함, 50 s), irsim 라인 커버리지 97 %
GPU: CuPy 14.2, CUDA 장치 1개(compute capability 12.0)에서 GPU 시험을 실제로 실행했습니다.

시험은 구현과 같은 차례에 썼습니다. 먼저 실행해 실패를 확인하는 RED 단계는 거치지 않았습니다.

## Implementation Status

| UF-ID | Function | Status | Tests | Notes |
|---|---|:---:|---|---|
| UF-04-01 | `irsim.render.raster.rasterize_cpu` | IMPLEMENTED | 공유 변 무틈·무겹침, 깊이·동점, 면적 수렴, 화면 밖, 오류 2 | 무작위 80개 삼각형에서 표본별 전수 계산과 비트 동일 |
| UF-04-02 | `rasterize_gpu` | IMPLEMENTED | CPU와 비트 동일(1500개 삼각형, 동점 포함) | CuPy RawKernel, FMA 축약 끔(`--fmad=false`), 64비트 atomicMax |
| UF-04-03 | `clip_near_plane` | IMPLEMENTED | 5가지 경우 | |
| UF-04-04 | `irsim.render.view.sample_grid_rays` | IMPLEMENTED | 중심 정렬 s = 1 ~ 4, 크기 상한 | 광축 cos는 반올림으로 1을 넘지 않게 자름 |
| UF-04-05 | `ground_intersections` | IMPLEMENTED | 교점·영역 우선순위·오류 | |
| UF-04-06 | `resolve_visibility` | IMPLEMENTED | 단위 경계 + 통합 | 정확 교차 실패 수를 진단값으로 반환 |
| UF-04-07 | `irsim.render.shadow.build_shadow_map` | IMPLEMENTED | 축·범위·텍셀 확대·빈 메시·오류 | |
| UF-04-08 | `lit_by_shadow_map` | IMPLEMENTED | 기둥 그림자 17.30 m(해석 17.32 m, 허용 0.06 m), 방향 ±1°, 자기 그림자 없음 | |
| UF-04-09 | `truth_layers` | IMPLEMENTED | 중심 표본·sunlit 순서 보호 | |
| UF-04-10, 11 | (P1) | 미구현 | — | P1 |
| UF-04-12 | `render_view` | IMPLEMENTED | 엔진 이름 거부 + 통합 4 | |

## REQ-006 수락 기준 결과

| 기준 | 결과 |
|---|---|
| 평판 투영 면적(96 × 96 화소 FPA로 축소, 평판 약 2794 화소) | s = 2: −0.47 %, s = 4: −0.07 %(허용 0.5 %), s = 8: +0.12 % < s = 2 |
| 기둥 그림자(태양 고도 30.07°, 렌더 화면) | 그림자 끝 차이 0.04 m(허용 텍셀 + 표본 간격 0.15 m), 방향 ±1° 안 |
| 가려진 면 | 정육면체 뒷면 face_idx가 어떤 표본에도 없음, object_id는 {0, −1} |
| CPU·GPU 렌더 | hit_kind·face_idx·sunlit 일치율 ≥ 99.99 %(실측 100 %) |

실제 크기(MW0 640 × 512, s = 4, 표본 2080 × 2592, 정육면체 1개)의 렌더 시간은 CPU 0.9 s, GPU 2.0 s입니다(메시가 작아 GPU 이점 없음, 성능 상한은 Q-06 미정).

## 설계와 다르게 정한 점

- `render_view`는 (sample, truth)에 진단값 dict를 더한 `RenderResult(sample, truth, diag)`를 돌려줍니다. 정확 교차 실패 수, 그림자 텍셀 실제값·확대 여부, 지도 밖 점 수를 담습니다(설계는 metadata 진단값 기록만 요구).
- `SampleField`에 `sunlit_set` 표시를 두어 UF-04-09의 `sunlit_not_set` 검사를 가능하게 했습니다.
- 렌더 통합 시험은 FPA를 96 × 96으로 줄였습니다. s = 8에서 640 × 512 전체 표본(2160만 개)은 시험 메모리가 큽니다.

## Action Items

- [ ] IF-08 센서, IF-09 산출물, IF-11 실행, IF-10 평가
- [ ] P1: UF-04-10 하늘 조망 계수, UF-04-11 일사 비율
