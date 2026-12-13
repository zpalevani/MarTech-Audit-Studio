"""List the consent signals that were seen. This records facts, never compliance."""


def consent_signals(evidence):
    """Return (rule ID, evidence references) for each kind of signal present."""
    consent = evidence["consent"]
    if consent["status"] == "could_not_check":
        return [("CON-000", ["consent"])]
    found = []
    if consent["gtag_commands"]:
        found.append(("CON-001", ["consent"]))
    parameter_refs = [ref for name in ("gcs", "gcd") for item in consent[name] for ref in item["evidence"]]
    if parameter_refs:
        found.append(("CON-002", list(dict.fromkeys(parameter_refs))))
    if consent["tcf"]["present"]:
        found.append(("CON-003", ["consent"]))
    return found
