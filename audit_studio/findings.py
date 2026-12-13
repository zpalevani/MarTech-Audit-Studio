"""Turn detections into findings with recommendations, ratings and stable identifiers.

Reads only the saved evidence, so the same file always gives the same findings.
"""

import hashlib

from audit_studio import platforms
from audit_studio.consent import consent_signals
from audit_studio.detect import BLOCKED, COULD_NOT_CHECK, LOADED, REFERENCED, inventory
from audit_studio.duplicates import CROSS_HOST, REPEAT, RETRY, find_duplicates, find_repeated_loads

RULE_VERSION = "1.0"
NO_FIX = "No remediation required."

SEVERITY_ORDER = ["High", "Medium", "Low", "Informational"]
CONFIDENCE_ORDER = ["High", "Medium", "Low", "Unable to verify"]


def rule(category, title, status, method, impact, remediation, validation, limitations):
    return {
        "category": category, "title": title, "status": status, "method": method,
        "impact": impact, "remediation": remediation, "validation": validation,
        "limitations": limitations,
    }


RULES = {
    "INV-001": rule(
        "Inventory", "{platform} detected: {state}", "Observation",
        "Matched request addresses and page code against the pattern table.",
        "Shows which tracking tool is present on the page, for the tool inventory.",
        NO_FIX,
        "No check needed. To go further, compare with the list of tools the site owner expects.",
        "One page, no clicks and no consent choice. Delivery and account setup are not checked. "
        "A library address may carry no ID, so an ID found only in page code can be shown as "
        "Loaded without proof that this ID was running.",
    ),
    "INV-002": rule(
        "Inventory", "{platform}: {mention} referenced in code; not seen running", "Observation",
        "Found in page code or text. No library load or tracking request was seen.",
        "A mention can be an example, a comment or unused code, so it does not show the tool is in use.",
        NO_FIX,
        "No check needed. To go further, ask the site owner whether this tool should be running.",
        "One page, no clicks and no consent choice. The tool may load only after consent or a click.",
    ),
    "DUP-001": rule(
        "Data quality", "{platform}: possible duplicate '{event}' requests", "Potential issue",
        "Two or more blocked requests matched on ID, event and key parameters and came from "
        "different script calls.",
        "If the same action is counted more than once, reports and bidding may be overstated.",
        "If the check shows one action is counted more than once, remove or adjust the extra tag, "
        "snippet or trigger so the event is sent once per action. Before relying on a transaction "
        "or event ID to discard repeats, confirm in the vendor's documentation that it applies.",
        "Check first: on a test site, or with a test transaction the site owner approves, perform "
        "the action once and count the events in the vendor's test or debug tool. Test events may "
        "still appear in live reports. Also check for two tags or triggers firing this event.",
        "Requests were blocked, so vendor-side deduplication is unknown. Blocking can trigger "
        "retries, and one action can intentionally be sent to several hosts.",
    ),
    "DUP-002": rule(
        "Data quality", "{platform}: repeated '{event}' requests that may be retries", "Observation",
        "Blocked requests matched, but came from one script call or had no call information.",
        "No impact can be stated: the tool cannot tell a retry from a real repeat.",
        NO_FIX,
        "Optional: watch this event in the vendor's test view if counts look high.",
        "A retry cannot be told apart from a real repeat without separate script calls.",
    ),
    "DUP-003": rule(
        "Data quality", "{platform}: '{event}' sent to more than one vendor address", "Observation",
        "Matching blocked requests went to a Google Ads conversion or view-through address and to "
        "www.google.com.",
        "No impact can be stated: the tool assumes, without vendor confirmation, that these two "
        "requests are one Google tag hit sent to two addresses.",
        NO_FIX,
        "Optional: watch this event in the vendor's test view if counts look high.",
        "Two tags sending the same action to different addresses would look the same.",
    ),
    "LOAD-001": rule(
        "Hygiene", "{platform}: library or container loaded more than once", "Observation",
        "The same vendor library address was fetched successfully more than once.",
        "No effect on counting was shown. It is worth knowing about when the tag setup is tidied.",
        NO_FIX,
        "Optional: look in the page code and tag manager for two copies of the same snippet.",
        "A repeated load does not show that events are counted twice.",
    ),
    "CON-000": rule(
        "Consent", "Consent signals could not be checked", "Could not check",
        "The consent check did not run.",
        "Nothing can be said about consent signals on this page.",
        "Run the scan again and make sure the consent check finishes.",
        "Repeat the scan until the consent check reports a result.",
        "No consent information is available from this run.",
    ),
    "CON-001": rule(
        "Consent", "Google consent commands were recorded", "Observation",
        "Read gtag consent 'default' and 'update' commands.",
        "Shows the consent states the page set during this visit. The tool made no consent choice.",
        NO_FIX,
        "Compare the recorded values with the site's consent design.",
        "This is a record only. It does not show legal compliance. No consent choice was made.",
    ),
    "CON-002": rule(
        "Consent", "Google consent parameters were seen on requests", "Observation",
        "Read the raw gcs and gcd values from blocked requests.",
        "Raw values help a specialist review how consent is signaled.",
        NO_FIX,
        "A specialist can compare the raw values with Google's own debugging tools.",
        "Values are not decoded. The presence of gcd does not show that consent mode is set up.",
    ),
    "CON-003": rule(
        "Consent", "An IAB TCF consent interface was present", "Observation",
        "Read the __tcfapi presence, gdprApplies and eventStatus values.",
        "Shows that a consent framework interface exists on the page.",
        NO_FIX,
        "Compare with the consent platform's own settings.",
        "This does not show legal compliance. Results can differ by visitor region.",
    ),
    "COV-001": rule(
        "Coverage", "{platform} could not be checked", "Could not check",
        "The page check did not finish.",
        "This platform may or may not be present; the report cannot say.",
        "Fix the cause listed under coverage reasons, then run the scan again.",
        "Run the scan again and confirm the scan status is complete for this platform.",
        "No statement about presence or absence is made.",
    ),
    "COV-002": rule(
        "Coverage", "A check stopped with an error: {event}", "Could not check",
        "The named check raised an error.",
        "Results from this check are missing.",
        "Report the error to the tool maintainer and run the analysis again.",
        "Run the analysis again and make sure the check completes.",
        "Other checks still ran.",
    ),
}


def identifier(rule_id, platform, public_id, event):
    # Built only from stable values: fingerprints and timestamps change every run.
    text = "|".join([rule_id, platform or "", public_id or "", event or ""])
    return f"{rule_id}-{hashlib.sha256(text.encode('utf-8')).hexdigest()[:10]}"


def make_finding(run, rule_id, severity, confidence, evidence, platform=None,
                 public_id=None, event=None, state=None, observed=""):
    definition = RULES[rule_id]
    name = platforms.PLATFORM_NAMES.get(platform, "")
    mention = "ID" if public_id else "library address"
    title = definition["title"].format(platform=name, event=event, state=state, mention=mention)
    if public_id:
        title += f" ({public_id})"
    return {
        "identifier": identifier(rule_id, platform, public_id, event),
        "category": definition["category"],
        "title": title,
        "status": definition["status"],
        "rule_id": rule_id,
        "rule_version": RULE_VERSION,
        "platform_key": platform,
        "public_id": public_id,
        "event": event,
        "evidence": evidence or ["run"],
        "observed": observed,
        "detection_method": definition["method"],
        "severity": severity,
        "confidence": confidence,
        "business_impact": definition["impact"],
        "remediation": definition["remediation"],
        "validation_requirements": definition["validation"],
        "limitations": definition["limitations"],
        "scan_time": run["scan_time"],
        "requested_url": run["requested_url"],
        "final_url": run["final_url"],
        "consent_context": "no interaction",
    }


def what_matched(item):
    text = f"{len(item['evidence'])} requests matched on {platforms.MATCHED_VALUES[item['platform']]}"
    if item["sets"] > 1:
        text += f", in {item['sets']} separate sets"
    return text + {
        REPEAT: ". They were sent by different places in the page code.",
        CROSS_HOST: ". One went to a Google Ads conversion address and one to www.google.com.",
        RETRY: ". They came from one place in the page code, or its location was not recorded.",
    }[item["kind"]]


def duplicate_findings(run, duplicates):
    found = []
    for item in duplicates:
        if item["kind"] == REPEAT:
            conversion = platforms.is_conversion(item["platform"], item["event"])
            rule_id, severity = "DUP-001", "High" if conversion else "Medium"
        else:
            rule_id, severity = {RETRY: "DUP-002", CROSS_HOST: "DUP-003"}[item["kind"]], "Informational"
        found.append(make_finding(
            run, rule_id, severity, "High", item["evidence"],
            item["platform"], item["public_id"], item["event"], observed=what_matched(item),
        ))
    return found


def load_findings(run, loads):
    return [
        make_finding(
            run, "LOAD-001", "Low", "Medium", item["evidence"], item["platform"], item["public_id"],
            observed=f"The same address was loaded {len(item['evidence'])} times.",
        )
        for item in loads
    ]


def consent_findings(run, signals):
    ratings = {"CON-000": "Unable to verify", "CON-001": "Medium", "CON-002": "High", "CON-003": "Medium"}
    return [
        make_finding(run, rule_id, "Informational", ratings[rule_id], evidence)
        for rule_id, evidence in signals
    ]


def inventory_findings(run, rows):
    found = []
    for row in rows:
        platform, public_id, state = row["platform_key"], row["public_id"], row["state"]
        if state == COULD_NOT_CHECK:
            found.append(make_finding(
                run, "COV-001", "Informational", "Unable to verify", row["evidence"], platform,
            ))
        elif state in (BLOCKED, LOADED, REFERENCED):
            # High confidence needs both a blocked attempt and its ID.
            confidence = "Low" if state == REFERENCED else "Medium"
            if state == BLOCKED and public_id:
                confidence = "High"
            rule_id = "INV-002" if state == REFERENCED else "INV-001"
            found.append(make_finding(
                run, rule_id, "Informational", confidence, row["evidence"],
                platform, public_id, state=state,
            ))
    return found


def sort_key(finding):
    return (
        SEVERITY_ORDER.index(finding["severity"]),
        CONFIDENCE_ORDER.index(finding["confidence"]),
        finding["platform_key"] or "",
        finding["rule_id"],
        finding["public_id"] or "",
        finding["event"] or "",
    )


def build_results(evidence):
    run = evidence["run"]
    status = run["status"]
    reasons = list(run["reasons"])
    found = []

    # Looked up here, not at import time, so a test can make one check fail.
    checks = [
        ("duplicate requests", find_duplicates, duplicate_findings),
        ("repeated loads", find_repeated_loads, load_findings),
        ("consent signals", consent_signals, consent_findings),
    ]
    for name, check, to_findings in checks:
        try:
            found += to_findings(run, check(evidence))
        except Exception:  # one broken check must not hide the others
            found.append(make_finding(run, "COV-002", "Informational", "Unable to verify", [], event=name))
            if status == "complete":
                status = "partial"
            reasons.append("check_crashed")

    rows = inventory(evidence, all_checks_ran=status == "complete")
    found += inventory_findings(run, rows)
    return {
        "status": status,
        "reasons": list(dict.fromkeys(reasons)),
        "inventory": rows,
        "findings": sorted(found, key=sort_key),
    }
