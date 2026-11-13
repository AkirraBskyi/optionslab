"""Start OptionsLab Desk in its own window (falls back to the browser).

    python desktop.py            # desktop window
    python desktop.py --browser  # open in the default browser instead
"""
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from desk.app import build_app
from desk.state import Desk

ROOT = Path(__file__).resolve().parent
ACCOUNT_PATH = ROOT / "data" / "desk" / "account.json"


def free_port(preferred=8601):
    for port in (preferred, 0):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("no free port")


def wait_until_up(url, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url, timeout=2).read(1)
            return True
        except OSError:
            time.sleep(0.2)
    return False


def main():
    ACCOUNT_PATH.parent.mkdir(parents=True, exist_ok=True)
    app = build_app(Desk(ACCOUNT_PATH))
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    server = threading.Thread(target=lambda: app.run(host="127.0.0.1", port=port, debug=False), daemon=True)
    server.start()
    if not wait_until_up(url):
        print("The app did not start.")
        return 1

    if "--browser" not in sys.argv:
        try:
            import webview
            webview.create_window("OptionsLab Desk", url, width=1560, height=980, min_size=(1100, 700),
                                  background_color="#0f141b")
            webview.start()
            return 0
        except Exception as exc:  # no pywebview / no WebView2 runtime
            print(f"Desktop window is unavailable ({exc}); opening the browser instead.")
    webbrowser.open(url)
    print(f"OptionsLab Desk is running at {url}. Close this window to stop it.")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
