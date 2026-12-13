"""FR-11, FR-12, D-01, D-02, D-04, R-04 and the offline boundary."""

import ast
import json
import re
import socket
from html import unescape
from pathlib import Path

import pytest

from audit_studio import cli, report_html
from audit_studio.observation import InputRefused, check_observation
from fixtures import IDS, hit, library, observation, request

PACKAGE = Path(__file__).resolve().parent.parent / "audit_studio"

# None of these may appear in any output file or on screen.
PLANTED = [
    "jane.doe@mail.example", "jane.doe%40mail.example", "+15551234567", "Jane Doe", "Jane+Doe",
    "221 Baker Street", "sessionSECRET99", "clickSECRET99", "tokenSECRET99", "cookieSECRET99",
    "bodySECRET99", "pathSECRET99", "fragSECRET99", "TXN-SECRET-99",
]


def planted_observation():
    leak = {
        "cid": "sessionSECRET99", "gclid": "clickSECRET99", "token": "tokenSECRET99",
        "ep.email": "jane.doe@mail.example", "ep.transaction_id": "TXN-SECRET-99",
        "ep.jane.doe@mail.example": "1", "ph": "+15551234567",
    }
    requests = [
        hit("ga4", extra=leak, call=1),
        hit("ga4", event="jane.doe@mail.example", call=2),
        hit("ga4", event="Jane Doe", call=3),
        hit("meta", event="pathSECRET99", extra={"ud[address]": "221 Baker Street", "eid": "cookieSECRET99"}),
        hit("microsoft_uet", event="Jane Doe", extra={"evt": "jane.doe@mail.example"}),
        hit("google_ads", event="jane.doe@mail.example"),
        request("https://jane.doe:tokenSECRET99@cdn.example/pathSECRET99/jane.doe%40mail.example.js?a=bodySECRET99#fragSECRET99"),
        request("https://u123456789012.cdn.example/x", method="POST", outcome="blocked", body="bodySECRET99"),
    ]
    consent = {
        "status": "checked",
        "gtag_commands": [{"command": "default", "values": {"Jane Doe": "bodySECRET99", "ad_storage": "cookieSECRET99"}}],
        "tcf": {"present": True, "gdpr_applies": True, "event_status": "sessionSECRET99"},
    }
    data = observation(requests=requests, consent=consent)
    data["run"]["requested_url"] = "https://shop.example/pathSECRET99?email=jane.doe%40mail.example#fragSECRET99"
    data["run"]["final_url"] = "https://shop.example/account/Jane+Doe"
    data["page_code"] = [{"id": "jane.doe@mail.example", "kind": "text", "content": "Jane Doe cookieSECRET99"}]
    return data


def test_planted_values_appear_in_no_output(analyze, capsys):
    result = analyze(planted_observation())
    outputs = "".join(f.read_text(encoding="utf-8") for f in result.folder.iterdir())
    outputs += capsys.readouterr().out
    for value in PLANTED:
        assert value.lower() not in outputs.lower(), value
    assert "u123456789012" not in outputs


def test_no_bodies_query_strings_or_keys_are_stored(analyze):
    result = analyze(planted_observation())
    saved = json.dumps(result.evidence)
    assert "?" not in saved
    assert '"body"' not in saved and '"content"' not in saved and '"key"' not in saved


def test_fingerprints_change_between_runs(analyze):
    data = observation(requests=[hit("ga4")])
    first, second = analyze(data).evidence, analyze(data).evidence
    assert first["requests"][0]["payload_fingerprint"] != second["requests"][0]["payload_fingerprint"]


HOSTILE = '<script>alert(1)</script>"><img src=x onerror=alert(1)>\x1b[31m\x07'


def test_hostile_input_runs_no_script_and_loads_nothing(analyze):
    requests = [
        hit("ga4", event=HOSTILE),
        hit("meta", public_id=HOSTILE),
        request("https://evil.example/" + HOSTILE, outcome="blocked", resource_type=HOSTILE, method=HOSTILE),
    ]
    data = observation(requests=requests, page_code=[{"id": HOSTILE, "kind": "text", "content": HOSTILE}])
    result = analyze(data)
    html = result.html
    assert "<script" not in html.lower() and "<img" not in html.lower()
    assert not re.search(r"(src|href)\s*=|url\(|@import", html, re.IGNORECASE)
    assert "default-src 'none'" in html
    assert not re.search(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", html + json.dumps(result.report, ensure_ascii=False))


def test_template_escapes_text_even_if_cleaning_missed_it(analyze):
    report = analyze(observation(requests=[hit("ga4")])).report
    report["findings"][0]["title"] = HOSTILE
    report["coverage"]["blocked_requests"] = [{"reference": "r1", "method": "GET", "host": HOSTILE, "path": HOSTILE, "resource_type": "script"}]
    html = report_html.render(report)
    assert "<script" not in html and "<img" not in html
    assert "&lt;script&gt;" in html


def test_report_puts_coverage_first_says_synthetic_and_sorts(analyze):
    requests = [hit("ga4", call=1), hit("ga4", call=2), library("gtm"), library("gtm")]
    result = analyze(observation(requests=requests))
    html = result.html
    assert html.index("synthetic") < html.index("Coverage and limitations")
    assert html.index("Coverage and limitations") < html.index("Inventory") < html.index("Findings")
    assert "synthetic" in result.report["data_notice"].lower()
    severity_rank = ["High", "Medium", "Low", "Informational"]
    ranks = [severity_rank.index(f["severity"]) for f in result.report["findings"]]
    assert ranks == sorted(ranks)
    assert "Assumed" in " ".join(result.report["coverage"]["limitations"])


def test_every_blocked_host_is_listed(analyze):
    requests = [request("https://chat.example/w.js", outcome="blocked"), hit("meta")]
    result = analyze(observation(requests=requests))
    hosts = [b["host"] for b in result.report["coverage"]["blocked_requests"]]
    assert hosts == ["chat.example", "www.facebook.com"]
    assert "chat.example" in result.html


def test_json_schema_and_match_with_html(analyze):
    result = analyze(observation(requests=[hit("ga4", call=1), hit("ga4", call=2)]))
    report = result.report
    assert report["schema_version"] == "1.0"
    assert report["synthetic"] is True
    for key, kind in [("data_notice", str), ("run", dict), ("coverage", dict), ("inventory", list), ("consent", dict), ("findings", list)]:
        assert isinstance(report[key], kind), key
    in_html = re.findall(r'data-finding="([^"]+)"', result.html)
    assert in_html == [f["identifier"] for f in report["findings"]]
    # Compare inside each finding's own block, so swapped ratings cannot pass.
    articles = re.findall(r"<article.*?</article>", result.html, flags=re.DOTALL)
    for finding, article in zip(report["findings"], articles, strict=True):
        text = unescape(article)
        assert f"<h3>{finding['title']}</h3>" in text
        assert f"<strong>{finding['status']}</strong>" in text
        assert f"Severity: {finding['severity']} |" in text
        assert f"Confidence: {finding['confidence']} |" in text


FORBIDDEN = {"socket", "ssl", "http", "asyncio", "subprocess", "requests", "httpx", "playwright", "prototype"}


def test_package_imports_nothing_that_can_use_the_network():
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [f"{node.module}.{alias.name}" for alias in node.names]
            else:
                continue
            for name in names:
                assert name.split(".")[0] not in FORBIDDEN, f"{path.name}: {name}"
                assert not name.startswith("urllib.request"), f"{path.name}: {name}"


def test_there_is_no_scan_command():
    assert cli.main(["scan", "https://shop.example/"]) == cli.EXIT_REFUSED


def test_full_analysis_works_with_network_disabled(analyze, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("network use attempted")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    result = analyze(observation(requests=[library("ga4"), hit("ga4")]))
    assert result.exit_code == 0


@pytest.mark.parametrize(
    "change",
    [
        {"synthetic": False},
        {"synthetic": "true"},
        {"schema_version": "9"},
        {"requests": "SECRETCONTENT"},
        {"requests": [{"url": "SECRETCONTENT"}]},
        {"run": {"scan_time": "SECRETCONTENT"}},
    ],
)
def test_bad_input_is_refused_without_echo(analyze, capsys, change):
    data = observation()
    data.update(change)
    result = analyze(data)
    output = capsys.readouterr()
    assert result.exit_code == cli.EXIT_REFUSED
    assert "Refused" in output.out + output.err
    assert "SECRETCONTENT" not in output.out + output.err
    assert not result.folder.exists()


@pytest.mark.parametrize("content", [b"SECRETCONTENT {", b"\xff\xfe\x00", b"[" * 100000])
def test_unreadable_file_is_refused(tmp_path, monkeypatch, capsys, content):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "bad.json").write_bytes(content)
    assert cli.main(["analyze", "bad.json"]) == cli.EXIT_REFUSED
    output = capsys.readouterr()
    assert "SECRETCONTENT" not in output.out + output.err


@pytest.mark.parametrize("outcome", ["loaded", "failed"])
def test_collection_request_not_blocked_is_refused(outcome):
    sent = hit("ga4")
    sent["outcome"] = outcome
    with pytest.raises(InputRefused):
        check_observation(observation(requests=[sent]))


def test_ids_are_kept(analyze):
    result = analyze(observation(requests=[hit(p) for p in ["ga4", "meta", "tiktok"]]))
    found = {r["public_id"] for r in result.report["inventory"]}
    assert {IDS["ga4"], IDS["meta"], IDS["tiktok"]} <= found
