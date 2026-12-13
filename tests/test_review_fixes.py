"""PROD-001 revision 1: one test per review finding (SEC and QA reports)."""

import json
import re
from html import unescape

import pytest

from audit_studio import cli, retention, sanitize
from fixtures import IDS, code, hit, library, observation, request

PAIR_OF_CALLS = (1, 2)


def all_output(result):
    return "".join(f.read_text(encoding="utf-8") for f in result.folder.iterdir())


def visible_text(html):
    """What a reader sees: tags, styles and attributes removed."""
    html = re.sub(r"<style>.*?</style>", " ", html, flags=re.DOTALL)
    return unescape(re.sub(r"<[^>]+>", " ", html))


def duplicates_of(result):
    return [(f["rule_id"], f["status"], f["severity"]) for f in result.findings("DUP")]


# SEC 1 and QA M1
@pytest.mark.parametrize("label", ["jane_smith", "Jane_Doe", "sessionSECRET99", "abcDEF123label"])
def test_google_ads_labels_are_never_saved(analyze, label):
    result = analyze(observation(requests=[hit("google_ads", event=label)]))
    assert label.lower() not in all_output(result).lower()
    assert result.report["inventory"][2]["events"] == ["conversion label 1"]


# SEC 2
@pytest.mark.parametrize(
    "name, value",
    [("gcd", "11Jane-Doe-221-Baker-St"), ("gcd", "11janedoe1"), ("gcs", "G1Jane"), ("gcs", "G1-Doe")],
)
def test_free_text_in_consent_parameters_is_dropped(analyze, name, value):
    result = analyze(observation(requests=[hit("meta", extra={name: value})]))
    assert value not in all_output(result)


def test_well_formed_consent_parameters_are_kept(analyze):
    result = analyze(observation(requests=[hit("ga4", extra={"gcs": "G1--", "gcd": "13r3r3r3r5"})]))
    assert result.report["consent"]["gcs"] == ["G1--"]
    assert result.report["consent"]["gcd"] == ["13r3r3r3r5"]
    assert any("gcs and gcd" in limit for limit in result.report["coverage"]["limitations"])


# SEC 5
def test_redacting_a_conversion_id_changes_only_the_id(analyze):
    url = "https://www.google.com/pagead/1p-conversion/1/?label=x"
    result = analyze(observation(requests=[request(url, outcome="blocked", call=1)]))
    assert result.evidence["requests"][0]["path"] == "/pagead/1p-conversion/{id}/"
    assert result.state("google_ads") == ["Attempted, blocked"]


# SEC 7
def test_nesting_too_deep_to_rewrite_does_not_crash(monkeypatch):
    def too_deep(*args, **kwargs):
        raise RecursionError

    monkeypatch.setattr(sanitize.json, "dumps", too_deep)
    assert sanitize.json_values('{"a": {"b": 1}}') is None


def test_deeply_nested_body_is_handled(analyze):
    body = '{"a":' * 5000 + "1" + "}" * 5000
    sent = hit("tiktok")
    sent["body"] = body
    assert analyze(observation(requests=[sent])).exit_code == cli.EXIT_COMPLETE


# SEC 8, RecursionError part
def test_deeply_nested_marker_does_not_stop_later_runs(analyze):
    folder = analyze(observation()).folder
    (folder / retention.MARKER_NAME).write_text("[" * 100000, encoding="utf-8")
    assert analyze(observation()).exit_code == cli.EXIT_COMPLETE


# QA M2
def test_unchecked_consent_says_not_checked(analyze):
    consent = {"status": "could_not_check", "gtag_commands": [], "tcf": {}}
    result = analyze(observation(consent=consent))
    text = visible_text(result.html)
    assert "Not checked" in text
    assert "none seen" not in text and "IAB TCF consent interface: No" not in text
    assert result.report["consent"]["tcf"] is None
    assert result.report["consent"]["gcs"] is None


def test_failed_scan_does_not_claim_nothing_was_blocked(analyze):
    result = analyze(observation(requests=[hit("ga4")], status="failed", reasons=["dns_error"]))
    text = visible_text(result.html)
    assert "No blocked requests were recorded" not in text
    assert "Blocked requests: not checked" in text
    assert "none seen" not in text


# QA M3
def test_code_mention_is_not_called_a_detected_tool(analyze):
    result = analyze(observation(page_code=[code("meta")]))
    finding = result.findings("INV")[0]
    assert "ID referenced in code; not seen running" in finding["title"]
    assert "present on the page" not in finding["business_impact"]
    assert "detected" not in finding["title"]


# QA M4
def cross_host_copies():
    label = "?label=abc"
    urls = [
        "https://www.googleadservices.com/pagead/conversion/123456789/" + label,
        "https://www.google.com/pagead/1p-conversion/123456789/" + label,
    ]
    return [request(url, outcome="blocked", call=call) for url, call in zip(urls, PAIR_OF_CALLS)]


def test_cross_host_copies_are_an_observation(analyze):
    result = analyze(observation(requests=cross_host_copies()))
    assert duplicates_of(result) == [("DUP-003", "Observation", "Informational")]


def test_a_real_repeat_on_one_host_is_still_flagged_beside_a_copy(analyze):
    requests = cross_host_copies()
    requests.append(request(requests[0]["url"], outcome="blocked", call=3))
    result = analyze(observation(requests=requests))
    assert duplicates_of(result) == [("DUP-001", "Potential issue", "High")]
    assert result.findings("DUP")[0]["evidence"] == ["r1", "r3"]


# Consultant readability
def readable_observation():
    consent = {
        "status": "checked",
        "gtag_commands": [{"command": "default", "values": {"ad_storage": "denied"}}],
        "tcf": {"present": True, "gdpr_applies": None, "event_status": "cmpuishown"},
    }
    requests = [
        library("meta", outcome="blocked"), library("gtm"), library("gtm"),
        hit("ga4", call=1), hit("ga4", call=2), hit("ga4", event="private_name", call=3),
    ]
    return observation(requests=requests, page_code=[code("linkedin")], consent=consent)


def test_coverage_comes_first_then_the_summary(analyze):
    result = analyze(readable_observation())
    html = result.html
    assert html.index("synthetic") < html.index("Coverage and limitations")
    assert html.index("Coverage and limitations") < html.index("Results at a glance") < html.index("<h2>Inventory")
    summary = visible_text(html[html.index("Results at a glance"):html.index("<h2>Inventory")])
    assert "1 potential issue" in summary
    assert "possible duplicate 'purchase'" in summary
    assert result.report["summary"]["potential_issues"] == 1


def test_main_limitations_are_short(analyze):
    html = analyze(readable_observation()).html
    section = html[html.index("Coverage and limitations"):html.index("Results at a glance")]
    always_visible = re.sub(r"<details>.*?</details>", "", section, flags=re.DOTALL)
    assert always_visible.count("<li>") <= 6


def test_severity_and_confidence_are_defined(analyze):
    text = visible_text(analyze(readable_observation()).html)
    assert "Severity: how much it could matter" in text
    assert "Confidence: how directly the tool saw it" in text


def test_no_raw_internal_values_are_shown(analyze):
    text = visible_text(analyze(readable_observation()).html)
    for raw in ["vendor_library_failed", "True", "None", "False", "cmpuishown", "custom_event", "no_label"]:
        assert not re.search(rf"\b{raw}\b", text), raw
    assert not re.search(r"\b[rc][0-9]+\b", text)


def test_duplicate_finding_says_how_many_and_what_matched(analyze):
    finding = analyze(readable_observation()).findings("DUP-001")[0]
    assert finding["observed"].startswith("2 requests matched on measurement ID, event name and all event parameters")


def test_repeated_load_claims_no_harm(analyze):
    finding = analyze(readable_observation()).findings("LOAD")[0]
    assert finding["remediation"] == "No remediation required."
    assert "adds page weight" not in finding["business_impact"]


# Revision 2: only Google Ads' own pair of addresses counts as a harmless copy.
def blocked_twice(first_url, second_url):
    return [request(url, outcome="blocked", call=call) for url, call in zip([first_url, second_url], PAIR_OF_CALLS)]


def test_ga4_repeat_across_hosts_is_a_potential_issue(analyze):
    query = f"/g/collect?tid={IDS['ga4']}&en=purchase"
    requests = blocked_twice("https://region1.google-analytics.com" + query, "https://analytics.google.com" + query)
    assert duplicates_of(analyze(observation(requests=requests))) == [("DUP-001", "Potential issue", "High")]


def test_doubleclick_and_google_com_are_a_copy(analyze):
    requests = blocked_twice(
        "https://googleads.g.doubleclick.net/pagead/viewthroughconversion/123456789/?label=a",
        "https://www.google.com/pagead/1p-user-list/123456789/?label=a",
    )
    assert duplicates_of(analyze(observation(requests=requests))) == [("DUP-003", "Observation", "Informational")]


def test_two_main_google_ads_hosts_are_not_a_copy(analyze):
    requests = blocked_twice(
        "https://www.googleadservices.com/pagead/conversion/123456789/?label=a",
        "https://googleads.g.doubleclick.net/pagead/viewthroughconversion/123456789/?label=a",
    )
    assert duplicates_of(analyze(observation(requests=requests))) == [("DUP-001", "Potential issue", "High")]


# Revision 2: a consent value that was dropped must not read as absent.
@pytest.mark.parametrize("name", ["gcs", "gcd"])
def test_unaccepted_consent_value_says_seen_not_recorded(analyze, name):
    result = analyze(observation(requests=[hit("ga4", extra={name: "Jane-Doe"})]))
    text = visible_text(result.html)
    assert f"Google consent code {name}, as sent: seen, not recorded" in text
    assert f"Google consent code {name}, as sent: none seen" not in text
    assert result.report["consent"]["not_recorded"] == [name]
    assert "Jane-Doe" not in all_output(result)


def test_accepted_and_unaccepted_values_are_both_reported(analyze):
    requests = [hit("ga4", call=1, extra={"gcs": "G100"}), hit("meta", call=2, extra={"gcs": "odd"})]
    text = visible_text(analyze(observation(requests=requests)).html)
    assert "Google consent code gcs, as sent: G100; also seen, not recorded" in text
    assert "Google consent code gcd, as sent: none seen" in text


def test_collapsed_sections_print_in_full(analyze):
    html = analyze(observation()).html
    assert "@media print { details::details-content { content-visibility: visible;" in html


# Weak tests named by QA
@pytest.mark.parametrize("platform, noise", [("ga4", "_p"), ("meta", "ts"), ("google_ads", "random")])
def test_duplicates_ignore_timestamps_and_cache_busters(analyze, platform, noise):
    requests = [hit(platform, call=1, extra={noise: "111"}), hit(platform, call=2, extra={noise: "222"})]
    assert [f["rule_id"] for f in analyze(observation(requests=requests)).findings("DUP")] == ["DUP-001"]


@pytest.mark.parametrize("platform, event", [("ga4", "page_view"), ("meta", "ViewContent")])
def test_non_conversion_duplicate_is_medium(analyze, platform, event):
    requests = [hit(platform, event=event, call=1), hit(platform, event=event, call=2)]
    assert duplicates_of(analyze(observation(requests=requests))) == [("DUP-001", "Potential issue", "Medium")]


def container(public_id):
    return request(f"https://www.googletagmanager.com/gtm.js?id={public_id}")


def test_two_containers_loaded_once_each_are_not_a_repeat(analyze):
    requests = [container(IDS["gtm"]), container("GTM-SECOND1")]
    assert analyze(observation(requests=requests)).findings("LOAD") == []


def test_each_repeated_container_gets_its_own_finding(analyze):
    requests = [container(IDS["gtm"]), container("GTM-SECOND1")] * 2
    loads = analyze(observation(requests=requests)).findings("LOAD")
    assert sorted(f["public_id"] for f in loads) == ["GTM-SECOND1", IDS["gtm"]]
