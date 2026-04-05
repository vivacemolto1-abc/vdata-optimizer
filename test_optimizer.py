#!/usr/bin/env python3
"""
test_optimizer.py — sspp 없는 완전 독립 테스트 실행기

sspp (SPICE 시뮬레이터) 없이 Python만으로 전체 최적화 루프를 테스트합니다.
mock_sspp.py를 내부에서 직접 호출하여 .measure.out을 생성하고,
core.py의 process_optimization_step()이 실제로 전압을 수렴시키는지 검증합니다.

사용법:
  # NMOS 테스트
  python3 test_optimizer.py samples/nmos_test

  # PMOS 테스트
  python3 test_optimizer.py samples/pmos_test

  # 기본값 (samples/nmos_test)
  python3 test_optimizer.py
"""
import sys
import os
import glob
import time

# ── vdata-optimizer 루트를 import 경로에 추가 ─────────────────────────────────
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from mock_sspp import simulate as mock_simulate
from core import process_optimization_step, set_running, reset_state
from logger import log_print


# ── 색상 출력 (지원하는 터미널) ──────────────────────────────────────────────
CYAN  = "\033[96m"
GREEN = "\033[92m"
YELLOW= "\033[93m"
RED   = "\033[91m"
RESET = "\033[0m"
BOLD  = "\033[1m"


def banner(text: str, color: str = CYAN):
    line = "═" * 52
    print(f"\n{color}{BOLD}{line}")
    print(f"  {text}")
    print(f"{line}{RESET}")


def run_test(work_dir: str, max_runs: int = 40):
    work_dir = os.path.abspath(work_dir)
    if not os.path.isdir(work_dir):
        print(f"{RED}❌ 폴더가 존재하지 않습니다: {work_dir}{RESET}")
        sys.exit(1)

    os.chdir(work_dir)
    banner(f"Vdata Optimizer — Mock Test Runner")
    print(f"  작업 폴더 : {work_dir}")
    print(f"  최대 반복 : {max_runs}회")

    # ── config 폴더 확인 ──────────────────────────────────────────────────────
    config_dir = os.path.join(work_dir, "config")
    if not os.path.isdir(config_dir):
        print(f"{RED}❌ config 폴더가 없습니다. samples/nmos_test 또는 samples/pmos_test를 사용하세요.{RESET}")
        sys.exit(1)

    # ── 이전 결과 정리 ────────────────────────────────────────────────────────
    reset_state()

    sp_files = sorted(glob.glob("*.sp") + glob.glob("*.in"))
    if not sp_files:
        print(f"{RED}❌ .sp/.in 파일이 없습니다.{RESET}")
        sys.exit(1)

    print(f"\n  시뮬레이션 파일: {', '.join(sp_files)}\n")

    set_running(True)
    t_start = time.time()

    for run_idx in range(1, max_runs + 1):
        # 완료된 파일 제외
        active = []
        completed = set()
        if os.path.exists("result.csv"):
            with open("result.csv", "r", encoding="utf-8-sig") as f:
                for line in f:
                    if line.strip() and not line.startswith("Target_Name"):
                        completed.add(line.split(",")[0].strip())

        for f in sp_files:
            base = os.path.splitext(f)[0]
            if base not in completed:
                active.append(f)

        if not active:
            banner("모든 파일 최적화 완료!", GREEN)
            break

        print(f"\n{YELLOW}{'─'*52}")
        print(f"  루프 {run_idx:>2}/{max_runs}  |  활성 파일: {len(active)}개")
        print(f"{'─'*52}{RESET}")

        # ── 가상 시뮬레이션 실행 ──────────────────────────────────────────────
        sim_start = time.time()
        all_ok = True
        for f in active:
            if not mock_simulate(f):
                print(f"{RED}  ⚠️  시뮬레이션 실패: {f}{RESET}")
                all_ok = False

        if not all_ok:
            print(f"{RED}  일부 시뮬레이션이 실패했습니다. 종료합니다.{RESET}")
            break

        # ── 최적화 알고리즘 실행 ──────────────────────────────────────────────
        print()
        done = process_optimization_step()

        elapsed = time.time() - t_start
        print(f"\n  {CYAN}누적 경과: {elapsed:.1f}초{RESET}")

        if done:
            banner("🎉 모든 타겟 도달 — 최적화 성공!", GREEN)
            break

    else:
        banner(f"⚠️  최대 반복({max_runs}회) 도달 — 수렴 미완료", YELLOW)

    set_running(False)

    # ── 최종 결과 출력 ────────────────────────────────────────────────────────
    _print_results(work_dir)


def _print_results(work_dir: str):
    """result.csv / extracted_vdata.csv 최종 결과 요약"""
    result_file = os.path.join(work_dir, "result.csv")
    vdata_file  = os.path.join(work_dir, "extracted_vdata.csv")

    print(f"\n{BOLD}{'═'*52}")
    print("  최종 결과 요약")
    print(f"{'═'*52}{RESET}")

    if os.path.exists(result_file):
        print(f"\n{CYAN}[result.csv]{RESET}")
        with open(result_file, "r", encoding="utf-8-sig") as f:
            for line in f:
                print(f"  {line.rstrip()}")
    else:
        print(f"  {YELLOW}result.csv 없음 (미수렴){RESET}")

    if os.path.exists(vdata_file):
        print(f"\n{GREEN}[extracted_vdata.csv]{RESET}")
        with open(vdata_file, "r", encoding="utf-8-sig") as f:
            for line in f:
                print(f"  {line.rstrip()}")

    interlog = os.path.join(work_dir, "intermediate_log.csv")
    if os.path.exists(interlog):
        with open(interlog, "r", encoding="utf-8-sig") as f:
            lines = f.readlines()
        rows = len(lines) - 1
        print(f"\n  📋 intermediate_log.csv: {rows}건 기록됨")

    print()


# ── 진입점 ──────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    target_dir = sys.argv[1] if len(sys.argv) > 1 else "samples/nmos_test"
    max_runs   = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    run_test(target_dir, max_runs)
