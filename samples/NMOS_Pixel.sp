* ===========================================================================
* Vdata Optimizer 테스트 샘플 — NMOS 구동 TFT 기반 OLED 픽셀 회로
* ===========================================================================
*
* [회로 구조]  2T1C (Two Transistor, One Capacitor) 픽셀
*
*              ELVDD (5.5V)
*                 │
*              VSENSE_R (전류 측정 암미터)
*                 │
*              oled_r ──┬── G_NMOS_R ──→ GND
*                       │   (NMOS 구동 TFT 행동 모델)
*                       │   I = Kn * (Vdata - Vth)²
*                       │
*              같은 구조가 G, B 채널에도 반복됨
*
* [NMOS 특성]
*   • Vdata ↑  →  Vgs ↑  →  구동 전류 ↑  (정비례 관계)
*   • 최적화 알고리즘 방향: 전류 부족 → Vdata 증가 / 전류 과잉 → Vdata 감소
*
* [초기값 vs. 해(解)]
*   채널   초기 Vdata   목표 전류     해(Vdata)
*   ─────────────────────────────────────────
*   R      3.50000 V    4.50e-9 A    ≈ 4.00 V
*   G      3.60000 V    3.20e-9 A    ≈ 3.80 V
*   B      3.70000 V    5.10e-9 A    ≈ 4.21 V
*
* [사용 방법]
*   1. 이 파일을 작업 폴더에 복사
*   2. config/ 폴더에 info.csv (NMOS,NMOS,NMOS) 및 Target_Current.csv 배치
*   3. python3 main.py 로 GUI 실행 후 폴더 경로 지정
*   4. '루프 시작' 버튼으로 자동 최적화
*
* [호환] HSPICE / Spectre (sspp) 행동 모델 (B-element, G-element)
* ===========================================================================

.TITLE NMOS_Pixel_Sample

* ── 글로벌 시뮬레이션 파라미터 ─────────────────────────────────────────────
.PARAM ELVDD    = 5.5     $[V] 양극 전원
.PARAM ELVSS    = 0.0     $[V] 음극 전원 (GND)
.PARAM TFR      = 1000u   $[s] 프레임 주기 (1 ms)
.PARAM TD       = 10u     $[s] 시뮬레이션 초기 안정화 지연

* ── NMOS TFT 행동 모델 파라미터 ────────────────────────────────────────────
* 포화 영역 근사: I_D = Kn × (Vgs − Vth)²  [Vgs > Vth 일 때]
* Kn 계산 기준: Kn_R × (V_sol_R − Vth_N_R)² = I_target_R
*
.PARAM Vth_N_R  = 1.5     $[V] R채널 NMOS 문턱전압
.PARAM Vth_N_G  = 1.5     $[V] G채널 NMOS 문턱전압
.PARAM Vth_N_B  = 1.5     $[V] B채널 NMOS 문턱전압
.PARAM Kn_R     = 7.200e-10  $[A/V²] R채널 이득  → V=4.0V  → I=4.50nA
.PARAM Kn_G     = 6.050e-10  $[A/V²] G채널 이득  → V=3.80V → I=3.20nA
.PARAM Kn_B     = 7.000e-10  $[A/V²] B채널 이득  → V=4.21V → I=5.10nA

* ── DOE 파라미터 자동 삽입 위치 ────────────────────────────────────────────
* vdata-optimizer 'DOE' 기능이 아래 위치에 .PARAM 라인을 추가합니다
* < DOE PARAMETER >

* ── 데이터 전압 (Vdata) — vdata-optimizer가 다음 라인 값을 자동 갱신 ─────
* 아래 .PARAM 라인에 'VD_R255', 'VD_G255', 'VD_B255' 세 키워드가 반드시 포함되어야 함
.PARAM VD_R255=3.50000 VD_G255=3.60000 VD_B255=3.70000
3.50000 3.60000 3.70000

* ── 전원 공급 ───────────────────────────────────────────────────────────────
VELVDD  elvdd  0      DC  'ELVDD'
VELVSS  elvss  0      DC  'ELVSS'

* ── 데이터 전압 소스 ────────────────────────────────────────────────────────
* PWL 파형: 0V 유지 → TD 시점에 계단 인가 → 이후 일정
* 1ns 라이즈 타임으로 수렴 안정성 확보
VR  vr  0  PWL  0      0
+               'TD'   0
+               'TD+1n'  'VD_R255'
+               '7*TFR'  'VD_R255'

VG  vg  0  PWL  0      0
+               'TD'   0
+               'TD+1n'  'VD_G255'
+               '7*TFR'  'VD_G255'

VB  vb  0  PWL  0      0
+               'TD'   0
+               'TD+1n'  'VD_B255'
+               '7*TFR'  'VD_B255'

* ── NMOS 픽셀 전류 모델 (채널별) ────────────────────────────────────────────
*
* 전류 경로: ELVDD → VSENSE_x (암미터) → oled_x → G_NMOS_x → GND
*
* VSENSE_x : 직렬 0V 전압원 → I(VSENSE_x) = 픽셀 공급 전류
* G_NMOS_x : 행동 모델 전류 싱크 (NMOS 포화 특성)
*            CUR 음수 부호: 전류가 oled_x에서 GND 방향으로 흐르도록 설정
*
* [R 채널]
VSENSE_R  elvdd  oled_r  DC  0
G_NMOS_R  0  oled_r  CUR='-Kn_R * PWR(MAX(V(vr)-Vth_N_R, 0), 2)'

* [G 채널]
VSENSE_G  elvdd  oled_g  DC  0
G_NMOS_G  0  oled_g  CUR='-Kn_G * PWR(MAX(V(vg)-Vth_N_G, 0), 2)'

* [B 채널]
VSENSE_B  elvdd  oled_b  DC  0
G_NMOS_B  0  oled_b  CUR='-Kn_B * PWR(MAX(V(vb)-Vth_N_B, 0), 2)'

* ── 과도 해석 설정 ──────────────────────────────────────────────────────────
* [중요] vdata-optimizer가 아래 < TRAN FILE > ~ < END TRAN FILE > 블록 전체를
*        자동으로 교체합니다. 초기값은 기본 NORMAL 모드(6 프레임) 설정입니다.
*
* 형식: +step1, stop_time, step2, next_stop
*   step1   : 측정 구간 출력 스텝 (0.2ns — 정밀 측정)
*   stop_time: 이 세그먼트 종료 시각
*   step2   : 비측정 구간 최대 내부 스텝 (0.1μs)
*   next_stop: 다음 세그먼트 시작 시각
*
* < TRAN FILE >
.TRAN
+0.2n, 'TD+500u+TFR*0', 0.1u, 'TD+TFR*1'
+0.2n, 'TD+500u+TFR*1', 0.1u, 'TD+TFR*2'
+0.2n, 'TD+500u+TFR*2', 0.1u, 'TD+TFR*3'
+0.2n, 'TD+500u+TFR*3', 0.1u, 'TD+TFR*4'
+0.2n, 'TD+500u+TFR*4', 0.1u, 'TD+TFR*5'
+0.2n, 'TD+500u+TFR*5', 0.1u, 'TD+TFR*6 + 10u'
* < END TRAN FILE >

* ── 측정 항목 ───────────────────────────────────────────────────────────────
* vdata-optimizer가 아래 세 값을 파싱하여 오차율을 계산합니다
* FROM: 프레임 시작 후 500μs 안정화 대기
* TO  : 첫 번째 프레임 종료
*
.MEASURE TRAN ioled_red_avg   AVG I(VSENSE_R)  FROM='TD+500u'  TO='TD+TFR*1'
.MEASURE TRAN ioled_green_avg AVG I(VSENSE_G)  FROM='TD+500u'  TO='TD+TFR*1'
.MEASURE TRAN ioled_blue_avg  AVG I(VSENSE_B)  FROM='TD+500u'  TO='TD+TFR*1'

.END
