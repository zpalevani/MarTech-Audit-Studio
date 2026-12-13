"""Audit one website in its own process, then exit.

The request comes in on stdin and the result goes out on stdout. Raw page data stays
in this process's memory and is gone when it ends; only the cleaned report leaves.
"""

import json
import sys

from audit_studio.findings import build_results
from audit_studio.observation import MAX_BYTES, InputRefused, check_observation
from audit_studio.report_html import render
from audit_studio.report_json import build_report
from audit_studio.sanitize import sanitize
from live_scanner.address_guard import Refused
from live_scanner.limits import Limits
from live_scanner.public_network import PublicNetwork, normalize_url
from live_scanner.scanner import ScanRefused, scan
from web.advisory import build_advisory

LIMITS = Limits(seconds=90, redirects=10, requests=600, bytes=30 * 1024 * 1024)
SETTLE_MILLISECONDS = 6000  # tags often send a few seconds after the page has loaded
BAD_ADDRESS = "Enter a public website address, such as https://www.example.com."


def audit(url_text, network, limits=LIMITS, settle_ms=SETTLE_MILLISECONDS):
    try:
        url, hosts = normalize_url(url_text)
    except Refused:
        raise ScanRefused(BAD_ADDRESS) from None
    observation = scan(url, hosts, network, limits, settle_ms).observation
    if len(json.dumps(observation)) > MAX_BYTES:
        raise ScanRefused("The page produced more data than the report step accepts.")
    check_observation(observation, allow_live=True)
    # The rules read the saved form of the evidence, never the raw observation.
    evidence = json.loads(json.dumps(sanitize(observation)))
    report = build_report(evidence, build_results(evidence))
    advisory = build_advisory(report)
    return {"report": report, "advisory": advisory, "html": render(report, advisory)}


def main():
    try:
        request = json.loads(sys.stdin.read(10_000))
        answer = {"ok": True, **audit(str(request["url"]), PublicNetwork())}
    except (ScanRefused, InputRefused) as problem:
        answer = {"ok": False, "message": str(problem)}
    except Exception:  # details could hold page data or addresses, so none are passed on
        answer = {"ok": False, "message": "The analysis stopped because of an internal error."}
    sys.stdout.write(json.dumps(answer))


if __name__ == "__main__":
    main()
