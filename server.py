#!/usr/bin/env python3
"""
Vdata Optimizer - Web Server
HTTP API 서버 및 라우팅을 담당합니다.
웹 UI는 web_ui.html에서 별도 로드합니다.
"""
import os
import json
import time
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import socketserver

from logger import log_print, get_logs
from core import (
    IS_RUNNING, set_running,
    set_device_info, reset_state, extract_results,
    run_single_simulation, run_optimization_loop,
)
from generators import (
    generate_doe, generate_voltage, generate_nit, generate_targets, generate_tran,
)

# web_ui.html 경로 (server.py와 같은 폴더)
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UI_FILE = os.path.join(_BASE_DIR, "web_ui.html")


class ThreadingHTTPServer(socketserver.ThreadingMixIn, HTTPServer):
    daemon_threads = True


# server 인스턴스를 모듈 레벨에서 참조할 수 있도록 전역 보관
_server = None


def _read_ui() -> bytes:
    with open(UI_FILE, "r", encoding="utf-8") as f:
        return f.read().encode("utf-8")


def _json_resp(handler, data: dict, status=200):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _ok(handler):
    _json_resp(handler, {"ok": True})


# ── 통계 집계 ──────────────────────────────────────────────────────────────
def _parse_stats() -> dict:
    """
    result.csv, config/*_State.csv를 파싱해 진행 통계를 반환합니다.
    - passed : result.csv에서 모든 채널이 error_limit 이내인 타겟
    - stuck  : result.csv에 있지만 한 채널이라도 error_limit 초과
    - search : State.csv 파일이 있고 아직 result.csv에 없는 타겟
    - pending: .sp/.in 파일만 있고 State.csv·result.csv 모두 없는 타겟
    """
    import glob as g

    sp_files = g.glob("*.in") + g.glob("*.sp")
    all_names = set(os.path.splitext(f)[0] for f in sp_files)
    total = len(all_names)

    # Error_Limit.csv 읽기
    error_limit = 3.0
    limit_file = os.path.join("config", "Error_Limit.csv")
    if os.path.exists(limit_file):
        try:
            with open(limit_file, "r", encoding="utf-8-sig") as f:
                error_limit = float(f.read().strip())
        except Exception:
            pass

    # result.csv → passed / stuck 분류
    passed_set, stuck_set = set(), set()
    if os.path.exists("result.csv"):
        target_errors = {}
        with open("result.csv", "r", encoding="utf-8-sig") as f:
            for line in f:
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 6 and line.strip() and not line.startswith("Target_Name"):
                    name = parts[0]
                    try:
                        err = abs(float(parts[5]))
                        target_errors.setdefault(name, []).append(err)
                    except ValueError:
                        pass
        for name, errors in target_errors.items():
            if all(e <= error_limit for e in errors):
                passed_set.add(name)
            else:
                stuck_set.add(name)

    done_set = passed_set | stuck_set

    # config/*_State.csv → 탐색 중인 타겟
    has_state = set()
    for sf in g.glob(os.path.join("config", "*_State.csv")):
        name = os.path.basename(sf).replace("_State.csv", "")
        if name in all_names and name not in done_set:
            has_state.add(name)

    pending = len(all_names - done_set - has_state)

    return {
        "total": total,
        "passed": len(passed_set),
        "search": len(has_state),
        "stuck": len(stuck_set),
        "pending": pending,
        "error": 0,
    }


class Handler(BaseHTTPRequestHandler):

    def do_GET(self):
        if self.path == "/":
            try:
                body = _read_ui()
            except OSError:
                body = b"<h1>web_ui.html not found</h1>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        elif self.path == "/status":
            _json_resp(self, {
                "running": IS_RUNNING,
                "cwd": os.getcwd(),
                "logs": get_logs(),
                "stats": _parse_stats(),
            })

        elif self.path == "/logs":
            _json_resp(self, get_logs())

        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path != "/api":
            self.send_response(404)
            self.end_headers()
            return

        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            req = json.loads(body)
        except (ValueError, json.JSONDecodeError):
            _json_resp(self, {"ok": False, "error": "invalid JSON"}, 400)
            return

        action = req.get("action", "")
        payload = req.get("payload", {})

        self._dispatch(action, payload)

    def _dispatch(self, action: str, payload: dict):
        global _server

        # ── 경로 변경 ──────────────────────────────────────────────────────
        if action == "change_dir":
            path = payload.get("target_path", "").strip()
            if path:
                try:
                    os.chdir(path)
                    log_print(f"📁 작업 폴더 변경: {os.getcwd()}")
                except OSError as e:
                    log_print(f"🚨 경로 변경 실패: {e}")
            else:
                log_print(f"📁 현재 작업 폴더: {os.getcwd()}")
            _json_resp(self, {"ok": True, "cwd": os.getcwd()})
            return

        # ── 실행 제어 ──────────────────────────────────────────────────────
        if action == "start_loop":
            if not IS_RUNNING:
                set_running(True)
                threading.Thread(target=run_optimization_loop, args=(payload,), daemon=True).start()
            else:
                log_print("🚨 이미 실행 중입니다.")

        elif action == "start_single":
            if not IS_RUNNING:
                set_running(True)
                threading.Thread(target=run_single_simulation, args=(payload,), daemon=True).start()
            else:
                log_print("🚨 이미 실행 중입니다.")

        elif action == "stop_sim":
            set_running(False)
            log_print("🛑 중지 명령 수신.")

        elif action == "extract_result":
            threading.Thread(target=extract_results, daemon=True).start()

        elif action == "reset_state":
            threading.Thread(target=reset_state, daemon=True).start()

        # ── 파일 생성 ──────────────────────────────────────────────────────
        elif action == "set_tran":
            threading.Thread(target=generate_tran, args=(payload,), daemon=True).start()

        elif action == "generate_doe":
            threading.Thread(target=generate_doe, args=(payload,), daemon=True).start()

        elif action == "generate_voltage":
            threading.Thread(target=generate_voltage, args=(payload,), daemon=True).start()

        elif action == "set_device":
            set_device_info(payload.get("type", "NMOS"))

        elif action == "generate_nit":
            threading.Thread(target=generate_nit, args=(payload,), daemon=True).start()

        elif action == "generate_targets":
            threading.Thread(target=generate_targets, args=(payload,), daemon=True).start()

        # ── 확장자 스캔 ─────────────────────────────────────────────────────
        elif action == "get_extensions":
            files = [f for f in os.listdir(".") if os.path.isfile(f)]
            exts = sorted(set(
                os.path.splitext(f)[1].lower()
                for f in files
                if os.path.splitext(f)[1]
            ))
            _json_resp(self, {"ok": True, "extensions": exts})
            return

        # ── 확장자 일괄 삭제 ────────────────────────────────────────────────
        elif action == "delete_extension":
            ext = payload.get("ext", "").strip()
            if ext:
                to_delete = [f for f in os.listdir(".") if os.path.isfile(f) and f.lower().endswith(ext.lower())]
                count = 0
                for f in to_delete:
                    try:
                        os.remove(f)
                        count += 1
                    except OSError as e:
                        log_print(f"⚠️ 삭제 실패 ({f}): {e}")
                log_print(f"🗑 '{ext}' 파일 {count}개 삭제 완료.")

        # ── 서버 종료 ──────────────────────────────────────────────────────
        elif action == "shutdown":
            log_print("👋 서버 종료 명령 수신.")
            _ok(self)
            if _server:
                threading.Thread(target=lambda: (time.sleep(0.5), _server.shutdown()), daemon=True).start()
            return

        else:
            log_print(f"⚠️ 알 수 없는 액션: {action}")

        _ok(self)

    def log_message(self, fmt, *args):
        pass  # HTTP 접근 로그 억제


# ── 서버 시작 ────────────────────────────────────────────────────────────────
def start_server(port_start: int = 8080, port_end: int = 8090) -> int:
    global _server
    port = port_start
    while port <= port_end:
        try:
            _server = ThreadingHTTPServer(("", port), Handler)
            return port
        except OSError:
            port += 1

    raise RuntimeError(f"포트 {port_start}~{port_end}가 모두 사용 중입니다.")
