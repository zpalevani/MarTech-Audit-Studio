"""FR-06, FR-08 to FR-10, R-03 and section 9 items 2, 3, 5 and 9."""

import json
from html import unescape

import pytest

from audit_studio import findings as findings_module
from fixtures import EVENTS, OTHER_IDS, code, hit, library, observation, request

SENDING = ["ga4", "google_ads", "meta", "linkedin", "microsoft_uet", "tiktok"]

# Written before the code: a repeat of the first event with separate calls.
DUPLICATE_SEVERITY = {
    "ga4": "High",
    "google_ads": "High",
    "meta": "High",
    "linkedin": "High",
    "microsoft_uet": "Medium",
    "tiktok": "High",
}

REQUIRED_FIELDS = [
    "identifier", "category", "title", "status", "rule_id", "rule_version", "evidence",
    "detection_method", "severity", "confidence", "business_impact", "remediation",
    "validation_requirements", "limitations", "scan_time", "requested_url", "final_url",
    "consent_context",
]


@pytest.mark.parametrize("platform", SENDING)
def test_true_duplicate(analyze, platform):
    result = analyze(observation(requests=[hit(platform, call=1), hit(platform, call=2)]))
    duplicates = result.findings("DUP")
    assert [(f["rule_id"], f["status"], f["severity"], f["confidence"]) for f in duplicates] == [
        ("DUP-001", "Potential issue", DUPLICATE_SEVERITY[platform], "High")
    ]


@pytest.mark.parametrize("platform", SENDING)
def test_different_id_is_not_a_duplicate(analyze, platform):
    requests = [hit(platform, call=1), hit(platform, public_id=OTHER_IDS[platform], call=2)]
    assert analyze(observation(requests=requests)).findings("DUP") == []


@pytest.mark.parametrize("platform", SENDING)
def test_different_event_is_not_a_duplicate(analyze, platform):
    requests = [hit(platform, call=1), hit(platform, event=EVENTS[platform][1], call=2)]
    assert analyze(observation(requests=requests)).findings("DUP") == []


@pytest.mark.parametrize("platform", SENDING)
@pytest.mark.parametrize("call", [1, None])
def test_retry_or_missing_stack_is_informational(analyze, platform, call):
    result = analyze(observation(requests=[hit(platform, call=call), hit(platform, call=call)]))
    assert [(f["rule_id"], f["status"], f["severity"]) for f in result.findings("DUP")] == [
        ("DUP-002", "Observation", "Informational")
    ]


@pytest.mark.parametrize("platform", SENDING)
def test_preflight_is_ignored(analyze, platform):
    requests = [hit(platform, call=1), hit(platform, call=2, method="OPTIONS")]
    assert analyze(observation(requests=requests)).findings("DUP") == []


@pytest.mark.parametrize(
    "platform, parameter",
    [("ga4", "ep.transaction_id"), ("google_ads", "oid"), ("meta", "eid"),
     ("microsoft_uet", "gv"), ("tiktok", "event_id")],
)
def test_different_key_parameter_is_not_a_duplicate(analyze, platform, parameter):
    requests = [
        hit(platform, call=1, extra={parameter: "1001"}),
        hit(platform, call=2, extra={parameter: "1002"}),
    ]
    assert analyze(observation(requests=requests)).findings("DUP") == []


@pytest.mark.parametrize("platform", ["ga4", "gtm", "meta"])
def test_repeated_library_load_is_low(analyze, platform):
    result = analyze(observation(requests=[library(platform), library(platform)], page_code=[code(platform)]))
    assert [(f["status"], f["severity"], f["confidence"]) for f in result.findings("LOAD")] == [
        ("Observation", "Low", "Medium")
    ]


def test_ratings_cover_every_level(analyze):
    requests = [
        hit("ga4", call=1), hit("ga4", call=2),
        hit("microsoft_uet", call=3), hit("microsoft_uet", call=4),
        library("gtm"), library("gtm"),
    ]
    result = analyze(observation(requests=requests, page_code=[code("meta")]))
    assert {f["severity"] for f in result.report["findings"]} == {"High", "Medium", "Low", "Informational"}
    confidences = {f["confidence"] for f in result.report["findings"]}
    partial = analyze(observation(status="partial", reasons=["request_limit"]))
    confidences |= {f["confidence"] for f in partial.report["findings"]}
    assert confidences == {"High", "Medium", "Low", "Unable to verify"}


def busy_observation():
    requests = [library("gtm"), library("gtm"), library("ga4"), library("meta")]
    requests += [hit("ga4", call=1), hit("ga4", call=2), hit("meta", call=3), hit("meta", call=3)]
    requests += [hit("ga4", event="my_custom_thing", call=4), request("https://chat.example/w.js", outcome="blocked")]
    return observation(requests=requests, page_code=[code("linkedin")])


def test_every_finding_has_every_field(analyze):
    result = analyze(busy_observation())
    for finding in result.report["findings"]:
        for field in REQUIRED_FIELDS:
            assert finding[field], f"{field} missing in {finding['rule_id']}"
        assert finding["consent_context"] == "no interaction"


def test_every_finding_traces_to_evidence_and_a_rule(analyze):
    result = analyze(busy_observation())
    evidence = result.evidence
    known = {e["id"] for e in evidence["requests"]} | {e["id"] for e in evidence["references"]}
    for finding in result.report["findings"]:
        assert finding["rule_id"] in findings_module.RULES
        assert finding["evidence"] and set(finding["evidence"]) <= known


def test_every_rule_has_remediation_and_validation_text():
    for rule_id, rule in findings_module.RULES.items():
        assert rule["remediation"] and rule["validation"], rule_id
        if rule["status"] == "Observation":
            assert rule["remediation"] == "No remediation required."
        if rule["status"] == "Potential issue":
            assert rule["remediation"].startswith("If ")


def test_potential_issues_are_never_presented_as_confirmed(analyze):
    result = analyze(busy_observation())
    potential = [f for f in result.report["findings"] if f["status"] == "Potential issue"]
    assert potential
    for finding in potential:
        assert finding["validation_requirements"].startswith("Check first")
        assert finding["remediation"].startswith("If ")
        # The page escapes apostrophes, so decode it before comparing sentences.
        assert finding["validation_requirements"] in unescape(result.html)
        assert finding["remediation"] in unescape(result.html)
    assert "confirmed" not in result.html.lower()
    assert "confirmed" not in json.dumps(result.report["findings"]).lower()


def test_three_runs_give_identical_results(analyze):
    runs = [analyze(busy_observation()) for _ in range(3)]
    reports = [run.report for run in runs]
    assert reports[0] == reports[1] == reports[2]
    assert runs[0].html == runs[1].html == runs[2].html
    identifiers = [f["identifier"] for f in reports[0]["findings"]]
    assert len(identifiers) == len(set(identifiers))


def test_rules_rerun_from_saved_evidence_give_identical_findings(analyze):
    result = analyze(busy_observation())
    again = findings_module.build_results(result.evidence)
    assert json.loads(json.dumps(again["findings"])) == result.report["findings"]


def test_identifiers_do_not_depend_on_scan_time(analyze):
    later = busy_observation()
    later["run"]["scan_time"] = "2027-01-01T00:00:00+00:00"
    first = [f["identifier"] for f in analyze(busy_observation()).report["findings"]]
    assert [f["identifier"] for f in analyze(later).report["findings"]] == first


def test_negative_fixture_has_no_findings(analyze):
    requests = [request("https://shop.example/app.js"), request("https://chat.example/w.js", outcome="blocked")]
    result = analyze(observation(requests=requests))
    assert result.report["findings"] == []
    assert result.exit_code == 0
