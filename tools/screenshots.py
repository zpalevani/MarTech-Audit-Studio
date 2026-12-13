"""Take the README screenshots from the built website.

Run from the project folder, after `python web/build.py`:
    .venv\\Scripts\\python.exe tools\\screenshots.py
"""
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from audit_app.quota import Quota, load_config  # noqa: E402
from audit_app.server import AppServer  # noqa: E402
SITE = PROJECT / "web" / "dist"
TARGET = PROJECT / "docs" / "screenshots"
FAKE_ORIGIN = "http://site.invalid/"


def serve_from_disk(route):
    """Answer the browser from the built files, so no server or network is needed."""
    name = route.request.url.removeprefix(FAKE_ORIGIN).split("#")[0].split("?")[0]
    path = SITE / (name or "index.html")
    if path.is_file():
        route.fulfill(path=path)
    else:
        route.abort()


def main():
    TARGET.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()

        def open_page(width, height, address, scheme="light"):
            page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=scheme,
                                    reduced_motion="reduce")
            page.route("**/*", serve_from_disk)
            page.goto(FAKE_ORIGIN + address)
            return page

        for scheme in ("light", "dark"):
            page = open_page(1440, 900, "index.html", scheme)
            page.locator("#priority li").first.wait_for(timeout=30000)
            page.screenshot(path=TARGET / f"overview-{scheme}.png")

            page.get_by_role("navigation").get_by_role("link", name="Measurement Quality").click()
            page.wait_for_timeout(700)
            page.screenshot(path=TARGET / f"measurement-quality-{scheme}.png")

        page = open_page(390, 844, "index.html")
        page.locator("#priority li").first.wait_for(timeout=30000)
        page.screenshot(path=TARGET / "phone-overview.png")

        # The local application's start screen. No website is analyzed.
        with AppServer(0, SITE, None, Quota(load_config())) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            page = browser.new_page(viewport={"width": 1440, "height": 760}, reduced_motion="reduce")
            page.goto(f"http://127.0.0.1:{server.server_port}/#key={server.access_key}")
            page.locator("#live-form").wait_for(timeout=30000)
            page.screenshot(path=TARGET / "local-app.png")
            server.shutdown()

        browser.close()
    print("Saved screenshots to docs/screenshots")


if __name__ == "__main__":
    main()
