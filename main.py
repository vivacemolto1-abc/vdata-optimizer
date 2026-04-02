#!/usr/bin/env python3
"""
Vdata Optimizer — 진입점
실행: python3 main.py [--port 8080]
"""
import sys
import argparse
import webbrowser
import os

from server import start_server, _server


def main():
    parser = argparse.ArgumentParser(description="Vdata Optimizer Web GUI")
    parser.add_argument("--port", type=int, default=8080, help="시작 포트 (기본: 8080)")
    parser.add_argument("--no-browser", action="store_true", help="브라우저 자동 열기 비활성화")
    args = parser.parse_args()

    try:
        port = start_server(args.port, args.port + 10)
    except RuntimeError as e:
        print(f"🚨 {e}")
        sys.exit(1)

    url = f"http://localhost:{port}"
    print(f"\n✅ Vdata Optimizer 서버가 시작되었습니다.")
    print(f"   접속 주소: {url}")
    print(f"   작업 폴더: {os.getcwd()}")
    print(f"   종료: Ctrl+C 또는 GUI의 '서버 종료' 버튼\n")

    if not args.no_browser:
        try:
            webbrowser.get("firefox").open(url)
        except Exception:
            try:
                webbrowser.open(url)
            except Exception:
                pass

    try:
        from server import _server as srv
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n\n👋 서버를 종료합니다.")
        from server import _server as srv
        if srv:
            srv.server_close()
        sys.exit(0)


if __name__ == "__main__":
    main()
