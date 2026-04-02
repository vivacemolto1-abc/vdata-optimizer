* ===========================================================================
* Vdata Optimizer 테스트 샘플 — PMOS 구동 TFT 기반 OLED 픽셀 회로
* ===========================================================================
*
* [회로 구조]  2T1C (Two Transistor, One Capacitor) 픽셀
*
*              ELVDD (6.0V)
*                 │
*             G_PMOS_R (PMOS 구동 TFT 행동 모델)
*             I = Kp × (ELVDD − Vdata − |Vth_p|)²
*                 │
*              oled_r
*                 │
*              VSENSE_R (전류 측정 암미터)
*                 │
*              OLED_LOAD → ELVSS (0V)
*
*              같은 구조가 G, B 채널에도 반복됨
*
* [PMOS 특성]
*   • Vdata ↑  →  |Vgs| ↓  →  구동 전류 ↓  (역비례 관계)
*   • 최적화 알고리즘 방향: 전류 부족 → Vdata 감소 / 전류 과잉 → Vdata 증가
*   • config/info.csv 설정: PMOS, PMOS, PMOS (반드시 PMOS로 설정)
*
* [초기값 vs. 해(解)]
*   채널   초기 Vdata   목표 전류     해(Vdata)   |Vgs|
*   ───────────────────────────────────────────────────
*   R      3.50000 V    4.50e-9 A    ≈ 3.00 V    3.00V
*   G      3.60000 V    3.20e-9 A    ≈ 2.50 V    3.50V
*   B      3.70000 V    5.10e-9 A    ≈ 3.48 V    2.52V
*
* [초기 오차 예시 — 옵티마이저가 해결할 문제]
*   R: Vdata=3.5V → I=2.53nA < 4.5nA (부족) → Vdata를 낮춰야 함
*   G: Vdata=3.6V → I=3.53nA > 3.2nA (과잉) → Vdata를 높여야 함
*   B: Vdata=3.7V → I=3.83nA < 5.1nA (부족) → Vdata를 낮춰야 함
*
* [호환] HSPICE / Spectre (sspp) 행동 모델 (G-element)
* ===========================================================================

.TITLE PMOS_Pixel_Sample

* ── 글로벌 시뮬레이션 파라미터 ─────────────────────────────────────────────
.PARAM ELVDD    = 6.0     $[V] 양극 전원 (PMOS는 NMOS보다 높게 설정)
.PARAM ELVSS    = 0.0     $[V] 음극 전원 (GND)
.PARAM TFR      = 1000u   $[s] 프레임 주기 (1 ms)
.PARAM TD       = 10u     $[s] 시뮬레이션 초기 안정화 지연

* ── PMOS TFT 행동 모델 파라미터 ────────────────────────────────────────────
* 포화 영역 근사: I_D = Kp × (ELVDD − Vdata − |Vth_p|)²  [ELVDD−Vdata > |Vth_p|]
* 드레인 전류는 ELVDD에서 OLED 방향으로 흐름 (소스=ELVDD, 드레인=OLED_anode)
*
* Kp 계산 기준: Kp_x × (ELVDD − V_sol_x − |Vth_p|)² = I_target_x
* ─────────────────────────────────────────────────────────────
.PARAM ELVDD_P  = 6.0     $[V] PMOS 소스 전압 (= ELVDD, 파라미터 참조용)
.PARAM Vth_P    = 1.0     $[V] PMOS |문턱전압| (절댓값으로 사용)

.PARAM Kp_R     = 1.125e-9   $[A/V²] R채널 이득  → V=3.00V → I=4.50nA
.PARAM Kp_G     = 5.120e-10  $[A/V²] G채널 이득  → V=2.50V → I=3.20nA
.PARAM Kp_B     = 2.267e-9   $[A/V²] B채널 이득  → V=3.48V → I=5.10nA

* ── DOE 파라미터 자동 삽입 위치 ────────────────────────────────────────────
* < DOE PARAMETER >

* ── 데이터 전압 (Vdata) — vdata-optimizer가 다음 라인 값을 자동 갱신 ─────
.PARAM VD_R255=3.50000 VD_G255=3.60000 VD_B255=3.70000
3.50000 3.60000 3.70000

* ── 전원 공급 ───────────────────────────────────────────────────────────────
VELVDD  elvdd  0      DC  'ELVDD'
VELVSS  elvss  0      DC  'ELVSS'

* ── 데이터 전압 소스 ────────────────────────────────────────────────────────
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

* ── PMOS 픽셀 전류 모델 (채널별) ────────────────────────────────────────────
*
* 전류 경로: ELVDD → G_PMOS_x (소스) → oled_x → VSENSE_x → GND/ELVSS
*
* G_PMOS_x : 행동 모델 전류 소스 (PMOS 포화 특성)
*            ELVDD에서 oled_x로 전류 공급 (소스→드레인 방향)
*            CUR = Kp × (ELVDD − Vdata − Vth_P)²
*            → Vdata 낮을수록 |Vgs| 크고 전류 많음
*
* VSENSE_x : 직렬 0V 전압원 (oled_x → GND)
*            I(VSENSE_x) = PMOS가 공급하는 OLED 전류
*
* ROLED_x  : 간이 OLED 부하 저항 (수렴성 확보용, 전류에 거의 영향 없음)
*
* [R 채널]
G_PMOS_R  elvdd  oled_r  CUR='Kp_R * PWR(MAX(ELVDD_P - V(vr) - Vth_P, 0), 2)'
VSENSE_R  oled_r  oled_r_bot  DC  0
ROLED_R   oled_r_bot  0  10MEG   $[Ω] 부동 노드 방지용 대형 저항

* [G 채널]
G_PMOS_G  elvdd  oled_g  CUR='Kp_G * PWR(MAX(ELVDD_P - V(vg) - Vth_P, 0), 2)'
VSENSE_G  oled_g  oled_g_bot  DC  0
ROLED_G   oled_g_bot  0  10MEG

* [B 채널]
G_PMOS_B  elvdd  oled_b  CUR='Kp_B * PWR(MAX(ELVDD_P - V(vb) - Vth_P, 0), 2)'
VSENSE_B  oled_b  oled_b_bot  DC  0
ROLED_B   oled_b_bot  0  10MEG

* ── 과도 해석 설정 ──────────────────────────────────────────────────────────
* [중요] vdata-optimizer가 이 블록을 자동 교체합니다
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
.MEASURE TRAN ioled_red_avg   AVG I(VSENSE_R)  FROM='TD+500u'  TO='TD+TFR*1'
.MEASURE TRAN ioled_green_avg AVG I(VSENSE_G)  FROM='TD+500u'  TO='TD+TFR*1'
.MEASURE TRAN ioled_blue_avg  AVG I(VSENSE_B)  FROM='TD+500u'  TO='TD+TFR*1'

.END
