#!/usr/bin/env python3
"""
Vdata Optimizer — CLI 진입점
run.sh 내부에서 호출되거나 직접 실행할 수 있습니다.
  python3 cli.py           → 최적화 스텝 1회 실행
  python3 cli.py result    → 결과 취합 (Aggregated_Results.csv)
  python3 cli.py reset     → 상태 초기화
"""
import sys
from core import process_optimization_step, reset_state, extract_results


def main():
    cmd = sys.argv[1].lower() if len(sys.argv) > 1 else "optimize"

    if cmd == "result":
        extract_results()
    elif cmd == "reset":
        reset_state()
    else:
        process_optimization_step()


if __name__ == "__main__":
    main()
