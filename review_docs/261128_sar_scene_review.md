# reference/SAR/sar_scene 검토 — 삭제 전 지식 보존과 RADAR P0 이식 판단

- 일시: 2026-11-28 / 성격: 조사·검토 (대상 저장소 변경 없음)
- 대상: `reference/SAR/sar_scene` (GitHub 저장소 삭제 예정, 로컬 보관본). Python + CuPy, 최종본 핵심 코드 약 1,500줄(`sar_sim_mesh.py` 643, `gpu_functions.py` 500, `terrain_sim.py` 281, `geom.py` 130, `tile_geotiff.py` 112, `rcs_weight.py` 21)과 노트북, 이전 판 `ver1`~`ver4`, 브랜치 2개(`mcp-e2e-test`, `cycle/sar-demo-001`)
- 관점: 기존 검토 [261128_sar_reference_review.md](261128_sar_reference_review.md)(이하 "sar_imaging 검토")와 같습니다. **"RADAR 고충실도 모의 모델(1단계 SAR, P0)의 기반이나 부품으로 쓸 수 있는가"**를 보고, 저장소가 사라진 뒤에도 남겨야 할 지식을 고릅니다. 요구사항 ID는 `rd/requirements.md`의 REQ-001~REQ-025를 따릅니다.
- 수치 증거: 본 검토에서 CPU(NumPy)로만 실행했습니다. GPU 코드는 실행하지 않았습니다. 재현 절차와 스크립트 요지는 부록 A에 있습니다. 실행 스크립트 원본은 세션 임시 폴더에 있어 보존되지 않으므로, 결과 수치를 이 문서에 고정합니다.

---

## 0. 결론 먼저

1. **sar_scene은 "주파수 영역 점산란 합 + 백프로젝션(BP)" 학습·데모 코드입니다.** 핵심 경로는 Harrison의 교재 예제(*Introduction to SAR Using Python and MATLAB*, Artech House)를 GPU로 옮긴 것입니다. 기하는 장면 중심 높이와 같은 평면에서 ±3° 원호를 도는 턴테이블형(앙각 0°)이고, 고도·look angle·속도·PRF·시간 축이 없습니다. 송신 파형, 안테나, 레이더 방정식, 잡음, 방사 보정, 지표 계산이 모두 없습니다. sar_imaging보다 신호 사슬이 더 짧습니다.
2. **최종본(top-level)에는 산란 모델이 없습니다.** 클래스 docstring은 "hybrid shadow, pulse마다 sigma 재계산"을 말하지만(`sar_sim_mesh.py:7-13`), 그 기능은 `ver1/sar_sim.py`에만 있고 이후 판에서 빠졌습니다. 최종 데모는 지형 facet 중심점을 진폭 1의 점산란체로 씁니다(`demo_sar_sim_mesh.ipynb` 셀 5, `rcs=None`). 면적·법선·거칠기·STL 객체는 계산만 하고 신호에 들어가지 않습니다.
3. **조용한 기하 결함 3건을 수치로 확인했습니다(§2).** (a) near-field 위상 이력 모드는 부호가 반대라서 영상이 기준점에 대해 **점대칭(180° 회전)으로 뒤집힙니다**. (b) 데모가 쓰는 far-field 모드는 정확한 거리로 BP하는 결상기와 맞지 않아 장면 가장자리에서 **해상도 셀 1개 이상 측위 오차**가 납니다. (c) 최종본에서 추가된 `ref_point[2] = 0`은 고도가 있는 장면에서 영상 좌표를 **약 10% 늘립니다**. 셋 다 영상 겉모습으로는 드러나지 않습니다.
4. **방위 표본 수 계산에 도/라디안 혼용 버그가 있습니다**(`sar_sim_mesh.py:114-115`). 필요한 펄스 수의 **57.3배**를 만들고, 1 km 장면 데모의 6.4 GB GPU 메모리 부족(OOM)이 바로 이 값에서 나왔습니다(283,039 펄스 × 2,830 주파수 × 8 B). 교재 예제의 같은 패턴을 그대로 물려받았습니다.
5. **`cycle/sar-demo-001` 브랜치의 "거버넌스·검증"은 물리 근거가 없습니다.** `bp_unit.py`는 BP가 아니라 시드 고정 백색 잡음 영상을 반환하고, 해상도 지표는 입력 크기로 계산한 상수입니다. 시험은 그 상수를 단언합니다. 지표 가이드의 거리해상도 기준 5건은 모두 주어진 대역폭의 이론 한계 c/(2B)보다 작아 달성할 수 없는 값입니다(예: 300 MHz에서 ≤ 0.3 m, 이론 0.5 m).
6. **그래도 남길 것이 있습니다.** (a) 보간 없이 화소마다 주파수 합으로 계산하는 **직접합 BP 공식**(`example/bp_cupy_mat.ipynb`)은 REQ-006·REQ-020의 "기준 BP"로 바로 쓸 수 있습니다. (b) 영채움 길이 규칙 `8·2^⌈log2 nf⌉`은 ≥ 8배 업샘플(REQ-006)을 구조적으로 보장합니다. (c) F16.stl(4,092 facet)과 인제 30 m DEM(UTM 52N, 48 km)은 P1 장면 충실도의 시험 자료입니다. (d) STL 배치·DEM→메시·GeoTIFF 타일링 코드, VTK OBB 가림 판정, 방위별 RCS 표 보간은 P1 프로토타입 참고 자료입니다. (e) 증거 묶음 스크립트(`tools/evidence_pack_local.py`)는 RADAR의 `evidence_pack/` 운영에 쓸 수 있습니다.
7. **권고:** sar_scene 코드를 RADAR 코어로 들여오지 않습니다. P0에서는 §5.1의 P0 항목(기준 BP 공식, 영채움 규칙, 단위 혼용 회귀 사례, 증거 묶음 도구)만 **재작성**해 가져옵니다. 나머지는 P1 자료로 보관합니다. `example/`의 교재 코드는 저작권 고지가 있으므로 이식하지 않습니다.

---

## 1. 개요

### 1.1 무엇인가

```
장면 입력 ─┬─ GeoTIFF DEM(30 m, UTM) → PyVista StructuredGrid → 삼각분할 → facet 중심·법선·면적
           ├─ 합성 지형(flat / hill / sine)
           └─ STL 객체(F16) → RPY 회전 + 지형 스냅 → facet 중심
산란 모델 ── (최종본) 없음: facet 중심 = 진폭 1 점산란체, ±50 m 밖은 버림
            (ver1만) Phong형 "PO-lite" σ + backface/OBB 레이트레이스 그림자 + 방위 RCS 표 W(θ)
기하      ── 장면 중심 높이의 수평면에서 반경 R, 방위 ±3° 원호 (앙각 0°, 시간·속도 없음)
위상 이력 ── S(θ_k, f_n) = Σ_i a_i · exp(+j·4π·f_n·ΔR_i(k)/c),  f_n ∈ [f0, f0+B]  (stepped-frequency, 이미 압축된 형태)
결상      ── 펄스별 IFFT(영채움 8·2^⌈log2 nf⌉) → 선형보간 → exp(+j·4π·f0·ΔR/c) 곱해 누적 (BP, CuPy RawKernel)
후처리    ── 방위·주파수 Hanning 창, 정규화 dB 영상 표시 (지표 계산 없음)
```

동작한 데모 조건은 C-band 5 GHz, 300~600 MHz, 반경 1 km, 장면 100 m입니다(`ver4/demo_sar_sim_mesh.ipynb` 셀 4). 1 km 장면은 OOM으로 실패했습니다(`demo_sar_sim_mesh.ipynb` 셀 6 출력).

### 1.2 판 계보 (ver1 → ver4 → top-level)

| 판 | 주요 파일 | 내용 | 상태 |
|---|---|---|---|
| ver1 | `sar_sim.py`(708줄), `sar_sim_point.py`, `bp_gpu.py`, `backprojection.py`, `ex_point_bp.py`, `main_scene_demo.py` | 유일하게 산란 모델이 있는 판. facet "PO-lite" σ(`ver1/sar_sim.py:146-172`), backface 그림자(178-182), VTK OBB 레이트레이스 가림(184-253), W(θ) 가중(613-619), 쌍정지(bistatic) Tx/Rx(305-428). 교재 BP를 옮긴 `sar_sim_point.py` | **실행 불가.** 같은 폴더에 `geom.py`·`terrain_sim.py`가 없고, `bp_gpu.py:93-108`은 `bp_image`를 정의하지 않은 채 누적하며 `rc`를 펄스별로 자르지 않음. `main_scene_demo.py:102`가 부르는 `bp_2d_streaming`은 존재하지 않음. 노트북 출력은 보관본과 다른 판에서 나온 것으로 보임(불확실) |
| ver2 | `sar_sim_point.py`, `geom.py`, `terrain_sim.py`(116줄), `rcs_weight.py` | `sar_sim.py` 삭제. 점 시뮬레이터에 STL facet 중심을 넣어 결상 | `ver2/sar_sim_point.py`는 ver1과 주석만 다름 |
| ver3 | `sar_sim_mesh.py`(276줄) | 점 시뮬레이터를 이름만 바꿔 메시 데모로 사용. docstring은 ver1 것을 그대로 둠 | 산란 모델 없음 |
| ver4 | `sar_sim_mesh.py`(632줄), `gpu_functions.py`(499줄), `terrain_sim.py`(280줄), `quickbook.txt`, Inje DEM | fused CUDA 위상 이력 커널, fused BP 커널, 자동 range gate, GPU 균일격자 보간, GeoTIFF DEM 로딩 | GPU 데모 동작(100 m 장면) |
| top-level | 위 + `tile_geotiff.py`, `tiles_2km/`(600개) | ver4 대비 `refine_targets()`(±50 m 고정 마스크, `sar_sim_mesh.py:70-76`)와 `ref_point[2] = 0`(479행) 추가. 2 km 타일 데모 | 1 km ROI에서 OOM |

`ver4/gpu_functions.py`·`terrain_sim.py`·`rcs_weight.py`·`quickbook.txt`·`F16.stl`·DEM은 top-level과 바이트 단위로 같습니다(`diff`/`cmp` 확인). top-level의 `__pycache__/`에는 `sar_sim.cpython-310.pyc`, `bp_gpu.cpython-310.pyc`가 남아 있어 ver1 모듈이 한때 최상위에 있었음을 보여 줍니다.

### 1.3 브랜치

| 브랜치 | HEAD | 내용 |
|---|---|---|
| `main` | `fe53673` (2026-02-02, "Initial commit") | 위 §1.2 전체. ver1~ver4는 **main에만** 있음 |
| `mcp-e2e-test` | `92e7e52` (2026-02-03) | 코드를 `src/`로 옮기고 ver1~ver4·노트북 일부 삭제. 요구사항 작성 프롬프트, 지표 가이드(SAR/제어/탐색기), 정책 팩(`policy/defense-lite.yaml`), CODEOWNERS, CI, `BL-TEST-001`, 추적 행렬, `tools/evidence_pack_local.py` 추가 |
| `cycle/sar-demo-001` | `298ab7b` (2026-02-04) | 위 + `src/sar/bp_unit.py`, `src/pipeline/run_sar_pipeline.py`, `tests/`, `docs/sar_metrics_guide.md` 확장, `rules/standards/*.yaml`, `requirements/baseline/BL-SAR-DEMO-001.md`, `trace/matrices/trace_BL-SAR-DEMO-001.csv`, `tools/validate_coverage.py`, `kb/kb.sqlite`(FTS5, 21문서) |

---

## 2. 직접 수치 검증 (본 검토에서 실행)

`sar_sim_mesh.py`와 `gpu_functions.py`를 임시 폴더로 복사해 `use_cupy=False`(NumPy)로 위상 이력을 만들었습니다. BP는 `_bp_one_pass`(`sar_sim_mesh.py:347-400`)와 같은 식을 화소 목록에 대해 다시 짰습니다. 모듈의 `range_compress_batched`와 `UniformGridInterp1D`(선형)를 그대로 썼고, 원래 함수는 CPU에서 기본값(`auto_gate=True`)으로 부르면 `.get()` 호출(419행)에서 `AttributeError`가 나므로 쓰지 않았습니다. fused GPU 커널은 실행하지 않고 같은 산술을 NumPy로 흉내 냈습니다. 방위 표본 수는 [1]을 제외하고 라디안으로 바로잡은 값을 썼습니다(결과 영상에는 영향이 없고 계산량만 줄어듭니다).

| # | 시험 | 결과 | 판정 |
|---|---|---|---|
| 1 | 방위 표본 수, 1 km 장면·5 GHz | 코드 na = **283,039**, 라디안 기준 4,940 (×57.30). nf = 2,830 → 283,039 × 2,830 × 8 B = 6,408,002,960 B = 데모 OOM 메시지(6,408,003,072 B, 512 B 정렬) | ❌ 단위 혼용 (`sar_sim_mesh.py:114-115`) |
| 1' | 주파수 간격, 100 m 장면 | 목표 df = c/(2·141.42 m) = 1.0599 MHz, 실제 `linspace` 간격 1.0619 MHz → 비모호 창 141.15 m < 대각 141.42 m | ⚠ off-by-one(`floor` + `linspace(nf)`), 0.2% |
| 2 | near-field 모드 방향성 (점 4개, (4,2)에 σ 9배) | 가장 밝은 피크 **(2.00, 1.00)**. 기준점(RCS 가중 무게중심) (3, 1.5)에 대한 (4,2)의 점대칭 위치 | ❌ 영상이 180° 뒤집힘 |
| 2' | far-field 모드 같은 장면 | 피크 (4.00, 2.00), peak/ideal −0.08 dB (0.1 m 격자 표본 손실 포함) | ✅ 방향 정상 |
| 3 | far-field 위상 이력 + 정확 거리 BP, R = 1 km, 표적 오프셋 (5,2.5) / (20,10) / (40,20) m | 피크 (5.00,2.50) / (20.05,9.80) / **(40.20,19.20)**. peak/ideal −0.04~−0.06 dB | ⚠ 초점은 유지되나 45 m 오프셋에서 측위 오차 0.82 m(≈ 거리해상도 0.72 m의 1.1배). REQ-022의 0.1 화소에 크게 미달 |
| 3' | near-field, 같은 표적 | (−5.00,−2.55) / (−19.90,−10.40) / (−39.60,−21.65) | ❌ 점대칭 + 1.6 m 추가 오차 |
| 4 | 거리 IRW (Hanning, B = 300 MHz, 5 mm 격자 절단면) | 0.705 m. 이론 1.44·c/(2B): 대역 끝점 간격 기준 0.720 m(−2.1%), 등가 직사각 대역 nf·df 기준 0.707 m(−0.3%) | ✅ 이론과 일치(대역폭 정의에 따라 0.3~2.1%) |
| 5 | 고도 474 m 장면(ver4 F16 배치 높이), `ref_point[2]=0` + BP 평면 z0 = 0 | (10,5) 표적이 **(10.50, 5.25)**에 나타남. 기준점 (5,2.5)에서의 변위가 10% 늘어남 = 1/cos(atan(474/1000)) = 1.107. BP 평면을 z0 = 474 m로 두면 (10.00, 5.00) | ❌ 겉모습 보정용 수정이 측위를 왜곡 |
| 6 | `refine_targets` 후 rcs 길이 | 표적 2개 중 1개가 ±50 m 밖 → 표적 1개, rcs 2개가 남고 **오류 없음**. 무게중심 계산이 브로드캐스트로 조용히 틀림 | ❌ 산란체–RCS 대응이 깨짐 (`sar_sim_mesh.py:38,70-76,88`) |
| 7 | fused 위상 이력 커널의 float32 위상 오차 (산란체 2만 개, ±50 m) | C 1 km: rms 0.008 / 최대 0.038 rad. **X 7.07 km(GEOM0 경사거리)**: rms 0.096 / 최대 **0.298** rad. X 50 km: rms 0.771 / 최대 2.42 rad | ⚠ GEOM0에서 π/8(0.39 rad) 예산의 76%를 위상 이력 단계에서만 소비. 50 km에서는 결상 불가 |

**왜 2·3이 생기나.** 위상 이력은 `exp(+j·4π·f·ΔR/c)`로 만들고(`sar_sim_mesh.py:146,191`, `gpu_functions.py:364,382`), IFFT 후 `fftshift`하면 거리 프로파일의 피크가 range 축의 **−ΔR**에 놓입니다. BP는 화소의 +ΔR 위치에서 표본을 읽고 `exp(+j·4π·f0·ΔR/c)`를 곱하므로(398행), 점대칭 위치(ΔR_pixel = −ΔR_target)에서만 위상이 맞습니다. far-field 모드는 `ΔR = (x − ref)·los`로 정의하는데(181-182행, `gpu_functions.py:460`), los가 기준점에서 센서를 향하므로 near-field의 `R − Rref`와 **부호가 반대**입니다. 그래서 far-field 모드만 방향이 맞고, near-field 모드는 뒤집힙니다. 교재 원본(`example/backprojection.py`, `ver1/ex_point_bp.py:131-138`)은 far-field 형태만 쓰므로 이 문제가 드러나지 않았고, sar_scene이 near-field를 추가하면서 부호를 맞추지 않았습니다. 3의 측위 오차는 평면파 근사의 2차 항 |d|²/(2R)이 개구 내에서 천천히 변하며 생기는 위치 이동입니다.

---

## 3. 신호 사슬별 평가

각 항목은 "실제로 하는 것 → 물리 정합성 → RADAR P0 적합성" 순서입니다.

### 3.1 송신 파형

- **하는 것:** 파형이 없습니다. 주파수 축 `linspace(f0, f0+B, nf)`(`sar_sim_mesh.py:99`)에서 산란체별 `exp(+j·4π·f·ΔR/c)`를 더한 값이 곧 "압축 전 신호"입니다. 이는 이상적 dechirp(또는 이상적 정합필터 후 주파수 영역) 출력과 같고, 펄스 폭 tp·PRF·fast-time 표본화가 없습니다. `range_compress_batched`(284-294행)는 IFFT 한 번이며 `range_window` 인자를 쓰지 않습니다.
- **물리 정합성:** 대역 제한 응답(주기 sinc, Dirichlet 핵)은 정확합니다(§2-4, IRW 이론 일치). 하지만 주파수 간격 df가 장면 대각에서 정해지므로(95-96행) 비모호 창 = 장면 대각입니다. 창 밖 산란체는 **경고 없이 반대편으로 접혀 들어옵니다**. 실제 stepped-frequency 레이더의 성질이지만, 펄스 LFM SAR의 모의로서는 인공물입니다. 장면이 해상도 셀보다 작으면 nf ≤ 1이 되어 `freq_space[1]` 접근(335행)에서 실패합니다(코드 판독).
- **P0 적합성:** REQ-002(LFM 해석식·replica), REQ-005(FFT 정합필터·윈도우·순환 겹침 방지)를 충족하지 못합니다. **REQ-010 fast 모드의 대안 공식**으로는 쓸 수 있습니다. 압축 응답을 해석적으로 바로 만들고, 8배 이상 영채움으로 PSF 지원 폭이 장면 크기와 무관하게 해상도 단위로 보장되기 때문입니다(§3.8). 단 fast 모드는 REQ-010이 정의한 "이상적 sinc 직접 합성"과 같은 결과인지 truth 대비 오차로 정량해야 합니다.

### 3.2 안테나·빔

- **하는 것:** 안테나 패턴이 없습니다. 모든 산란체가 모든 펄스에서 같은 이득을 받습니다. 대신 `refine_targets()`가 x, y ±50 m 밖 산란체를 버립니다(`sar_sim_mesh.py:70-76`). 이 값은 `x_span`과 무관한 상수라서, 1 km ROI 데모(`demo_sar_sim_mesh.ipynb` 셀 5)에서도 지형 facet 8,712개 중 ±50 m 안의 몇십 개만 남습니다. `quickbook.txt:24-50`과 `gpt pdf/beam footprint.pdf`는 "image span ≤ beam footprint"를 개념으로 설명하고, PDF는 3 dB 원뿔 안팎을 가르는 이진 마스크 코드를 제안합니다. 코드에 반영되지 않았습니다.
- **물리 정합성:** 이진 사각 마스크는 안테나 패턴이 아니라 장면 자르기입니다. 사이드로브, 양방향 감쇠, 방위 모호성이 생기지 않습니다(sar_imaging L-11·L-12와 같은 부류이고 더 단순합니다).
- **P0 적합성:** REQ-003의 2D sinc² 패턴(G0·sinc²(L_a sinφ/λ)·sinc²(H_a sinθ'/λ))과 θ_az/2에서 −6 dB 시험에 쓸 자산이 없습니다. A5에 기여하지 않습니다.

### 3.3 레이더 방정식·잡음·방사 보정

- **하는 것:** 진폭은 `rcs` 값 그대로이거나(σ를 진폭으로 사용, `sar_sim_mesh.py:141-143`), `rcs=None`이면 1입니다. Pt, G², λ², R⁴, 손실, 잡음, 보정 상수가 모두 없습니다. ver1의 장면 경로만 √σ를 씁니다(`ver1/sar_sim.py:675,705`). 같은 ver1의 점 경로는 `rcs`를 진폭으로 씁니다(336-337행). 같은 판 안에서도 규약이 둘입니다.
- **물리 정합성:** sar_imaging의 L-02·L-03·L-15(F-017)와 같은 결함입니다. 영상 밝기에서 σ⁰나 NESZ를 읽을 수 없습니다. 영상은 최대값으로 정규화한 dB로만 표시합니다(`demo_sar_sim_mesh.ipynb` 셀 9).
- **P0 적합성:** REQ-003(진폭식, −12.04 dB R/2R 시험), REQ-004(kT0Ff_s 잡음), REQ-007(K_cal 해석 도출), REQ-021(NESZ ±0.5 dB)에 쓸 것이 없습니다.

### 3.4 산란·RCS (rcs_weight.py, STL facet 모델 포함)

- **하는 것 (최종본):** STL을 `pv.read`로 읽어 RPY 회전·지형 스냅 후(`geom.py:49-120`) `mesh_to_facets`로 중심·법선·면적을 구합니다(123-130행). 데모는 **중심점만** 시뮬레이터에 넘기고(`ver4/demo_sar_sim_mesh.ipynb` 셀 4, `targets=c_objs, rcs=None`), 최종 데모는 F16을 아예 넘기지 않고 지형 facet만 넘깁니다(`demo_sar_sim_mesh.ipynb` 셀 5, `targets=c_ter`). 따라서 facet 크기, 법선, 그림자, 재질이 신호에 영향을 주지 않습니다. F16 4,092 facet의 중앙 변 길이는 0.22 m(X-band 약 7λ)이고, 각 facet이 진폭 1 점이 되므로 메시가 촘촘한 부분이 밝아집니다. **메시 해상도가 곧 밝기**인 셈입니다.
- **하는 것 (ver1 `facet_sigma_po_lite`, `ver1/sar_sim.py:146-172`):**
  σ = [μ⁴·(align)^p·A²·k_spec + μ·A·k_diff] / λ², p = 30/(1 + 20·roughness). μ = n·k̂_in, align = 반사 방향과 수신 방향의 코사인.
  - 단위: 정반사 항 A²/λ²는 m²이지만 PO 평판 피크 4πA²/λ²의 4π가 빠졌습니다. 확산 항 A/λ²는 **무차원**이어서 σ[m²]와 더할 수 없습니다.
  - 주파수 의존: 정반사 엽 폭은 PO에서 ~λ/L로 주파수와 facet 크기에 따라 변해야 하는데, 여기서는 지수 p가 λ와 무관한 상수입니다. Phong 셰이딩이며 sar_imaging의 `facet_brdf`(sar_imaging 검토 L-14)와 같은 계열입니다.
  - 튜닝 계수: `k_spec_obj`, `k_diff_obj`, `k_spec_ter`, `k_diff_ter`를 데모마다 바꾸고(1.0→3.0, "terrain을 더 diffuse하게 → clutter 강화", `ver1/main_scene_demo.py:38-41`, `ver1/demo.ipynb` 셀 2), f0 = 100 GHz·800 MHz 같은 비현실 조건으로 그림을 맞췄습니다. REQ-025가 금지하는 겉모습 튜닝 계수입니다.
- **그림자 (ver1):** 지형은 backface(μ > 0)만(178-182행). 객체는 backface 후보 중 σ 상위 top-K(8,000)만 VTK `vtkOBBTree.IntersectWithLine`으로 Tx→facet 중심 가림을 판정합니다(184-253행). OBB 트리를 **매 펄스마다 다시 만듭니다**(248행). 데모는 `scene_mesh=obj_mesh`를 넘겨(ver1 `demo.ipynb` 셀 8) 지형이 객체를 가리지 못합니다. 그림자 판정을 "밝은 것만" 하므로, 가려진 어두운 facet은 계속 보입니다.
- **`rcs_weight.make_W_of_theta` (`rcs_weight.py:4-21`):** 방위각별 RCS 표(dBsm)를 선형 σ로 바꿔 평균으로 나눈 W(θ) = σ(θ)/mean(σ)를 360° 주기로 선형보간합니다. ver1에서 쓰는 곳(613-619행)은 θ를 **고정 기준점**(`theta_ref_point`)과 Tx로 계산하고, W를 객체와 **지형 σ 모두에** 곱합니다. 모든 판에서 호출부가 주석 처리되어 실제로 쓰인 적이 없습니다(`grep` 확인).
  - 물리 정합성: 정규화된 W는 절대 σ가 아니라 변조 계수입니다. facet 모델 위에 곱하면 aspect 의존성을 두 번 넣는 것이고, 지형에 곱할 근거가 없습니다. 고각 축이 없습니다.
- **P0 적합성:** P0는 점산란체와 σ⁰ 분포면만 다룹니다(A7). facet·PO·그림자는 P1(sar_imaging 검토 P1-1, P1-2)입니다. REQ-008의 `pattern(los_unit) → sigma_eff` 인터페이스에는 "표로 주어진 aspect RCS"라는 아이디어만 쓸 수 있습니다. 그러려면 산란체별·펄스별 실제 LOS(REQ-008 Constraints), 방위·고각 2D 표, 정규화 대신 절대 σ[m²]가 필요합니다. REQ-009의 분포면(해상도 셀당 부산란체 ≥ 10, 무작위 위상)과 정준 형상 RCS 계산기에 해당하는 코드는 없습니다. 지형 facet은 30 m DEM 격자 1칸(약 450 m²)당 점 1개이고 위상도 결정적이라 A8 스페클 조건을 만족하지 못합니다.

### 3.5 지형·DEM

- **하는 것:** `TerrainSimulator._build_from_tif`(`terrain_sim.py:85-131`)가 rasterio로 DEM을 읽어 nodata를 최솟값으로 채우고(66-80행), 최대 변 `max_size` 기준 **stride 솎아내기**(57-64행) 후 픽셀 중심 좌표를 만들어 평균을 빼 원점 정렬합니다(117-119행). PyVista StructuredGrid를 삼각분할해 facet을 만듭니다. `tile_geotiff.py`는 투영 CRS를 검사하고 2 km 타일로 자르며, 파일 이름에 UTM 모서리 좌표를 넣습니다(92행). 보관된 DEM은 다음과 같습니다(TIFF 태그 직접 판독).

  | 파일 | 크기 | 간격 | 좌표계 | 자료형 | nodata |
  |---|---|---|---|---|---|
  | `Inje_48km.tif`, `Inje_48km_utm.tif` | 1611 × 1606 px (48.3 × 48.2 km) | 30 m | WGS 84 / UTM 52N (EPSG:32652) | float64 | −9999 |
  | `tiles_2km/utm2km_rRR_cCC_E…_N….tif` (600개, 24행 × 25열) | 67 × 67 px | 30 m | 같음 | float64 | −9999 |

  고도 범위는 63.6~1,576 m입니다(`ver4/demo_sar_sim_mesh.ipynb` 셀 1 출력). 두 원본 tif는 태그가 같고 파일 크기만 약 10 KB 다릅니다(차이 내용 불확실). DEM 출처(SRTM, Copernicus 등)와 사용 조건은 저장소에 기록이 없습니다(불확실).
- **물리·구현 결함:**
  - `height_fn`(166-193행)은 `y[::-1]`로 축만 뒤집고 `Z`는 뒤집지 않습니다. DEM(행이 북→남)에서는 **남북이 뒤바뀐 높이**를 읽고, 합성 지형(y 오름차순)에서는 내림차순 배열에 `searchsorted`를 써서 결과가 정의되지 않습니다. 객체 지형 스냅이 이 함수를 씁니다(`geom.py:111`).
  - `facets_with_roughness`의 거칠기는 기울기를 최댓값으로 정규화한 0.02~0.17의 무차원 값입니다(`terrain_sim.py:225-238`). rms 높이·상관 길이 같은 물리량이 아니고, 장면마다 정규화 기준이 달라집니다. facet마다 Python 루프로 표본화합니다(279행).
  - stride 솎아내기에 저역 통과가 없습니다. 평균 원점 정렬 후 원점의 UTM 좌표를 저장하지 않아 지오레퍼런스가 끊깁니다(`self.transform`은 원본 값만 보관).
  - 타일 크기는 `round(2000/30) = 67` px = **2,010 m**이고, 마지막 열 타일은 3 px만 실데이터이며 나머지는 −9999로 채웁니다(`tile_geotiff.py:29-30,65-77`). 이를 `fill_nodata="min"`이 최솟값 평지로 바꿉니다.
  - `geom.place_object_on_terrain`은 z → y → x 순으로 **고정축** 회전합니다(97-102행). 결과 행렬은 Rx·Ry·Rz이고, 항공 관례의 yaw-pitch-roll 내재 회전 Rz·Ry·Rx와 다릅니다. docstring의 "내재 회전 느낌"이라는 설명과 맞지 않습니다. `height_fn`을 주면 스냅이 강제로 켜집니다(107-108행).
  - `geom.py:5`에 SAR와 무관한 문장(Gazebo/PX4 HITL 질문)이 주석으로 남아 있습니다.
- **P0 적합성:** P0 장면은 평면 지면입니다(REQ-007 incidence_angle_map "1단계는 평면 지면"). DEM 지형 산란은 P1-4입니다. P0에서 쓸 수 있는 곳은 REQ-006 `grid.z`의 "[Ny, Nx] 지도" 입력 시험 정도인데, 이때도 y 뒤집힘 수정과 ENU 원점 위경도 기록(REQ-006 grid_meta, A3)이 먼저 필요합니다.

### 3.6 기하

- **하는 것:** 센서 위치 = 기준점 + R·(cos θ, sin θ, 0), θ ∈ [−3°, +3°](`sar_sim_mesh.py:131-134`). **z는 기준점 높이와 같습니다**(133행). 앙각 0°의 원호 개구, 즉 턴테이블(ISAR)형 spotlight 기하입니다. 기준점은 산란체 무게중심(또는 RCS 가중 무게중심, 78-88행)이고, 결상 격자는 기준점이 아니라 항상 원점 (0,0) 중심입니다(318-319행). 시간, 속도, PRF, 비행 방위, 고도, look angle이 없습니다. ver1만 반경·고도·시작/끝 각도를 받는 궤적 함수와 쌍정지를 지원했습니다(그 함수 `make_tx_rx_trajectory`는 보관본 어디에도 없습니다).
- **물리 정합성:**
  - near-field 부호 반전과 far-field 측위 오차(§2-2, §2-3).
  - 방위 Nyquist 유도 자체(`quickbook.txt:2-11`)는 방향이 맞지만, 엄밀식 dθ ≤ λ/(4r)를 "여유를 두고" λ/(2r)로 **완화**한다고 적었습니다. 코드는 r을 장면 **대각 전체**로 써서 결과적으로 dθ ≤ λ/(2D)라는 올바른 조건이 됩니다. 다만 λ를 시작 주파수 f0로 계산해(114행) 최고 주파수 f0 + B 기준보다 느슨합니다. 그리고 결과(라디안)를 도 단위 구간에 나눠 57.3배 과표본합니다(115행). 교재 예제(`example/backprojection_point_targets_example.ipynb`, `ver1/ex_point_bp.py:95-98`)에 같은 패턴이 있습니다.
  - `backprojection_image_fused`가 `self.ref_point`를 제자리에서 바꿉니다(`ref_point = self.ref_point; ref_point[2] = 0`, 478-479행). 이후 같은 객체로 위상 이력을 다시 만들면 기준점이 달라집니다. 고도가 있는 장면에서 영상 좌표가 약 10% 늘어납니다(§2-5).
  - `get_sensor_positions` 126행 `self.set_az_space`는 괄호가 없어 아무것도 하지 않습니다(영향 없음).
- **P0 적합성:** GEOM0(고도 5 km, look 45°, 100 m/s 직선 비행)을 표현할 수 없습니다. REQ-001의 고도·PRF·tp 검증 대상 파라미터가 없습니다. REQ-008의 비행 방위 회전 시험은 정의되지 않습니다. REQ-022의 0.1 화소 측위는 far-field 모드에서 깨지고 near-field 모드에서는 뒤집힙니다. **이식 대상이 아닙니다.** 남길 지식은 단위 혼용 회귀 사례와 각도 표본 조건(§5.1 P0-3)입니다.

### 3.7 위상 이력 생성

- **하는 것:** 세 가지 구현이 있습니다.
  1. `generate_phase_history`(`sar_sim_mesh.py:139-199`): float64/complex128, 펄스 루프 안에서 산란체 덩어리마다 (N × nf) 복소 지수 행렬을 만듭니다(191행 주석 "병목").
  2. `generate_phase_history_fused`(201-282행) + `ph_accum_nearfield_c64`·`ph_accum_farfield_c64`(`gpu_functions.py:331-499`): 주파수 bin 하나당 블록 하나, 256 스레드가 산란체를 나눠 더한 뒤 공유 메모리로 합산하고 `atomicAdd`합니다. 센서·산란체 좌표, 주파수, 거리, 위상이 모두 **float32**입니다(208-215행, 커널 353-382행). 커널 주석은 "baseband ±B/2"라고 하지만 실제로는 절대 주파수(f0~f0+B)를 넘깁니다(344행 vs 212행).
  3. ver1 `generate_phase_history_scene`(`ver1/sar_sim.py:560-660`): `use_baseband=True`가 기본인데(42-45행), 이 경우 주파수 축이 ±B/2이고 위상이 `exp(−j·2π·f_bb·R_sum/c)`라서(676, 706행) **반송파 위상 4π·f0·R/c가 빠집니다**. 방위 위상 이력이 없으므로 f0를 쓰는 BP로는 초점이 맺히지 않습니다(코드 판독, 미실행). 부호도 점 경로(+j)와 반대입니다.
- **물리 정합성:** stop-and-go가 암묵 가정입니다(펄스당 위치 1개). 대역 제한 응답 자체는 정확합니다(§2-4). 결함은 부호(§2-2), far-field 근사(§2-3), float32(§2-7), 비모호 창 접힘(§3.1)입니다.
- **P0 적합성:** REQ-003은 시간 영역 raw(지연 파형 + 레이더 방정식 진폭 + `exp(−j2πf_cτ)`)를 요구하므로 직접 대응하지 않습니다. REQ-010 fast 모드의 독립 구현, 또는 REQ-005·REQ-006 단위 시험의 해석 기준 신호로는 가치가 있습니다. 조건은 float64, 부호를 REQ-003 규약 `exp(−j·4π·f·R/c)`에 맞추기, near/far 단일화(정확 거리만 사용), 비모호 창 밖 산란체 거부 또는 경고입니다.

### 3.8 결상(BP)·GPU 구현

- **하는 것:**
  - 거리 축: `range_window = linspace(−ext/2, +ext/2, N_fft)`, ext = c/(2df)(335-339행), N_fft = 8·2^⌈log2 nf⌉(120-121행). 표본 간격은 ext/N_fft ≤ (c/2B)/8이므로 **장면 크기와 무관하게 해상도 대비 ≥ 8배 과표본**이 보장됩니다. sar_imaging의 SAR-B01(bin 개수 고정 sinc 절단)과 같은 결함이 구조적으로 생기지 않습니다.
  - 누적: 선형보간 후 `exp(+j·4π·f0·ΔR/c)`(398행). f0가 시작 주파수인 것은 IFFT 지수 0이 f0에 대응하므로 맞습니다.
  - `bp_fused_c64`/`bp_fused_c128` RawKernel(`gpu_functions.py:202-329`): 스레드 1개 = 화소 1개, 펄스는 호스트 루프로 순차 실행합니다. atomic이 없어 실행 순서가 결정적입니다. range gate(244행)로 창 밖 화소를 건너뜁니다. 데모는 항상 c64(float32 좌표·거리)를 씁니다(셀 7·8). c128 판은 `complex<double>`을 쓰면서 `cupy/complex.cuh`를 명시적으로 include하지 않아 컴파일 여부가 불확실합니다(실행 이력 없음).
  - 자동 range gate(406-452행, 594-632행): 성긴 BP(96×96~128×128, 펄스 1/4)의 **최대 화소 하나**로 ΔR 범위를 정하고 ±5 m 여유를 둡니다. 산란체가 여럿인 장면에서는 그 표적에서 5 m 넘게 떨어진 모든 응답을 지웁니다(코드 판독). 데모는 `auto_gate=False`로 썼습니다.
  - `UniformGridInterp1D`(`gpu_functions.py:4-200`): NumPy/CuPy 공용 균일격자 보간으로 nearest/previous/next/linear/quadratic(3점 Lagrange)/cubic(Catmull-Rom)을 지원합니다. 가장자리에서 선형으로 물러섭니다. BP는 linear만 씁니다.
  - CPU 경로: `use_cupy=False`로 만들 수는 있지만, BP의 기본값 `auto_gate=True`에서 `.get()`(419, 423, 428, 436행)이 NumPy에서 실패합니다. fused 경로는 CuPy 전용입니다. CPU 기준모델과 GPU 등가시험이 없습니다.
- **물리 정합성:** 보간·누적 식 자체는 교재 BP와 같고 정확합니다(§2-2', §2-4). 정밀도는 c64 커널의 float32 거리(242행)와 float32 센서 좌표(208행) 때문에 REQ-006 Constraints(위치·거리·위상·누적기 float64)를 어깁니다. 선형보간을 쓰므로 8~16배 과표본에서의 보간 손실이 남습니다(정량하지 않음).
- **P0 적합성:** RADAR는 sar_imaging의 float64 BP 커널과 CPU/GPU 등가시험을 이식하기로 했습니다(problem_statement Initial Constraints). sar_scene BP는 그보다 나은 점이 없습니다. REQ-023(`backend_used`, 등가 1e-4)과 REQ-024(측정 조건 기록)에 쓸 장치가 없습니다. 남길 것은 **영채움 길이 규칙**(REQ-006 업샘플 ≥ 8)과 **range gate로 연산을 줄이는 착안**(REQ-024, 다중 표적에서는 gate를 산란체 분포 전체로 잡아야 함)입니다. `example/bp_cupy_mat.ipynb`의 직접합 BP는 §5.1 P0-1로 따로 다룹니다.

### 3.9 지표

- **하는 것 (main):** IRW·PSLR·ISLR·NESZ 등 어떤 지표도 계산하지 않습니다. 영상은 최대값 정규화 dB(`demo_sar_sim_mesh.ipynb` 셀 9)로만 보고, `quickbook.txt:17-23`에 방위해상도 식 δ_az = λR/(2L)을 적어 두었습니다(식은 맞음).
- **하는 것 (`cycle/sar-demo-001`):**
  - `src/sar/bp_unit.py:22-43`: `rng.standard_normal(input_shape) × scenario_factor` 영상을 반환합니다. `scenario_factor`는 시나리오 문자열의 문자 코드 합으로 정합니다(29행). `resolution_est = 0.3 + (min(shape) % 10)·0.001`, `latency_s = H·W/1e6·0.8`입니다(32-33행). **BP도 SAR도 아닙니다.**
  - `tests/test_sar_pipeline.py:20-30`은 60×60 입력에서 `resolution_est ≤ 0.3`을 단언합니다. 60 % 10 = 0이라 정확히 0.3이 되므로 통과하도록 맞춘 시험입니다. 64×64(`test_unit_sar_bp_001.py`)였다면 0.304로 실패합니다.
  - `docs/sar_metrics_guide.md:5-9`의 거리해상도 예시 **5건 모두** 이론 경사거리 해상도 c/(2B)보다 작아 달성할 수 없습니다: BW 200 MHz → ≤ 0.5 m(이론 0.75 m), 300 MHz → ≤ 0.3 m(0.5 m), 160 MHz → ≤ 0.6 m(0.94 m), 250 MHz → ≤ 0.4 m(0.6 m), 140 MHz → ≤ 0.7 m(1.07 m). 지상 투영(해상도가 더 나빠짐)이나 윈도우 확폭을 고려하면 차이는 더 커집니다. 수치에 유도가 없습니다.
  - `requirements/baseline/BL-SAR-DEMO-001.md`의 인용 `KB:33d2e98d7555ef33#c0`, `KB:9e8a7973f322749b#c2`는 `kb/kb.sqlite`의 문서 `prompts/req_reviewer_sar.md`, `docs/sar_metrics_guide.md`, 즉 **저장소 자신의 프롬프트·가이드**입니다(순환 인용). `trace/matrices/trace_BL-SAR-DEMO-001.csv`의 12행은 `from_type, from_id, to_type, to_id`가 **전부 비어 있습니다**.
  - `.github/workflows/ci.yml:36-40`: `env:` 블록이 `run: |` 스크립트 안쪽으로 들여쓰여 셸 명령으로 실행됩니다. GitHub의 `bash -e`에서 이 줄이 실패해 테스트 단계가 깨졌을 가능성이 높습니다(실행 기록 미확인, 불확실). `--cov=src`는 시험하지 않는 `sar_sim_mesh.py` 등도 포함하므로 70% 게이트(`policy/defense-lite.yaml:9`) 통과 여부도 불확실합니다. 마지막 커밋 "Increase bp_unit coverage"가 그 흔적으로 보입니다.
- **P0 적합성:** REQ-012(칩 ±16 셀, ≥ 8배 보간, 첫 영점 경계, 잡음 없으면 NESZ 키 없음)와 REQ-020(12조합 PSF)에 쓸 코드가 없습니다. 거버넌스 문서의 형식 규칙(SHALL, 수치+단위, 시나리오·시드 명시, 증거 묶음)은 RADAR REQ 블록이 이미 더 엄격하게 갖추고 있습니다. 증거 묶음 스크립트만 쓸모가 있습니다(§5.1 P0-4).

---

## 4. sar_imaging(기존 레퍼런스) 대비 차이

### 4.1 sar_scene에만 있는 것

| 항목 | sar_scene 근거 | sar_imaging 상태 | RADAR 가치 |
|---|---|---|---|
| STL 메시 객체 불러오기·RPY 배치·지형 스냅 | `geom.py:49-130`, `F16.stl` | 2.5D DEM만, 오버행·객체 메시 불가(sar_imaging 검토 L-21) | P1-1 메시 레이트레이싱 시험 자료 |
| 실 DEM 고도 GeoTIFF(UTM) → 메시, 2 km 타일링 | `terrain_sim.py:85-131`, `tile_geotiff.py`, Inje DEM | 광학 tif 밝기 → 상수 높이(L-22). rasterio는 텍스처용으로만 사용(`scene/texture_loader.py:12-40`) | P1-4 장면 정답 데이터 |
| stepped-frequency(k-space) 위상 이력과 IFFT 압축 | `sar_sim_mesh.py:90-121,139-199` | 시간 영역 이상적 sinc 직접 합성(L-01), bin 개수 고정 절단(SAR-B01) | REQ-010 fast 모드 대안, 단위 시험 기준 신호 |
| 영채움 규칙으로 ≥ 8배 과표본 보장 | `sar_sim_mesh.py:120-121` | 2배 오버샘플 + 선형보간(L-26) | REQ-006 설계 규칙 |
| 표본화 조건 유도(df ≤ c/2D, dθ ≤ λ/2D) 문서화 | `quickbook.txt:2-16`, `gpt pdf/SAR_nf와na설정.pdf` | config 검증 없음(M-02) | REQ-001 근거 메모(단위 버그 포함) |
| 주파수당 블록 감산 PH 커널, 화소당 스레드 BP 커널 + range gate | `gpu_functions.py:202-499` | float64 BP 커널, CPU 기준모델·등가시험 있음 | REQ-024 최적화 착안 |
| GPU 공용 cubic(Catmull-Rom)·quadratic 균일격자 보간 | `gpu_functions.py:4-200` | 선형보간만 | REQ-006 보간 비교 후보 |
| VTK OBB 레이트레이스 가림(객체 top-K) | `ver1/sar_sim.py:184-253` | DEM ray-march / horizon 그림자 | P1-1 착안(성능·정확도 미검증) |
| 방위별 RCS 표 보간 W(θ) | `rcs_weight.py:4-21` | 없음 | REQ-008 `pattern` 아이디어(P1) |
| 쌍정지 Tx/Rx 궤적 지원(ver1 점 경로) | `ver1/sar_sim.py:356-360,397-400` | 단일정지만 | P2 이후 |
| 실측 SAR 자료(AFRL GOTCHA pass8 VV) 로더와 직접합 BP | `example/bp_mat.ipynb`, `example/bp_cupy_mat.ipynb` | 외부 진실 대조 0건(M-07) | 외부 대조(sar_imaging 검토 §5.3) |
| 증거 묶음(manifest + zip + sha256), 커버리지 게이트, CODEOWNERS | `cycle/sar-demo-001:tools/evidence_pack_local.py`, `tools/validate_coverage.py`, `.github/CODEOWNERS` | 결정·발견 대장(`graph/edges.csv`), 감사 문서 | RADAR `evidence_pack/` 운영 |

### 4.2 sar_imaging에만 있는 것 (sar_scene에 없음)

- 고도·look angle을 가진 직선 등속 궤적, stripmap/spotlight 모드, 비행 방위(sar_imaging 검토 §1). sar_scene은 앙각 0° 원호뿐입니다.
- float64 BP 커널, **CPU 기준모델과 GPU 등가시험**, 결정적 재현 시험(같은 검토 §5.1-5).
- `model_assumptions` 메타, ProductWriter 단일 I/O 계층, config 체계(같은 검토 §5.1-5). sar_scene은 생성자 인자와 노트북 셀 값뿐이고 산출물 파일을 쓰지 않습니다.
- 방위 안테나 이득(가우시안, 기본 off), DEM 기반 그림자·layover 판정, 지표 산출기(IRW·PSLR·ISLR·NESZ 등, 일부는 무효 — 같은 검토 M-02·M-08).
- 시험 묶음과 감사 대장(F-001~F-034). sar_scene의 시험은 `cycle` 브랜치의 가짜 단위 6개뿐입니다.

### 4.3 둘 다 없는 것

송신 파형과 정합필터(REQ-002·REQ-005), 레이더 방정식 진폭(REQ-003), 열잡음(REQ-004), 2D 안테나 패턴(REQ-003), 해석적 방사 보정(REQ-007), 정준 형상 RCS 계산기와 σ⁰ 분포면(REQ-009), 외부 진실 대조 시험(M-07). 두 레퍼런스 모두 P0의 앞단을 채워 주지 못하므로 RADAR P0의 신호 사슬 앞단은 새로 작성해야 합니다.

### 4.4 같은 계열의 결함

- 진폭에 σ를 그대로 씀: sar_scene `sar_sim_mesh.py:141-143` ↔ sar_imaging F-017.
- Phong형 facet 산란 + 튜닝 계수: `ver1/sar_sim.py:146-172` ↔ sar_imaging `facet_brdf`(L-14, M-09).
- 대표 위치로 aspect 계산: ver1 W(θ)의 고정 `theta_ref_point`(613-616행) ↔ sar_imaging M-03 하드코딩 대표 위치.
- 그림이 그럴듯하면 수락: 두 저장소 모두 시각 판정이 사실상 수락 기준이었습니다. sar_scene은 지표 자체가 없습니다.

---

## 5. 이식 후보 목록

### 5.1 이식 후보

"이식"은 코드를 복사하는 것이 아니라, 아래 조건을 반영해 RADAR 규약(float64, SI 단위 계약, REQ 시험)으로 **다시 작성**한다는 뜻입니다.

| # | 자산 | 위치 | 대상 REQ | 조건·필요한 수정 | 우선순위 |
|---|---|---|---|---|---|
| P0-1 | **직접합 기준 BP 공식**: img(p) = Σ_k Σ_n S_k(f_n)·exp(+j·4π·f_n·(\|p − s_k\| − r0_k)/c). 보간 없음 | `example/bp_cupy_mat.ipynb` 셀 1(`bp_imaging_cupy_streaming`: 화소 타일·시간 배치·주파수 덩어리 스트리밍, dR = R − r0) | REQ-006·REQ-020 "보간 없이 화소마다 직접 평가한 기준 BP", REQ-010 truth/fast 대조 | float64로 재작성(원본 기본값 `use_float32=True`, 셀 3도 float32 호출). 위상 부호를 REQ-003의 `exp(−j2πf_cτ)` 규약과 한 번에 맞춤. 시간 영역 raw에 쓸 때는 정합필터 응답의 해석식 평가로 대체하고, 두 형태의 동등성을 단위 시험으로 확인. GOTCHA 전용 배열 형상 처리와 `load_sar_mat`의 키 오타 `r_coorect`/`ph_coorect`(셀 2와 `bp_mat.ipynb`는 `r_correct`)는 버림. 셀 3이 부르는 `bp_imaging_cupy_mat`은 노트북에 정의되어 있지 않아, 저장된 그림이 셀 1 함수로 만든 것인지 불확실 | **P0** |
| P0-2 | **영채움 길이 규칙** N_fft = 8·2^⌈log2 nf⌉ → 거리 프로파일 표본 간격 ≤ 해상도/8, 장면 크기와 무관 | `sar_sim_mesh.py:120-121`, 335-339 | REQ-006(업샘플 ≥ 8, 지원 폭을 해상도 셀 단위로), REQ-005(N_fft ≥ N_fast + len(replica) − 1와 함께) | 공식만 가져옴. 시간 영역 압축에서는 "업샘플 배율 = N_fft·df/B ≥ 8"을 config 검증 항목으로 둠 | **P0** |
| P0-3 | **표본화 조건 유도와 단위 혼용 회귀 사례**: df ≤ c/(2D), dθ ≤ λ_min/(2D); 도/라디안 혼용으로 57.3배 과표본 → 6.4 GB OOM | `quickbook.txt:2-16`, `sar_sim_mesh.py:90-118`, `demo_sar_sim_mesh.ipynb` 셀 6 출력 | REQ-001(PRF·격자·f_s 검증, 단위 명시), REQ-025(키별 단위 선언) | λ_min = c/(f0 + B) 사용, 각도는 라디안 하나로 통일. REQ-001 시험에 "도 단위 각도 구간을 라디안 간격으로 나눈 config" 같은 단위 혼용 사례를 회귀 항목으로 추가 검토 | **P0**(문서·시험 사례) |
| P0-4 | **증거 묶음 스크립트**: manifest.json + zip + sha256 | `cycle/sar-demo-001:tools/evidence_pack_local.py`(59줄) | REQ 전반의 `evidence_pack/<area>/`, REQ-011(config_hash·seed·backend 기록), REQ-023 | manifest에 config_hash, seed, backend_used, 코드 버전, 측정 조건(REQ-024)을 추가. 빈 추적 행렬을 넣어도 통과하는 구조이므로 trace ID 비어 있음 검사를 추가. CI YAML 들여쓰기 결함(`ci.yml:39-40`)은 가져오지 않음 | **P0**(공정 도구) |
| P1-1 | **F16.stl** (ASCII, 4,092 facet, 외곽 6.91 × 2.95 × 11.29 m, 표면적 79.6 m², 중앙 변 0.22 m) | 최상위·`ver2`~`ver4` 동일 파일 | A7·sar_imaging 검토 P1-1(메시 레이트레이싱·SBR/PO), REQ-008 aspect 의존 시험 | 실기체(길이 약 15 m) 대비 약 0.75배라 **단위·축척 미상**(불확실). 출처·라이선스 미기록(불확실). 법선 방향 일관성(`auto_orient_normals` 의존) 확인 | P1 |
| P1-2 | **인제 30 m DEM**과 2 km 타일 600개 | `Inje_48km*.tif`, `tiles_2km/` | sar_imaging 검토 P1-4(장면 정답 데이터), REQ-006 `grid.z` 지도 입력 | 출처·라이선스 확인(불확실). 원본 두 파일의 차이 확인. 타일은 2,010 m이고 가장자리 열은 nodata 패딩 | P1 |
| P1-3 | **DEM → 메시, 객체 배치** | `terrain_sim.py:57-131`, `geom.py:49-130`, `tile_geotiff.py` | P1-4 장면 경로, A3(ENU 원점) | `height_fn` 남북 뒤집힘 수정(174, 189행), ENU 원점 위경도 보존(117-119행), stride 대신 저역통과 리샘플, 회전 순서를 Rz·Ry·Rx로 고치고 문서화, 기울기 정규화 거칠기(225-238행) 제거 | P1 |
| P1-4 | **방위·고각 RCS 표 → `pattern(los)`** | `rcs_weight.py:4-21` | REQ-008 `pattern` 인터페이스(P0 시험은 반공간 계단 함수로 충분) | 정규화 W 대신 절대 σ[m²], 방위·고각 2D, 산란체별·펄스별 실제 LOS, 객체에만 적용, 보간 영역(선형 σ vs dB) 명시 | P1 |
| P1-5 | **GOTCHA 실측 자료 경로** | `example/bp_mat.ipynb` 셀 2·5, `bp_cupy_mat.ipynb` | 외부 진실 대조(sar_imaging 검토 §5.3, M-07) | 자료는 저장소에 없음(원 경로는 다른 PC의 로컬 디렉터리). 공개 배포 조건 확인. `bp_mat.ipynb` 셀 5는 r0를 빼지 않고 절대거리 R로 위상을 곱하므로 그대로 쓰면 초점이 맺히지 않을 것으로 보임(코드 판독, 미실행). 펄스 119개로 자른 이유 미상 | P1 |
| P1-6 | **GPU 공용 균일격자 보간(Catmull-Rom/quadratic)** | `gpu_functions.py:4-200` | REQ-006 보간 오차 비교(선형 대비) | 오차 에너지 ≤ −40 dB·피크 손실 ≤ 0.05 dB를 시험으로 비교한 뒤 채택 여부 결정. 가장자리 선형 대체 동작 문서화 | P1 |
| P1-7 | **VTK OBB 가림 판정** | `ver1/sar_sim.py:184-253` | sar_imaging 검토 P1-1 | 착안만. 펄스마다 OBB 재구성(248행) 제거, top-K 밝기 선별 제거(모든 후보 판정), 지형 포함 장면 메시 사용 | P1 |
| P2-1 | **fused 커널 구조**(주파수당 블록 + 공유메모리 감산, 화소당 스레드 BP + range gate) | `gpu_functions.py:202-499`, `sar_sim_mesh.py:201-282,466-642` | REQ-024(성능, GATE-BLOCKED) | float64 좌표·거리, gate는 단일 최대 화소가 아니라 산란체 분포 전체로 계산, `blockDim = 256` 가정 명시 | P2 |
| P2-2 | **재현성·추적 체크리스트 문구** | `cycle:docs/standards_checklist_sar.md`, `docs/standards_checklist_domain.md`, `governance/runs.yaml` | REQ-011·REQ-023 보조 | RADAR REQ 블록과 `policies/TRACEABILITY.md`에 이미 포함된 내용과 중복되는지 확인 후 빠진 항목(환경 잠금 해시, 데이터셋 sha256)만 반영 | P2 |

### 5.2 이식하지 않을 것

| 자산 | 위치 | 이유 |
|---|---|---|
| `SARSimulator` 클래스 전체 | `sar_sim_mesh.py` | 앙각 0° 원호 기하, near-field 부호 반전, far-field 측위 오차, 도/라디안 혼용, float32 fused 경로, `ref_point` 제자리 변경, CPU 경로 기본값 실패. 고칠 부분이 클래스 대부분임(§2, §3.6~3.8) |
| `refine_targets()` ±50 m 고정 마스크 | `sar_sim_mesh.py:70-76` | `x_span`과 무관한 장면 자르기이며 rcs 배열과 대응을 깨뜨림(§2-6). 안테나 패턴이 아님 |
| `ref_point[2] = 0` | `sar_sim_mesh.py:479` | 고도 장면의 영상 좌표를 약 10% 늘리는 겉모습 맞춤(§2-5). REQ-022 위반 |
| 단일 최대 화소 기반 자동 range gate | `sar_sim_mesh.py:406-452,594-632` | 다중 산란체 장면에서 다른 응답을 지움 |
| `facet_sigma_po_lite`와 k_spec/k_diff 계수 | `ver1/sar_sim.py:146-172` | Phong 셰이딩, 확산 항 단위 오류, λ 무관 엽 폭, 데모별 튜닝 계수. REQ-025와 problem_statement의 "겉모습 튜닝 계수 금지" 위반. P1 물리 산란은 PO/SBR로 새로 작성 |
| 기울기 정규화 거칠기 | `terrain_sim.py:225-238` | 물리량(rms 높이, 상관 길이)이 아닌 장면 상대값 |
| ver1 장면 위상 이력(baseband) | `ver1/sar_sim.py:560-708` | 반송파 위상 누락, 부호가 점 경로와 반대, 실행 불가 판 |
| `example/` 교재 코드·노트북 13개와 `backprojection.py` | `example/*.ipynb`, `example/backprojection.py:1-11`, `ver1/backprojection.py`, `ver1/ex_point_bp.py` | Artech House 저작권 고지("can not be copied and/or distributed without the express permission"). 교재를 문헌으로 인용만 함. 도/라디안 혼용도 이 코드에서 왔음 |
| `bp_unit.py`, `run_sar_pipeline.py`, `tests/` | `cycle/sar-demo-001:src/sar/`, `src/pipeline/`, `tests/` | 백색 잡음 영상과 입력 크기로 계산한 상수 지표. 시험은 그 상수를 단언하는 동어반복 |
| `docs/sar_metrics_guide.md` 수치, `BL-SAR-DEMO-001`, `BL-TEST-001`, 초안 요구사항 | `cycle/sar-demo-001:docs/`, `requirements/` | 유도 없는 수치, 거리해상도 기준 5건 모두 이론 c/(2B)보다 작음, 순환 인용 |
| 추적 행렬, `kb/kb.sqlite`, 프롬프트, `rules/standards/*.yaml` | `cycle/sar-demo-001:trace/`, `kb/`, `prompts/`, `rules/` | from/to ID가 빈 행렬, 저장소 자신을 색인한 KB(21문서), RADAR의 REQ 형식이 이미 더 엄격함 |
| CI 워크플로 | `.github/workflows/ci.yml` | `env:` 들여쓰기 결함, 자리표시 추적 행렬을 매 실행 생성(50-57행). 착안만 P0-4에 반영 |
| `gpt pdf/` 7건 | `gpt pdf/*.pdf` | ChatGPT 대화 내보내기(2026-01-21~27). 검증되지 않은 생성 텍스트이며 결론은 이 문서 §3에 반영함. 보관본에만 둠 |
| `result_images/` | `result_images/*.png` | 정규화 dB 그림이라 정량 근거가 없음. 보관본에만 둠 |
| `__pycache__/`, `.vscode/` | — | 실행 부산물 |

---

## 6. 보관 메모

### 6.1 보관 위치

| 경로 | 내용 | 확인 |
|---|---|---|
| `reference/SAR/sar_scene/` | `main` 작업 트리 클론. HEAD `fe536731e1ba21a80365d0e7e25ea04f6b1b676d`, 원격 없음, 브랜치 `main`만 있음 | `git status` 깨끗함(검토 전후 동일) |
| `reference/SAR/sar_scene_bundle/sar_scene_all.bundle` (33.7 MB) | 3개 브랜치 전체 이력 | `git bundle verify`: "complete history". heads: `main` `fe53673`, `mcp-e2e-test` `92e7e52`, `cycle/sar-demo-001` `298ab7b` |

다른 브랜치를 볼 때는 보관 클론을 건드리지 말고 번들에서 새 임시 클론을 만듭니다.

```bash
git clone <RADAR>/reference/SAR/sar_scene_bundle/sar_scene_all.bundle /tmp/sar_scene_x
git -C /tmp/sar_scene_x branch -a          # origin/main, origin/mcp-e2e-test, origin/cycle/sar-demo-001
git -C /tmp/sar_scene_x show origin/cycle/sar-demo-001:src/sar/bp_unit.py
```

### 6.2 어느 브랜치에 무엇이 있나

| 자료 | main | mcp-e2e-test | cycle/sar-demo-001 |
|---|---|---|---|
| 최상위 코드(`sar_sim_mesh.py`, `gpu_functions.py`, `terrain_sim.py`, `geom.py`, `rcs_weight.py`, `tile_geotiff.py`) | 최상위 | `src/`로 이동(내용 동일) | `src/` |
| **ver1~ver4** (ver1 산란·그림자 코드 포함) | **있음 (여기에만)** | 삭제 | 삭제 |
| `example/`(교재 코드, GOTCHA 노트북) | 있음 | 있음 | 있음 |
| F16.stl, Inje DEM, `tiles_2km/`(600개) | 최상위 | `src/`(DEM·STL), 타일 600개 | 같음 |
| `gpt pdf/`, `result_images/` | 있음 | 있음 | 있음 |
| 정책·프롬프트·지표 가이드·CODEOWNERS·CI·`evidence_pack_local.py`·`BL-TEST-001` | 없음 | **처음 추가** | 있음(가이드 확장) |
| `bp_unit.py`, 파이프라인, `tests/`, `BL-SAR-DEMO-001`, `rules/standards/`, `validate_coverage.py`, `kb/kb.sqlite` | 없음 | 없음 | **여기에만** |

### 6.3 삭제 후 잃는 것과 대비

- GitHub 쪽 CI 실행 기록(성공·실패, 커버리지 수치)은 번들에 들어 있지 않습니다. §3.9의 CI 판단은 그래서 불확실로 남깁니다.
- GOTCHA 원자료, DEM 원출처, F16.stl 출처는 저장소에도 없었습니다. 출처를 알면 이 문서 §5.1 P1-1·P1-2·P1-5에 추가합니다.
- 노트북 출력(그림 포함)은 `.ipynb` 안에 남아 있습니다. `ver2/demo_sar_sim_mesh.ipynb`(11 MB)가 가장 큽니다.

---

## 7. 다음 단계 제안

1. §5.1 P0-1(직접합 기준 BP)을 RADAR의 REQ-006·REQ-020 시험 기준 구현으로 새로 작성합니다. sar_imaging BP 커널을 이식한 뒤 이 기준과 오차 에너지(≤ −40 dB)를 비교하는 것이 첫 등가 판정입니다.
2. REQ-001 시험 목록에 단위 혼용 사례(P0-3)를 넣을지 정합니다. REQ-025 정적 검사의 "단위가 선언되지 않은 키 0건"이 이 부류를 잡는지도 확인합니다.
3. P1 착수 시 F16.stl·Inje DEM의 출처와 사용 조건부터 확인합니다.

---

## 부록 A. 재현 절차 (§2 수치)

- 환경: Windows, Python 3.14, NumPy 2.4.3, SciPy 1.17.1. CuPy 없음. 대상 모듈은 임시 폴더로 **복사**해 읽어 들였습니다(보관본에 `__pycache__`를 만들지 않기 위해).
- 공통 조건: f0 = 5 GHz, B = 300 MHz, R = 1 km, 방위 ±3°, Hanning(방위·주파수), `x_span = y_span = 20 m`(시험 3·5는 100 m·40 m).
- 기준 피크(ideal): σ/N_fft · Σ w_f · Σ w_az. 선형보간·격자 표본 손실이 함께 들어갑니다.
- 핵심 코드:

```python
sar = SARSimulator(f0=5e9, bandwidth=300e6, az_start=-3, az_end=3, radius=1000,
                   window_type="Hanning", targets=T, rcs=A, x_span=20, y_span=20, use_cupy=False)
# 방위 표본 수를 라디안으로 바로잡음 (시험 1 제외)
da = c / (2*hypot(x_span, y_span)*sar.f0); sar.na = round(radians(6)/da)
sar.az_space = np.linspace(-3, 3, sar.na)
sig, _, _ = sar.generate_phase_history(use_farfield=ff); sig = sar.postprocess(sig)
# BP: _bp_one_pass와 같은 식
rw  = np.linspace(-ext/2, ext/2, sar.fft_length)            # ext = c/(2 df)
rc  = sar.range_compress_batched(sig, rw)
for k in range(sar.na):
    rng = norm(P - sensor[k]) - r0[k]                         # r0 = |sensor - ref|
    img += UniformGridInterp1D(rw, rc[k], np, "linear")(rng) * exp(1j*4*pi*sar.f0/c * rng)
```

- 시험 7(float32): 센서 (R0, 0, 0), 산란체 2만 개를 ±50 m 평면에 균일 배치하고, `w·(R − Rref)`를 float32와 float64로 각각 계산해 위상 차의 rms·최대를 구했습니다. f = f0 + B(최고 주파수)입니다.
