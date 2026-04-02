#!/usr/bin/env python3
"""
Vdata Optimizer - Core Engine
최적화 알고리즘, 시뮬레이션 실행 제어, 결과 추출을 담당합니다.
"""
import os
import glob
import re
import json
import math
import shutil
import time
import threading
import subprocess
from datetime import datetime

from logger import log_print

CONFIG_DIR = "config"

# ── 전역 실행 상태 플래그 ────────────────────────────────────────────────────
IS_RUNNING = False
_run_lock = threading.Lock()


def set_running(value: bool):
    global IS_RUNNING
    IS_RUNNING = value


# ── 설정 파일 경로 상수 ──────────────────────────────────────────────────────
def cfg(filename: str) -> str:
    return os.path.join(CONFIG_DIR, filename)


# ── 공통 유틸 ────────────────────────────────────────────────────────────────
def get_unique_dir(base_dir: str, suffix: str = "") -> str:
    base_name = f"{base_dir}_{suffix}" if suffix else base_dir
    if not os.path.exists(base_name):
        return base_name
    idx = 1
    while os.path.exists(f"{base_name}_{idx}"):
        idx += 1
    return f"{base_name}_{idx}"


def set_device_info(device_type: str):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    dt = device_type.upper()
    with open(cfg("info.csv"), "w", encoding="utf-8-sig") as f:
        f.write(f"{dt}, {dt}, {dt}\n")
    log_print(f"⚙️  [디바이스 설정] 모든 채널(R,G,B)을 '{dt}'(으)로 변경했습니다.")


def reset_state():
    log_print("🧹 [초기화] 시뮬레이션 진행 상태를 초기화합니다...")
    os.makedirs(CONFIG_DIR, exist_ok=True)
    targets = [
        "result.csv",
        "extracted_vdata.csv",
        "intermediate_log.csv",
        cfg("history_log.json"),
    ]
    targets += glob.glob(cfg("*_State.csv"))

    deleted = 0
    for path in targets:
        if os.path.exists(path):
            os.remove(path)
            log_print(f"  🗑️  삭제: {path}")
            deleted += 1

    if deleted == 0:
        log_print("  💡 이미 초기 상태입니다.")
    else:
        log_print(f"✅ {deleted}개 파일 삭제 완료.")


def extract_results():
    log_print("📊 [결과 취합] .measure.out 파일에서 전류값을 추출합니다...")
    out_files = sorted(glob.glob("*.measure.out"))
    if not out_files:
        log_print("❌ 분석할 .measure.out 파일이 없습니다.")
        return

    regex = {
        c: re.compile(rf'ioled_{c}_avg\s*=\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)', re.I)
        for c in ["red", "green", "blue"]
    }

    rows = []
    for fpath in out_files:
        vals = {"red": "N/A", "green": "N/A", "blue": "N/A"}
        try:
            with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    for col, rx in regex.items():
                        if vals[col] == "N/A":
                            m = rx.search(line)
                            if m:
                                vals[col] = m.group(1)
        except OSError:
            pass
        name = fpath.replace(".measure.out", "")
        rows.append((name, vals["red"], vals["green"], vals["blue"]))

    header = f"{'File_Name':<30} | {'R_Value':<15} | {'G_Value':<15} | {'B_Value':<15}"
    log_print(header)
    log_print("-" * len(header))

    with open("Aggregated_Results.csv", "w", encoding="utf-8-sig") as f:
        f.write("File_Name, R_Value, G_Value, B_Value\n")
        for name, r, g, b in rows:
            log_print(f"{name:<30} | {r:<15} | {g:<15} | {b:<15}")
            f.write(f"{name}, {r}, {g}, {b}\n")

    log_print(f"✅ 취합 완료 → Aggregated_Results.csv ({len(rows)}건)")


# ── 모드 설정 로더 ───────────────────────────────────────────────────────────
DEFAULT_MODE_SETTINGS = {
    "Current_Mode": "NORMAL",
    "Normal_Step1": "0.2n", "Normal_Step2": "0.1u", "Normal_Frame_Count": 6,
    "Fast_Step1": "0.05u", "Fast_Step2": "0.1u", "Fast_Frame_Count": 4,
    "Frame_Var": "TFR", "Delay_Var": "TD", "Hold_Time": "500u", "End_Margin": "10u",
}


def load_mode_settings() -> dict:
    settings = DEFAULT_MODE_SETTINGS.copy()
    mode_file = cfg("Mode_Settings.csv")
    if os.path.exists(mode_file):
        try:
            with open(mode_file, "r", encoding="utf-8-sig") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    parts = [p.strip() for p in line.split(",")]
                    if len(parts) >= 2:
                        settings[parts[0]] = parts[1]
            settings["Normal_Frame_Count"] = int(settings["Normal_Frame_Count"])
            settings["Fast_Frame_Count"] = int(settings["Fast_Frame_Count"])
        except Exception:
            settings["Normal_Frame_Count"] = 6
            settings["Fast_Frame_Count"] = 4
    return settings


def build_tran_lines(step1, step2, frame_count, frame_var, delay_var, hold_time, end_margin) -> list:
    lines = [".TRAN\n"]
    for i in range(frame_count):
        if i == frame_count - 1:
            line = f"+{step1}, '{delay_var}+{hold_time}+{frame_var}*{i}', {step2}, '{delay_var}+{frame_var}*{i+1} + {end_margin}'\n"
        else:
            line = f"+{step1}, '{delay_var}+{hold_time}+{frame_var}*{i}', {step2}, '{delay_var}+{frame_var}*{i+1}'\n"
        lines.append(line)
    return lines


# ── 핵심 최적화 알고리즘 (Binary → Adaptive 2-Phase) ─────────────────────────
def process_optimization_step() -> bool:
    """
    .measure.out 결과를 읽어 다음 전압을 계산하고 .in/.sp 파일을 업데이트합니다.
    모든 타겟이 통과하면 True를 반환합니다.
    """
    os.makedirs(CONFIG_DIR, exist_ok=True)
    log_print("▶️  파이썬 최적화 알고리즘 실행 중...")

    mode_settings = load_mode_settings()

    # ── 설정 파일 경로 ────────────────────────────────────────────────────────
    file_initial_step = cfg("Initial_Step.csv")
    file_target = cfg("Target_Current.csv")
    file_info = cfg("info.csv")
    file_error = cfg("Error_Limit.csv")
    file_transition_error = cfg("Transition_Error.csv")
    file_default_target = cfg("Default_Target.csv")

    templates = {
        file_initial_step: "R, 0.5, 0.0, 7.0\nG, 0.5, 0.0, 7.0\nB, 0.5, 0.0, 7.0\n",
        file_default_target: "4.5e-09, 3.2e-09, 5.1e-09, Target_A\n",
        file_info: "NMOS, NMOS, NMOS\n",
        file_error: "3.0\n",
        file_transition_error: "50.0\n",
    }
    for path, content in templates.items():
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)

    if not os.path.exists(file_target):
        open(file_target, "w").close()

    # ── 타겟 전류 로드 ────────────────────────────────────────────────────────
    targets_dict = {}
    try:
        with open(file_target, "r", encoding="utf-8-sig") as f:
            for line in f:
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 4 and parts[0]:
                    try:
                        targets_dict[parts[0]] = {
                            "R": float(parts[1]),
                            "G": float(parts[2]),
                            "B": float(parts[3]),
                        }
                    except ValueError:
                        pass
    except OSError:
        pass

    # ── 실제 파일 목록과 동기화 ───────────────────────────────────────────────
    input_files = glob.glob("*.in") + glob.glob("*.sp")
    detected_targets = sorted(set(os.path.splitext(f)[0] for f in input_files))

    for ghost in [t for t in list(targets_dict) if t not in detected_targets]:
        del targets_dict[ghost]
    for name in detected_targets:
        if name not in targets_dict:
            targets_dict[name] = {"R": 4.5e-9, "G": 3.2e-9, "B": 5.1e-9}

    with open(file_target, "w", encoding="utf-8-sig") as f:
        for name in detected_targets:
            tg = targets_dict[name]
            f.write(f"{name}, {tg['R']}, {tg['G']}, {tg['B']}\n")

    # ── 기타 설정 파일 로드 ───────────────────────────────────────────────────
    try:
        initial_steps = {}
        with open(file_initial_step, "r", encoding="utf-8-sig") as f:
            for line in f:
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 4 and parts[0]:
                    try:
                        initial_steps[parts[0]] = {
                            "step": float(parts[1]),
                            "min": float(parts[2]),
                            "max": float(parts[3]),
                        }
                    except ValueError:
                        pass

        with open(file_info, "r", encoding="utf-8-sig") as f:
            parts = [p.strip().upper() for p in f.readline().split(",")]
            infos = {"R": parts[0], "G": parts[1], "B": parts[2]} if len(parts) >= 3 else {"R": "NMOS", "G": "NMOS", "B": "NMOS"}

        with open(file_error, "r", encoding="utf-8-sig") as f:
            error_limit = float(f.read().strip())

        with open(file_transition_error, "r", encoding="utf-8-sig") as f:
            transition_error = float(f.read().strip())  # noqa: F841 (reserved for future use)
    except Exception as e:
        log_print(f"🚨 설정 파일 로드 실패: {e}")
        return False

    # ── 완료된 타겟 조회 ──────────────────────────────────────────────────────
    completed_targets = set()
    if os.path.exists("result.csv"):
        with open("result.csv", "r", encoding="utf-8-sig") as f:
            for line in f:
                if line.strip() and not line.startswith("Target_Name"):
                    completed_targets.add(line.split(",")[0].strip())

    # ── 이력 데이터 로드 ──────────────────────────────────────────────────────
    history_file = cfg("history_log.json")
    history_data = {}
    if os.path.exists(history_file):
        try:
            with open(history_file, "r", encoding="utf-8") as f:
                history_data = json.load(f)
        except (json.JSONDecodeError, OSError):
            pass

    regex_dict = {
        col: re.compile(rf'ioled_{name}_avg\s*=\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)', re.I)
        for col, name in [("R", "red"), ("G", "green"), ("B", "blue")]
    }

    inter_log_file = "intermediate_log.csv"
    inter_log_exists = os.path.exists(inter_log_file)
    out_files = glob.glob("*.measure.out")

    target_status = {t: "Pending" for t in targets_dict}
    for t in completed_targets:
        if t in target_status:
            target_status[t] = "Passed"

    new_target_passed = False

    # ── 각 .measure.out 처리 루프 ─────────────────────────────────────────────
    for out_file in out_files:
        target_name = out_file.replace(".measure.out", "")
        in_file = (
            f"{target_name}.in"
            if os.path.exists(f"{target_name}.in")
            else f"{target_name}.sp"
        )
        state_file = cfg(f"{target_name}_State.csv")

        if target_name in completed_targets or not os.path.exists(in_file) or target_name not in targets_dict:
            continue

        current_mtime = os.path.getmtime(out_file)
        if history_data.get(target_name, {}).get("mtime") == current_mtime:
            continue

        log_print(f"\n{'─'*44}")
        log_print(f"▶️  분석: {target_name}")

        targets = targets_dict[target_name]

        # 상태 파일 유효성 확인
        state_valid = True
        if os.path.exists(state_file):
            with open(state_file, "r", encoding="utf-8-sig") as f:
                for line in f:
                    if len(line.split(",")) < 6:
                        state_valid = False
                        break

        if not os.path.exists(state_file) or not state_valid:
            with open(state_file, "w", encoding="utf-8-sig") as f:
                for c in ["R", "G", "B"]:
                    f.write(f"{c}, BINARY, {initial_steps[c]['min']}, {initial_steps[c]['max']}, {initial_steps[c]['step']}, NONE\n")

        states = {}
        with open(state_file, "r", encoding="utf-8-sig") as f:
            for line in f:
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 6 and parts[0]:
                    try:
                        states[parts[0]] = {
                            "phase": parts[1],
                            "search_min": float(parts[2]),
                            "search_max": float(parts[3]),
                            "step": float(parts[4]),
                            "prev_err": parts[5],
                        }
                    except ValueError:
                        pass

        # 실제 전류 추출
        actual_i = {}
        try:
            with open(out_file, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    for col, rx in regex_dict.items():
                        if col not in actual_i:
                            m = rx.search(line)
                            if m:
                                val = float(m.group(1))
                                if not (math.isnan(val) or math.isinf(val)):
                                    actual_i[col] = val
                    if len(actual_i) == 3:
                        break
        except OSError:
            pass

        if len(actual_i) != 3:
            log_print(f"⚠️  {out_file}: 결과 불완전 — 대기열에서 제외합니다.")
            target_status[target_name] = "Error"
            continue

        # 현재 전압 읽기
        with open(in_file, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()

        cur_vs = []
        for i, line in enumerate(lines):
            if all(k in line for k in ["VD_R255", "VD_G255", "VD_B255"]) and i + 1 < len(lines):
                try:
                    cur_vs = list(map(float, lines[i + 1].split()))
                except ValueError:
                    pass
                break

        if not cur_vs or len(cur_vs) < 3:
            log_print(f"⚠️  {in_file}: VD_R255/G/B 라인을 찾을 수 없습니다.")
            continue

        # FAST/NORMAL 판단
        cur_f_cnt = 0
        has_fast_step = False
        t_inside = False
        for line in lines:
            if re.search(r'<\s*TRAN\s+FILE\s*>', line, re.I):
                t_inside = True
            elif re.search(r'<\s*END\s+TRAN\s+FILE\s*>', line, re.I):
                t_inside = False
            elif t_inside and line.strip().startswith("+"):
                cur_f_cnt += 1
                if str(mode_settings["Fast_Step1"]) in line:
                    has_fast_step = True

        was_fast_run = (
            mode_settings["Current_Mode"].upper() == "FAST"
            and has_fast_step
            and cur_f_cnt == int(mode_settings["Fast_Frame_Count"])
        )

        # ── 채널별 전압 계산 ──────────────────────────────────────────────────
        errors, is_all_passed, force_stop, next_vs = {}, True, False, []
        status_msgs, next_v_logs = [], []

        for idx, col in enumerate(["R", "G", "B"]):
            trg_i = targets[col]
            act_i = actual_i[col]
            cur_v = cur_vs[idx]
            device = infos[col]
            abs_min_v = initial_steps[col]["min"]
            abs_max_v = initial_steps[col]["max"]

            s = states[col]
            phase = s["phase"]
            search_min = s["search_min"]
            search_max = s["search_max"]
            cur_step = s["step"]
            prev_err_str = s["prev_err"]

            prev_data = str(prev_err_str).split("|")
            prev_err_val = prev_data[0]
            streak = int(prev_data[1]) if len(prev_data) > 1 else 0
            prev_v_val = prev_data[2] if len(prev_data) > 2 else "NONE"

            error_rate = ((act_i - trg_i) / trg_i) * 100 if trg_i != 0 else 999.9
            errors[col] = error_rate

            D = (1 if error_rate > 0 else -1) if device == "PMOS" else (-1 if error_rate > 0 else 1)

            if prev_err_val not in ("NONE", "BINARY_START"):
                try:
                    if (error_rate * float(prev_err_val)) > 0:
                        streak += 1
                    else:
                        streak = 0
                except ValueError:
                    streak = 0
            else:
                streak = 0

            if phase == "BINARY" and (abs(error_rate) <= 80.0 or streak >= 3):
                phase = "ADAPTIVE"
                cur_step = min(abs(search_max - search_min) / 4.0, initial_steps[col]["step"])
                if cur_step < 0.001:
                    cur_step = initial_steps[col]["step"]
                streak = 0

            limit_reached = False
            is_stuck = False
            next_v = cur_v

            if phase == "BINARY":
                if device == "PMOS":
                    search_min, search_max = (cur_v, search_max) if act_i > trg_i else (search_min, cur_v)
                else:
                    search_min, search_max = (search_min, cur_v) if act_i > trg_i else (cur_v, search_max)
                next_v = (search_min + search_max) / 2.0
                if abs(search_max - search_min) < 0.0001:
                    limit_reached = True
            else:
                jump_done = False
                if prev_err_val not in ("NONE", "BINARY_START") and prev_v_val != "NONE":
                    try:
                        pef = float(prev_err_val)
                        pvf = float(prev_v_val)
                        delta_err = error_rate - pef
                        delta_v = cur_v - pvf
                        if abs(delta_err) > 1.0:
                            slope = delta_v / delta_err
                            predicted_v = cur_v - (error_rate * slope)
                            max_jump = initial_steps[col]["step"] * 3.0
                            jump_diff = predicted_v - cur_v
                            if abs(jump_diff) > max_jump:
                                predicted_v = cur_v + (max_jump if jump_diff > 0 else -max_jump)
                            next_v = predicted_v
                            cur_step = abs(predicted_v - cur_v)
                            jump_done = True
                    except ValueError:
                        pass

                if not jump_done:
                    if prev_err_val not in ("NONE", "BINARY_START"):
                        try:
                            pef = float(prev_err_val)
                            if (error_rate * pef) < 0:
                                cur_step /= 2.0
                            elif abs(error_rate) > 10.0:
                                cur_step = min(cur_step * 1.5, initial_steps[col]["step"] * 3.0)
                        except ValueError:
                            pass
                    next_v = cur_v + (D * cur_step)

                if (next_v <= abs_min_v + 1e-5 and D < 0) or (next_v >= abs_max_v - 1e-5 and D > 0):
                    is_stuck = True
                limit_reached = (cur_step < 0.0001) or is_stuck
                next_v = max(abs_min_v, min(abs_max_v, next_v))

            if abs(error_rate) > error_limit:
                is_all_passed = False
                if is_stuck:
                    status = "🛑 한계(벽)"
                elif limit_reached:
                    status = "🛑 한계(보폭)"
                    force_stop = True
                else:
                    status = "❌ 탐색중"
            else:
                status = "✅ 달성"

            new_state_str = (
                f"{error_rate}|{streak}|{cur_v}"
                if phase == "ADAPTIVE"
                else f"BINARY_START|{streak}|{cur_v}"
            )
            states[col] = {
                "phase": phase,
                "search_min": search_min,
                "search_max": search_max,
                "step": cur_step,
                "prev_err": new_state_str,
            }

            next_vs.append(next_v)
            next_v_logs.append(next_v)
            phase_tag = "[이분법]" if phase == "BINARY" else "[어댑티브]"
            status_msgs.append(
                f"  {col}: 오차 {error_rate:+.2f}% {phase_tag} {status} "
                f"| {cur_v:.5f}V → {next_v:.5f}V (보폭 {cur_step:.4f}V)"
            )

        # FAST 모드로 통과 시 NORMAL 재검증 요청
        if is_all_passed and was_fast_run:
            is_all_passed = False
            next_vs = cur_vs[:]
            next_v_logs = cur_vs[:]
            status_msgs.append("  ⚠️  FAST 통과 → NORMAL 모드로 정밀 재검증합니다.")

        max_err = max(abs(errors[c]) for c in ["R", "G", "B"])
        use_fast = mode_settings["Current_Mode"].upper() == "FAST" and max_err > 5.0
        log_print(f"  TRAN: {'[FAST]' if use_fast else '[NORMAL]'} (최대 오차 {max_err:.2f}%)")
        for msg in status_msgs:
            log_print(msg)

        # TRAN 라인 갱신
        t_step1 = mode_settings["Fast_Step1"] if use_fast else mode_settings["Normal_Step1"]
        t_step2 = mode_settings["Fast_Step2"] if use_fast else mode_settings["Normal_Step2"]
        t_fc = mode_settings["Fast_Frame_Count"] if use_fast else mode_settings["Normal_Frame_Count"]
        tran_lines = build_tran_lines(
            t_step1, t_step2, t_fc,
            mode_settings["Frame_Var"], mode_settings["Delay_Var"],
            mode_settings["Hold_Time"], mode_settings["End_Margin"],
        )

        # 중간 로그 기록
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(inter_log_file, "a", encoding="utf-8-sig") as il:
            if not inter_log_exists:
                il.write("Timestamp, Target_Name, Color, Target_Current, Actual_Current, "
                         "Data_Voltage, Error_Rate(%), Phase, Step_Size, Next_Voltage, Status\n")
                inter_log_exists = True
            for idx, col in enumerate(["R", "G", "B"]):
                step_status = "Pass" if abs(errors[col]) <= error_limit else "Stuck" if force_stop else "Searching"
                il.write(
                    f"{now_str}, {target_name}, {col}, {targets[col]:.3e}, "
                    f"{actual_i[col]:.3e}, {cur_vs[idx]:.5f}, {errors[col]:.2f}, "
                    f"{states[col]['phase']}, {states[col]['step']:.5f}, "
                    f"{next_v_logs[idx]:.5f}, {step_status}\n"
                )

        # 상태 업데이트
        if is_all_passed:
            target_status[target_name] = "Passed"
            new_target_passed = True
        elif force_stop:
            target_status[target_name] = "Stuck"
        else:
            target_status[target_name] = "Searching"

        # 결과 기록 또는 파일 업데이트
        if is_all_passed or force_stop:
            msg = "🎉 목표 도달!" if is_all_passed else "🛑 탐색 한계 도달 (강제 종료)"
            log_print(msg)
            file_exists = os.path.exists("result.csv")
            with open("result.csv", "a", encoding="utf-8-sig") as rf:
                if not file_exists:
                    rf.write("Target_Name, Color, Target_Current, Final_Current, Data_Voltage, Error_Rate(%)\n")
                for idx, col in enumerate(["R", "G", "B"]):
                    rf.write(f"{target_name}, {col}, {targets[col]:.3e}, {actual_i[col]:.3e}, {cur_vs[idx]:.5f}, {errors[col]:.2f}\n")

            if is_all_passed:
                vdata_exists = os.path.exists("extracted_vdata.csv")
                with open("extracted_vdata.csv", "a", encoding="utf-8-sig") as vf:
                    if not vdata_exists:
                        vf.write("Vdata_R, Vdata_G, Vdata_B, Target_Currents(R/G/B), File_Name\n")
                    vf.write(
                        f"{cur_vs[0]:.5f}, {cur_vs[1]:.5f}, {cur_vs[2]:.5f}, "
                        f"{targets['R']:.3e} / {targets['G']:.3e} / {targets['B']:.3e}, {in_file}\n"
                    )
                log_print("💾 Vdata가 extracted_vdata.csv에 저장되었습니다.")
        else:
            # 다음 루프를 위해 in_file 업데이트
            new_lines, inside_tran, tran_replaced = [], False, False
            for line in lines:
                if re.search(r'<\s*TRAN\s+FILE\s*>', line, re.I):
                    new_lines.append(line)
                    inside_tran = True
                    new_lines.extend(tran_lines)
                    tran_replaced = True
                elif re.search(r'<\s*END\s+TRAN\s+FILE\s*>', line, re.I):
                    inside_tran = False
                    new_lines.append(line)
                elif not inside_tran:
                    new_lines.append(line)

            if tran_replaced:
                lines = new_lines

            for i, line in enumerate(lines):
                if all(k in line for k in ["VD_R255", "VD_G255", "VD_B255"]):
                    if i + 1 < len(lines):
                        lines[i + 1] = f"{next_vs[0]:.5f} {next_vs[1]:.5f} {next_vs[2]:.5f}\n"
                    break

            with open(in_file, "w", encoding="utf-8") as f:
                f.writelines(lines)
            with open(state_file, "w", encoding="utf-8-sig") as f:
                for c in ["R", "G", "B"]:
                    f.write(
                        f"{c}, {states[c]['phase']}, {states[c]['search_min']:.5f}, "
                        f"{states[c]['search_max']:.5f}, {states[c]['step']:.5f}, {states[c]['prev_err']}\n"
                    )

        history_data[target_name] = {"mtime": current_mtime, "actual_i": actual_i}
        with open(history_file, "w", encoding="utf-8") as f:
            json.dump(history_data, f, indent=4)

    # ── 요약 대시보드 ─────────────────────────────────────────────────────────
    counts = {s: sum(1 for v in target_status.values() if v == s)
              for s in ("Passed", "Searching", "Stuck", "Pending", "Error")}
    active_total = len(target_status) - counts["Error"]

    log_print("\n" + "=" * 50)
    log_print("📊 [요약] 전체 진행 현황")
    log_print("=" * 50)
    log_print(f"  전체: {len(target_status)}  ✅완료: {counts['Passed']}  "
              f"🏃탐색: {counts['Searching']}  🛑한계: {counts['Stuck']}  "
              f"⏳대기: {counts['Pending']}", )
    if counts["Error"]:
        log_print(f"  ⚠️  오류: {counts['Error']}")
    log_print("=" * 50)

    if active_total > 0 and counts["Passed"] == active_total:
        if new_target_passed:
            os.makedirs("Archive", exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            for fname in ("result.csv", "extracted_vdata.csv"):
                if os.path.exists(fname):
                    shutil.copyfile(fname, os.path.join("Archive", f"{fname.split('.')[0]}_{ts}.csv"))
            log_print("💾 최종 결과가 Archive 폴더에 백업되었습니다.")
        log_print("🎉 모든 타겟이 목표 오차율에 도달했습니다!")
        return True

    return False


# ── 시뮬레이션 대기 ──────────────────────────────────────────────────────────
def wait_for_simulations(active_files: list, sim_start_time: float, max_wait: int = 3600):
    wait_time = 0
    while True:
        if not IS_RUNNING:
            break
        all_done = all(
            os.path.exists(f"{os.path.splitext(f)[0]}.measure.out")
            and os.path.getmtime(f"{os.path.splitext(f)[0]}.measure.out") > sim_start_time
            for f in active_files
        )
        if all_done:
            log_print("✅ 시뮬레이션 결과 갱신 확인 완료!")
            break
        if wait_time >= max_wait:
            log_print("🚨 대기 시간 초과 — 시뮬레이터가 멈췄을 수 있습니다.")
            break
        time.sleep(3)
        wait_time += 3


def _launch_sim(file: str):
    """sspp 명령어로 단일 파일 시뮬레이션 제출"""
    cmd = f"sspp {file}"
    subprocess.Popen(
        ["bash", "-i", "-c", cmd],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


# ── 단일 실행 모드 ───────────────────────────────────────────────────────────
def run_single_simulation(_payload=None):
    global IS_RUNNING
    log_print("=" * 50)
    log_print("🚀 [단일 실행] 모든 파일을 1회 실행합니다...")
    log_print("=" * 50)

    sim_start = time.time()
    time.sleep(1)
    active_files = []

    for f in sorted(glob.glob("*.sp") + glob.glob("*.in")):
        log_print(f"  → 제출: {f}")
        _launch_sim(f)
        active_files.append(f)
        time.sleep(1)

    if not active_files:
        log_print("✅ 실행할 파일이 없습니다.")
        set_running(False)
        return

    wait_for_simulations(active_files, sim_start)
    if IS_RUNNING:
        time.sleep(10)
        extract_results()
    set_running(False)


# ── 자동화 루프 ──────────────────────────────────────────────────────────────
def run_optimization_loop(payload=None):
    global IS_RUNNING
    max_runs = int((payload or {}).get("runs", 20))

    log_print("=" * 50)
    log_print(f"🚀 [자동화 루프] 최대 {max_runs}회 최적화를 시작합니다...")
    log_print("=" * 50)

    for i in range(1, max_runs + 1):
        if not IS_RUNNING:
            break

        log_print(f"\n{'─'*50}")
        log_print(f"🔄 [루프 {i}/{max_runs}]")

        sim_start = time.time()
        time.sleep(1)
        active_files = []

        for f in sorted(glob.glob("*.sp") + glob.glob("*.in")):
            base = os.path.splitext(f)[0]
            if os.path.exists("result.csv"):
                with open("result.csv", "r", encoding="utf-8-sig") as rf:
                    if any(line.startswith(f"{base},") for line in rf):
                        log_print(f"  ⏩ 스킵 (완료됨): {f}")
                        continue
            log_print(f"  → 제출: {f}")
            _launch_sim(f)
            active_files.append(f)
            time.sleep(1)

        if not active_files:
            log_print("✅ 모든 최적화가 완료되었습니다!")
            break

        wait_for_simulations(active_files, sim_start)
        if not IS_RUNNING:
            break

        time.sleep(30)

        try:
            if process_optimization_step():
                break
        except Exception as e:
            log_print(f"🚨 알고리즘 오류: {e}")
            break

        time.sleep(2)

    set_running(False)
