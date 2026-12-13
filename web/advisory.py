"""Turn an engine report into the dashboard's metrics, action plan, impacts and opportunities.

Everything here is derived from findings the engine already made. Nothing is scored,
estimated or added as a new defect.
"""

from audit_studio import platforms

SEEN_RUNNING = {"Attempted, blocked", "Loaded"}

NO_ACTION = (
    "No action is indicated by what was observed. This does not show the setup is correct: "
    "only one page was examined, nothing was clicked, and recognized tracking requests were blocked."
)
NO_IMPACT = (
    "Nothing observed here indicates a business impact. That is not evidence that measurement "
    "is accurate."
)

PURCHASE_EVENTS = {"purchase", "Purchase", "CompletePayment", "PlaceAnOrder"}


def metrics(report):
    findings = report["findings"]
    issues = [f for f in findings if f["status"] == "Potential issue"]
    running = {r["platform_key"] for r in report["inventory"] if r["state"] in SEEN_RUNNING}
    unchecked = {r["platform_key"] for r in report["inventory"] if r["state"] == "Could not check"}
    blocked = report["coverage"]["blocked_requests"]
    return [
        {"label": "Potential issues to verify", "value": len(issues)},
        {"label": "Of which high severity", "value": sum(f["severity"] == "High" for f in issues)},
        {"label": f"Platforms seen running, of {len(platforms.PLATFORM_NAMES)} covered", "value": len(running)},
        {"label": "Platforms not checked", "value": len(unchecked)},
        {"label": "Observations", "value": sum(f["status"] == "Observation" for f in findings)},
        {"label": "Tracking and other requests blocked",
         "value": "Not checked" if blocked is None else len(blocked)},
    ]


def action(priority, finding, title, step, then=""):
    return {
        "priority": priority, "title": title, "step": step, "then": then,
        "findings": [finding["identifier"]],
    }


def action_plan(report):
    """Potential issues first (engine order), then coverage gaps, then optional tidy-ups."""
    findings = report["findings"]
    actions = [
        action("Verify first", f, f["title"], f["validation_requirements"], f["remediation"])
        for f in findings if f["status"] == "Potential issue"
    ]
    unchecked = [f for f in findings if f["status"] == "Could not check"]
    if unchecked:
        gap = action(
            "Complete the picture", unchecked[0], "Finish the checks that did not run",
            "Fix the cause listed under scan status, then run the analysis again. Until then, "
            "absence of a finding means nothing for the unchecked platforms.",
        )
        gap["findings"] = [f["identifier"] for f in unchecked]
        actions.append(gap)
    actions += [
        action("Optional check", f, f["title"], f["validation_requirements"])
        for f in findings if f["rule_id"] == "LOAD-001"
    ]
    nothing_to_do = not any(f["status"] in ("Potential issue", "Could not check") for f in findings)
    return {"statement": NO_ACTION if nothing_to_do else "", "items": actions}


def duplicate_impacts(finding):
    """Which business areas a repeated event may touch, if a check shows it is counted twice."""
    platform, event = finding["platform_key"], finding["event"]
    if not platforms.is_conversion(platform, event):
        return [
            ("Measurement accuracy", "Activity figures for this event may be overstated."),
            ("Media optimization", "Audiences or signals built on this event may be skewed."),
        ]
    areas = [
        ("Measurement accuracy", "Conversion counts may be overstated."),
        ("Attribution", "Channels and campaigns may be credited with more conversions than occurred."),
        ("Media optimization", "Automated bidding may learn from inflated conversion signals."),
    ]
    if event in PURCHASE_EVENTS:
        areas.insert(1, ("Revenue reporting", "Reported revenue may be higher than actual sales."))
    return areas


def business_impacts(report):
    items = []
    for finding in report["findings"]:
        if finding["rule_id"] == "DUP-001":
            items.append({
                "title": finding["title"],
                "condition": "Only if the check shows the action is counted more than once:",
                "areas": [{"area": area, "text": text} for area, text in duplicate_impacts(finding)],
                "finding": finding["identifier"],
            })
    unchecked = [f for f in report["findings"] if f["status"] == "Could not check"]
    if unchecked:
        items.append({
            "title": "Gaps in coverage",
            "condition": "Because some checks did not finish:",
            "areas": [{
                "area": "Measurement accuracy",
                "text": "It may not be known whether the unchecked tools are present or measuring.",
            }],
            "finding": unchecked[0]["identifier"],
        })
    return {"statement": "" if items else NO_IMPACT, "items": items}


OPPORTUNITIES = [
    (
        {"DUP-001"}, "Conversion tracking verification",
        "Walk through the flagged events with the site owner in the vendors' test tools.",
    ),
    (
        {"DUP-002", "DUP-003", "LOAD-001"}, "Tag configuration review",
        "Look at how repeated loads and requests are set up in the page and tag manager.",
    ),
    (
        {"INV-002"}, "Tool ownership confirmation",
        "Ask whether tools that are only mentioned in code are still meant to be in use.",
    ),
    (
        {"CON-001", "CON-002", "CON-003"}, "Consent signal walkthrough",
        "Compare the recorded signals with the consent design, together with privacy owners. "
        "This is not a legal assessment.",
    ),
    (
        {"COV-001", "COV-002"}, "Follow-up analysis with full coverage",
        "Repeat the analysis once the cause of the unfinished checks is addressed.",
    ),
    (
        {"INV-001"}, "Tag inventory baseline",
        "Keep this inventory as a reference point and compare it after site changes.",
    ),
]


def opportunities(report):
    result = []
    for rule_ids, title, text in OPPORTUNITIES:
        based_on = [f["identifier"] for f in report["findings"] if f["rule_id"] in rule_ids]
        if based_on:
            result.append({"title": title, "text": text, "findings": based_on})
    return result


def build_advisory(report):
    return {
        "metrics": metrics(report),
        "actions": action_plan(report),
        "impacts": business_impacts(report),
        "opportunities": opportunities(report),
    }
