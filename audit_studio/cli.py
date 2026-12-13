"""Command line: analyze a synthetic observation file, or delete old results.

There is no scan command: this stage never contacts a website.
"""

import argparse
import json
import re
from datetime import datetime

from audit_studio import retention
from audit_studio.findings import build_results
from audit_studio.observation import InputRefused, load_observation
from audit_studio.report_html import render
from audit_studio.report_json import build_report
from audit_studio.sanitize import sanitize

EXIT_COMPLETE = 0
EXIT_REFUSED = 2  # also what argparse uses for a wrong command
EXIT_PARTIAL = 3
EXIT_FAILED = 4

EXIT_BY_STATUS = {"complete": EXIT_COMPLETE, "partial": EXIT_PARTIAL, "failed": EXIT_FAILED}
WINDOWS_DEVICE_NAMES = r"(?i)con|prn|aux|nul|com[0-9]|lpt[0-9]"


def say(message):
    # Strip terminal control characters so text can never drive the terminal.
    print(re.sub(r"[\x00-\x1f\x7f-\x9f]", "", message))


def check_run_name(name):
    valid = re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_\-]{0,63}", name)
    if not valid or re.fullmatch(WINDOWS_DEVICE_NAMES, name):
        raise InputRefused("The run name may use only letters, numbers, '-' and '_' (up to 64).")
    return name


def to_json(data):
    return json.dumps(data, indent=2)


def analyze(input_file, run_name):
    if run_name is None:
        run_name = "run-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    check_run_name(run_name)
    evidence = sanitize(load_observation(input_file))
    evidence_text = to_json(evidence)
    # The rules read the saved form of the evidence, never the raw input.
    saved_evidence = json.loads(evidence_text)
    results = build_results(saved_evidence)
    report = build_report(saved_evidence, results)
    folder = retention.save_files(run_name, {
        "evidence.json": evidence_text,
        "report.json": to_json(report),
        "report.html": render(report),
    })
    say(f"Synthetic input analyzed. Scan status: {results['status']}. Findings: {len(results['findings'])}.")
    say(f"Report: {folder / 'report.html'}")
    return EXIT_BY_STATUS[results["status"]]


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m audit_studio",
        description="Offline MarTech audit of synthetic observation files.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    analyze_command = commands.add_parser("analyze", help="make a report from an observation file")
    analyze_command.add_argument("input_file", help="observation JSON file")
    analyze_command.add_argument("--run-name", help="folder name under audit-results/")
    commands.add_parser("delete-expired", help="delete the tool's results older than 30 days")
    return parser


def main(argv=None):
    try:
        arguments = build_parser().parse_args(argv)
    except SystemExit as stop:
        return stop.code
    try:
        removed = retention.delete_expired()
        if arguments.command == "delete-expired":
            say(f"Deleted {removed} expired result file(s).")
            return EXIT_COMPLETE
        if removed:
            say(f"Deleted {removed} expired result file(s).")
        return analyze(arguments.input_file, arguments.run_name)
    except (InputRefused, retention.UnsafeLocation) as problem:
        say(f"Refused: {problem}")
        return EXIT_REFUSED
    except OSError:
        say("Refused: a file or folder could not be read or written.")
        return EXIT_REFUSED
