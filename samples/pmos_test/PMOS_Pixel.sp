* ===========================================================================
* Vdata Optimizer 테스트 샘플 — PMOS 구동 TFT 기반 OLED 픽셀 회로
* ===========================================================================
.TITLE PMOS_Pixel_Sample

.PARAM ELVDD    = 6.0
.PARAM ELVSS    = 0.0
.PARAM TFR      = 1000u
.PARAM TD       = 10u

* PMOS 행동 모델: I = Kp × (ELVDD − Vdata − |Vth_p|)²  [ELVDD−Vdata > |Vth_p|]
.PARAM ELVDD_P  = 6.0
.PARAM Vth_P    = 1.0
.PARAM Kp_R     = 1.125e-9
.PARAM Kp_G     = 5.120e-10
.PARAM Kp_B     = 2.267e-9

* < DOE PARAMETER >

.PARAM VD_R255=3.50000 VD_G255=3.60000 VD_B255=3.70000
3.00000 2.52609 3.50188

VELVDD  elvdd  0      DC  'ELVDD'
VELVSS  elvss  0      DC  'ELVSS'

VR  vr  0  PWL  0 0  'TD' 0  'TD+1n' 'VD_R255'  '7*TFR' 'VD_R255'
VG  vg  0  PWL  0 0  'TD' 0  'TD+1n' 'VD_G255'  '7*TFR' 'VD_G255'
VB  vb  0  PWL  0 0  'TD' 0  'TD+1n' 'VD_B255'  '7*TFR' 'VD_B255'

G_PMOS_R  elvdd  oled_r  CUR='Kp_R * PWR(MAX(ELVDD_P - V(vr) - Vth_P, 0), 2)'
VSENSE_R  oled_r  oled_r_lo  DC  0
ROLED_R   oled_r_lo  0  10MEG

G_PMOS_G  elvdd  oled_g  CUR='Kp_G * PWR(MAX(ELVDD_P - V(vg) - Vth_P, 0), 2)'
VSENSE_G  oled_g  oled_g_lo  DC  0
ROLED_G   oled_g_lo  0  10MEG

G_PMOS_B  elvdd  oled_b  CUR='Kp_B * PWR(MAX(ELVDD_P - V(vb) - Vth_P, 0), 2)'
VSENSE_B  oled_b  oled_b_lo  DC  0
ROLED_B   oled_b_lo  0  10MEG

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
