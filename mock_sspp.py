#!/usr/bin/env python3
"""
mock_sspp.py — 가상 SPICE 시뮬레이터

sspp 없이 vdata-optimizer를 테스트하기 위한 순수 Python 모의 시뮬레이터입니다.
.sp 파일을 읽어 NMOS/PMOS 행동 모델로 전류를 계산하고,
실제 sspp가 생성하는 것과 동일한 형식의 .measure.out 파일을 출력합니다.

사용법:
  python3 mock_sspp.py <파일명.sp>

자동 sspp 대체 (PATH 등록):
  alias sspp='python3 /path/to/vdata-optimizer/mock_sspp.py'
"""
import sys
import re
import os
import time
import math


# ── 물리 모델 ────────────────────────────────────────────────────────────────
def nmos_current(vdata: float, kn: float, vth: float) -> float:
    """NMOS 포화 영역: I = Kn × (Vdata − Vth)²"""
    return kn * (max(vdata - vth, 0.0) ** 2)


def pmos_current(vdata: float, kp: float, elvdd: float, vth_abs: float) -> float:
    """PMOS 포화 영역: I = Kp × (ELVDD − Vdata − |Vth|)²"""
    return kp * (max(elvdd - vdata - vth_abs, 0.0) ** 2)


# ── .sp 파일 파서 ────────────────────────────────────────────────────────────
def parse_sp(filepath: str) -> dict:
    """
    .sp 파일에서 다음을 추출합니다:
      - params   : 모든 .PARAM 값 (대문자 키)
      - voltages : VD_R255/G255/B255 다음 라인의 3개 숫자 [R, G, B]
      - ptype    : 'NMOS' | 'PMOS' | None  (G_NMOS / G_PMOS 소자명으로 판별)
    """
    result = {"params": {}, "voltages": None, "ptype": None}

    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError as e:
        print(f"[mock_sspp] 파일 읽기 오류: {e}", file=sys.stderr)
        return result

    for i, line in enumerate(lines):
        # ── .PARAM 파싱 ───────────────────────────────────────────────────
        if line.strip().upper().startswith(".PARAM"):
            for m in re.finditer(r'(\w+)\s*=\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)', line):
                key = m.group(1).upper()
                try:
                    result["params"][key] = float(m.group(2))
                except ValueError:
                    pass

        # ── 데이터 전압 라인 ──────────────────────────────────────────────
        if all(k in line for k in ["VD_R255", "VD_G255", "VD_B255"]) and i + 1 < len(lines):
            try:
                vals = list(map(float, lines[i + 1].split()))
                if len(vals) >= 3:
                    result["voltages"] = vals[:3]
            except ValueError:
                pass

        # ── 픽셀 타입 판별 ────────────────────────────────────────────────
        if re.search(r'\bG_NMOS|\bB_NMOS', line, re.I) and result["ptype"] is None:
            result["ptype"] = "NMOS"
        elif re.search(r'\bG_PMOS|\bB_PMOS', line, re.I) and result["ptype"] is None:
            result["ptype"] = "PMOS"

    return result


# ── 시뮬레이션 실행 ──────────────────────────────────────────────────────────
def simulate(filepath: str, verbose: bool = True) -> bool:
    """
    .sp 파일 하나를 시뮬레이션하여 .measure.out 파일을 생성합니다.
    """
    if not os.path.exists(filepath):
        print(f"[mock_sspp] 파일 없음: {filepath}", file=sys.stderr)
        return False

    data = parse_sp(filepath)
    voltages = data["voltages"]
    params = data["params"]
    ptype = data["ptype"]

    if voltages is None:
        print(f"[mock_sspp] VD_R255 라인을 찾지 못했습니다: {filepath}", file=sys.stderr)
        return False

    vr, vg, vb = voltages

    # ── 전류 계산 ──────────────────────────────────────────────────────────
    if ptype == "NMOS":
        kn_r  = params.get("KN_R",    7.200e-10)
        kn_g  = params.get("KN_G",    6.050e-10)
        kn_b  = params.get("KN_B",    7.000e-10)
        vth_r = params.get("VTH_N_R", 1.5)
        vth_g = params.get("VTH_N_G", 1.5)
        vth_b = params.get("VTH_N_B", 1.5)

        ir = nmos_current(vr, kn_r, vth_r)
        ig = nmos_current(vg, kn_g, vth_g)
        ib = nmos_current(vb, kn_b, vth_b)

    elif ptype == "PMOS":
        kp_r  = params.get("KP_R",    1.125e-9)
        kp_g  = params.get("KP_G",    5.120e-10)
        kp_b  = params.get("KP_B",    2.267e-9)
        elvdd = params.get("ELVDD_P", 6.0)
        vth_p = params.get("VTH_P",   1.0)

        ir = pmos_current(vr, kp_r, elvdd, vth_p)
        ig = pmos_current(vg, kp_g, elvdd, vth_p)
        ib = pmos_current(vb, kp_b, elvdd, vth_p)

    else:
        # 타입 불명 → 0 출력 (옵티마이저가 에러로 처리)
        print(f"[mock_sspp] 픽셀 타입 감지 실패 (G_NMOS/G_PMOS 소자 없음): {filepath}", file=sys.stderr)
        ir = ig = ib = 0.0

    # ── .measure.out 작성 ──────────────────────────────────────────────────
    base = os.path.splitext(filepath)[0]
    out_path = f"{base}.measure.out"

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(f"* ================================================\n")
        f.write(f"* Mock SPICE Simulation Output\n")
        f.write(f"* Source : {os.path.basename(filepath)}\n")
        f.write(f"* Type   : {ptype}\n")
        f.write(f"* Vdata  : R={vr:.5f}V  G={vg:.5f}V  B={vb:.5f}V\n")
        f.write(f"* ================================================\n\n")
        f.write(f"ioled_red_avg   = {ir:.6e}\n")
        f.write(f"ioled_green_avg = {ig:.6e}\n")
        f.write(f"ioled_blue_avg  = {ib:.6e}\n")

    if verbose:
        name = os.path.basename(filepath)
        print(
            f"[mock_sspp] {name:30s} "
            f"R={ir:.3e}A  G={ig:.3e}A  B={ib:.3e}A"
        )

    return True


# ── CLI 진입점 ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("사용법: python3 mock_sspp.py <파일명.sp>")
        sys.exit(1)

    target = sys.argv[1]
    ok = simulate(target)
    sys.exit(0 if ok else 1)
