# SAR raw 합성 계산량 절감 — 연구 동향 조사와 적용 권고

> 작성일: 2026-11-28
> 대상: IF 검토 결정 D-1 (`rd/if_list.md` §검토 이력)
> 근거 실험: `review_docs/261128_raw_synthesis_evidence/` (`exp_raw_synthesis.py`, `results.txt`)
> 후속 측정(같은 날): 프로젝트 `impulse_fft` 구현의 쌍당 비용 분해 — `exp_cost_breakdown.py`, `exp_taylor_order.py`, `results_cost_breakdown.txt` (§3.7)

## 0. 결론

1. **가장 큰 절감은 알고리즘을 정확히 등가인 형태로 바꾸는 데서 나옵니다. 근사나 AI가 아닙니다.**
   - 방법: 펄스마다 에코 스펙트럼을 `RAW(f) = S(f)·H_rx(f)·Σ_i a_i·exp(−j2π(f_c+f)τ_i)`로 만들고, 산란체 합 부분을 NUFFT(비균일 FFT)로 계산합니다.
   - 비용: 산란체·펄스 쌍마다 비용이 N_rep(≈7200 표본)에서 커널 폭(≈24점)으로 줄어듭니다.
   - 실측(numpy, 단일 프로세스): 315~1131배 빨랐고, NUFFT 자체 오차는 −235 dB였습니다.
2. **직접 시간영역 평가는 "정답"이 아닙니다.**
   - 해석식을 표본 시각에서 바로 평가하면 수신기 안티앨리어싱 필터가 없는 신호가 됩니다. 대역 밖 chirp 성분이 접혀 들어와 raw에서 −36 dB, 대역 안에서 −51 dB의 앨리어싱이 생깁니다.
   - 대역 제한 수신기를 기준으로 삼으면 주파수 영역 합성과의 차이가 사라집니다. 기준을 2배 더 세밀하게 표본화할 때마다 차이가 6 dB씩 줄어 대역 내 −75 dB까지 내려갑니다(§3).
   - 따라서 REQ-002의 "해석식 직접 평가, 표본 보간 금지" 제약은 "수신기 대역 필터를 포함한 정확 합성"으로 바꾸는 것이 물리적으로 더 정확합니다.
3. **AI 연구는 echo 합성 연산을 가속하지 않습니다.** 조사 범위 안에서는 raw echo 합성을 AI로 가속하고 정확도를 검증한 연구를 찾지 못했습니다.
   - 이유: echo 합성은 핵이 알려진 선형 연산이고, 이미 정확한 고속 알고리즘이 있습니다.
   - AI가 실제로 쓰이는 곳: 전자기 산란(RCS·패턴) 대리모델, 영상 영역 데이터 생성(ATR 증강), 클러터 질감, sim-to-real 보정입니다. 대부분 물리 경로 밖이거나 2단계(P1) 이후에 해당합니다.
4. **권고:** truth 경로는 "주파수 영역 펄스별 합성 + NUFFT + 명시적 수신기 필터"로 정합니다. 직접 시간영역 경로는 소규모 교차검증 기준으로만 남깁니다. 안테나 조사 게이팅은 효과가 작으므로 선택 옵션으로 둡니다(§3.4). AI는 1단계 truth 경로에 넣지 않고 §4.3의 세 용도로만 후보에 둡니다.

## 1. 비용 구조

truth 모드 raw 합성 비용은 다음과 같습니다.

```
C_direct ≈ Σ_k N_illum(k) × N_rep × (복소 지수 1회 + 곱셈·누적)
```

| 인자 | 기준 장면 값 (X-band GEOM0, 500 m × 500 m, L_a = 1 m 가정) | 줄이는 방법 |
|---|---|---|
| 산란체 수 N | 약 1.4×10⁷ (해상도 셀 0.35 m × 0.5 m, 셀당 10개) | 부산란체 밀도, 등가 산란체 집약 |
| 산란체당 조사 펄스 | 약 550 (빔 자국 220 m, PRF 250 Hz) | 조사 게이팅 |
| 항당 fast-time 표본 N_rep | 7200 (10 µs × 720 MHz) | **주파수 영역 합성(NUFFT) → 약 24** |
| 항당 연산 | chirp 위상 sincos | 조회표, GPU |

합계는 약 5.5×10¹³항입니다. 세 인자 가운데 N_rep 인자만 정확도를 잃지 않고 수백 배 줄일 수 있습니다.

## 2. 연구 방향별 정리

### 2.1 고전적 방법 A — 정확 등가 재구성 (오차는 수치 허용오차뿐)

| 방법 | 핵심 아이디어 | 대표 문헌 | 감소 | 가정·한계 | 우리 적합성 |
|---|---|---|---|---|---|
| **A1. 펄스별 주파수 영역 합성 + NUFFT** | 펄스 하나의 에코 스펙트럼은 산란체 지연의 비균일 지수합입니다. type-1 NUFFT로 O(N·w + N_fft log N_fft)에 계산합니다 | Xie·An·Huang·Zhou 2014(등가 산란체 + 서브개구 + NUFFT, 임의 운동); Barnett 외 2019 FINUFFT; Shih 외 2021 cuFINUFFT | 항당 N_rep → 2w (실측 315~1131배) | 펄스 안에서 τ가 상수라는 가정(펄스 내 도플러는 §3.5의 Taylor 전개로 처리). 3D 산란체와 임의 궤적을 그대로 지원 | **최적.** 현 IF-04 구조(펄스 블록 × 산란체 청크)를 그대로 쓸 수 있음 |
| A2. 장면 단위 2D 주파수 영역 | 장면 반사도 격자를 2D FFT하고 SAR 전달함수를 곱합니다 | Franceschetti 외 1992 SARAS; Franceschetti·Iodice·Perna·Riccio 2006 | 장면 전체 O(N log N), 수 초 | 좁은 빔, 직선 또는 완만한 궤적 편차, 격자형 반사도 | fast 모드 후보. truth에는 부적합(임의 궤적·3D 산란체 불가) |
| A3. 역결상(inverse ω-k / inverse chirp scaling) | 집속 알고리즘을 거꾸로 돌려 반사도 지도에서 raw를 만듭니다 | Khwaja·Ferro-Famil·Pottier 2009; ocean IOK | 장면 단위 FFT 비용 | 직선 궤적. 같은 알고리즘의 역으로 만든 데이터로 그 알고리즘을 시험하면 순환 검증이 됨(Dogan·Kartal 2010) | 우리 결상기는 BP라 순환 문제는 작음. 다만 궤적 제약 때문에 fast 모드 한정 |
| A4. 방위 1D 주파수 + 거리 시간영역 혼합 | 궤적 편차가 클 때 2D 방식을 완화합니다 | Franceschetti 외 2006(TGRS 44(10)) | 시간영역보다 크게 빠름 | 공중 넓은 빔 근사 유효 범위를 해석 | A1이 더 일반적이라 우선순위 낮음 |

### 2.2 고전적 방법 B — 근사 (오차 예산 필요)

| 방법 | 내용 | 효과 | 오차 | 판단 |
|---|---|---|---|---|
| B1. 안테나 조사 게이팅 | 양방향 이득이 문턱 미만인 산란체-펄스 쌍 제외 | 직접법에서만 의미 있음. NUFFT를 쓰면 쌍당 비용이 작아 이득이 작음 | 문턱 −40/−60/−80 dB에서 버려지는 에너지 −38.7/−54.2/−69.3 dB (§3.4) | 선택 옵션, 기본 off |
| B2. 부산란체 감축·등가 산란체 집약 | 셀당 개수를 줄이거나 같은 거리 고리의 산란체를 등가 하나로 묶음(Xie 외 2014) | N을 수 배 감소 | 방위 aspect 변화에 따른 스페클 탈상관이 줄어듦 | REQ-009 K-S·ENL 시험으로 하한(셀당 개수)을 실측해 정함 |
| B3. chirp 조회표·거리 bin 집약 | sincos를 미리 계산한 과표본 replica 보간으로 대체, 같은 bin 산란체 합산 | 상수배 | 보간 오차 | A1을 쓰면 불필요 |

### 2.3 구현 가속 C

| 방법 | 근거 | 수치 |
|---|---|---|
| 다중 GPU 시간영역 | Zhang·Hu·Li·Hu·Li 2014 (IEEE JSTARS 7(9)) | 단일 GPU 기존 방법 대비 5배, GPU 4장으로 CPU 대비 500배 이상 |
| CPU/GPU 협업 + atomic 없는 리덕션 | 같은 그룹 2016 (JSTARS) | 순차 CPU 대비 최대 250배 |
| GPU NUFFT | cuFINUFFT (Shih 외 2021) | 저정밀에서 GPU 안 처리량 약 10⁹ 점/s, 28스레드 FINUFFT 대비 4~10배 |
| RTX/OptiX 광선추적 | arXiv 2005.09736 | 점표적 위상 이력 계산을 크게 가속(산란 계산 쪽) |

GPU 가속은 A1과 곱해집니다. 대략 추정하면 기준 장면의 점 수는 1.4×10⁷ × 550 ≈ 7.7×10⁹입니다. cuFINUFFT 처리량을 적용하면 GPU에서 수십 초 규모입니다. 고정밀 설정과 펄스별 FFT를 포함하면 몇 배 늘 수 있습니다. 이 수치는 문헌 처리량을 대입한 추정이며 측정값이 아닙니다(Q-05 HW 미정).

> **정정(§3.7):** 이 추정에는 두 가지 낙관이 있습니다.
> - 쌍 수: 게이트 기본값이 off이므로 산란체는 기록된 모든 펄스에서 처리됩니다. 기준 장면은 1.4×10⁷ × 1800 ≈ 2.5×10¹⁰쌍으로, 위 값의 3.3배입니다.
> - 정밀도: 10⁹ 점/s는 cuFINUFFT의 **저정밀** 처리량입니다. 소비자 GPU(RTX 계열)의 FP64 연산 성능은 FP32의 1/64(제원값)입니다. 따라서 위상·지연을 float64로 계산하는 현재 규칙에서는 이 처리량을 기대할 수 없습니다. GPU 이득은 §3.7.5의 fp32 경로가 성립할 때에만 현실적입니다.

### 2.4 AI 기반 방법 D

| 방향 | 대표 연구 | 무엇을 빠르게 하나 | raw 수준 충실도 | 우리 프로젝트에서의 위치 |
|---|---|---|---|---|
| D1. 전자기 산란 대리모델 | U-PINet (arXiv 2508.03774, 물리 정보 계층 GNN으로 3D RCS 예측); 광선추적 SAR의 에코 세기를 DNN으로 대체(IEEE 9472584) | 형상 기반 σ·aspect 패턴 계산(PO/SBR·MoM 대체) | echo 합성과 무관. 산란 값의 정확도는 해석·수치해와 대조해야 함 | **P1(형상 기반 산란) 단계 후보.** `AspectPattern` 인터페이스 뒤에 둘 수 있음 |
| D2. 영상 영역 생성 모델 | GeoDiff-SAR (2026 preprint, 기하 사전 + 확산), SAR-DisentDM (AAAI), 생성 AI-SAR 서베이 (Huang 외, arXiv 2411.05027) | raw·결상을 건너뛰고 SAR 영상을 직접 생성 | 없음(방사·위상 해석 불가). 저자들도 sim-to-real 격차를 지적 | truth 아님. ATR 학습 증강용 별도 "synthetic" 모드로만 가능 |
| D3. 신경 장면 표현·미분 가능 렌더러 | SAR-NeRF (arXiv 2307.05087), Radar Fields (arXiv 2312.12961), 미분 가능 SAR 렌더러 (Fu·Xu 2022, IEEE TIP 31), SAR-GS (2025), SpINR (FMCW, 2025) | 다시점 영상 생성, 역문제(3D 재구성) | raw 수준 검증 없음. SpINR만 해석적 주파수 영역 모델을 사용 | 역문제·표적 재구성 도구로는 의미 있으나 1단계 범위 밖 |
| D4. 학습 클러터·센서 모델 | 해상 클러터 Transformer-GAN (Symmetry 2025), 조건부 흐름 GCC-FLOW (2024 preprint), 비정렬 실측으로 순방향 센서 모델 학습 (arXiv 2011.14389) | 통계적으로 사실적인 클러터 시계열, sim-to-real 보정 | 통계 유사성만 보장 | σ⁰ 지도·질감 생성기로 물리 합성의 **입력**에 쓸 수 있음(후속) |
| D5. 학습 결상 | RDAnet (arXiv 2001.08202) | raw → 영상(역방향) | — | 해당 없음 |

**AI로 echo 합성 자체를 대체하지 않는 이유**
- echo 합성은 `raw = Σ a_i·h(t; τ_i)` 형태의 선형 연산이고 핵 h가 정확히 알려져 있습니다.
- A1은 이 연산을 오차 −120 dB 이하로, O(N) 근처 비용에 계산합니다.
- 신경망 대리모델은 이보다 빠를 여지가 거의 없습니다. 오히려 검증 불가능한 오차를 더하고, 학습 분포 밖의 기하(대역·궤적)에서 성능이 보장되지 않습니다.
- AI가 비용 대비 효과를 내는 곳은 비선형이면서 비싼 계산, 또는 물리 모델이 없는 부분입니다. 예: 전자기 산란, 장면 내용, 실측 질감.

## 3. 근거 실험

조건은 다음과 같습니다(`exp_raw_synthesis.py`).
- 파라미터: X-band f_c 9.65 GHz, B 600 MHz, f_s 720 MHz, tp 10 µs(N_rep 7201), 펄스 1개, 무작위 복소 진폭 산란체 N개(지연 0~2 µs).
- 비교 대상 A: 직접 시간영역(해석 chirp를 표본 시각에서 평가).
- 비교 대상 B: 주파수 영역 정확 합.
- 비교 대상 C: 주파수 영역 NUFFT(Gaussian gridding, 커널 반폭 msp = 12, 과표본 2배).
- 실행 환경: numpy 단일 프로세스(HW 사양 미기록).

### 3.1 정확도

| 항목 | N = 2000 | N = 20000 |
|---|---|---|
| NUFFT vs 정확 합 (msp = 12) | −234.8 dB | −235.3 dB |
| NUFFT vs 정확 합 (msp = 6) | −122.1 dB | — |
| raw, 직접 vs 주파수 영역 | −35.9 dB | −35.8 dB |
| 정합필터 출력, 직접 vs 주파수 영역 | −50.6 dB | −50.9 dB |
| 대역 내(\|f\| ≤ B/2), 직접 vs NUFFT | −50.7 dB | −51.0 dB |

### 3.2 차이의 원인은 직접법 쪽의 앨리어싱입니다

방법은 다음과 같습니다.
- 대역 제한 수신기 기준을 만듭니다. 해석 에코를 OS배 표본율로 평가하고, 이상적 저역통과(|f| < f_s/2)를 거친 뒤 데시메이션합니다. 이것이 안티앨리어싱 필터가 있는 실제 수신기 출력에 해당합니다.
- 이 기준과 NUFFT 합성(같은 필터를 거친 replica 사용)을 비교했습니다(N = 500).

| 기준 표본화 OS | raw 차이 | 대역 내 차이 |
|---|---|---|
| 2 | −46.1 dB | −57.1 dB |
| 4 | −52.3 dB | −63.2 dB |
| 8 | −58.5 dB | −69.3 dB |
| 16 | −64.5 dB | −75.4 dB |

차이는 OS를 2배 할 때마다 약 6 dB씩 줄어듭니다. 남은 차이는 기준 쪽의 잔여 앨리어싱이고, 주파수 영역 합성은 대역 제한 수신기 출력으로 수렴합니다. 직접 시간영역 평가가 만드는 −36 dB(raw)·−51 dB(대역 내) 차이는 수신기 필터를 모델에서 빼서 생긴 오차입니다.

요구사항에 주는 함의는 세 가지입니다.
- 수신기 대역 필터 H_rx(f)를 레이더 모델의 명시적 파라미터로 둬야 합니다.
- truth raw는 대역 제한 신호로 정의해야 합니다.
- REQ-003의 "피크 위상 ≤ 0.01 rad"류 기준은 영향을 받지 않습니다. 대역 내 −51 dB 차이는 위상으로 약 0.003 rad 수준입니다.

### 3.3 속도

| N | 직접 | 주파수 영역 정확 합 | NUFFT | 직접/NUFFT |
|---|---|---|---|---|
| 2000 | 0.49 s | 0.74 s | 0.002 s | 315배 |
| 20000 | 4.65 s | 7.09 s | 0.004 s | 1131배 |

N이 커질수록 비율이 커집니다. 펄스별 FFT 고정비가 상각되면서 이론값 N_rep/(2·msp) ≈ 300보다 커집니다.

### 3.4 조사 게이팅의 효과

양방향 sinc⁴ 패턴(u = L_a·sinφ/λ)에서 문턱 밖 꼬리 에너지는 다음과 같습니다.

| 문턱 (양방향) | 제외 경계 \|u\| | 버려지는 에너지 |
|---|---|---|
| −40 dB | 3.2 | −38.7 dB |
| −60 dB | 10.1 | −54.2 dB |
| −80 dB | 31.8 | −69.3 dB |

−60 dB 문턱은 영상 오차 기준(≤ −40 dB)은 만족합니다. 그러나 raw 기준(제안 ≤ −60 dB)은 넘습니다. −80 dB 문턱은 3 dB 빔폭 약 72개 폭을 남기므로, 통상 장면에서는 거의 모든 펄스가 포함되어 절감이 미미합니다. A1을 쓰면 쌍당 비용이 작으므로 게이팅은 기본 off가 맞습니다.

### 3.5 펄스 내 도플러(exact 지연 모델)

exact 모델의 τ̇ 항은 펄스 안에서 위상 2π·f_d·(t − t_k)를 만듭니다. X-band 100 m/s, L_a = 1 m에서 f_d는 3 dB 빔 가장자리에서 약 89 Hz(2π·f_d·tp ≈ 0.006 rad), 먼 사이드로브 u = 10에서 약 2 kHz(≈ 0.13 rad)입니다. 이 항은 exp(−j2π·f_d·t′) ≈ Σ_m (−j2π·f_d·t′)^m/m!로 전개해 처리할 수 있습니다. m차 항마다 가중치 f_d^m의 NUFFT를 하나씩 수행하고 시간 영역에서 t′^m을 곱하면 됩니다. 3~4항이면 1e-3 이하이므로 비용은 3~4배입니다. 이는 D-2(raw는 항상 exact)와 함께 정할 사항입니다.

### 3.6 한계

- 펄스 1개, 안테나 이득·τ̇ 미포함, numpy 단일 프로세스 실험입니다.
- GPU 수치는 문헌의 처리량을 대입한 추정입니다.
- 기준 장면 전체(1.4×10⁷ 산란체 × 1800 펄스)의 실행 시간은 측정하지 않았습니다. 쌍당 비용으로 외삽한 값은 §3.7.6에 있습니다.

### 3.7 후속 측정: 프로젝트 구현의 쌍당 비용 분해

**조건**
- 대상 코드: 개발 세션이 구현한 `src/radarsim`의 `impulse_fft`(2026-11-28 23:15 판, `radarsim.kernels` 조회표 커널 포함)를 그대로 불렀습니다.
- 계측용 복제본(`synth_replica`)은 단계마다 타이머를 넣은 사본입니다. 출력이 프로젝트 `synthesize`와 **비트 단위로 같음**을 확인했습니다.
- 장면은 세 가지입니다.
  - 중간 장면: X-band GEOM0(f_s 720 MHz, tp 2 µs, N_rep 1440), 무작위 점산란체 N = 40000, 펄스 K = 64, 방위 ±150 m × 지상거리 ±40 m. 2.56×10⁶쌍.
  - 넓은 장면: N = 20000, K = 32, 방위 ±1000 m(±8°). 원거리 사이드로브 쌍을 포함합니다.
  - 정확도 기준: REQ-003 X-band 적합성 장면(산란체 401개, 6펄스). 기준값은 `direct`(os_factor 16)입니다.
- 실행 환경: Windows 11, Python 3.14.3, numpy 2.4.3 단일 스레드. GPU(RTX 5080)는 CuPy와 FINUFFT가 설치되지 않아 쓰지 않았습니다.
- 시간은 1회 측정값입니다. 반복 실행 사이에 최대 약 15% 차이가 있었습니다.

#### 3.7.1 비용은 대부분 산란체 퍼뜨리기(spreading)에서 나옵니다

중간 장면, 현재 코드(taps 32, Kaiser β 8, 조회표 커널)의 측정값입니다.

| 단계 | ns/쌍 | 비중 |
|---|---|---|
| 기여 계산 전체(지연·이득·정렬) | 275 | 14 % |
| ㄴ 정확 지연(고정점 반복) | 95 | |
| ㄴ 블록 정렬(lexsort) | 71 | |
| 합성: 누적(bincount, Taylor 3항) | 1068 | 55 % |
| 합성: 커널 평가 | 493 | 25 % |
| 합성: 나머지(가중치·FFT·모멘트·IFFT) | 115 | 6 % |
| **합계** | **약 1950** | |

- 펄스별 FFT와 IFFT는 쌍당 15 ns 미만입니다. 비용은 FFT가 아니라 쌍 단위 작업에서 나옵니다.
- 23:14 이전 코드는 탭마다 i0를 계산했습니다. 그때 커널 평가는 2451 ns/쌍으로 합성 시간의 67%였고, 그중 i0가 77~81%를 차지했습니다. 개발 세션이 도입한 조회표 커널로 합성 시간이 2.2배 줄었습니다. 이 측정과 같은 결론이 이미 코드에 반영된 것입니다.

#### 3.7.2 커널 탭 수는 줄일 수 있습니다

적합성 장면에서 탭 수마다 가장 좋은 β를 골랐습니다.

| taps (최적 β) | 대역 내 오차 vs direct | 중간 장면 합성 시간 |
|---|---|---|
| 8 (8) | −73.9 dB | 1.38 s |
| 12 (10) | −93.8 dB | 1.88 s |
| 16 (14) 이상 | −94.4 dB (기준 한계) | — |
| 32 (8, 현재 기본값) | −93.0 dB | 4.25 s |

- 수락 기준은 대역 내 −70 dB입니다.
- taps 12는 여유가 24 dB이고 합성 시간이 2.3배 줄어듭니다. taps 8은 여유가 4 dB뿐이라 기본값으로 쓰기에는 부족합니다.
- −94.4 dB에서 더 내려가지 않는 것은 기준인 os 16 direct 자체의 한계로 보입니다.
- 진폭 계층화를 따로 시험했습니다. 진폭이 펄스 최대값보다 −30 dB 이상 낮은 쌍에 짧은 커널을 쓰는 방식입니다. 넓은 장면에서는 쌍의 85~89%가 이 계층에 듭니다. 기본 32탭과 비교하면 약 2배 빨랐습니다. 그러나 taps 12를 적용한 뒤에는 추가 이득이 없었습니다(0.41 s vs 0.42 s). **채택하지 않습니다.**

#### 3.7.3 펄스 내 도플러 Taylor 차수는 2에서 1로 줄일 수 있습니다

| 차수 | 적합성 장면 대역 내 (taps 12) | 중간 장면, 차수 2 대비 (taps 32) | 합성 시간 (taps 12) |
|---|---|---|---|
| 2 (현재) | −93.8 dB | — | 1.70 s |
| 1 | −93.9 dB | −107.3 dB | 1.31 s |
| 0 | −87.9 dB | **−74.9 dB** | 0.96 s |

- 현재 코드는 지연 변화율(exact 지연)이 0이 아니면 항상 3항을 누적합니다. 1차로 줄이면 누적 비용이 2/3이 되고, 오차는 −107 dB로 무시할 수 있는 수준입니다.
- **0차는 적합성 장면을 −88 dB로 통과합니다. 그런데 중간 장면에서는 −75 dB로 기준 −70 dB에 바짝 붙습니다.** 지금의 REQ-003 적합성 장면(6펄스, 주빔 안)은 펄스 내 도플러 오차를 잘 드러내지 못한다는 뜻입니다.

#### 3.7.4 taps 12와 1차를 함께 적용한 효과

- 합성 시간이 3.93 s에서 1.31 s로 줄었습니다(3.0배).
- 기여 계산을 포함한 전체 시간은 4.63 s에서 2.01 s로 줄었습니다(2.3배).
- 이때 기여 계산(정확 지연, 정렬)이 전체의 약 35%가 됩니다. 다음 병목입니다.

#### 3.7.5 fp32 경로의 수치 가능성 (최악 조건 R = 50 km, X-band, 장면 ±2.5 km)

| 방식 | 최대 위상 오차 | 최대 지연 오차 |
|---|---|---|
| float32로 \|p − x\| 직접 계산 | 2.32 rad | 0.028 표본 |
| 타일 국소 기준(fp64) + fp32 차분, 타일 1000 m | 0.046 rad | 5×10⁻⁴ 표본 |
| 같은 방식, 타일 200 m | 0.0078 rad | 9×10⁻⁵ 표본 |
| 같은 방식, 타일 50 m | 0.0019 rad | 2×10⁻⁵ 표본 |

- 차분은 ΔR = (|δ|² − 2·d₀·δ)/(R + R_ref)로 계산합니다. 여기서 δ = x − x_tile이고, R_ref와 그 위상은 (펄스, 타일)마다 fp64로 한 번만 계산합니다.
- 타일이 200 m 이하이면 적합성 기준(위상 0.01 rad, 시간 0.01 표본)과 BP 기준(π/8)을 모두 만족합니다. 쌍 단위 연산을 fp32로 바꿀 수 있다는 뜻이고, 소비자 GPU를 활용하려면 이것이 전제입니다.
- 적용하려면 산란체 청크를 공간 타일 순서로 정렬해야 합니다. 비트 단위 재현성 규칙과 함께 설계해야 합니다.
- GPU 속도 자체는 측정하지 않았습니다. CuPy 또는 cuFINUFFT 설치가 필요하고, 설치 여부는 사용자가 정할 사항입니다.

> **정정 (2026-12-01, §3.7.12 참조):** 이 절의 결론 두 가지가 틀렸습니다.
> 1. "타일 200 m이면 충분하다"는 판단은 합성 방식 적합성 기준(위상 0.01 rad)으로만 본 것입니다. GPU 경로가 지켜야 하는 기준은 REQ-023의 CPU/GPU 등가(slc 상대오차 ≤ 1e-4)입니다. 상대오차는 대략 rms 위상 오차에 해당하므로 약 1e-4 rad 이하가 필요합니다. 그런데 0.0078 rad는 이를 두 자릿수 가까이 넘습니다. fp32 차분으로 이 기준을 맞추려면 타일이 수 m 이하여야 해서 실용성이 낮습니다.
> 2. "소비자 GPU를 쓰려면 fp32가 전제"라는 판단은 측정으로 반증됐습니다. float64 그대로 구현한 GPU 경로가 CPU 작업자 8보다 12~26배 빨랐습니다. 이 작업은 FP64 연산이 아니라 메모리 접근과 원자적 덧셈이 지배하기 때문입니다. 따라서 M5(fp32 타일 경로를 GPU 설계 전제로)는 철회합니다.

#### 3.7.6 쌍 수와 외삽

- 게이트를 끈 경우(기본) 쌍 수는 N × K입니다. 사이드로브가 끝없이 이어지므로 꺼진 게이트는 아무 쌍도 걸러내지 않습니다.
  - −60 dB 게이트도 ±18°를 남깁니다. 3 dB 빔 펄스 수의 24배입니다.
  - −80 dB 게이트는 ±81°를 남깁니다.
  - 따라서 수백 m 장면에서는 게이트를 켜도 쌍 수가 거의 줄지 않습니다.
- 기준 장면(2.5×10¹⁰쌍)을 numpy 단일 스레드로 외삽하면 다음과 같습니다. 측정값이 아닙니다.
  - 현재 코드: 1950 ns/쌍, 약 13.5시간
  - taps 12 + 1차: 790 ns/쌍, 약 5.5시간
  - 펄스 단위로 16코어에 병렬화하면 이상적으로 1/16이 됩니다.

#### 3.7.7 권고

| # | 내용 | 효과 | 영향 문서 |
|---|---|---|---|
| M1 | `impulse_fft` 기본값을 taps 32/β 8에서 taps 12/β 10으로 변경 | 합성 2.3배, 여유 24 dB | UF-04-15 파라미터, config 스키마 |
| M2 | Taylor 차수를 파라미터로 노출하고 기본값을 1로 설정(2는 선택) | 합성 1.3배, −107 dB | UF-04-15 |
| M3 | REQ-003 적합성 장면에 넓은 방위(±8° 이상)·다펄스 장면 추가 | 0차 같은 도플러 결함을 잡아냄 | REQ-003, UF-04-16 |
| M4 | 다음 병목인 기여 계산(지연 반복 횟수, 블록 정렬) 개선 | 전체의 35% | UF-04-14, UF-04-05 |
| M5 | ~~fp32 타일 국소 경로를 GPU 백엔드 설계 전제로 기록~~ **철회** — REQ-023(≤ 1e-4)을 못 맞추고, float64 GPU가 이미 12~26배 빠름(§3.7.5 정정, §3.7.12) | — | — |
| M6 | 진폭 계층 커널 | 추가 이득 없음 | 채택 안 함 |

GPU·FINUFFT 실측은 설치 결정(Q-05, FINUFFT 보류) 뒤로 미룹니다.

#### 3.7.8 반영 결과 (2026-11-29, 개발 세션, 커밋 전)

M1~M3을 `src/radarsim/signal/synth_impulse_fft.py`와 `conformance.py`에 반영했습니다. 적합성 결과는 `reports/raw_echo/conformance_impulse_fft.json`에 있습니다. 판정은 PASS입니다.

- **M1:** 기본값을 taps 12, β 10으로 바꿨습니다. 하한은 lo=8 그대로입니다.
- **M2:** `taylor_order` 파라미터를 추가했습니다. 범위는 0–2, 기본값은 1입니다. 모멘트 캐시 키는 (bin, 최고 차수)입니다.
  - 포락선 시간 스케일링 항(−j2πκτ̇·M_2)을 Taylor 차수에서 떼어 냈습니다. 이 항은 묶음의 최대 위상 πκ|τ̇|t_p²/2가 1e-4 rad를 넘을 때만 붙습니다.
  - 그래서 차수 1에서도 극단 τ̇ 단위 시험이 −60 dB를 지킵니다. 보통 장면에서는 이 항이 붙지 않습니다.
- **M3:** `default_scene_set`에 "X-wide" 장면을 추가했습니다(`wide=False`로 끌 수 있음). 64펄스, 산란체 200개와 점표적 1개, 방위 ±8°, 거리 ±8셀입니다.

| 장면 | raw | 대역 내 | 피크 위상차 | 시각차 |
|---|---|---|---|---|
| L | −80.6 dB | −81.8 dB | 9.6e-8 rad | 9.9e-7 표본 |
| C | −90.0 dB | −91.2 dB | 5.5e-9 rad | 9.5e-7 표본 |
| X | −92.1 dB | −93.9 dB | 1.0e-8 rad | 9.2e-7 표본 |
| X-wide | −94.2 dB | −95.3 dB | 2.0e-8 rad | 9.0e-7 표본 |

REQ-003 수락 항목(X)도 모두 통과했습니다.

| 항목 | 결과 |
|---|---|
| 시각 오차 | 0.0004 표본 |
| 전력 오차 | +0.0066 dB |
| R/2R | −12.041 dB |
| 3 dB 반폭 | −6.022 dB |

X-wide 장면이 Taylor 차수를 구분하는지 확인했습니다(`reports/raw_echo/wide_azimuth_taylor_order.json`).

| taylor_order | raw | 대역 내 | 판정 |
|---|---|---|---|
| 0 | −67.9 dB | −67.9 dB | FAIL (기준 −70 dB) |
| 1 | −94.4 dB | −95.5 dB | PASS |

차수 1이 충분하다는 근거를 이제 적합성 시험으로 확인할 수 있습니다. 이 구분은 `tests/conformance/test_raw_synthesizer.py::test_wide_azimuth_scene_discriminates_intrapulse_doppler_order`로 고정했습니다.

통합·E2E 시험도 다시 돌렸습니다. 결과는 25 passed, 1 skipped(GPU 장치 없음)이고 452 s 걸렸습니다. 사슬 결과에는 영향이 없습니다. 로그는 `evidence_pack/impl/pytest_int_e2e_m1m3.log`에 있습니다.

#### 3.7.9 바뀐 기본값의 실제 실행 시간 (2026-12-01)

이번에는 계측 사본이 아니라 프로젝트 코드를 직접 불러 쟀습니다. 측정 조건은 다음과 같습니다.
- 코드: 커밋 0a1fa0e, 레지스트리 경로로 `impulse_fft` 호출
- 환경: numpy 단일 스레드, 3회 교차 실행의 중앙값
- 비교 대상: 이전 기본값(taps 32, β 8, 2차)과 새 기본값(taps 12, β 10, 1차)
- 오차 기준: impulse_fft(taps 64, β 20, 2차) 출력. direct 기준이 아닙니다.
- 스크립트·출력: `exp_new_defaults.py`, `results_cost_breakdown.txt` F절

| 장면 | 쌍 수 | 기여 계산 | 이전 전체 | 새 전체 | 전체 배율 | 합성만 배율 | 새 기본값 대역 내 오차 |
|---|---|---|---|---|---|---|---|
| 중간 (N 40000, K 64, 방위 ±150 m) | 2.56e6 | 0.63 s | 3.60 s | 1.55 s | 2.32× | 3.22× | −102.4 dB |
| 넓은 방위 (N 20000, K 256, 방위 ±1000 m) | 5.12e6 | 1.17 s | 6.75 s | 3.56 s | 1.89× | 2.33× | −102.3 dB |

- **중간 장면:** 전체 2.32배, 합성만 3.22배였습니다. 계측 사본으로 예측한 2.3배·3.0배와 맞습니다.
- **넓은 방위 장면:** 배율이 더 작았습니다. 두 장면 모두 도플러 bin은 1개였으므로, bin 수 때문은 아닙니다.
  - 펄스당 산란체 수가 절반이라, 펄스마다 드는 고정 비용(FFT, 역컨볼루션, 모멘트 결합)의 비중이 커집니다. 탭 수를 줄여도 이 고정 비용은 줄지 않습니다.
  - 두 장면의 합성 시간으로 추정하면, 새 기본값에서 쌍당 약 0.26 µs, 펄스당 약 4 ms입니다. 측정점이 둘뿐인 추정입니다.
- **정확도:** 두 장면 모두 새 기본값의 오차가 이전 기본값(−98 dB)보다 작았습니다.
- **다음 병목:** 새 기본값에서는 기여 계산이 전체의 33~40%를 차지합니다. M4의 근거가 그대로 유지됩니다.

#### 3.7.10 M4 기여 계산 최적화 결과 (2026-12-01, 개발 세션, 커밋 전)

개발 세션이 9ca5c03 위에서 세 가지를 바꿨습니다(`contributions.py`, `geometry.py`). 증적은 `evidence_pack/perf_m4_20261201/`에 있습니다.

| 후보 | 변경 | 출력 영향 |
|---|---|---|
| 1. 정렬 | `lexsort`를 없애고, 청크별 펄스 개수와 누적 오프셋으로 바로 배치 | 비트 동일. 3장면, 기여 배열 7종, raw를 확인 |
| 2. 지연 | 고정점 반복을 닫힌 해로 대체: τ = 2(r_tx + d_tx·v/c) / (c(1 − \|v\|²/c²)). \|v\| ≥ c면 오류 | 최대 \|Δτ\| 2.0e-20 s(상대 약 2 ulp). raw 변화 −167 dB |
| 3. 중복 | 비공개 함수로 p − x와 \|p − x\|를 한 번만 계산 | 비트 동일. 공개 함수 계약은 그대로 |

시험 결과는 다음과 같습니다.
- 전체 시험: 200 passed, 2 skipped(GPU, FINUFFT)
- 적합성: PASS 유지. 장면별 오차 변화는 2.3e-5 dB 이하입니다.
- 지연 공식 변경 영향: imaging의 `two_way_delay`도 같은 닫힌 해를 씁니다. 결과 차이는 약 1e-20 s입니다.
- 문서: `rd/uf.md`의 UF-04-05와 UF-04-14를 갱신했습니다.

이 세션에서도 두 가지를 직접 확인했습니다.
- **실행 시간:** 같은 스크립트로 다시 쟀습니다(아래 표, `results_cost_breakdown.txt` G절).
- **지연 오차:** 9ca5c03의 반복 해와 새 닫힌 해를 비교했습니다. 조건은 K 64, N 5000, 속도 200 m/s, 장면 ±3 km입니다. 최대 |Δτ|는 2.7e-20 s, 상대 오차는 5.0e-16입니다.

| 장면 | 기여 계산 (전 → 후) | 새 기본값 전체 (전 → 후) | 처음 기본값 대비 전체 배율 |
|---|---|---|---|
| 중간 | 0.63 → 0.29 s | 1.55 → 1.22 s | 3.60 → 1.22 s, 2.95× |
| 넓은 방위 | 1.17 → 0.60 s | 3.56 → 2.86 s | 6.75 → 2.86 s, 2.36× |

- **기여 계산:** 약 2배 빨라졌습니다. 기여 계산 비중은 24% 안팎(중간 24%, 넓은 방위 21%)으로 줄었습니다.
- **남은 비용:** 합성의 퍼뜨리기·누적입니다. 넓은 방위 장면에서는 펄스당 고정 비용(약 4 ms, 추정)도 큽니다.
- **다음 단계:** 더 줄이려면 CPU 다중 스레드(펄스 병렬)나 GPU(M5)가 필요합니다.
- **측정 편차:** 개발 세션 측정과 이 세션 측정의 차이는 5% 안쪽입니다.

#### 3.7.11 CPU 펄스 병렬화 결과 (2026-12-01, 개발 세션, 커밋 전)

기준 하드웨어(Q-05: CPU 8코어, 메모리 8 GB)에 맞춰 개발 세션이 병렬화를 구현했습니다. 증적은 `evidence_pack/perf_workers_20261201/`에 있습니다.

- **병렬 단위:** 고정 8펄스 작업마다 기여 계산과 합성을 함께 합니다. 작업 경계가 작업자 수와 무관하므로 출력도 작업자 수와 무관합니다.
- **스레드 선택:** 스레드(`ThreadPoolExecutor`)를 씁니다. 같은 연산을 8 스레드와 8 프로세스로 재면 확장률이 같았습니다. 즉 병목은 GIL이 아니라 메모리 대역폭입니다.
- **캐시 블로킹:** 대역폭 병목에 대응해 퍼뜨리기를 8192쌍씩 나누고, 산란체 청크를 65536에서 4096으로 줄였습니다. 이것만으로 단일 작업자 시간이 약 40% 줄었습니다.
- **config:** `processing.workers`의 기본값은 min(코어, 8)입니다. `processing.memory_budget_gb`의 기본값은 8입니다. 예산을 넘으면 작업자 수를 줄이고 `WORKERS_CAPPED` 경고를 냅니다. 8 GB에서 작업자 8은 산란체 약 110만 개까지 들어갑니다.
- **적용 범위:** direct도 같은 틀에 얹었습니다. IF 계약은 추가만 했습니다.
- **주의:** `make_pulse_contributions`를 직접 부를 때 기본값은 workers=1입니다. 병렬이 되려면 config 경로를 쓰거나 workers를 넘겨야 합니다.

이 세션에서 다시 쟀습니다. 새 기본값, 같은 프로세스 안에서 교차 실행, 3회 중앙값입니다(`results_cost_breakdown.txt` H절).

| 장면 | M4 후 (병렬화 전) | 작업자 1 | 작업자 8 | 처음 기본값 대비 |
|---|---|---|---|---|
| 중간 | 1.22 s | 0.63 s | 0.33 s | 3.60 → 0.33 s, 약 11× |
| 넓은 방위 | 2.86 s | 1.53 s | 0.85 s | 6.75 → 0.85 s, 약 8× |

- **비트 동일:** 작업자 1과 8의 raw sha256이 개발 세션 값과 같았습니다(d98a2b050f68, ea2ca3825e77). `test_parallel_determinism_integration.py`도 2 passed입니다.
- **확장 효율이 낮습니다.** 작업자 8의 효율은 0.23~0.30이고, 작업자 4와 8의 시간이 거의 같습니다. 메모리 대역폭에 묶여 있다는 뜻이므로, 코어를 더 늘려도 이득이 작습니다. 다음 이득은 연산 강도를 높이는 GPU 경로(M5)에서 기대합니다.
- **REQ-024 수락 실행:** `reports/performance/benchmark.json`에서 작업자 1·2·4·8의 raw 비트 동일 True, 메모리 예산 안 True를 확인했습니다. 피크는 230 MB 이하입니다.
- **수치 변화:** 캐시 블로킹 때문에 넓은 방위 장면 509,952표본 중 4개가 complex64 1 ulp(−261 dB) 다릅니다. 적합성은 PASS를 유지했습니다.
- **기준 장면 외삽:** 2.5×10¹⁰쌍에 작업자 8 기준 120~160 ns/쌍을 곱하면 약 50~67분입니다. 이 PC 기준이며, 실제 8코어 기계의 메모리 대역폭에 따라 달라집니다. 측정하지 않은 값입니다.
- **비용 모델:** 고정비와 쌍당비를 분리하려면 장면 2개 이상으로 맞춰야 합니다(Q-06 트레이드오프 실험의 입력).

#### 3.7.12 GPU 경로 결과 (2026-12-01, 개발 세션, 커밋 전)

개발 세션이 `src/radarsim/signal/synth_impulse_fft_gpu.py`를 구현했습니다.
- **설치:** CuPy(`cupy-cuda13x[ctk]==14.2.0`, `cuda-toolkit 13.1`)를 그 세션 사용자의 승인을 받아 설치했습니다. FINUFFT·cuFINUFFT는 설치하지 않았습니다.
- **정밀도:** 전부 float64입니다. §3.7.5의 fp32 전제(M5)는 쓰지 않았습니다(§3.7.5 정정 참조).
- **장치에서 하는 일:** 펄스 32개 × 산란체 청크 단위로 기하, 닫힌 해 지연, 이득, 레이더 방정식, 수신창을 계산합니다.
  - CUDA RawKernel이 원자적 덧셈으로 격자에 퍼뜨립니다. CPU와 같은 조회표 커널을 씁니다.
  - 이후 펄스별 cuFFT, 역컨볼루션, 모멘트 결합을 합니다.
- **CPU와 일치:** 계수(수신창 밖·게이트 쌍 수)와 도플러 bin 수가 CPU와 같습니다.

이 세션에서 `bench_gpu.py`를 다시 돌린 결과입니다. RTX 5080, 3회 중앙값, warmup 제외(`results_cost_breakdown.txt` I절).

| 장면 | CPU 작업자 1 | CPU 작업자 8 | GPU | GPU / 작업자 8 | GPU ns/쌍 | GPU vs CPU 상대오차 |
|---|---|---|---|---|---|---|
| 중간 (N 40000, K 64) | 0.627 s | 0.325 s | 0.024 s | 13.3× | 9.6 | 1.2e-10 |
| 넓은 방위 (N 20000, K 256) | 1.605 s | 0.797 s | 0.061 s | 13.1× | 11.9 | 3.0e-10 |
| 큰 장면 (N 400000, K 64) | 6.573 s | 4.123 s | 0.160 s | 25.8× | 6.2 | 7.2e-11 |

- **수치는 개발 세션 보고와 5% 안에서 일치합니다.** 처음 단일 스레드 기본값(3.60 s, 6.75 s) 대비 GPU는 약 150배, 110배입니다.
- **REQ-023 등가:** `test_gpu_cpu_equivalence_integration.py`가 이 세션에서도 1 passed였습니다. 이전에는 skip이었습니다. 상대오차는 1e-10 수준으로, 기준 1e-4보다 훨씬 작습니다.
- **기준 장면 외삽:** 2.5×10¹⁰쌍 × 6~12 ns/쌍이면 약 2.5~5분입니다. GPU는 기준 사양이 아니므로 확장 하드웨어 참고값이며, 측정하지 않은 값입니다.
- **첫 호출 비용:** CUDA 초기화와 커널 컴파일 때문에 프로세스마다 첫 호출에 약 24초가 듭니다. 작은 장면을 많이 돌리는 트레이드오프 실험이라면 한 프로세스에서 장면을 이어 돌려야 이 비용이 상쇄됩니다.
- **재현성 문제 (미결):** GPU raw는 원자적 덧셈 순서 때문에 실행마다 비트 동일하지 않습니다. 넓은 방위 5회 실행에서 509,952표본 중 최대 6개가 1 ulp 달랐습니다.
  - REQ-023의 비트 동일 기준은 CPU 2회 실행에만 걸려 있으므로, 요건 위반은 아닙니다.
  - 그러나 `run.backend` 기본값 "auto"가 GPU를 고르므로, GPU가 있는 PC에서는 기본 설정 실행이 비트 재현되지 않습니다. REQ-023 제목의 "같은 config·seed는 같은 결과"와 어긋납니다.
  - 처리 방향(기본 backend를 cpu로 둘지, GPU 누적을 결정적으로 바꿀지)은 사용자 결정 사항입니다. → 사용자가 GPU 누적 결정화를 골랐고, §3.7.13에서 해결했습니다.

#### 3.7.13 GPU 누적 결정화 (2026-12-01, 개발 세션, 커밋 전)

사용자 결정에 따라 REQ-023에 "같은 config·seed로 GPU 2회 실행하면 raw·slc가 비트 동일" 기준을 추가했습니다. 개발 세션은 이 기준에 맞춰 다음과 같이 구현했습니다.
- **원인:** 사슬에서 GPU로 도는 단계는 raw 합성뿐이었습니다. 비결정성의 원인은 float64 atomicAdd 퍼뜨리기 하나였습니다.
- **방식:** 정수 고정소수점 누적으로 바꿨습니다.
  - 청크마다 uint64 격자에 정수 atomicAdd를 합니다. 척도는 (펄스, 가중 집합)마다 2의 거듭제곱으로 잡고, 넘침이 없도록 상한을 고정 순서 리덕션으로 구합니다.
  - 항마다 상위·하위 두 정수 워드로 나눠 누적합니다.
  - 청크 결과는 정해진 순서(오름차순)로 float64에 더합니다.
  - 작업 경계(펄스 32개, 청크 2²¹쌍)는 상수라 장치·메모리와 무관합니다.

이 세션에서 `gpu_determinism.py`를 다시 돌린 결과입니다. 5회 실행, 정밀도는 complex128로 비교했습니다(`results_cost_breakdown.txt` J절).

| 장면 | 결정화 5회 동일 | 이전(float64 원자) 5회 동일 | 결정화 vs 이전 상대오차 | 이전 시간 | 결정화 시간 | 비율 |
|---|---|---|---|---|---|---|
| 중간 | True | False | 9.6e-16 | 0.023 s | 0.029 s | 1.24 |
| 넓은 방위 | True | False | 6.0e-16 | 0.062 s | 0.075 s | 1.21 |
| 큰 장면 | True | False | 3.0e-15 | 0.158 s | 0.213 s | 1.34 |

- **시험:** 새 시험 2개와 기존 등가 시험이 이 세션에서도 통과했습니다(3 passed). REQ-023 Tests에 경로를 넣었습니다.
  - `test_raw_synthesizer_impulse_fft.py::test_gpu_raw_bit_identical_over_five_runs`
  - `test_gpu_cpu_equivalence_integration.py::test_gpu_runs_bit_identical_raw_and_slc`
  - 두 시험 모두 이전 float64 원자 모듈로 바꾸면 실패하는 것을 개발 세션이 확인했습니다.
- **비용:** 결정화 비용은 시간 1.2~1.3배입니다. 그래도 CPU 작업자 8보다 11~20배 빠릅니다.
- **단일 워드 변형:** 상위 정수만 누적하는 단일 워드 변형은 시간 비율이 1.04배로 더 빠릅니다. 그러나 상대오차가 최대 6.4e-14라서 두 워드를 택했습니다. 두 값 모두 REQ-023 등가 기준 1e-4보다 훨씬 작습니다.

## 4. 적용 권고

### 4.1 D-1 수정안

| 항목 | 현재 | 권고 |
|---|---|---|
| truth 합성 방식 | 해석식 직접 시간영역 평가(REQ-002 제약) | 펄스별 주파수 영역 합성: `RAW(f) = S(f)·H_rx(f)·NUFFT{a_i·e^{−j2πf_cτ_i}}`. NUFFT 허용오차 1e-9 이하(≈ −180 dB) |
| 수신기 모델 | 없음 | 수신기 대역 필터 H_rx(f)를 config 파라미터로 둠(기본: 대역 f_s/2 이상 차단, 통과 대역 평탄) |
| 직접 시간영역 경로 | 주 경로 | 교차검증 기준으로 유지(소규모 장면, OS ≥ 16 대역 제한 기준) |
| 수락 기준(신규 제안) | — | NUFFT vs 정확 합 ≤ −120 dB; 주파수 합성 vs OS = 16 대역 제한 직접 기준, 대역 내 ≤ −70 dB |
| 조사 게이팅 | 제안 중 | 선택 옵션, 기본 off. 켜면 문턱을 metadata에 기록 |
| fast 모드 | 이상적 sinc | 장면 단위 2D 주파수(A2) 또는 역 ω-k(A3)를 직선 궤적 전용 fast 경로 후보로 추가 검토 |
| GPU | CuPy RawKernel | NUFFT는 cuFINUFFT 사용 검토(Python 바인딩 제공, 라이선스 확인 필요) |

### 4.2 바뀌는 문서

- **REQ-002:** 제약의 "지연 평가는 표본 보간이 아니라 해석식 직접 평가" 문구를 "수신기 대역 필터를 포함한 정확 합성(수치 허용오차만 허용)"으로 바꾸고, 위 수락 기준을 추가합니다.
- **REQ-003:** 입력에 H_rx를 추가하고, 신호 식을 대역 제한형으로 고칩니다.
- **IF-04:**
  - UF-04-09 `accumulate_pulse_echo`를 `synthesize_pulse_spectrum`(NUFFT)과 `inverse_transform_pulse`로 나눕니다.
  - UF-04-01은 S(f)·H_rx(f)를 제공합니다.
  - 직접법은 IF-08 기준모델 쪽(`reference_raw_direct`)으로 옮깁니다.
- **assumptions:** "수신기는 선형·시불변 대역 필터"를 가정으로 추가합니다.

### 4.3 AI 활용 후보 (1단계 truth 경로 밖)

| 후보 | 시점 | 조건 |
|---|---|---|
| 형상 기반 RCS·aspect 패턴 대리모델(D1) | P1 | PO/SBR 기준해 대비 오차를 수락 기준으로 두고 `AspectPattern` 뒤에 배치 |
| σ⁰ 지도·클러터 질감 생성(D4) | P1~P2 | 생성 결과를 물리 합성의 입력으로만 사용. 출력 raw는 여전히 물리 경로 |
| ATR 증강용 영상 영역 생성(D2) | 별도 | truth·fast와 구분되는 "synthetic" 모드로 metadata에 명시. 방사량 보장 없음 |

## 출처

- Franceschetti, Migliaccio, Riccio, Schirinzi, "SARAS: a SAR raw signal simulator," IEEE TGRS 30(1), 1992 — https://ui.adsabs.harvard.edu/abs/1992ITGRS..30..110F/abstract
- Franceschetti, Iodice, Perna, Riccio, "Efficient Simulation of Airborne SAR Raw Data of Extended Scenes," IEEE TGRS 44(10), 2006 — https://iris.cnr.it/handle/20.500.14243/336020 , https://vde-verlag.de/proceedings-en/562960091.html
- Khwaja, Ferro-Famil, Pottier, "Efficient SAR Raw Data Generation for Anisotropic Urban Scenes Based on Inverse Processing," IEEE GRSL 6(4), 2009 — https://hal.archives-ouvertes.fr/hal-00518418 , https://vde-verlag.de/proceedings-en/562960092.html
- Dogan, Kartal, "Time Domain SAR Raw Data Simulation of Distributed Targets," EURASIP JASP 2010 — https://link.springer.com/article/10.1155/2010/784815 , https://research.itu.edu.tr/en/publications/time-domain-sar-raw-data-simulation-of-distributed-targets/
- SAR raw data simulation for ocean scenes using inverse Omega-K — https://bvbvf1.bib-bvb.de/vufind/PrimoRecord/cdi_proquest_journals_1811327961
- Sliding spotlight SAR raw simulation (EURASIP 2011) — https://link.springer.com/article/10.1186/1687-6180-2011-52
- Xie, An, Huang, Zhou, "Efficient Raw Signal Generation Based on Equivalent Scatterer and Subaperture Processing for SAR with Arbitrary Motion," Radioengineering 23(4), 2014 — https://dspace.vutbr.cz/handle/11012/36575 , https://www.radioeng.cz/fulltexts/2014/14_04_1169_1179.pdf
- High-squint spotlight SAR raw simulation with NUFFT, Remote Sensing 14(3):651, 2022 — https://mdpi.com/2072-4292/14/3/651
- An Efficient SAR Raw Signal Simulator Accounting for Large Trajectory Deviation (PMC) — https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12299651/ (본문 미확인)
- Barnett, Magland, af Klinteberg, "A Parallel Nonuniform Fast Fourier Transform Library Based on an 'Exponential of Semicircle' Kernel," SIAM J. Sci. Comput. 41(5), 2019 — https://arxiv.org/abs/1808.06736v2
- Shih, Wright, Andén, Blaschke, Barnett, "cuFINUFFT," arXiv 2102.08463, 2021 — https://arxiv.org/pdf/2102.08463 , https://finufft.readthedocs.io/
- Zhang, Hu, Li, Hu, Li, "Accelerating time-domain SAR raw data simulation for large areas using multi-GPUs," IEEE JSTARS 7(9), 2014 — https://pure.bit.edu.cn/en/publications/accelerating-time-domain-sar-raw-data-simulation-for-large-areas-
- CPU/GPU collaborative SAR raw data simulation, IEEE JSTARS 2016 — https://unpaywall.org/10.1109%2FJSTARS.2016.2594272 , https://research.buaa.edu.cn/en/publications/a-deep-collaborative-computing-based-sar-raw-data-simulation-on-m/
- OptiX/RTX SAR phase history simulation, arXiv 2005.09736 — https://ar5iv.labs.arxiv.org/html/2005.09736
- U-PINet, arXiv 2508.03774 — https://arxiv.org/html/2508.03774v2
- DNN echo intensity for SAR ray-tracing simulation — https://ieeexplore.ieee.org/document/9472584/
- GeoDiff-SAR, arXiv 2601.03499 — https://arxiv.org/html/2601.03499
- Huang et al., "Generative Artificial Intelligence Meets Synthetic Aperture Radar: A Survey," arXiv 2411.05027 — https://arxiv.org/pdf/2411.05027
- SAR-DisentDM (AAAI) — https://ojs.aaai.org/index.php/AAAI/article/download/38165/42127
- SAR-NeRF, arXiv 2307.05087 — https://arxiv.org/abs/2307.05087v1
- Radar Fields, arXiv 2312.12961 — https://arxiv.org/html/2312.12961v1
- Fu, Xu, "Differentiable SAR Renderer and Image-Based Target Reconstruction," IEEE TIP 31, 2022 — https://arxiv.org/pdf/2205.07099 , https://dblp.org/rec/journals/tip/Fu022
- SAR-GS, arXiv 2506.21633 — https://arxiv.org/html/2506.21633v2
- SpINR, arXiv 2503.23313 — https://arxiv.org/html/2503.23313v2
- Sea clutter generation with transformer GAN, Symmetry 17(9):1489 — https://www.mdpi.com/2073-8994/17/9/1489
- GCC-FLOW sea clutter generation (preprint) — https://www.preprints.org/manuscript/202406.1419
- "There and Back Again: Learning to Simulate Radar Data for Real-World Applications," arXiv 2011.14389 — https://arxiv.org/pdf/2011.14389
- RDAnet, arXiv 2001.08202 — https://arxiv.org/pdf/2001.08202
