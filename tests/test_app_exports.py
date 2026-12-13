"""HTML, JSON and PDF exports of an audit made in the local application.

The audit is real code against servers on this computer, so no website is visited and
nothing is counted against the daily limit.
"""

import json
import threading

import pytest

from audit_app.quota import Quota
from audit_app.server import AppServer
from audit_app.worker import audit
from live_scanner.fixture_network import find_openssl
from test_live_audit import SITES, PublicStandIn
from test_web_browser import assert_complete_pdf, pdf_text, squash
from web.build import build

playwright_api = pytest.importorskip("playwright.sync_api")
pytestmark = pytest.mark.skipif(not find_openssl(), reason="openssl not found")
KEY = "local-key-for-tests-only-123456"
MARGIN = dict.fromkeys(["top", "bottom", "left", "right"], "10mm")


@pytest.fixture(scope="module")
def exports(tmp_path_factory):
    folder = tmp_path_factory.mktemp("exports")
    with PublicStandIn(SITES) as network:
        result = audit("shop.example", network, settle_ms=2500)
    quota = Quota({"daily_limit": 5, "monthly_limit": 5}, folder)
    app = AppServer(0, build(folder / "site"), KEY, quota, audit=lambda url: result)
    threading.Thread(target=app.serve_forever, daemon=True).start()
    errors = []
    try:
        with playwright_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page()
            page.on("console", lambda m: m.type == "error" and errors.append(m.text))
            page.goto(f"http://127.0.0.1:{app.server_port}/#key={KEY}")
            page.locator("#url").fill("shop.example")
            page.locator("#run-live").click()
            page.locator("#download-report").wait_for()
            for button, name in (("#download-report", "report.html"), ("#download-json", "report.json")):
                with page.expect_download() as download:
                    page.locator(button).click()
                download.value.save_as(folder / name)
            # What "Print or save as PDF" produces; page.pdf() fires the same print events.
            page.pdf(path=folder / "app.pdf", format="A4", print_background=True)
            standalone = browser.new_page()
            standalone.goto((folder / "report.html").as_uri())
            standalone.pdf(path=folder / "report.pdf", format="A4", margin=MARGIN)
            browser.close()
    finally:
        app.shutdown()
        app.server_close()
    return folder, result, errors


def test_json_export_holds_the_audit(exports):
    folder, result, errors = exports
    saved = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    assert saved == result["report"] and saved["synthetic"] is False and saved["findings"]
    assert errors == []


def test_html_export_is_the_full_report(exports):
    folder, result, _ = exports
    saved = (folder / "report.html").read_text(encoding="utf-8")
    assert saved.replace("\r\n", "\n") == result["html"].replace("\r\n", "\n")
    for heading in ("Recommended actions", "Inventory", "Other hosts", "Consent signals", "Findings"):
        assert heading in saved
    assert "SYNTHETIC" not in saved


@pytest.mark.parametrize("name", ["app.pdf", "report.pdf"])
def test_pdf_exports_are_complete(exports, name):
    folder, result, _ = exports
    assert_complete_pdf(folder / name, result["report"])
    text = pdf_text((folder / name).read_bytes())
    for row in result["report"]["third_party_hosts"]:
        assert squash(row["host"]) in text
    # Read without squash(), which would remove the very headers being checked.
    printed = "".join(pdf_text((folder / name).read_bytes()).split())
    assert "SYNTHETIC" not in printed
    assert "One-visitobservation" in printed
