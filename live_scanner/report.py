"""Make the report straight from memory, so raw data is never written to disk (D-01).

These are the same steps as "audit_studio analyze", minus reading a file.
"""

import json

from audit_studio import retention
from audit_studio.cli import EXIT_BY_STATUS, check_run_name, say, to_json
from audit_studio.findings import build_results
from audit_studio.observation import check_observation
from audit_studio.report_html import render
from audit_studio.report_json import build_report
from audit_studio.sanitize import sanitize


def analyze_in_memory(observation, run_name):
    """Return the same exit code "analyze" would."""
    check_run_name(run_name)
    retention.delete_expired()
    check_observation(observation)
    evidence_text = to_json(sanitize(observation))
    # The rules read the saved form of the evidence, never the raw observation.
    evidence = json.loads(evidence_text)
    results = build_results(evidence)
    report = build_report(evidence, results)
    folder = retention.save_files(run_name, {
        "evidence.json": evidence_text,
        "report.json": to_json(report),
        "report.html": render(report),
    })
    say(f"Synthetic input analyzed. Scan status: {results['status']}. "
        f"Findings: {len(results['findings'])}.")
    say(f"Report: {folder / 'report.html'}")
    return EXIT_BY_STATUS[results["status"]]
