#!/usr/bin/env python3
"""
Vdata Optimizer - Generators
DOE/Sweep/Combi/Voltage/Nit/Target 파일 생성 기능을 담당합니다.
"""
import os
import re
import glob
import shutil
import itertools
import sys

from logger import log_print
from core import get_unique_dir, CONFIG_DIR, build_tran_lines

# ── 워크스페이스 셋업 ────────────────────────────────────────────────────────
def setup_workspace(output_dir: str, target_entries: list):
    """생성된 폴더에 config/Target_Current.csv 및 스크립트를 복사합니다."""
    config_dir = os.path.join(output_dir, "config")
    os.makedirs(config_dir, exist_ok=True)
    with open(os.path.join(config_dir, "Target_Current.csv"), "w", encoding="utf-8-sig") as f:
        f.writelines(target_entries)

    copied = []
    current_py = os.path.basename(sys.argv[0])
    if os.path.exists(current_py):
        shutil.copyfile(current_py, os.path.join(output_dir, current_py))
        copied.append(current_py)
    for sh in glob.glob("*.sh"):
        shutil.copyfile(sh, os.path.join(output_dir, sh))
        copied.append(sh)

    if copied:
        log_print(f"🛠️  {', '.join(copied)} 파일을 복사했습니다.")
    log_print(f"👉 '{output_dir}' 폴더로 이동하여 작업하세요.\n")


# ── TRAN 파일 생성 ────────────────────────────────────────────────────────────
def generate_tran(data: dict):
    suffix = data.get("suffix", "Tran")
    step1 = data.get("step1", "0.2n")
    step2 = data.get("step2", "0.1u")
    frame_var = data.get("frame_var", "TFR")
    delay_var = data.get("delay_var", "TD")
    hold_time = data.get("hold_time", "500u")
    end_margin = data.get("end_margin", "10u")
    try:
        frame_count = int(data.get("frame_count", 6))
    except (ValueError, TypeError):
        frame_count = 6

    log_print("\n" + "=" * 50)
    log_print("⏱️  [TRAN 생성] 파라미터 기반 TRAN 블록을 덮어씁니다...")
    log_print("=" * 50)

    output_dir = get_unique_dir("Generated_Tran", suffix)
    tran_lines = build_tran_lines(step1, step2, frame_count, frame_var, delay_var, hold_time, end_margin)

    base_files = glob.glob("*.in") + glob.glob("*.sp")
    if not base_files:
        return log_print("❌ 원본 시뮬레이션 파일이 없습니다.")
    os.makedirs(output_dir, exist_ok=True)

    gen_count = 0
    for base_file in base_files:
        base_name, ext = os.path.splitext(base_file)
        try:
            with open(base_file, "r", encoding="utf-8", errors="replace") as f:
                file_lines = f.readlines()
        except OSError:
            continue

        new_lines, inside, replaced = [], False, False
        for line in file_lines:
            if re.search(r'<\s*TRAN\s+FILE\s*>', line, re.I):
                new_lines.append(line)
                inside = True
                new_lines.extend(tran_lines)
                replaced = True
            elif re.search(r'<\s*END\s+TRAN\s+FILE\s*>', line, re.I):
                inside = False
                new_lines.append(line)
            elif not inside:
                new_lines.append(line)

        if not replaced:
            new_lines = file_lines[:]

        with open(os.path.join(output_dir, f"{base_name}_{suffix}{ext}"), "w", encoding="utf-8") as f:
            f.writelines(new_lines)
        gen_count += 1

    if gen_count == 0:
        log_print("❌ 생성된 파일이 없습니다.")
    else:
        log_print(f"✅ {gen_count}개 파일 → '{output_dir}'")


# ── DOE 공통 처리 ─────────────────────────────────────────────────────────────
def _process_doe_files(headers: list, data_rows, output_dir: str, summary_name: str):
    base_files = glob.glob("*.in") + glob.glob("*.sp")
    if not base_files:
        return log_print("❌ 원본 시뮬레이션 파일이 없습니다.")
    os.makedirs(output_dir, exist_ok=True)

    summary_log, new_entries = [], []
    for bf in base_files:
        bn, ext = os.path.splitext(bf)
        try:
            with open(bf, "r", encoding="utf-8", errors="replace") as f:
                flines = f.readlines()
        except OSError:
            continue

        for s_idx, row in enumerate(data_rows):
            tag = f"DOE{s_idx + 1:02d}"
            new_path = os.path.join(output_dir, f"{bn}_{tag}{ext}")
            nl = []
            for line in flines:
                nl.append(line)
                if re.search(r'<\s*DOE\s+PARAMETER\s*>', line, re.I):
                    for h_idx, h in enumerate(headers):
                        if h and h_idx < len(row):
                            nl.append(f".PARAM {h} = {row[h_idx]}\n")

            with open(new_path, "w", encoding="utf-8") as f:
                f.writelines(nl)

            summary_log.append(f"{bn}_{tag}{ext}, {tag}, {', '.join(map(str, row))}\n")
            new_entries.append(f"{bn}_{tag}, 4.5e-09, 3.2e-09, 5.1e-09\n")

    if summary_log:
        with open(os.path.join(output_dir, summary_name), "w", encoding="utf-8-sig") as f:
            f.write(f"File_Name, DOE_Tag, {', '.join(headers)}\n")
            f.writelines(summary_log)

    log_print(f"✅ DOE 파일 생성 완료 → '{output_dir}'")
    setup_workspace(output_dir, new_entries)


# ── DOE 생성 (Split / Sweep / Combi) ────────────────────────────────────────
def generate_doe(data: dict):
    doe_type = data.get("type", "Split")
    suffix = data.get("suffix", doe_type)
    grid_data = data.get("gridData", [])

    log_print("\n" + "=" * 50)
    log_print(f"🧬 [{doe_type} DOE] 그리드 데이터 기반 파일을 생성합니다...")
    log_print("=" * 50)

    if not grid_data:
        return log_print("❌ 입력된 데이터가 없습니다.")

    output_dir = get_unique_dir(f"Generated_{doe_type}", suffix)

    if doe_type == "Split":
        headers = list(grid_data[0].keys())
        rows = [[row[h] for h in headers] for row in grid_data]
        _process_doe_files(headers, rows, output_dir, "Split_DOE_Summary.csv")

    elif doe_type == "Sweep":
        params = []
        for row in grid_data:
            try:
                s = float(row.get("Start", 0))
                e = float(row.get("End", 0))
                c = int(row.get("Count", 1))
                u = row.get("Unit", "")
                values = (
                    [f"{s:g}{u}"]
                    if c <= 1
                    else [f"{round(s + ((e - s) / (c - 1)) * i, 6):g}{u}" for i in range(c)]
                )
                params.append({"name": row.get("Variable", ""), "values": values})
            except (ValueError, TypeError):
                continue
        if params:
            _process_doe_files(
                [p["name"] for p in params],
                list(itertools.product(*[p["values"] for p in params])),
                output_dir,
                "Sweep_DOE_Summary.csv",
            )

    elif doe_type == "Combi":
        params = []
        for row in grid_data:
            v_name = row.get("Variable", "").strip()
            v_vals = [v.strip() for v in row.get("Values", "").split(",") if v.strip()]
            if v_name and v_vals:
                params.append({"name": v_name, "values": v_vals})
        if params:
            _process_doe_files(
                [p["name"] for p in params],
                list(itertools.product(*[p["values"] for p in params])),
                output_dir,
                "Combi_DOE_Summary.csv",
            )


# ── 전압 강제 주입 ────────────────────────────────────────────────────────────
def generate_voltage(data: dict):
    suffix = data.get("suffix", "Voltage")
    grid_data = data.get("gridData", [])

    log_print("\n" + "=" * 50)
    log_print("⚡ [전압 주입] Vdata 값으로 시뮬레이션 파일을 생성합니다...")
    log_print("=" * 50)

    if not grid_data:
        return log_print("❌ 전압 데이터가 없습니다.")

    output_dir = get_unique_dir("Generated_Voltages", suffix)
    base_files = glob.glob("*.in") + glob.glob("*.sp")
    if not base_files:
        return log_print("❌ 원본 시뮬레이션 파일이 없습니다.")

    os.makedirs(output_dir, exist_ok=True)
    base_names = [os.path.splitext(f)[0] for f in base_files]
    gen_count = 0
    new_entries = []

    for base_file in base_files:
        base_name, ext = os.path.splitext(base_file)
        try:
            with open(base_file, "r", encoding="utf-8", errors="replace") as f:
                file_lines = f.readlines()
        except OSError:
            continue

        target_idx = -1
        for i, line in enumerate(file_lines):
            if all(k in line for k in ["VD_R255", "VD_G255", "VD_B255"]) and i + 1 < len(file_lines):
                target_idx = i
                break

        if target_idx == -1:
            continue

        for idx, row in enumerate(grid_data):
            r_val = row.get("Vdata_R", "").strip()
            g_val = row.get("Vdata_G", "").strip()
            b_val = row.get("Vdata_B", "").strip()
            if not (r_val and g_val and b_val):
                continue

            tag = row.get("Tag", "").strip() or f"Vdata{idx + 1:03d}"
            clean_tag = re.sub(r'\.(in|sp|measure\.out)$', '', tag, flags=re.I).strip()

            is_related = any(b == clean_tag or clean_tag.startswith(b) for b in base_names)
            if is_related and not (base_name == clean_tag or clean_tag.startswith(base_name)):
                continue

            new_name = (
                f"{clean_tag}_Verify{ext}"
                if (clean_tag == base_name or clean_tag.startswith(base_name))
                else f"{base_name}_{clean_tag}{ext}"
            )
            new_lines = file_lines[:]
            new_lines[target_idx + 1] = f"{r_val} {g_val} {b_val}\n"

            with open(os.path.join(output_dir, new_name), "w", encoding="utf-8") as f:
                f.writelines(new_lines)
            gen_count += 1

            target_str = row.get("Target_Currents", "").strip()
            if not target_str:
                target_str = "4.5e-09, 3.2e-09, 5.1e-09"
            else:
                target_str = target_str.replace("/", ",")
            new_entries.append(f"{os.path.splitext(new_name)[0]}, {target_str}\n")

    log_print(f"✅ {gen_count}개 검증 파일 생성 → '{output_dir}'")
    setup_workspace(output_dir, new_entries)


# ── Nit 기반 생성 ─────────────────────────────────────────────────────────────
def _interpolate(x, x_data, y_data):
    if x <= x_data[0]:
        return y_data[0]
    if x >= x_data[-1]:
        return y_data[-1]
    for i in range(len(x_data) - 1):
        if x_data[i] <= x <= x_data[i + 1]:
            x1, x2, y1, y2 = x_data[i], x_data[i + 1], y_data[i], y_data[i + 1]
            return y1 if x1 == x2 else y1 + (x - x1) * (y2 - y1) / (x2 - x1)
    return y_data[0]


def generate_nit(data: dict):
    raw_nits = data.get("nits", "").strip()
    suffix = data.get("suffix", "Nit").strip()
    os.makedirs(CONFIG_DIR, exist_ok=True)

    if raw_nits:
        _generate_nit_interpolate(raw_nits, suffix)
    else:
        _generate_nit_match(suffix)


def _generate_nit_interpolate(raw_nits: str, suffix: str):
    nit_values = []
    for v in raw_nits.split(","):
        try:
            nit_values.append(float(v.strip()))
        except ValueError:
            pass

    if not nit_values:
        return log_print("❌ 유효한 Nit 숫자가 없습니다.")

    log_print("\n" + "=" * 50)
    log_print(f"💡 [Nit 보간법] Nit={', '.join(map(str, nit_values))}로 파일을 생성합니다...")
    log_print("=" * 50)

    nit_table_file = os.path.join(CONFIG_DIR, "Nit_Table.csv")
    if not os.path.exists(nit_table_file):
        with open(nit_table_file, "w", encoding="utf-8-sig") as f:
            f.write("Nit, R_Current, G_Current, B_Current\n"
                    "0.5, 4.5e-10, 3.2e-10, 5.1e-10\n"
                    "10.0, 4.5e-09, 3.2e-09, 5.1e-09\n"
                    "25.0, 1.1e-08, 8.0e-09, 1.2e-08\n")
        return log_print(f"💡 '{nit_table_file}' 템플릿이 생성되었습니다. 값을 채운 후 다시 실행하세요.")

    nit_data = []
    try:
        with open(nit_table_file, "r", encoding="utf-8-sig") as f:
            lines = [l.strip() for l in f if l.strip()]
        for line in lines[1:]:
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 4:
                try:
                    nit_data.append((float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3])))
                except ValueError:
                    pass
        nit_data.sort(key=lambda x: x[0])
    except OSError as e:
        return log_print(f"❌ '{nit_table_file}' 읽기 실패: {e}")

    if not nit_data:
        return log_print(f"❌ '{nit_table_file}'에 유효한 데이터가 없습니다.")

    nits_arr = [x[0] for x in nit_data]
    r_arr = [x[1] for x in nit_data]
    g_arr = [x[2] for x in nit_data]
    b_arr = [x[3] for x in nit_data]

    base_files = [
        f for f in (glob.glob("*.in") + glob.glob("*.sp"))
        if not re.search(r'_\d+(?:\.\d+)?nit\.(in|sp)$', f, re.I)
    ]
    if not base_files:
        return log_print("❌ 원본 시뮬레이션 파일이 없습니다.")

    output_dir = get_unique_dir("Generated_Nit_Workspace", suffix or "Interpolated")
    os.makedirs(output_dir, exist_ok=True)
    new_entries, gen_count = [], 0

    for base_file in base_files:
        base_name, ext = os.path.splitext(base_file)
        for t_nit in nit_values:
            calc_r = _interpolate(t_nit, nits_arr, r_arr)
            calc_g = _interpolate(t_nit, nits_arr, g_arr)
            calc_b = _interpolate(t_nit, nits_arr, b_arr)
            nit_str = str(int(t_nit)) if float(t_nit).is_integer() else str(t_nit)
            new_name = f"{base_name}_{nit_str}nit{ext}"
            shutil.copyfile(base_file, os.path.join(output_dir, new_name))
            new_entries.append(f"{os.path.splitext(new_name)[0]}, {calc_r:.4e}, {calc_g:.4e}, {calc_b:.4e}\n")
            gen_count += 1

    log_print(f"✅ {gen_count}개 파일 생성 (보간) → '{output_dir}'")
    setup_workspace(output_dir, new_entries)


def _generate_nit_match(suffix: str):
    log_print("\n" + "=" * 50)
    log_print("🔆 [Nit 매칭] Max Nit / Target Nit 기반으로 환경을 구축합니다...")
    log_print("=" * 50)

    target_nit_file = os.path.join(CONFIG_DIR, "Target_Nit.csv")
    nit_table_file = os.path.join(CONFIG_DIR, "Nit_to_Current_Table.csv")

    if not os.path.exists(target_nit_file) or not os.path.exists(nit_table_file):
        if not os.path.exists(target_nit_file):
            with open(target_nit_file, "w", encoding="utf-8-sig") as f:
                f.write("Target_Tag, Max_Nit, Target_Nit\nNit1000_0.5, 1000.0, 0.5\nNit1000_500, 1000.0, 500.0\n")
        if not os.path.exists(nit_table_file):
            with open(nit_table_file, "w", encoding="utf-8-sig") as f:
                f.write("Max_Nit, Index, Nit, R_Current, G_Current, B_Current\n")
                spec = {"max_nit": 1000.0, "r": 4.5e-9, "g": 3.2e-9, "b": 5.1e-9}
                for i in range(512):
                    ratio = i / 511.0 if i > 0 else 0
                    f.write(f"{spec['max_nit']:.1f}, {i}, {spec['max_nit']*ratio:.2f}, "
                            f"{spec['r']*ratio:.3e}, {spec['g']*ratio:.3e}, {spec['b']*ratio:.3e}\n")
        return log_print(f"💡 템플릿 파일 2개가 '{CONFIG_DIR}'에 생성되었습니다. 작성 후 다시 실행하세요.")

    targets, nit_table = [], []
    try:
        with open(target_nit_file, "r", encoding="utf-8-sig") as f:
            for line in [l.strip() for l in f if l.strip()][1:]:
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 3 and parts[0]:
                    try:
                        targets.append({"tag": parts[0], "max_nit": float(parts[1]), "target_nit": float(parts[2])})
                    except ValueError:
                        pass

        with open(nit_table_file, "r", encoding="utf-8-sig") as f:
            for line in [l.strip() for l in f if l.strip()][1:]:
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 6:
                    try:
                        nit_table.append({
                            "max_nit": float(parts[0]),
                            "nit": float(parts[2]),
                            "R": float(parts[3]),
                            "G": float(parts[4]),
                            "B": float(parts[5]),
                        })
                    except ValueError:
                        pass
    except OSError as e:
        return log_print(f"❌ 파일 읽기 실패: {e}")

    def find_closest(t_max, t_nit):
        filtered = [r for r in nit_table if abs(r["max_nit"] - t_max) < 1e-3]
        if not filtered:
            return None
        best = min(filtered, key=lambda x: abs(x["nit"] - t_nit))
        return best["R"], best["G"], best["B"], best["nit"]

    output_dir = get_unique_dir("Generated_Nit_Workspace", suffix or "Matched")
    base_files = glob.glob("*.in") + glob.glob("*.sp")
    if not base_files:
        return log_print("❌ 원본 시뮬레이션 파일이 없습니다.")
    os.makedirs(output_dir, exist_ok=True)
    new_entries, gen_count = [], 0

    for bf in base_files:
        bn, ext = os.path.splitext(bf)
        for tgt in targets:
            match = find_closest(tgt["max_nit"], tgt["target_nit"])
            if not match:
                continue
            new_name = f"{bn}_{tgt['tag']}{ext}"
            shutil.copyfile(bf, os.path.join(output_dir, new_name))
            new_entries.append(f"{os.path.splitext(new_name)[0]}, {match[0]:.3e}, {match[1]:.3e}, {match[2]:.3e}\n")
            gen_count += 1

    log_print(f"✅ {gen_count}개 파일 생성 (매칭) → '{output_dir}'")
    setup_workspace(output_dir, new_entries)


# ── 타겟 복제 증식 ────────────────────────────────────────────────────────────
def generate_targets(data: dict):
    suffix = data.get("suffix", "Clone")
    output_dir = get_unique_dir("Generated_Inputs", suffix)
    target_file = os.path.join(CONFIG_DIR, "Default_Target.csv")
    os.makedirs(CONFIG_DIR, exist_ok=True)

    log_print("\n" + "=" * 50)
    log_print("📑 [타겟 증식] Default_Target.csv 기반 파일을 복제합니다...")
    log_print("=" * 50)

    if not os.path.exists(target_file):
        with open(target_file, "w", encoding="utf-8") as f:
            f.write("4.5e-09, 3.2e-09, 5.1e-09, Target_A\n3.8e-09, 3.0e-09, 5.0e-09, Target_B\n")
        return log_print(f"💡 '{target_file}' 템플릿이 생성되었습니다. 작성 후 다시 실행하세요.")

    targets = []
    try:
        with open(target_file, "r", encoding="utf-8-sig") as f:
            for idx, line in enumerate(f):
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 3 and parts[0]:
                    targets.append({
                        "R": parts[0],
                        "G": parts[1],
                        "B": parts[2],
                        "suffix": parts[3] if len(parts) >= 4 and parts[3] else f"tgt{idx + 1}",
                    })
    except OSError:
        return

    base_files = glob.glob("*.in") + glob.glob("*.sp")
    if not base_files:
        return log_print("❌ 복제할 원본 파일이 없습니다.")
    os.makedirs(output_dir, exist_ok=True)

    new_entries = []
    for bf in base_files:
        bn, ext = os.path.splitext(bf)
        for tgt in targets:
            nn = f"{bn}_{tgt['suffix']}{ext}"
            shutil.copyfile(bf, os.path.join(output_dir, nn))
            new_entries.append(f"{bn}_{tgt['suffix']}, {tgt['R']}, {tgt['G']}, {tgt['B']}\n")

    log_print(f"✅ {len(new_entries)}개 파일 복제 완료 → '{output_dir}'")
    setup_workspace(output_dir, new_entries)
