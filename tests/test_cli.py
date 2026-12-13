"""FR-13 (analyze, delete-expired), FR-14 statuses, D-03 and the demo."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from audit_studio import cli, demo, findings, retention
from fixtures import hit, library, observation, request

FAILURES = [
    "dns_error", "certificate_error", "main_page_timeout", "main_page_http_error",
    "bot_challenge", "blocked_redirect", "crash_before_evidence",
]
PARTIALS = [
    "time_limit", "redirect_limit", "request_limit", "size_limit",
    "script_failed_to_load", "vendor_library_failed", "check_crashed",
]


def test_complete_exit_code(analyze):
    result = analyze(observation(requests=[library("ga4")]))
    assert result.exit_code == cli.EXIT_COMPLETE
    assert result.report["coverage"]["scan_status"] == "complete"


@pytest.mark.parametrize("reason", FAILURES)
def test_failed_scans(analyze, reason):
    # The error or challenge page carries tags; none may be audited as the site.
    result = analyze(observation(requests=[hit("ga4")], status="failed", reasons=[reason]))
    assert result.exit_code == cli.EXIT_FAILED
    assert {row["state"] for row in result.report["inventory"]} == {"Could not check"}
    assert {f["status"] for f in result.report["findings"]} == {"Could not check"}
    assert result.evidence["requests"] == []


@pytest.mark.parametrize("reason", PARTIALS)
def test_partial_scans(analyze, reason):
    result = analyze(observation(status="partial", reasons=[reason]))
    assert result.exit_code == cli.EXIT_PARTIAL
    assert "Not observed" not in {row["state"] for row in result.report["inventory"]}


def test_confirmed_host_script_failure_gives_partial(analyze):
    result = analyze(observation(requests=[request("https://shop.example/a.js", outcome="failed")]))
    assert result.exit_code == cli.EXIT_PARTIAL
    assert result.report["coverage"]["reasons"] == ["script_failed_to_load"]


def test_crashed_check_gives_partial_and_could_not_check(analyze, monkeypatch):
    def crash(evidence):
        raise RuntimeError("boom")

    monkeypatch.setattr(findings, "find_duplicates", crash)
    result = analyze(observation(requests=[hit("ga4")]))
    assert result.exit_code == cli.EXIT_PARTIAL
    assert [f["status"] for f in result.findings("COV-002")] == ["Could not check"]
    assert "Not observed" not in {row["state"] for row in result.report["inventory"]}


def test_refused_exit_code_for_missing_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["analyze", "nothing-here.json"]) == cli.EXIT_REFUSED


@pytest.mark.parametrize("name", ["..", "../out", "a/b", "a\\b", "C:\\temp", "con", "", ".hidden"])
def test_run_name_cannot_escape(tmp_path, monkeypatch, name):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "in.json").write_text(json.dumps(observation()), encoding="utf-8")
    assert cli.main(["analyze", "in.json", "--run-name", name]) == cli.EXIT_REFUSED
    assert list(tmp_path.iterdir()) == [tmp_path / "in.json"]


def test_existing_files_are_not_overwritten(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "in.json").write_text(json.dumps(observation()), encoding="utf-8")
    mine = tmp_path / "audit-results" / "mine" / "report.html"
    mine.parent.mkdir(parents=True)
    mine.write_text("my notes", encoding="utf-8")
    assert cli.main(["analyze", "in.json", "--run-name", "mine"]) == cli.EXIT_REFUSED
    assert mine.read_text(encoding="utf-8") == "my notes"


def age(folder, days):
    marker = folder / retention.MARKER_NAME
    record = json.loads(marker.read_text(encoding="utf-8"))
    record["created_at"] = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    marker.write_text(json.dumps(record), encoding="utf-8")


def test_delete_expired_removes_only_old_tool_files(analyze, tmp_path):
    old = analyze(observation()).folder
    recent = analyze(observation()).folder
    kept = old / "my-notes.txt"
    kept.write_text("keep me", encoding="utf-8")
    foreign = tmp_path / "audit-results" / "foreign" / "report.html"
    foreign.parent.mkdir()
    foreign.write_text("not from the tool", encoding="utf-8")
    age(old, 31)
    age(recent, 29)
    assert cli.main(["delete-expired"]) == cli.EXIT_COMPLETE
    assert [f.name for f in old.iterdir()] == ["my-notes.txt"]
    assert (recent / "report.html").exists()
    assert foreign.exists()


def test_tampered_marker_cannot_delete_other_files(analyze, tmp_path):
    folder = analyze(observation()).folder
    outside = tmp_path / "outside.txt"
    outside.write_text("keep me", encoding="utf-8")
    marker = folder / retention.MARKER_NAME
    record = json.loads(marker.read_text(encoding="utf-8"))
    record["files"] = ["../../outside.txt", str(outside)]
    marker.write_text(json.dumps(record), encoding="utf-8")
    age(folder, 31)
    cli.main(["delete-expired"])
    assert outside.exists()


def test_analyze_deletes_expired_results_first(analyze):
    old = analyze(observation()).folder
    age(old, 31)
    analyze(observation())
    assert not old.exists()


def test_demo_creates_input_that_analyzes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    demo.main()
    assert cli.main(["analyze", str(demo.OUTPUT), "--run-name", "demo"]) == cli.EXIT_COMPLETE
    report = json.loads((tmp_path / "audit-results" / "demo" / "report.json").read_text(encoding="utf-8"))
    assert {"DUP-001", "DUP-002", "LOAD-001", "INV-001"} <= {f["rule_id"] for f in report["findings"]}
