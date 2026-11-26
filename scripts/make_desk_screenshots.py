"""Regenerate README screenshots of OptionsLab Desk in docs/ (needs: pip install playwright, and Microsoft Edge).

Starts the Desk on a spare port with a throw-away paper account, opens each tab and saves PNGs.
Needs an internet connection: the option chain comes from Yahoo Finance.
"""
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from desk.app import build_app  # noqa: E402
from desk.state import Desk  # noqa: E402
from desktop import free_port, wait_until_up  # noqa: E402

DOCS = ROOT / "docs"
TABS = [("Market", "desk_market.png"), ("Volatility", "desk_volatility.png"),
        ("Trade", "desk_trade.png"), ("Positions", "desk_positions.png")]


def main():
    DOCS.mkdir(exist_ok=True)
    account = Path(tempfile.mkdtemp()) / "account.json"
    app = build_app(Desk(account))
    port = free_port(8611)
    url = f"http://127.0.0.1:{port}"
    threading.Thread(target=lambda: app.run(host="127.0.0.1", port=port, debug=False), daemon=True).start()
    if not wait_until_up(url):
        raise RuntimeError("desk did not start")
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")  # the Edge already on Windows
        page = browser.new_page(viewport={"width": 1560, "height": 980})
        page.goto(url)
        page.wait_for_timeout(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
        page.locator("#tour-close").click()  # close the first-run tour
        page.wait_for_timeout(500)

        def tab(label, name, before=None):
            page.get_by_text(label, exact=True).first.click()
            page.wait_for_timeout(3000)
            if before:
                before()
            page.screenshot(path=DOCS / name)
            print("saved", name)

        def build():  # a long ATM straddle with its payoff and Greeks
            page.get_by_role("button", name="Build", exact=True).click()
            page.wait_for_timeout(5000)

        def select_position():
            page.get_by_role("button", name="Open virtual position").click()
            page.wait_for_timeout(5000)
            page.get_by_text("Positions", exact=True).first.click()
            page.wait_for_timeout(2000)
            page.locator("#pos-select").click()
            page.locator("#pos-select .VirtualizedSelectOption, #pos-select [role=option]").first.click()
            page.keyboard.press("Escape")  # fold the dropdown back
            page.mouse.click(1500, 90)
            page.wait_for_timeout(5000)

        tab("Market", "desk_market.png")
        tab("Volatility", "desk_volatility.png")
        tab("Trade", "desk_trade.png", build)
        select_position()
        page.screenshot(path=DOCS / "desk_positions.png")
        print("saved desk_positions.png")
        browser.close()


if __name__ == "__main__":
    main()
