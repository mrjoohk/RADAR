# UF Implementation Report — irsim P0 2차 (IF-02 장면 구성)

Date: 2026-12-10
Design: `rd/ir/uf.md` IF-02, Gate G2 PASS
Code: `src/irsim/scene/{mesh,materials,assembly}.py`, `src/irsim/evaluation/brdf_reference.py`, `src/irsim/types.py`(SceneMesh, GroundModel)
Test run: `python -m pytest tests/ir -q --cov=irsim` → 52 passed(느린 시험 1개 포함, 50 s), irsim 라인 커버리지 95 %

시험은 구현과 같은 차례에 썼습니다. 먼저 실행해 실패를 확인하는 RED 단계는 거치지 않았습니다.

## Implementation Status

| UF-ID | Function | Status | Tests | Notes |
|---|---|:---:|---|---|
| UF-02-01 | `irsim.scene.mesh.parse_obj` | IMPLEMENTED | 정육면체·음수 색인·오각형 + 오류 10 | |
| UF-02-02 | `transform_vertices`, `rotation_zyx` | IMPLEMENTED | y_up·배율·yaw·위치 ≤ 1e-12 m | |
| UF-02-03 | `face_geometry` | IMPLEMENTED | 바깥 법선, 면적 합 54 m² ± 1e-9, 퇴화 경고 | |
| UF-02-04 | `irsim.scene.materials.load_material_records` | IMPLEMENTED | 3종 DB, 디렉터리 이름순, 오류 10 | 레코드의 알 수 없는 키는 `unknown_key`(설계에 명시 없음) |
| UF-02-05 | `build_emissivity_model` | IMPLEMENTED | band_gray 비트 동일, 반사율 표, nk(0.96, 브루스터), 방향 표 클램프 | 방향 표는 θ = 0°부터 시작해야 함(설계에 명시 없음, `table_coverage`) |
| UF-02-06 | `build_brdf_model`, `lobe_norm_table` | IMPLEMENTED | DHR 36개 조합 최대 오차 4e-6(허용 1e-4), 정규화 표 0.5°·45° 상대 6e-6·3e-5 | |
| UF-02-07 | (P1) | 미구현 | — | P1 |
| UF-02-08 | `irsim.scene.assembly.face_attributes` | IMPLEMENTED | 온도 우선순위, 오류 7 | |
| UF-02-09 | `build_ground_model` | IMPLEMENTED | 시계 방향 뒤집기, 오류 6 | |
| UF-02-10 | (P1) | 미구현 | — | P1 |
| UF-02-11 | `assemble_scene` | IMPLEMENTED | 두 객체 연결, EMPTY_SCENE, id 중복, REQ-002 오류 순서 | 통합 시험 `test_scene_to_render_integration.py`는 IF-04 구현 뒤 |
| UF-10-07 | `irsim.evaluation.brdf_reference.dhr_quadrature_reference` | IMPLEMENTED | Lambert, 정규화 cos⁵ 엽, 오류 3 | `lobe_hint_rad` 인자 추가(설계 입력에 없음, 거울 주변 세분 범위 지정용) |

## 설계와 맞지 않아 정한 점 (설계 문서 반영 필요)

- **없는 mesh_path:** REQ-002 수락 기준은 SceneError("mesh_unreadable")이지만, IF-01의 config 해시(UF-01-06)가 참조 파일을 먼저 읽어 ConfigError("source_unreadable")로 거부합니다. 시험은 두 경우를 나눠 고정했습니다. IF-01 검증 시 파일이 없으면 ConfigError이고, 검증 뒤 파일이 사라지면 IF-02가 SceneError("mesh_unreadable")를 냅니다. REQ-002 문구를 이 순서에 맞춰 고쳐야 합니다.
- **분광 표 격자점:** 표 λ가 μm로 적혀 격자 λ와 비트가 다를 수 있습니다. 상대 1e-12 안에서 격자점과 같은 표 점은 표 값을 그대로 씁니다(REQ-013 "격자점에서 1 − R와 비트 동일").
- **방향 표 클램프 판정:** arccos 반올림 때문에 θ_max 경계에 1e-9° 허용을 둡니다.

## Action Items

- [ ] REQ-002 수락 기준의 mesh_unreadable 문구 정리
- [ ] IF-06 대기, IF-07 복사, IF-04 렌더링, IF-08 센서, IF-09 산출물, IF-11 실행, IF-10 평가
- [x] 시험용 소재 값(`data/materials/irsim_reference.yaml`)의 출처 확보
