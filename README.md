# ⚡ Vdata Optimizer

OLED 시뮬레이터(sspp)와 연동하여 목표 전류(R/G/B)에 맞는 **데이터 전압(Vdata)**을 자동으로 탐색하는 최적화 도구입니다.

## 주요 기능

| 기능 | 설명 |
|------|------|
| **자동화 루프** | sspp 실행 → 결과 분석 → 전압 갱신을 반복하여 목표 오차 이하 달성 |
| **이분법 + 어댑티브** | 2-Phase 알고리즘으로 빠르고 정밀하게 수렴 |
| **FAST/NORMAL 모드** | 오차가 클 때 빠른 TRAN 설정으로 속도 향상 |
| **DOE 생성** | Split / Sweep / Combi 세 가지 방식으로 파라미터 조합 파일 일괄 생성 |
| **Nit 기반 증식** | 보간법/매칭법으로 Nit 값에 따른 전류 계산 및 파일 생성 |
| **전압 강제 주입** | 특정 Vdata 조합을 .in/.sp 파일에 직접 삽입 |
| **웹 GUI** | 브라우저 기반 UI — 다크 테마, 실시간 로그, 반응형 레이아웃 |
| **CLI** | 셸 스크립트 기반 자동화 지원 |

## 프로젝트 구조

```
vdata-optimizer/
├── main.py          # 웹 GUI 서버 진입점
├── cli.py           # CLI 진입점 (run.sh에서 호출)
├── run.sh           # 자동화 셸 스크립트
├── server.py        # HTTP 서버 & API 라우터
├── core.py          # 최적화 알고리즘 & 실행 제어
├── generators.py    # 파일 생성 기능 (DOE/Nit/Voltage/Target)
├── logger.py        # 전역 로그 버퍼
├── web_ui.html      # 웹 프론트엔드 (단일 파일)
└── config_templates/ (참고용 템플릿)
```

## 빠른 시작

### 웹 GUI 사용

```bash
python3 main.py
# → http://localhost:8080 자동 오픈
```

### CLI 사용

```bash
# 기본 20회 최적화 루프
source run.sh

# 횟수 직접 지정
source run.sh 50

# 단일 실행 + 결과 취합
source run.sh run

# 도움말
source run.sh manual
```

## config/ 폴더 설정 파일

처음 실행 시 `config/` 폴더에 아래 파일이 자동 생성됩니다.

| 파일 | 설명 | 기본값 |
|------|------|--------|
| `Target_Current.csv` | 파일명별 R/G/B 목표 전류 | — |
| `Initial_Step.csv` | 채널별 초기 탐색 보폭/범위 | step=0.5, min=0, max=7 |
| `info.csv` | 소자 타입 (NMOS/PMOS) | NMOS |
| `Error_Limit.csv` | 허용 오차율 (%) | 3.0 |
| `Transition_Error.csv` | 이분법→어댑티브 전환 임계 오차 | 50.0 |
| `Mode_Settings.csv` | FAST/NORMAL TRAN 파라미터 | (자동 생성) |

## 알고리즘 개요

```
1단계 (Binary Search)
  - 탐색 범위 [min, max]를 이분법으로 좁혀 나감
  - 오차 ≤ 80% 또는 같은 방향 3연속 → 2단계 전환

2단계 (Adaptive)
  - Newton-Raphson 유사 기울기 예측으로 점프
  - 이전/현재 (오차, 전압) 데이터로 다음 전압 예측
  - 예측 불가 시 보폭 조절 방식으로 fallback

FAST/NORMAL 자동 전환
  - 최대 오차 > 5% → FAST TRAN (빠른 수렴용)
  - FAST 모드에서 목표 달성 → NORMAL 모드로 정밀 재검증
```

## 요구사항

- Python 3.8 이상 (표준 라이브러리만 사용, 별도 pip 설치 불필요)
- macOS / Linux (bash 환경)
- `sspp` 명령어가 PATH에 등록되어 있어야 합니다.

## 라이선스

MIT
