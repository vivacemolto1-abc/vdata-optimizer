#!/bin/bash
# ==============================================================================
# Vdata Optimizer — CLI 자동화 실행 스크립트
# 사용법:
#   source run.sh           → 최대 20회 최적화 루프
#   source run.sh 50        → 최대 50회 최적화 루프
#   source run.sh run       → 단일 실행 + 결과 취합
#   source run.sh gui       → 웹 GUI 서버 시작
#   source run.sh manual    → 이 매뉴얼 출력
# ==============================================================================

PY_SCRIPT="main.py"
CLI_SCRIPT="cli.py"
LOCK_FILE=".vdata_run.lock"

exec 200>"$LOCK_FILE"
SCRIPT_NAME=$(basename "${BASH_SOURCE[0]:-$0}")

# ── 중복 실행 방지 ──────────────────────────────────────────────────────────
if ! flock -n 200; then
    echo "=================================================="
    echo "🚨 [경고] 이 폴더에서 이미 실행 중입니다!"
    echo "데이터 충돌 방지를 위해 중복 실행을 차단합니다."
    echo "=================================================="
    return 0 2>/dev/null || exit 1
fi

trap 'rm -f .sim_start_time "$LOCK_FILE"' EXIT

MODE_ARG=$(echo "$1" | tr '[:upper:]' '[:lower:]')

# ── 매뉴얼 ──────────────────────────────────────────────────────────────────
if [ "$MODE_ARG" = "manual" ] || [ "$MODE_ARG" = "help" ]; then
    echo "======================================================================"
    echo "📖 $SCRIPT_NAME — Vdata Optimizer 매뉴얼"
    echo "======================================================================"
    echo ""
    echo "명령어:"
    echo "  source $SCRIPT_NAME            → 최대 20회 최적화 루프 실행"
    echo "  source $SCRIPT_NAME 50         → 최대 50회 루프"
    echo "  source $SCRIPT_NAME run        → 단일 실행 + 결과 취합"
    echo "  source $SCRIPT_NAME gui        → 웹 GUI 서버 시작 (브라우저 자동 열기)"
    echo "  source $SCRIPT_NAME manual     → 이 매뉴얼 표시"
    echo ""
    echo "알고리즘 동작:"
    echo "  - sspp 실행 → .measure.out 대기 → Python 최적화 → 전압 갱신 반복"
    echo "  - 모든 타겟이 오차율(기본 3%) 이하 달성 시 조기 종료"
    echo "  - result.csv에 기록된 파일은 이후 루프에서 자동 스킵"
    echo ""
    echo "설정 파일 (config/ 폴더):"
    echo "  Target_Current.csv   — 파일명별 목표 전류 (R/G/B)"
    echo "  Initial_Step.csv     — 채널별 초기 보폭/범위"
    echo "  info.csv             — 소자 타입 (NMOS/PMOS)"
    echo "  Error_Limit.csv      — 허용 오차율 (%)"
    echo "  Mode_Settings.csv    — FAST/NORMAL TRAN 파라미터"
    echo "======================================================================"
    return 0 2>/dev/null || exit 0
fi

# ── GUI 서버 모드 ────────────────────────────────────────────────────────────
if [ "$MODE_ARG" = "gui" ]; then
    echo "=================================================="
    echo "🌐 [GUI 모드] 웹 GUI 서버를 시작합니다..."
    echo "=================================================="
    python3 "$PY_SCRIPT"
    return 0 2>/dev/null || exit 0
fi

# ── 단일 실행 모드 ────────────────────────────────────────────────────────────
if [ "$MODE_ARG" = "run" ]; then
    echo "=================================================="
    echo "🚀 [단일 실행] 전체 파일 1회 실행 + 결과 취합"
    echo "=================================================="

    touch .sim_start_time
    sleep 1

    sim_count=0
    active_files=()

    for file in *.sp *.in; do
        [ -e "$file" ] || continue
        echo "  → 제출: $file"
        sspp "$file" &
        sleep 1
        active_files+=("$file")
        ((sim_count++))
    done

    if [ "$sim_count" -eq 0 ]; then
        echo "✅ 실행할 파일이 없습니다."
        return 0 2>/dev/null || exit 0
    fi

    echo "⏳ ${sim_count}개 파일 결과 대기 중..."
    _wait_results

    echo "⏳ 결과 기록 안정화 대기 (10초)..."
    sleep 10

    python3 "$CLI_SCRIPT" result
    echo "🎉 완료! Aggregated_Results.csv 확인하세요."
    return 0 2>/dev/null || exit 0
fi

# ── 루프 횟수 설정 ────────────────────────────────────────────────────────────
if [[ "$1" =~ ^[0-9]+$ ]]; then
    MAX_RUNS=$1
else
    MAX_RUNS=20
fi

echo "=================================================="
echo "🚀 [자동화 루프] 최대 ${MAX_RUNS}회 최적화를 시작합니다..."
echo "=================================================="

_wait_results() {
    local wait_time=0
    local max_wait=3600
    while true; do
        local all_done=true
        for file in "${active_files[@]}"; do
            local base_name="${file%.*}"
            local out_file="${base_name}.measure.out"
            if [ ! -f "$out_file" ] || [ ! "$out_file" -nt .sim_start_time ]; then
                all_done=false
                break
            fi
        done
        if [ "$all_done" = true ]; then
            echo "✅ 시뮬레이션 결과 갱신 확인!"
            break
        fi
        if [ "$wait_time" -ge "$max_wait" ]; then
            echo "🚨 대기 시간 초과 (${max_wait}초). 시뮬레이터 오류 의심."
            break
        fi
        sleep 3
        ((wait_time+=3))
    done
}

for (( i=1; i<=MAX_RUNS; i++ )); do
    echo "--------------------------------------------------"
    echo "🔄 [루프 $i / $MAX_RUNS]"

    touch .sim_start_time
    sleep 1

    sim_count=0
    active_files=()

    for file in *.sp *.in; do
        [ -e "$file" ] || continue
        base_name="${file%.*}"

        if [ -f "result.csv" ] && grep -q "^${base_name}," "result.csv"; then
            echo "  ⏩ 스킵 (완료됨): $file"
            continue
        fi

        echo "  → 제출: $file"
        sspp "$file" &
        sleep 1
        active_files+=("$file")
        ((sim_count++))
    done

    if [ "$sim_count" -eq 0 ]; then
        echo "✅ 모든 파일이 최적화 완료되었습니다!"
        python3 "$CLI_SCRIPT"
        break
    fi

    echo "⏳ ${sim_count}개 결과 대기 중..."
    _wait_results

    echo "⏳ 결과 안정화 대기 (15초)..."
    sleep 15

    OUTPUT=$(python3 "$CLI_SCRIPT")
    echo "$OUTPUT"

    if echo "$OUTPUT" | grep -q "모든 타겟이 목표 오차율에 도달"; then
        echo "=================================================="
        echo "🎉 [조기 종료] ${i}회 만에 최적화 완료!"
        echo "=================================================="
        break
    fi

    [ "$i" -lt "$MAX_RUNS" ] && sleep 2
done

echo "=================================================="
echo "🏁 루프 종료. result.csv / extracted_vdata.csv 확인하세요."
echo "=================================================="
