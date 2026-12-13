"""FR-02 to FR-05 and FR-07: detection states, public IDs, consent signals, inventory."""

import pytest

from fixtures import IDS, code, hit, library, observation, request

REFERENCED = "Referenced"
LOADED = "Loaded"
BLOCKED = "Attempted, blocked"
NOT_OBSERVED = "Not observed"
COULD_NOT_CHECK = "Could not check"

SENDING = ["ga4", "google_ads", "meta", "linkedin", "microsoft_uet", "tiktok"]
ALL = SENDING + ["gtm"]


@pytest.mark.parametrize("platform", ALL)
def test_referenced(analyze, platform):
    result = analyze(observation(page_code=[code(platform)]))
    rows = [r for r in result.report["inventory"] if r["platform_key"] == platform]
    assert [(r["state"], r["public_id"]) for r in rows] == [(REFERENCED, IDS[platform])]
    assert [f["confidence"] for f in result.findings("INV")] == ["Low"]


@pytest.mark.parametrize("platform", ALL)
def test_loaded(analyze, platform):
    result = analyze(observation(requests=[library(platform)], page_code=[code(platform)]))
    rows = [r for r in result.report["inventory"] if r["platform_key"] == platform]
    assert [(r["state"], r["public_id"]) for r in rows] == [(LOADED, IDS[platform])]
    assert [f["confidence"] for f in result.findings("INV")] == ["Medium"]


@pytest.mark.parametrize("platform", SENDING)
def test_attempted_blocked(analyze, platform):
    result = analyze(observation(requests=[library(platform), hit(platform)]))
    rows = [r for r in result.report["inventory"] if r["platform_key"] == platform]
    assert [(r["state"], r["public_id"]) for r in rows] == [(BLOCKED, IDS[platform])]
    assert [f["confidence"] for f in result.findings("INV")] == ["High"]


@pytest.mark.parametrize("platform", ALL)
def test_not_observed_has_the_caveat_and_no_findings(analyze, platform):
    result = analyze(observation())
    row = [r for r in result.report["inventory"] if r["platform_key"] == platform][0]
    assert row["state"] == NOT_OBSERVED
    assert "Blocking or withheld consent may have prevented loading" in row["coverage"]
    assert result.report["findings"] == []


@pytest.mark.parametrize("platform", ALL)
def test_could_not_check(analyze, platform):
    result = analyze(observation(status="partial", reasons=["time_limit"]))
    assert result.state(platform) == [COULD_NOT_CHECK]
    finding = [f for f in result.findings("COV") if f["platform_key"] == platform][0]
    assert finding["status"] == "Could not check"
    assert finding["confidence"] == "Unable to verify"


@pytest.mark.parametrize(
    "platform, event",
    [("ga4", "purchase"), ("meta", "Purchase"), ("tiktok", "CompletePayment")],
)
def test_event_names_are_reported(analyze, platform, event):
    result = analyze(observation(requests=[hit(platform, event=event)]))
    row = [r for r in result.report["inventory"] if r["platform_key"] == platform][0]
    assert row["events"] == [event]


def test_ga4_batched_body_gives_one_entry_per_event(analyze):
    batched = request(
        f"https://www.google-analytics.com/g/collect?v=2&tid={IDS['ga4']}",
        method="POST",
        resource_type="ping",
        outcome="blocked",
        body="en=page_view\r\nen=purchase&ep.transaction_id=T1&gcs=G111",
        call=3,
    )
    result = analyze(observation(requests=[batched]))
    assert [r["event"] for r in result.evidence["requests"]] == ["page_view", "purchase"]
    assert result.report["inventory"][0]["events"] == ["page_view", "purchase"]


def test_failed_library_is_not_loaded(analyze):
    result = analyze(observation(requests=[library("ga4", outcome="failed")]))
    assert result.state("ga4") == [COULD_NOT_CHECK]
    assert result.report["coverage"]["scan_status"] == "partial"


def test_consent_signals_recorded(analyze):
    consent = {
        "status": "checked",
        "gtag_commands": [
            {"command": "default", "values": {"ad_storage": "denied", "analytics_storage": "denied"}},
            {"command": "update", "values": {"ad_storage": "granted"}},
        ],
        "tcf": {"present": True, "gdpr_applies": None, "event_status": "cmpuishown"},
    }
    requests = [hit("ga4", extra={"gcs": "G100", "gcd": "11l1l1l1l1"})]
    result = analyze(observation(requests=requests, consent=consent))
    recorded = result.report["consent"]
    assert [c["command"] for c in recorded["gtag_commands"]] == ["default", "update"]
    assert recorded["gtag_commands"][0]["values"]["ad_storage"] == "denied"
    assert recorded["tcf"] == {"present": True, "gdpr_applies": None, "event_status": "cmpuishown"}
    assert recorded["gcs"] == ["G100"]
    assert recorded["gcd"] == ["11l1l1l1l1"]
    assert sorted(f["rule_id"] for f in result.findings("CON")) == ["CON-001", "CON-002", "CON-003"]
    assert {f["severity"] for f in result.findings("CON")} == {"Informational"}


def test_no_consent_signals_gives_no_consent_findings(analyze):
    result = analyze(observation(requests=[hit("ga4")]))
    assert result.findings("CON") == []
    assert result.report["consent"]["gcs"] == []


def test_gcd_alone_does_not_claim_consent_mode(analyze):
    result = analyze(observation(requests=[hit("ga4", extra={"gcd": "11l1l1l1l1"})]))
    finding = result.findings("CON-002")[0]
    assert "does not show that consent mode is set up" in finding["limitations"]


def test_consent_check_failure_is_could_not_check(analyze):
    consent = {"status": "could_not_check", "gtag_commands": [], "tcf": {}}
    result = analyze(observation(consent=consent))
    assert [f["status"] for f in result.findings("CON")] == ["Could not check"]
    assert result.report["coverage"]["scan_status"] == "partial"


def test_inventory_lists_each_detection_once(analyze):
    requests = [library(p) for p in ALL] + [hit(p) for p in SENDING]
    requests.append(hit("ga4", event="page_view", call=9))
    result = analyze(observation(requests=requests, page_code=[code(p) for p in ALL]))
    rows = result.report["inventory"]
    assert sorted((r["platform_key"], r["public_id"]) for r in rows) == sorted(IDS.items())
    for row in rows:
        assert row["platform"] and row["state"] and row["coverage"] and row["evidence"]
