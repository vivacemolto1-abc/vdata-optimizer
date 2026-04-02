#!/usr/bin/env python3
"""
Vdata Optimizer - Logger
전역 로그 버퍼 및 로그 출력을 관리합니다.
"""
import threading
from datetime import datetime

_lock = threading.Lock()
LOG_BUFFER: list = []
MAX_BUFFER = 2000


def log_print(msg: str):
    """표준 출력 + 버퍼에 타임스탬프 로그 추가"""
    print(msg)
    ts = datetime.now().strftime("%H:%M:%S")
    entry = f"[{ts}] {msg}"
    with _lock:
        LOG_BUFFER.append(entry)
        if len(LOG_BUFFER) > MAX_BUFFER:
            del LOG_BUFFER[:len(LOG_BUFFER) - MAX_BUFFER]


def get_logs() -> list:
    with _lock:
        return list(LOG_BUFFER)


def clear_logs():
    with _lock:
        LOG_BUFFER.clear()
