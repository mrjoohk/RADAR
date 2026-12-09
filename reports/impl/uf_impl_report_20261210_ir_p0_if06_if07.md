# UF Implementation Report — irsim P0 3차 (IF-06 대기, IF-07 P0 복사)

Date: 2026-12-10
Design: `rd/ir/uf.md` IF-06, IF-07, Gate G2 PASS
Code: `src/irsim/atmosphere/models.py`, `src/irsim/radiometry/{band,radiance}.py`, `src/irsim/numerics.py`, `src/irsim/types.py`(AtmosphereState, SampleField, SampleRadiance)
Test run: `python -m pytest tests/ir -q --cov=irsim` → 68 passed(느린 시험 1개 포함, 52 s), irsim 라인 커버리지 96 %

시험은 구현과 같은 차례에 썼습니다. 먼저 실행해 실패를 확인하는 RED 단계는 거치지 않았습니다. 렌더링(IF-04)이 아직 없어 복사 시험은 합성 SampleField(`tests/ir/ir_support.py::flat_sample_field`)를 씁니다.

## Implementation Status

| UF-ID | Function | Status | Tests | Notes |
|---|---|:---:|---|---|
| UF-06-01 | `irsim.atmosphere.models.load_atm_table` | IMPLEMENTED | 단위 변환 + 오류 8 | |
| UF-06-02 | `resample_atm_table` | IMPLEMENTED | 격자점 비트 동일, 피복·L_t = 1 거부 | |
| UF-06-03 | `homogeneous_state` | IMPLEMENTED | 등온 항등식 ≤ 1e-9, β = 0, 15 km 센서 | |
| UF-06-04 | `table_state` | IMPLEMENTED | 격자점 비트 동일, 독립 이중 선형 ≤ 1e-12, 야간 행 | |
| UF-06-05 | `build_atmosphere_model` | IMPLEMENTED | none·homogeneous(스칼라·표)·table, 피복 4종, 고도 경고 | |
| UF-07-02 | `irsim.radiometry.band.BrightnessInverter` | IMPLEMENTED | 세 대역 200–1000 K 왕복 ≤ 1e-3 K(resp·det) | |
| UF-07-03 | `irsim.radiometry.radiance.resolve_material_temperature` | IMPLEMENTED | P0·P1 조회, 오류 3 | P1 조회 경로는 가짜 열 결과로만 시험 |
| UF-07-04 | `p0_sample_radiance` | IMPLEMENTED | 흑체 대역 vs quad ≤ 1e-6(최대 2.9e-7), SW0 Lambert 태양 반사, 묶음 크기 비트 동일 | |
| UF-07-05 | (P1) | 미구현 | — | `compute_radiometry(mode="p1")`는 RadiometryError("p1_not_implemented") |
| UF-07-06 | `pixel_average_radiance` | IMPLEMENTED | s = 1 ~ 5 선형 경사 중심 평균, 상수 보존 | |
| UF-07-07 | `compute_radiometry` | IMPLEMENTED | 모드 검사 + 통합(등온 흑체 사슬) | |

## 설계와 다르게 정한 점

- `homogeneous.t_air_k` 범위를 REQ-007의 [200, 330] K로 좁혔습니다(1차 스키마는 150–2000 K였음).
- 보간 함수(`interp_knots`, `interp_rows`)를 `irsim.numerics`로 옮겨 소재·대기가 같이 씁니다. `irsim.evaluation`은 이 모듈을 쓰지 않습니다.
- 밝기온도 역산 표는 `planck @ c`(행렬곱)로 만듭니다. 고정 순서 누적 규칙은 순방향 표본 적분(UF-07-04)에만 적용했습니다. 왕복 오차는 1e-3 K 안입니다.

## Action Items

- [ ] IF-04 렌더링(UF-04-01, 03 ~ 09, 12): SampleField 생산, 통합 시험 `test_scene_to_render_integration.py`
- [ ] IF-08 센서, IF-09 산출물, IF-11 실행, IF-10 평가
- [ ] P1 복사(UF-07-05)
