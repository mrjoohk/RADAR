# UF Implementation Report — irsim P0 1차 (IF-01, IF-03, UF-07-01)

Date: 2026-12-10
Design: `rd/ir/uf.md`, Gate G2 `rd/ir/uf_if_coverage_review.md` (UNCOVERED 0, REDUNDANT 0) — PASS
Code: `src/irsim/`, tests: `tests/ir/`
Test run: `python -m pytest tests/ir -q --cov=irsim` → 32 passed, irsim 라인 커버리지 95 %

시험은 구현과 같은 차례에 썼습니다. 시험을 먼저 실행해 실패를 확인하는 RED 단계는 거치지 않았습니다.

## Implementation Status

| UF-ID | Function | Status | Tests | Notes |
|---|---|:---:|---|---|
| UF-01-01 | `irsim.config.validate.load_ir_config_source` | IMPLEMENTED | 정상 3 + 오류 5 | radarsim `load_config_source` 재사용, 오류는 `__cause__` 유지 |
| UF-01-02 | `normalize_ir_config` | IMPLEMENTED | 정상 + 위반 18 | preset 출처 `preset:<이름>`, 접미사 변환, `_per_k`(DN/K)는 접미사 표 외 추가 처리 |
| UF-01-03 | `check_ir_key_rules` | IMPLEMENTED | 규칙 16 | 다른 검출기 형식 키를 사용자가 주면 `conflicting_fields` |
| UF-01-04 | `build_spectral_grid`, `simpson_weights` | IMPLEMENTED | 정상 4 + 거부 9 | 응답 표의 양수 구간은 양 끝 0 표본까지 포함 |
| UF-01-05 | `derive_view_quantities`, `margin_pixels` | IMPLEMENTED | GEOM-IR0 3종 + 거부 5 | 9 × 9 광선은 여유 화소 바깥 반 화소까지 덮음 |
| UF-01-06 | `compute_ir_config_hash` | IMPLEMENTED | 순서·내용·읽기 실패 | 경로 키와 객체 mesh·온도 지도 파일 내용 포함 |
| UF-01-07 | `validate_ir_config` | IMPLEMENTED | 단위 + 통합 | |
| UF-03-01 | `irsim.geometry.solar.solar_position` | IMPLEMENTED | SPA 예제, 하지·동지 6건, 오류 | SPA 예제 차이: 천정각 0.0008°, 방위각 0.0033° |
| UF-03-02 | `build_solar_spectrum` | IMPLEMENTED | 흑체 총량·거리, 표 | 흑체 적분 1361 W/m² ± 0.5 % |
| UF-03-03 | `irsim.geometry.camera.frame_times` | IMPLEMENTED | 등간격·목록·오류 | |
| UF-03-04 | `select_up_reference`, `camera_pose` | IMPLEMENTED | 직교·후보 3종·오류 | 응시점 위를 지나는 401프레임 비행에서 옆 방향 선택 확인 |
| UF-03-05 | `project_points` | IMPLEMENTED | 중심 투영·뒤쪽 점 | |
| UF-03-06 | `pixel_rays` | IMPLEMENTED | 왕복 ≤ 1e-9 화소 | |
| UF-03-07 | `platform_positions` | IMPLEMENTED | 방위 규약·오류 변환·K = 1 | radarsim 직선 궤적·Hermite 재사용 |
| UF-03-08 | `irsim.geometry.frames.build_frame_set` | IMPLEMENTED | 단위 + 통합 | |
| UF-07-01 | `irsim.radiometry.planck.planck_radiance` | IMPLEMENTED | quad·σT⁴·오류 | UF-03-02가 쓰므로 먼저 구현 |
| UF-10-06 일부 | `irsim.evaluation.solar_reference.spencer_declination_rad` | 일부 | 하지·동지 시험에서 사용 | 판정 함수(UF-10-06 전체)는 아직 |

공통 기반: `irsim.errors`(오류 계층, radarsim 오류 변환, `IrRunLog`), `irsim.types`, `irsim.constants`, `irsim.config.schema`(config 키 정본), `irsim.config.presets`(SENSSET), `irsim.scenarios`(GEOM-IR0), `data/materials/irsim_reference.yaml`(시험용 band_gray 소재, 값은 출처 없는 자리표시 값이고 status = unvalidated).

## I/O Chain Validation

| UF-N → UF-M | Output | Input | Match |
|---|---|---|:---:|
| UF-01-01 → UF-01-02 | dict | dict | ✅ |
| UF-01-02 → UF-01-03/04/05/06 | dict[str, IrConfigValue] | Mapping[str, IrConfigValue] | ✅ |
| UF-01-04 → UF-01-05 | SpectralGrid, band | SpectralGrid, band | ✅ |
| UF-03-03 → UF-03-07 | t_s float64 [K] | t_s float64 [K] | ✅ |
| UF-03-07 → UF-01-05 / UF-03-04 | pos, vel float64 [K,3] | positions, vel0 | ✅ |
| UF-03-04 → UF-03-05/06 | CameraPose | CameraPose | ✅ |
| UF-07-01 → UF-03-02 | float64 [N, L] | B_λ 행 | ✅ |

## 설계와 다르게 정한 점 (설계 문서 반영 필요)

- config 경로 값은 실행 디렉터리 기준입니다(radarsim과 같음). 설계 문서에는 기준 디렉터리가 적혀 있지 않습니다.
- 스키마에 Boundary Conditions 표가 정하지 않은 범위가 있습니다(yaw·heading ±360°, 수차·지터 상한, svf_directions 등). `schema.py`에 "guard"로 표시했습니다.
- `scene.materials_db` 기본값 `data/materials`에 시험용 소재 파일을 두었습니다.

## Action Items

- [ ] IF-02 장면 구성(P0 UF-02-01 ~ 06, 08, 09, 11)
- [ ] IF-06 대기, IF-07 복사(UF-07-02 ~ 04, 06, 07)
- [ ] IF-04 렌더링(P0 UF-04-01, 03 ~ 09, 12), IF-08 센서, IF-09 산출물, IF-11 실행, IF-10 평가
- [ ] REQ-001 E2E 시험(위반 10종, 실행 API 필요)
- [ ] 출처 대조: Michalsky·Spencer·SPA 예제 값(A10)
