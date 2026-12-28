"""
RISE — Rapid Image Similarity Engine
Entrypoint for CLI, quick launchers, and WSGI servers.
"""

import socket
import sys
import threading
import time
import webbrowser

from rise import config, create_app

app = create_app()


def _is_port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def main():
    if _is_port_in_use(config.HOST, config.PORT):
        print(f"[ERROR] Port {config.PORT} on {config.HOST} is already in use.")
        print(f"Open http://localhost:{config.PORT} if the server is already running, or set PORT=<num>.")
        sys.exit(1)

    def open_browser():
        time.sleep(1.0)
        webbrowser.open(f"http://localhost:{config.PORT}")

    threading.Thread(target=open_browser, daemon=True).start()
    print("=" * 60)
    print(f"  RISE — Rapid Image Similarity Engine -> http://localhost:{config.PORT}")
    print(f"  Cache directory                        -> {config.CACHE_DIR}")
    print("=" * 60)
    app.run(host=config.HOST, port=config.PORT, debug=False, threaded=True)


if __name__ == "__main__":
    main()
