"""Find repeated tracking requests and repeated library loads."""

from audit_studio.detect import kind_of


REPEAT = "repeat"  # separate script calls to one address
CROSS_HOST = "cross_host"  # one Google Ads conversion copied to Google's second address
RETRY = "retry"  # cannot be told apart from a retry


def is_google_copy(entry):
    """True for the www.google.com side of a Google Ads conversion."""
    return (
        entry["platform"] == "google_ads"
        and entry["host"] == "www.google.com"
        and entry["path"].startswith("/pagead/")
    )


def is_google_original(entry):
    return (
        entry["platform"] == "google_ads"
        and entry["host"] in ("www.googleadservices.com", "googleadservices.com", "googleads.g.doubleclick.net")
    )


def separate_calls(entries):
    return len({e["call_fingerprint"] for e in entries if e["call_fingerprint"]}) >= 2


def classify(entries):
    """Return (kind, the entries that show it) for one set of matching requests."""
    copies = [e for e in entries if is_google_copy(e)]
    originals = [e for e in entries if is_google_original(e)]
    if copies and originals:
        # Only this known pair is expected to send twice, so judge each side on its own.
        others = [e for e in entries if e not in copies]
        repeated = [e for side in (others, copies) if separate_calls(side) for e in side]
        return (REPEAT, repeated) if repeated else (CROSS_HOST, entries)
    return (REPEAT if separate_calls(entries) else RETRY), entries


def find_duplicates(evidence):
    """Group blocked attempts that match on every compared column.

    A repeat counts as a potential duplicate only when at least two different
    script calls made it.
    """
    groups = {}
    for entry in evidence["requests"]:
        is_attempt = kind_of(entry) == "collection" and entry["outcome"] == "blocked"
        if is_attempt and entry["method"] != "OPTIONS" and entry["destination_id"]:
            groups.setdefault(entry["payload_fingerprint"], []).append(entry)

    results = {}
    for entries in groups.values():
        if len(entries) < 2:
            continue
        kind, shown = classify(entries)
        first = entries[0]
        key = (first["platform"], first["destination_id"], first["event"], kind)
        results.setdefault(key, []).append([e["id"] for e in shown])
    return [
        {
            "platform": platform, "public_id": public_id, "event": event, "kind": kind,
            "sets": len(sets), "evidence": [ref for refs in sets for ref in refs],
        }
        for (platform, public_id, event, kind), sets in results.items()
    ]


def find_repeated_loads(evidence):
    loads = {}
    for entry in evidence["requests"]:
        is_load = kind_of(entry) == "library" and entry["outcome"] == "loaded"
        if is_load and entry["method"] != "OPTIONS" and entry["platform"]:
            loads.setdefault((entry["platform"], entry["destination_id"]), []).append(entry["id"])
    return [
        {"platform": p, "public_id": i, "evidence": refs}
        for (p, i), refs in loads.items()
        if len(refs) > 1
    ]
