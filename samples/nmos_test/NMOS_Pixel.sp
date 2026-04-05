* ===========================================================================
* Vdata Optimizer 테스트 샘플 — NMOS 구동 TFT 기반 OLED 픽셀 회로
* ===========================================================================
.TITLE NMOS_Pixel_Sample

.PARAM ELVDD    = 5.5
.PARAM ELVSS    = 0.0
.PARAM TFR      = 1000u
.PARAM TD       = 10u

* NMOS 행동 모델: I = Kn × (Vdata − Vth)²  [Vdata > Vth]
.PARAM Vth_N_R  = 1.5
.PARAM Vth_N_G  = 1.5
.PARAM Vth_N_B  = 1.5
.PARAM Kn_R     = 7.200e-10
.PARAM Kn_G     = 6.050e-10
.PARAM Kn_B     = 7.000e-10

* < DOE PARAMETER >

.PARAM VD_R255=3.50000 VD_G255=3.60000 VD_B255=3.70000
4.00000 3.78650 4.23016

VELVDD  elvdd  0      DC  'ELVDD'
VELVSS  elvss  0      DC  'ELVSS'

VR  vr  0  PWL  0 0  'TD' 0  'TD+1n' 'VD_R255'  '7*TFR' 'VD_R255'
VG  vg  0  PWL  0 0  'TD' 0  'TD+1n' 'VD_G255'  '7*TFR' 'VD_G255'
VB  vb  0  PWL  0 0  'TD' 0  'TD+1n' 'VD_B255'  '7*TFR' 'VD_B255'

VSENSE_R  elvdd  oled_r  DC  0
G_NMOS_R  0  oled_r  CUR='-Kn_R * PWR(MAX(V(vr)-Vth_N_R, 0), 2)'

VSENSE_G  elvdd  oled_g  DC  0
G_NMOS_G  0  oled_g  CUR='-Kn_G * PWR(MAX(V(vg)-Vth_N_G, 0), 2)'

VSENSE_B  elvdd  oled_b  DC  0
G_NMOS_B  0  oled_b  CUR='-Kn_B * PWR(MAX(V(vb)-Vth_N_B, 0), 2)'

* < TRAN FILE >
.TRAN
+0.2n, 'TD+500u+TFR*0', 0.1u, 'TD+TFR*1'
+0.2n, 'TD+500u+TFR*1', 0.1u, 'TD+TFR*2'
+0.2n, 'TD+500u+TFR*2', 0.1u, 'TD+TFR*3'
+0.2n, 'TD+500u+TFR*3', 0.1u, 'TD+TFR*4'
+0.2n, 'TD+500u+TFR*4', 0.1u, 'TD+TFR*5'
+0.2n, 'TD+500u+TFR*5', 0.1u, 'TD+TFR*6 + 10u'
* < END TRAN FILE >

.MEASURE TRAN ioled_red_avg   AVG I(VSENSE_R)  FROM='TD+500u'  TO='TD+TFR*1'
.MEASURE TRAN ioled_green_avg AVG I(VSENSE_G)  FROM='TD+500u'  TO='TD+TFR*1'
.MEASURE TRAN ioled_blue_avg  AVG I(VSENSE_B)  FROM='TD+500u'  TO='TD+TFR*1'

.END
