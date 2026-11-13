"""Regenerate README screenshots in docs/ (needs: pip install playwright, and Microsoft Edge).

Starts the app on a spare port, clicks through both tabs and saves PNGs.
"""
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
PORT = 8599
URL = f"http://localhost:{PORT}"


def wait_for_server(timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if urllib.request.urlopen(f"{URL}/_stcore/health", timeout=2).read() == b"ok":
                return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("streamlit did not start")


def choose(page, label, option):
    box = page.locator('[data-testid="stSelectbox"]').filter(has_text=label).first
    box.locator('[data-baseweb="select"]').click()
    page.get_by_role("option", name=option).click()
    page.wait_for_timeout(800)


def main():
    DOCS.mkdir(exist_ok=True)
    server = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app.py", "--server.headless", "true",
         "--server.port", str(PORT)], cwd=ROOT)
    try:
        wait_for_server()
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge")  # the Edge already on Windows
            page = browser.new_page(viewport={"width": 1500, "height": 1250})
            page.goto(URL)
            page.get_by_role("button", name="Run simulation").wait_for()

            choose(page, "Option", "Straddle (call + put)")
            page.get_by_role("spinbutton", name="Realized vol, %").fill("25")
            page.get_by_role("spinbutton", name="Realized vol, %").press("Enter")
            page.get_by_role("button", name="Run simulation").click()
            page.locator(".js-plotly-plot").nth(3).wait_for(timeout=120_000)
            page.wait_for_timeout(3000)
            page.screenshot(path=DOCS / "sim_histogram.png")

            page.get_by_role("tab", name="History").click()
            choose(page, "Position", "Short (sell)")
            choose(page, "Mode", "Rolling (reopen at expiry)")
            page.get_by_role("button", name="Run backtest").click()
            page.get_by_text("Total P&L").first.wait_for(timeout=120_000)
            page.wait_for_timeout(5000)
            page.screenshot(path=DOCS / "history_pnl.png")
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=20)


if __name__ == "__main__":
    main()
