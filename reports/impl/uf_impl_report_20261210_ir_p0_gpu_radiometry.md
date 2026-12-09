# UF Implementation Report — irsim P0 7차 (GPU 가속: 분광 적분·밝기온도·OTF)

Date: 2026-12-10
Design: `rd/ir/uf.md` UF-07-02, UF-07-04, UF-07-06, UF-07-07(GPU backend: "분광 적분만 GPU, 결과는 호스트로 복사"), UF-08-02/03, UF-06-03/04
Code: `src/irsim/radiometry/{radiance,band}.py`, `src/irsim/atmosphere/models.py`, `src/irsim/sensor/optics.py`, `src/irsim/runner/run.py`
Test run: `python -m pytest tests/ir -q --cov=irsim` → 129 passed(GPU 시험 5개를 실제 장치에서 실행, 106 s), irsim 라인 커버리지 96 %

## 바꾼 것

| 위치 | 변경 |
|---|---|
| UF-07-04 `p0_sample_radiance(..., xp)` | 분광 배열을 장치에서 계산하고 l_band·l_det만 호스트로 복사합니다. 플랑크 값은 서로 다른 온도마다 한 번 계산해 표본에 모읍니다. 고정 순서 누적(j = 0 … L − 1)은 그대로입니다. GPU 묶음은 2^18 표본입니다. |
| UF-06-03/04 대기 상태 | `tau_v(θ, xp)`, `l_path(θ, xp)`가 장치 배열을 받습니다. 상수 배열은 장치별로 한 번만 복사합니다. |
| UF-07-02 `BrightnessInverter(…, xp)` | 뉴턴 반복을 장치에서 합니다. B와 ∂B/∂T를 expm1 한 번으로 함께 구합니다(이전: expm1 두 번 + exp 한 번). |
| UF-08-02/03 OTF | FFT 격자 OTF(분광 201점 회절 합)를 장치에서 만들어 장치에 캐시합니다. |
| UF-11-04 `run_frame` | GPU 백엔드면 복사 계산에 CuPy를 넘깁니다. |

## 결과

GEOM-IR0, 640 × 512, s = 4, 3프레임, homogeneous 대기, 정육면체 1개(초 단위):

| 센서 | CPU 전체 | GPU 전체 | GPU 렌더 | GPU 복사 | GPU 센서 |
|---|---|---|---|---|---|
| SW0 | 92.2 | 7.9 | 3.8 | 2.8 | 0.4 |
| MW0 | 92.2 | 7.2 | 4.0 | 2.5 | 0.4 |
| LW0 | 92.4 | 8.1 | 4.5 | 2.7 | 0.4 |

- 가속 전 GPU 실행은 약 102 s였습니다(복사 89 s, 센서 8 s).
- 세 센서 모두 CPU와 GPU의 radiance_ap·signal_ideal·brightness_temp_k·dn 저장값이 같았습니다(float32 저장 후 차이 0). REQ-018 허용치(상대 1e-6, ±1 DN)보다 엄격한 결과이며, 장치 연산 차이가 float32 반올림 아래에 머문 사례입니다.
- 단위 시험: 무작위 장면에서 GPU 분광 적분이 CPU와 상대 ≤ 1e-12(none·homogeneous·table 세 대기).
- CPU 결과는 표본별 계산 참조 구현과 비트 동일합니다(온도별 플랑크 재사용이 값을 바꾸지 않음).
- CPU 실행은 거의 그대로입니다(약 92 s). CPU 시간은 표본마다 시선 천정각이 달라 생기는 대기 항(exp·expm1)과 [표본 × 201] 배열 연산이 차지합니다. 이번 범위는 GPU 경로였습니다.

## 남은 것

- GPU 실행에서 가장 긴 단계는 이제 렌더링(그림자 지도·호스트 쪽 가시성 계산, 프레임당 약 1.3 s)입니다.
- CPU 복사 계산 가속(대기 항 재사용 등)은 하지 않았습니다.
- 성능 상한(REQ-019)은 Q-06 미정이라 판정하지 않았습니다.
