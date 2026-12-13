"""WEB-002: dashboard content is derived from engine output and makes no new claims."""

import json
import re
from html import unescape
from pathlib import Path

import pytest

from web.build import build
from web.scenarios import SCENARIOS

WEB = Path(__file__).resolve().parent.parent / "web"
IDS = [scenario["id"] for scenario in SCENARIOS]


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return build(tmp_path_factory.mktemp("dist"))


def load(site, name):
    return json.loads((site / "data" / f"{name}.json").read_text(encoding="utf-8"))


def both(site, scenario_id):
    return load(site, scenario_id), load(site, f"{scenario_id}-advisory")


def page_text(site, name):
    html = (site / name).read_text(encoding="utf-8")
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", html)))


def referenced_findings(advisory):
    found = [i for item in advisory["actions"]["items"] for i in item["findings"]]
    found += [item["finding"] for item in advisory["impacts"]["items"]]
    found += [i for item in advisory["opportunities"] for i in item["findings"]]
    return found


@pytest.mark.parametrize("scenario_id", IDS)
def test_every_derived_item_links_to_a_real_finding(site, scenario_id):
    report, advisory = both(site, scenario_id)
    known = {f["identifier"] for f in report["findings"]}
    assert set(referenced_findings(advisory)) <= known
    for item in advisory["opportunities"]:
        assert item["findings"]


@pytest.mark.parametrize("scenario_id", IDS)
def test_metrics_are_counts_of_engine_output(site, scenario_id):
    report, advisory = both(site, scenario_id)
    values = [m["value"] for m in advisory["metrics"]]
    issues = [f for f in report["findings"] if f["status"] == "Potential issue"]
    running = {r["platform_key"] for r in report["inventory"] if r["state"] in ("Loaded", "Attempted, blocked")}
    unchecked = {r["platform_key"] for r in report["inventory"] if r["state"] == "Could not check"}
    assert values == [
        len(issues),
        sum(f["severity"] == "High" for f in issues),
        len(running),
        len(unchecked),
        sum(f["status"] == "Observation" for f in report["findings"]),
        len(report["coverage"]["blocked_requests"]),
    ]
    assert not any("score" in m["label"].lower() for m in advisory["metrics"])


@pytest.mark.parametrize("scenario_id", IDS)
def test_only_potential_issues_are_marked_verify_first(site, scenario_id):
    report, advisory = both(site, scenario_id)
    status = {f["identifier"]: f["status"] for f in report["findings"]}
    first = [a for a in advisory["actions"]["items"] if a["priority"] == "Verify first"]
    assert [a["findings"][0] for a in first] == [i for i, s in status.items() if s == "Potential issue"]
    for item in advisory["actions"]["items"]:
        if item["priority"] == "Optional check":
            assert item["then"] == ""


@pytest.mark.parametrize("scenario_id", IDS)
def test_impacts_are_hedged_and_have_no_figures(site, scenario_id):
    report, advisory = both(site, scenario_id)
    rules = {f["identifier"]: (f["rule_id"], f["status"]) for f in report["findings"]}
    for item in advisory["impacts"]["items"]:
        rule_id, status = rules[item["finding"]]
        assert rule_id == "DUP-001" or status == "Could not check"
        for area in item["areas"]:
            assert " may " in area["text"]
            assert not re.search(r"[0-9%$]", area["text"])


def test_double_counted_purchase_covers_the_four_business_areas(site):
    _, advisory = both(site, "online-shop")
    areas = [a["area"] for a in advisory["impacts"]["items"][0]["areas"]]
    assert areas == ["Measurement accuracy", "Revenue reporting", "Attribution", "Media optimization"]


@pytest.mark.parametrize("scenario_id", ["tidy-site", "consent-banner"])
def test_clean_result_says_no_action_without_calling_it_correct(site, scenario_id):
    _, advisory = both(site, scenario_id)
    assert advisory["actions"]["items"] == []
    assert advisory["actions"]["statement"].startswith("No action is indicated by what was observed.")
    assert "does not show the setup is correct" in advisory["actions"]["statement"]
    assert "not evidence that measurement is accurate" in advisory["impacts"]["statement"]


def test_partial_scan_asks_to_complete_the_checks(site):
    _, advisory = both(site, "partial-scan")
    assert advisory["actions"]["statement"] == ""
    assert [a["priority"] for a in advisory["actions"]["items"]] == ["Complete the picture"]


def test_headline_and_replay_wording(site):
    headline = "MarTech Audit Studio — From Marketing Technology Signals to Actionable Business Intelligence."
    assert headline in page_text(site, "index.html")
    index = page_text(site, "index.html")
    assert "Run Demo Audit" in index and "Nothing is scanned" in index
    assert "not confirmed needs" in index
    script = (site / "js" / "app.js").read_text(encoding="utf-8")
    assert "prefers-reduced-motion: reduce" in script and "Nothing is being scanned" in script


def test_behind_the_build_shows_names_and_tiers_only(site):
    page = (site / "behind.html").read_text(encoding="utf-8")
    definitions = list((WEB.parent / ".claude" / "agents").glob("*.md"))
    assert len(definitions) == 21
    assert page.count('<th scope="row">') == 21
    assert page.count("Has done work") == 5 and page.count("Available, not used") == 16
    for name in ["martech-domain-expert", "product-architect", "security-reviewer", "qa-reviewer", "cli-developer"]:
        assert f'<tr class="used"><th scope="row">{name}</th>' in page
    text = page_text(site, "behind.html")
    for fact in [
        "Live website scanning is disabled", "Some network routes are untested",
        "Several detection patterns are assumed", "An AI assistant coordinates the specialists",
    ]:
        assert fact in text
    # No line of prose from any agent definition may appear.
    for definition in definitions:
        body = definition.read_text(encoding="utf-8").split("---", 2)[2]
        for line in body.splitlines():
            if len(line.strip()) > 40:
                assert line.strip() not in page


def test_no_local_paths_or_internal_reports_are_published(site):
    for path in site.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert not re.search(r"[A-Za-z]:\\\\?Users|/Users/|docs/reviews|\.claude", text), path.name


def test_no_gendered_pronouns_on_the_pages(site):
    for name in ["index.html", "method.html", "behind.html"]:
        assert not re.search(r"\b(he|she|his|her|hers|him)\b", page_text(site, name), re.IGNORECASE)


def test_print_stylesheet_prints_everything(site):
    css = (site / "styles.css").read_text(encoding="utf-8")
    printed = css[css.index("@media print"):]
    for rule in [".finding[hidden]", "details::details-content", "#audit", ".no-print"]:
        assert rule in printed
    assert "SYNTHETIC DATA" in css
    assert "beforeprint" in (site / "js" / "print.js").read_text(encoding="utf-8")
