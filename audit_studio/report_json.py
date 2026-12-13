"""Build the versioned report. The HTML report is drawn from this same object.

A value of null means "not checked", which is different from an empty list
("checked, nothing seen").
"""

from datetime import datetime

from audit_studio import detect, platforms

REPORT_VERSION = "1.0"

DATA_NOTICE = (
    "SYNTHETIC DATA. This report was made from a made-up observation file. "
    "It does not describe any real website."
)

LIVE_NOTICE = (
    "Observed on a real website in one visit. This is evidence of what the page tried to do, "
    "not a confirmed audit of your accounts or data."
)

LIVE_LIMITATIONS = [
    "Scripts, style sheets and fonts were loaded from other sites. Images, frames and data calls "
    "to other sites were blocked, so tags that depend on them may be missing.",
    "Blocking covers only the tracking addresses the tool recognizes. A file loaded from another "
    "site, or a request to the analyzed site, can still carry data that gets recorded.",
    "Host names are shown as seen and could contain a name. Check the hosts list before sharing.",
    "Pages were fetched without cookies or a login, by a scanner that identifies itself. "
    "A site may treat it differently from a normal visitor.",
]

# Shown in full view. Keep short: everything else goes in STATED_LIMITS.
KEY_LIMITATIONS = [
    "One page only. Nothing was clicked, typed or accepted.",
    "Recognized tracking requests were blocked, so this does not show what any vendor received. "
    "Blocking can also hide other tags.",
    "'Not observed' never means 'not installed'.",
    "Several detection patterns are assumptions not yet checked against real vendor traffic.",
    "This is a first look, not a full measurement assessment or a legal check.",
]

STATED_LIMITS = [
    "This is a first-pass inventory and triage, not a full measurement assessment.",
    "One page, with no clicks, form entry, login or consent choice.",
    "Loading vendor libraries still contacts the vendor, and the analyzed site sees a visit.",
    "Tracking proxied through your own host by GET cannot be told apart from page content.",
    "Blocking may change page behavior and hide tags. 'Not observed' never means 'not installed'.",
    "LinkedIn's verified pattern covers the image pixel only.",
    "The two Google Ads conversion paths are verified from example URLs only.",
    "For privacy, unknown paths are removed, and custom event names and conversion labels "
    "are shown as numbers.",
]

REASONS = {
    "dns_error": "the site's address could not be found",
    "certificate_error": "the site's security certificate had an error",
    "main_page_timeout": "the page took too long to load",
    "main_page_http_error": "the page returned an error",
    "bot_challenge": "the site showed a bot check instead of the page",
    "blocked_redirect": "the page redirected to a host that was not allowed",
    "crash_before_evidence": "the scan crashed before collecting anything",
    "time_limit": "the time limit was reached",
    "redirect_limit": "the redirect limit was reached",
    "request_limit": "the request limit was reached",
    "size_limit": "the download size limit was reached",
    "script_failed_to_load": "a script from the audited site failed to load",
    "vendor_library_failed": "a vendor's library was blocked or failed to load",
    "check_crashed": "one of the tool's checks stopped with an error",
    "consent_check_failed": "consent signals could not be checked",
    "access_denied": "the site refused automated access",
    "robots_disallowed": "the site's robots.txt does not allow automated access to this page",
    "robots_restricted": "some of the site's own files are closed to automated access by robots.txt, "
                         "so they were not loaded",
    "rate_limited": "the site asked for fewer requests, so no more of its files were loaded",
    "access_restricted": "the site refused a request, so nothing more was requested from it",
    "robots_unreadable": "the site's robots.txt could not be read or was refused, so the page "
                         "was not opened",
}

SUMMARY_STATES = [
    (detect.BLOCKED, "Tracking requests seen (and blocked)"),
    (detect.LOADED, "Library loaded, no tracking request seen"),
    (detect.REFERENCED, "Mentioned in code only"),
    (detect.NOT_OBSERVED, "Not observed"),
    (detect.COULD_NOT_CHECK, "Could not check"),
]


def build_summary(results):
    issues = [f for f in results["findings"] if f["status"] == "Potential issue"]
    count = len(issues)
    if count:
        headline = f"{count} potential issue{'s' if count > 1 else ''} to check."
    else:
        headline = "No potential issues were flagged."
    if results["status"] == "partial":
        headline += " Some checks did not finish, so this is not the full picture."
    if results["status"] == "failed":
        headline = "The page could not be analyzed, so there are no results for it."
    platform_lines = []
    for state, label in SUMMARY_STATES:
        names = list(dict.fromkeys(r["platform"] for r in results["inventory"] if r["state"] == state))
        if names:
            platform_lines.append(f"{label}: {', '.join(names)}.")
    return {
        "headline": headline,
        "potential_issues": count,
        "issues": [f"{f['title']}. Severity: {f['severity']}." for f in issues],
        "platforms": platform_lines,
    }


def evidence_labels(evidence):
    """Plain names for the short references used in the evidence file."""
    labels = {"consent": "The consent check", "run": "The scan as a whole"}
    for entry in evidence["requests"]:
        labels[entry["id"]] = f"Request {entry['id'][1:]} to {entry['host']}"
    for reference in evidence["references"]:
        labels[reference["id"]] = f"Page code item {reference['id'][1:]} ({reference['source_kind']})"
    return labels


def blocked_requests(evidence):
    if evidence["run"]["status"] == "failed":
        return None
    return [
        {
            "reference": entry["id"],
            "method": entry["method"],
            "host": entry["host"],
            "path": entry["path"],
            "resource_type": entry["resource_type"],
        }
        for entry in evidence["requests"]
        if entry["outcome"] == "blocked"
    ]


def consent_record(consent):
    checked = consent["status"] == "checked"
    record = {
        "status": consent["status"],
        "gtag_commands": consent["gtag_commands"] if checked else None,
        "tcf": consent["tcf"] if checked else None,
    }
    # gcs and gcd come from requests, so values that were seen are still worth showing.
    for name in ("gcs", "gcd"):
        values = [item["value"] for item in consent[name]]
        record[name] = values if values or checked or name in consent["not_recorded"] else None
    record["not_recorded"] = consent["not_recorded"]
    return record


def third_party_hosts(evidence):
    """Every other host the page tried to reach, whether or not the tool recognizes it."""
    own = set(evidence["run"]["confirmed_hosts"])
    counts = {}
    for entry in evidence["requests"]:
        if entry["host"] in own:
            continue
        row = counts.setdefault(entry["host"], {"host": entry["host"], "loaded": 0, "blocked": 0, "failed": 0})
        row[entry["outcome"]] += 1
    return [counts[host] for host in sorted(counts)]


def build_report(evidence, results):
    run = evidence["run"]
    assumed = [f"Assumed, not yet verified: {label}." for label in platforms.assumed_limitations()]
    live = not evidence["synthetic"]
    limitations = STATED_LIMITS + assumed
    hidden = sum(1 for entry in evidence["requests"] if entry.get("proxy_only"))
    if hidden:
        limitations = [f"Requests stopped only by the backup blocker: {hidden}. Only the host is "
                       "known for these, not the method, path or purpose."] + limitations
    report = {
        "schema_version": REPORT_VERSION,
        "synthetic": not live,
        "data_notice": LIVE_NOTICE if live else DATA_NOTICE,
        "summary": build_summary(results),
        "coverage": {
            "scan_status": results["status"],
            "reasons": results["reasons"],
            "reason_descriptions": [REASONS[reason] for reason in results["reasons"]],
            "not_observed_note": detect.coverage_statement(detect.NOT_OBSERVED),
            "key_limitations": KEY_LIMITATIONS + (LIVE_LIMITATIONS if live else []),
            "limitations": limitations,
            "blocked_requests": blocked_requests(evidence),
        },
        "run": {
            "requested_url": run["requested_url"],
            "final_url": run["final_url"],
            "site_hosts": run["confirmed_hosts"],
            "scan_time": run["scan_time"],
            "scan_time_text": datetime.fromisoformat(run["scan_time"]).strftime("%d %B %Y at %H:%M %Z").strip(),
            "consent_context": "no interaction",
        },
        "inventory": results["inventory"],
        "consent": consent_record(evidence["consent"]),
        "evidence_labels": evidence_labels(evidence),
        "findings": results["findings"],
    }
    if live:
        report["third_party_hosts"] = third_party_hosts(evidence)
    return report
