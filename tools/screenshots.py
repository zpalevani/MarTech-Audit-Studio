"""Take the README screenshots from the built website.

Run from the project folder, after `python web/build.py`:
    .venv\\Scripts\\python.exe tools\\screenshots.py
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

PROJECT = Path(__file__).resolve().parent.parent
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

        def open_page(width, height, address):
            page = browser.new_page(viewport={"width": width, "height": height})
            page.route("**/*", serve_from_disk)
            page.goto(FAKE_ORIGIN + address)
            return page

        page = open_page(1280, 800, "index.html")
        page.screenshot(path=TARGET / "landing.png")
        page.get_by_role("button", name="Run Demo Audit").click()
        heading = page.get_by_role("heading", name="Executive summary")
        heading.wait_for(timeout=30000)
        heading.evaluate("element => element.scrollIntoView()")
        page.screenshot(path=TARGET / "executive-summary.png")

        page = open_page(1280, 800, "reports/online-shop.html")
        page.get_by_role("heading", name="Inventory").evaluate("element => element.scrollIntoView()")
        page.screenshot(path=TARGET / "report-inventory.png")

        page = open_page(390, 844, "reports/online-shop.html")
        page.get_by_role("heading", name="Inventory").evaluate("element => element.scrollIntoView()")
        page.screenshot(path=TARGET / "report-phone.png")
        browser.close()
    print("Saved screenshots to docs/screenshots")


if __name__ == "__main__":
    main()
