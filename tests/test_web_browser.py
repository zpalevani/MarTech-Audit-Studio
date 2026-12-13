"""WEB-003: the built demo site works in a real browser, under its own security headers.

The site is built into a temporary folder and served on 127.0.0.1 only. PDFs and
screenshots are kept only when RELEASE_ARTIFACTS names a folder.
"""

import json
import os
import re
import threading
import unicodedata
import zlib
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from web.build import build
from web.scenarios import SCENARIOS

IDS = [scenario["id"] for scenario in SCENARIOS]
NAMES = {scenario["id"]: scenario["name"] for scenario in SCENARIOS}
PAGES = ["index.html", "method.html", "behind.html"]
WIDTHS = [390, 768, 1280]
SEVERITIES = ["High", "Medium", "Low", "Informational"]
PRINT_HEADERS = [
    "SYNTHETIC DATA - demonstration report, not about any real website",
    "SYNTHETIC DATA - not about any real website",
]


def read_headers(site):
    lines = (site / "_headers").read_text(encoding="utf-8").splitlines()[1:]
    return [tuple(part.strip() for part in line.split(":", 1)) for line in lines if ":" in line]


class SiteHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, headers_to_add, **kwargs):
        self.headers_to_add = headers_to_add
        super().__init__(*args, **kwargs)

    def end_headers(self):
        for name, value in self.headers_to_add:
            self.send_header(name, value)
        super().end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return build(tmp_path_factory.mktemp("dist"))


@pytest.fixture(scope="module")
def base(site):
    handler = partial(SiteHandler, directory=str(site), headers_to_add=read_headers(site))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch()
        yield instance
        instance.close()


@pytest.fixture
def open_page(browser, base):
    """Open pages that record every problem; the test fails if there was any."""
    contexts = []
    problems = []

    def guard(route):
        if route.request.url.startswith(base):
            route.continue_()
        else:
            problems.append(f"request left the local server: {route.request.url}")
            route.abort()

    def watch(page):
        page.on("console", lambda m: m.type in ("error", "warning") and problems.append(f"console: {m.text}"))
        page.on("pageerror", lambda error: problems.append(f"page error: {error}"))
        page.on("response", lambda r: r.status >= 400 and problems.append(f"{r.status}: {r.url}"))

    def opener(path="index.html", width=1280, scheme="light", motion="reduce", **options):
        context = browser.new_context(
            viewport={"width": width, "height": 900}, color_scheme=scheme, reduced_motion=motion,
            **options,
        )
        contexts.append(context)
        context.route("**/*", guard)
        context.add_init_script(
            "document.addEventListener('securitypolicyviolation', (e) => "
            "console.error(`CSP violation: ${e.violatedDirective} ${e.blockedURI}`));"
        )
        context.on("page", watch)
        page = context.new_page()
        page.goto(base + path)
        return page

    yield opener
    for context in contexts:
        context.close()
    assert not problems, "\n".join(problems)


@pytest.fixture
def artifacts(tmp_path):
    folder = Path(os.environ.get("RELEASE_ARTIFACTS") or tmp_path)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def load(site, name):
    return json.loads((site / "data" / f"{name}.json").read_text(encoding="utf-8"))


def run_demo(page, scenario_id):
    page.get_by_role("radio", name=NAMES[scenario_id]).check()
    page.get_by_role("button", name="Analyze Demo Site").click()
    expect(page.locator("#report")).to_be_visible()


def visible_finding_ids(page):
    return page.locator("#findings article:visible").evaluate_all(
        "cards => cards.map((card) => card.id.replace('finding-', ''))"
    )


def texts(page, selector):
    """Text as written, including inside collapsed sections."""
    return page.locator(selector).evaluate_all("nodes => nodes.map((n) => n.textContent)")


@pytest.mark.parametrize("scenario_id", IDS)
def test_run_demo_shows_the_scenario_data(open_page, site, scenario_id):
    report, advisory = load(site, scenario_id), load(site, f"{scenario_id}-advisory")
    page = open_page()
    run_demo(page, scenario_id)

    expect(page.locator("#status")).to_have_text(f"Showing the precomputed result for: {NAMES[scenario_id]}.")
    expect(page.locator("#headline")).to_have_text(report["summary"]["headline"])
    expect(page.locator("#data-notice")).to_have_text(report["data_notice"])
    status = report["coverage"]["scan_status"]
    expect(page.locator("#scan-status")).to_contain_text(f"Scan status: {status.capitalize()}")
    assert texts(page, "#key-limitations li") == report["coverage"]["key_limitations"]
    assert texts(page, "#metrics .metric-value") == [str(m["value"]) for m in advisory["metrics"]]
    assert texts(page, "#metrics .metric-label") == [m["label"] for m in advisory["metrics"]]

    assert texts(page, "#action-plan h3") == [a["title"] for a in advisory["actions"]["items"]]
    assert texts(page, "#impacts h3") == [i["title"] for i in advisory["impacts"]["items"]]
    assert texts(page, "#opportunities h3") == [o["title"] for o in advisory["opportunities"]]
    for selector, statement in [
        ("#action-statement", advisory["actions"]["statement"]),
        ("#impact-statement", advisory["impacts"]["statement"]),
    ]:
        if statement:
            expect(page.locator(selector)).to_have_text(statement)
        else:
            expect(page.locator(selector)).to_be_hidden()

    assert texts(page, "#inventory th") == [row["platform"] for row in report["inventory"]]
    for item, row in zip(texts(page, "#inventory tr"), report["inventory"]):
        assert row["state"] in item and (row["public_id"] or "not visible") in item

    assert visible_finding_ids(page) == [f["identifier"] for f in report["findings"]]
    assert texts(page, "#findings h3") == [f["title"] for f in report["findings"]]
    for badges, finding in zip(texts(page, "#findings .badges"), report["findings"]):
        for value in (finding["status"], finding["severity"], finding["confidence"], finding["category"]):
            assert value in badges

    assert texts(page, "#limitations li") == report["coverage"]["limitations"]
    blocked = report["coverage"]["blocked_requests"]
    assert page.locator("#blocked tr").count() == (len(blocked) + 1 if blocked else 0)
    consent = " ".join(texts(page, "#consent li"))
    assert "gcs" in consent and "IAB TCF" in consent
    for value in report["consent"]["gcs"] or []:
        assert value in consent


def test_replay_with_motion_and_changing_scenario_hides_the_old_result(open_page):
    page = open_page(motion="no-preference")
    page.get_by_role("button", name="Analyze Demo Site").click()
    expect(page.get_by_role("button", name="Analyze Demo Site")).to_be_disabled()
    expect(page.locator("#report")).to_be_visible()
    expect(page.locator("#replay li")).to_have_count(4)
    page.get_by_role("radio", name=NAMES["tidy-site"]).check()
    expect(page.locator("#report")).to_be_hidden()


@pytest.mark.parametrize("scenario_id", IDS)
def test_severity_and_platform_filters(open_page, site, scenario_id):
    findings = load(site, scenario_id)["findings"]
    page = open_page()
    run_demo(page, scenario_id)

    def options(selector):
        return page.locator(f"{selector} option").evaluate_all("nodes => nodes.map((n) => n.value)")

    severities = options("#severity-filter")
    platforms = options("#platform-filter")
    assert severities == [""] + [s for s in SEVERITIES if any(f["severity"] == s for f in findings)]
    assert set(platforms) == {""} | {f["platform_key"] or "general" for f in findings}

    for severity in severities:
        for platform in platforms:
            page.select_option("#severity-filter", severity)
            page.select_option("#platform-filter", platform)
            expected = [
                f["identifier"] for f in findings
                if severity in ("", f["severity"]) and platform in ("", f["platform_key"] or "general")
            ]
            assert visible_finding_ids(page) == expected, (severity, platform)
            expect(page.locator("#finding-count")).to_have_text(
                f"Showing {len(expected)} of {len(findings)} findings."
            )


def test_finding_links_clear_filters_and_focus_the_finding(open_page, site):
    page = open_page()
    run_demo(page, "online-shop")
    target = load(site, "online-shop-advisory")["actions"]["items"][0]["findings"][0]
    page.select_option("#severity-filter", "Informational")
    expect(page.locator(f"#finding-{target}")).to_be_hidden()
    page.locator("#action-plan a").first.click()
    expect(page.locator(f"#finding-{target}")).to_be_visible()
    expect(page.locator(f"#finding-{target}")).to_be_focused()
    expect(page.locator("#severity-filter")).to_have_value("")


def test_evidence_expands_and_collapses(open_page, site):
    report = load(site, "online-shop")
    page = open_page()
    run_demo(page, "online-shop")
    for finding in report["findings"]:
        card = page.locator(f"#finding-{finding['identifier']}")
        details = card.locator("details")
        starts_open = finding["status"] == "Potential issue"
        assert details.evaluate("d => d.open") is starts_open
        if not starts_open:
            expect(card.locator("dl")).to_be_hidden()
            card.locator("summary").click()
        expect(card.locator("dl")).to_be_visible()
        for reference in finding["evidence"]:
            expect(card.locator("dl")).to_contain_text(report["evidence_labels"].get(reference, reference))
        card.locator("summary").click()
        expect(card.locator("dl")).to_be_hidden()
    for panel in page.locator("details.panel").all():
        panel.locator("summary").press("Enter")
        assert panel.evaluate("d => d.open")


def test_navigation_between_the_three_pages(open_page, base):
    page = open_page()
    targets = {
        "Overview": "index.html#overview",
        "Methodology": "method.html",
        "Zara's Dev Crew": "behind.html",
    }
    for start in PAGES:
        for label, address in targets.items():
            page.goto(base + start)
            page.get_by_role("navigation").get_by_role("link", name=label).click()
            expect(page).to_have_url(base + address)
            expect(page.locator("nav a[aria-current=page]")).to_have_text(label)
            expect(page.locator("h1")).to_be_visible()


@pytest.mark.parametrize("label,section", [
    ("Technology Inventory", "technology"), ("Measurement Quality", "quality"),
    ("Consent Signals", "consent-signals"), ("Action Plan", "plan"), ("Reports", "reports"),
])
def test_sidebar_goes_to_each_section(open_page, base, label, section):
    for start in ["index.html", "method.html"]:
        page = open_page(start)
        page.get_by_role("navigation").get_by_role("link", name=label).click()
        expect(page.locator(f"#{section}")).to_be_in_viewport()


def test_sidebar_collapses_on_desktop_and_opens_on_a_phone(open_page, base):
    page = open_page()
    page.get_by_role("button", name="Menu").click()
    expect(page.locator("#sidebar")).to_be_hidden()
    assert page.locator("main").evaluate("m => m.clientWidth") >= 1280 * 0.93
    page.goto(base + "method.html")
    expect(page.locator("#sidebar")).to_be_hidden()

    phone = open_page(width=390)
    expect(phone.locator("#sidebar")).to_be_hidden()
    phone.get_by_role("button", name="Menu").click()
    phone.get_by_role("link", name="Measurement Quality").click()
    expect(phone.locator("#sidebar")).to_be_hidden()


@pytest.mark.parametrize("name", PAGES)
def test_each_page_has_a_tab_icon(open_page, base, name):
    # Without one, a real browser asks for /favicon.ico and logs a 404. The test
    # browser never asks, so the link is checked directly.
    page = open_page(name)
    href = page.locator("link[rel=icon]").get_attribute("href")
    assert page.request.get(base + href).status == 200


def assert_focus_visible(page):
    focus = page.evaluate(
        """() => {
          const node = document.activeElement;
          const style = getComputedStyle(node);
          const box = node.getBoundingClientRect();
          return {
            what: node.outerHTML.slice(0, 80), style: style.outlineStyle,
            width: parseFloat(style.outlineWidth),
            onScreen: box.width > 0 && box.right > 0 && box.bottom > 0 &&
              box.left < innerWidth && box.top < innerHeight,
          };
        }"""
    )
    assert focus["style"] != "none" and focus["width"] >= 2 and focus["onScreen"], focus


def tab_to(page, selector, limit=120):
    for _ in range(limit):
        page.keyboard.press("Tab")
        if page.evaluate("s => document.activeElement.matches(s)", selector):
            assert_focus_visible(page)
            return
    raise AssertionError(f"Tab never reached {selector}")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_keyboard_operation_and_visible_focus(open_page, scheme):
    page = open_page(scheme=scheme)
    expect(page.locator("#run")).to_be_enabled()
    for selector in [".skip-link", "#sidebar-toggle", "#theme-toggle", "nav a[href='#overview']",
                     "nav a[href='method.html']", "nav a[href='behind.html']", "input[name=scenario]"]:
        tab_to(page, selector)
    page.keyboard.press("ArrowRight")
    expect(page.get_by_role("radio", name=NAMES["tidy-site"])).to_be_checked()
    assert_focus_visible(page)
    page.keyboard.press("ArrowLeft")
    tab_to(page, "#run")
    page.keyboard.press("Enter")
    expect(page.locator("#summary-title")).to_be_focused()
    assert_focus_visible(page)

    for selector in ["#priority a", "#severity-filter"]:
        tab_to(page, selector)
    page.keyboard.press("ArrowDown")
    expect(page.locator("#finding-count")).not_to_have_text(re.compile(r"Showing (\d+) of \1 findings"))
    tab_to(page, "#platform-filter")
    tab_to(page, "#findings summary")
    was_open = page.evaluate("document.activeElement.parentElement.open")
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.parentElement.open") is not was_open
    for selector in ["#action-plan a", "#opportunities summary", "#print", "#open-report",
                     "#download-report", "#download-json", "details.panel summary"]:
        tab_to(page, selector)


@pytest.mark.parametrize("name", ["method.html", "behind.html"])
def test_keyboard_on_the_other_pages(open_page, base, name):
    page = open_page(name)
    for selector in [".skip-link", "#sidebar-toggle", "#theme-toggle", "nav a[href='index.html#overview']",
                     "nav a[href='method.html']", "nav a[href='behind.html']"]:
        tab_to(page, selector)
    if name == "behind.html":
        tab_to(page, ".table-scroll")
    page.goto(base + name)
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(page).to_have_url(base + name + "#main")


@pytest.mark.parametrize("scenario_id", IDS)
def test_report_and_download_links_resolve(open_page, site, scenario_id):
    page = open_page(accept_downloads=True)
    run_demo(page, scenario_id)
    for selector, relative in [
        ("#download-report", f"reports/{scenario_id}.html"),
        ("#download-json", f"data/{scenario_id}.json"),
    ]:
        with page.expect_download() as download:
            page.click(selector)
        assert download.value.suggested_filename == Path(relative).name
        assert Path(download.value.path()).read_bytes() == (site / relative).read_bytes()
    page.click("#open-report")
    expect(page.locator("h1")).to_have_text("MarTech analysis report")
    # The report's own style block must survive the site's security header.
    assert page.locator(".notice").evaluate("n => getComputedStyle(n).backgroundColor") == "rgb(255, 243, 205)"


def test_report_links_work_without_javascript(open_page, base):
    page = open_page(java_script_enabled=False)
    links = page.locator("noscript a")
    hrefs = [links.nth(i).get_attribute("href") for i in range(links.count())]
    assert sorted(hrefs) == sorted(f"reports/{scenario_id}.html" for scenario_id in IDS)
    for href in hrefs:
        assert page.goto(base + href).status == 200


def assert_no_sideways_scroll(page, what):
    extra = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert extra <= 0, f"{what}: {extra}px wider than the window"


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", WIDTHS)
def test_no_horizontal_overflow(open_page, base, artifacts, width, scheme):
    page = open_page(width=width, scheme=scheme)
    keep = bool(os.environ.get("RELEASE_ARTIFACTS"))
    for scenario_id in IDS:
        run_demo(page, scenario_id)
        assert_no_sideways_scroll(page, f"{scenario_id} collapsed")
        page.evaluate("document.querySelectorAll('details').forEach((d) => (d.open = true))")
        assert_no_sideways_scroll(page, f"{scenario_id} expanded")
        if keep and scenario_id == "online-shop":
            page.screenshot(path=artifacts / f"audit-{width}-{scheme}.png", full_page=True)
    others = ["method.html", "behind.html"] + [f"reports/{scenario_id}.html" for scenario_id in IDS]
    for name in others:
        page.goto(base + name)
        page.evaluate("document.querySelectorAll('details').forEach((d) => (d.open = true))")
        assert_no_sideways_scroll(page, name)


def pdf_text(data):
    """Read the text back out of a Chromium PDF, using only the standard library."""
    objects = {int(n): body for n, body in re.findall(rb"(?m)^(\d+) 0 obj\b(.*?)\bendobj", data, re.DOTALL)}

    def stream(number):
        body = objects[number]
        raw = body[body.index(b"stream") + 6:body.rindex(b"endstream")].lstrip(b"\r\n")
        return zlib.decompressobj().decompress(raw) if b"FlateDecode" in body else raw

    def characters(number):
        """The table that turns a font's internal glyph numbers back into letters."""
        cmap = stream(number).decode("latin-1")
        table = {}

        def decode(value):
            return bytes.fromhex(value).decode("utf-16-be", "replace")

        for block in re.findall(r"beginbfchar(.*?)endbfchar", cmap, re.DOTALL):
            for glyph, value in re.findall(r"<(\w+)>\s*<(\w+)>", block):
                table[int(glyph, 16)] = decode(value)
        for block in re.findall(r"beginbfrange(.*?)endbfrange", cmap, re.DOTALL):
            for low, high, value in re.findall(r"<(\w+)>\s*<(\w+)>\s*<(\w+)>", block):
                for offset in range(int(high, 16) - int(low, 16) + 1):
                    table[int(low, 16) + offset] = chr(int(value, 16) + offset)
        return table

    fonts = {}
    for body in objects.values():
        for name, number in re.findall(rb"/(F\d+) (\d+) 0 R", body):
            to_unicode = re.search(rb"/ToUnicode (\d+) 0 R", objects[int(number)])
            if to_unicode:
                fonts[name] = characters(int(to_unicode.group(1)))

    pieces = []
    for number, body in objects.items():
        if b"stream" not in body or b"/Subtype /Image" in body or b"/Length1" in body:
            continue
        content = stream(number)
        if b"BT" not in content:
            continue
        table = {}
        for font, shown in re.findall(rb"/(F\d+) [\d.]+ Tf|<([0-9A-Fa-f]+)>", content):
            if font:
                table = fonts.get(font, {})
            else:
                glyphs = shown.decode()
                pieces += [table.get(int(glyphs[i:i + 4], 16), "") for i in range(0, len(glyphs), 4)]
    return squash("".join(pieces))


def squash(text):
    """Compare without spacing, because a PDF breaks lines and pages anywhere."""
    text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).replace("\x00", "")
    for header in PRINT_HEADERS:
        text = text.replace(re.sub(r"\s+", "", header), "")
    return text


def page_count(data):
    return len(re.findall(rb"/Type\s*/Page\b", data))


def expected_in_print(report):
    wanted = [report["data_notice"], report["summary"]["headline"]]
    wanted += report["coverage"]["key_limitations"] + report["coverage"]["limitations"]
    for finding in report["findings"]:
        wanted += [finding[key] for key in (
            "title", "observed", "business_impact", "validation_requirements", "remediation",
            "detection_method", "limitations", "identifier",
        ) if finding[key]]
        wanted += [report["evidence_labels"].get(ref, ref) for ref in finding["evidence"]]
    for item in report["coverage"]["blocked_requests"] or []:
        wanted += [item["host"], item["path"]]
    return wanted


def assert_complete_pdf(path, report):
    data = path.read_bytes()
    assert data.startswith(b"%PDF") and page_count(data) >= 2
    text = pdf_text(data)
    missing = [line for line in expected_in_print(report) if squash(line) not in text]
    assert not missing, f"{path.name} is missing {len(missing)}: {missing[:5]}"


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("scenario_id", IDS)
def test_audit_view_prints_everything_even_when_filtered(open_page, site, artifacts, scenario_id, scheme):
    report = load(site, scenario_id)
    page = open_page(scheme=scheme)
    run_demo(page, scenario_id)
    # Worst case for printing: everything collapsed and as much as possible filtered out.
    page.evaluate("document.querySelectorAll('details').forEach((d) => (d.open = false))")
    page.locator("#severity-filter").select_option(index=1)
    page.locator("#platform-filter").select_option(index=1)
    shown = visible_finding_ids(page)

    path = artifacts / f"audit-{scenario_id}-{scheme}.pdf"
    page.pdf(path=path, format="A4", print_background=True)
    assert_complete_pdf(path, report)
    assert squash("Analyze a website") not in pdf_text(path.read_bytes())
    # Printing leaves the screen as it was.
    assert visible_finding_ids(page) == shown
    assert page.locator("#report details[open]").count() == 0


def test_printed_page_is_light_and_nothing_is_cut_off(open_page):
    # 186mm of printable width on A4 is about 700 pixels.
    page = open_page(width=700, scheme="dark")
    run_demo(page, "online-shop")
    page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
    page.emulate_media(media="print", color_scheme="dark")
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(255, 255, 255)"
    assert page.evaluate("getComputedStyle(document.body).color") == "rgb(0, 0, 0)"
    assert_no_sideways_scroll(page, "print view")
    for box in page.locator(".table-scroll").all():
        assert box.evaluate("b => b.scrollWidth <= b.clientWidth"), "a table is cut off in print"


@pytest.mark.parametrize("scenario_id", IDS)
def test_standalone_report_prints_everything(open_page, site, artifacts, scenario_id):
    page = open_page(f"reports/{scenario_id}.html")
    path = artifacts / f"report-{scenario_id}.pdf"
    # A browser's print dialog adds page margins by default; page.pdf() adds none, and
    # without them the report's page header lands on top of its text.
    margin = dict.fromkeys(["top", "bottom", "left", "right"], "10mm")
    page.pdf(path=path, format="A4", print_background=True, margin=margin)
    assert_complete_pdf(path, load(site, scenario_id))


def theme_of(page):
    return page.evaluate("document.documentElement.dataset.theme")


def background(page):
    return page.evaluate("getComputedStyle(document.body).backgroundColor")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_theme_follows_the_system_then_remembers_the_choice(open_page, base, scheme):
    other = "dark" if scheme == "light" else "light"
    page = open_page(scheme=scheme)
    assert theme_of(page) == scheme
    before = background(page)

    page.get_by_role("button", name=f"Switch to {other} mode").click()
    assert theme_of(page) == other and background(page) != before
    for name in PAGES:
        page.goto(base + name)
        assert theme_of(page) == other, name
    expect(page.get_by_role("button", name=f"Switch to {scheme} mode")).to_be_visible()


def test_full_report_opens_in_the_chosen_theme(open_page):
    page = open_page(scheme="light")
    page.get_by_role("button", name="Switch to dark mode").click()
    run_demo(page, "online-shop")
    page.click("#open-report")
    expect(page.locator("h1")).to_have_text("MarTech analysis report")
    assert background(page) == "rgb(16, 17, 19)"


@pytest.mark.parametrize("width", [1280, 1920])
def test_findings_to_check_are_visible_without_scrolling(open_page, width):
    page = open_page(width=width)
    expect(page.locator("#priority a").first).to_be_in_viewport()
