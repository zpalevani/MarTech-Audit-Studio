"""Work out the detection state of each platform and public ID from saved evidence."""

from audit_studio import platforms

BLOCKED = "Attempted, blocked"
LOADED = "Loaded"
REFERENCED = "Referenced"
NOT_OBSERVED = "Not observed"
COULD_NOT_CHECK = "Could not check"

STRENGTH = {REFERENCED: 1, LOADED: 2, BLOCKED: 3}


def kind_of(entry):
    pattern = platforms.find_pattern(entry["host"], entry["path"])
    return pattern.kind if pattern else None


def sightings(evidence):
    """Every place a platform shows up, with the state that sighting supports."""
    found = []
    for entry in evidence["requests"]:
        kind = kind_of(entry)
        if not entry["platform"] or entry["method"] == "OPTIONS":
            continue
        if kind == "collection" and entry["outcome"] == "blocked":
            state = BLOCKED
        elif kind == "library" and entry["outcome"] == "loaded":
            state = LOADED
        else:
            continue
        found.append((entry["platform"], entry["destination_id"], state, entry["id"], entry["event"]))
    for reference in evidence["references"]:
        found.append((reference["platform"], reference["public_id"], REFERENCED, reference["id"], None))
    return found


def build_row(platform, public_id, items):
    state = max((item[2] for item in items), key=STRENGTH.get)
    events = list(dict.fromkeys(item[4] for item in items if item[4]))
    return {
        "platform": platforms.PLATFORM_NAMES[platform],
        "platform_key": platform,
        "public_id": public_id,
        "state": state,
        "events": events,
        "evidence": [item[3] for item in items],
    }


def platform_rows(platform, items):
    public_ids = list(dict.fromkeys(item[1] for item in items if item[1]))
    # A library load or code mention without an ID supports the IDs seen for that platform.
    shared = [item for item in items if not item[1] and item[2] != BLOCKED]
    unknown_attempts = [item for item in items if not item[1] and item[2] == BLOCKED]
    rows = [
        build_row(platform, public_id, [i for i in items if i[1] == public_id] + shared)
        for public_id in public_ids
    ]
    if unknown_attempts:
        rows.append(build_row(platform, None, unknown_attempts + ([] if public_ids else shared)))
    elif not public_ids and shared:
        rows.append(build_row(platform, None, shared))
    return rows


def empty_row(platform, state):
    return {
        "platform": platforms.PLATFORM_NAMES[platform],
        "platform_key": platform,
        "public_id": None,
        "state": state,
        "events": [],
        "evidence": [],
    }


def coverage_statement(state):
    return {
        BLOCKED: "A tracking request was created and stopped by the tool. Nothing shows it was delivered.",
        LOADED: "The vendor library was fetched. No tracking request was seen.",
        REFERENCED: "Appears in page code or text only.",
        NOT_OBSERVED: "Nothing seen. This does not mean it is not installed. "
                      "Blocking or withheld consent may have prevented loading.",
        COULD_NOT_CHECK: "The check did not finish, so nothing can be said about this platform.",
    }[state]


def inventory(evidence, all_checks_ran):
    found = sightings(evidence)
    missing_state = NOT_OBSERVED if all_checks_ran else COULD_NOT_CHECK
    rows = []
    for platform in platforms.PLATFORM_NAMES:
        items = [item for item in found if item[0] == platform]
        rows += platform_rows(platform, items) if items else [empty_row(platform, missing_state)]
    for row in rows:
        row["coverage"] = coverage_statement(row["state"])
    return rows
