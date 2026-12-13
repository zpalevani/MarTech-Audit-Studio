"""Turn a raw observation into evidence that is safe to save.

The rule is "keep only what is known to be safe". Anything else is dropped,
numbered, or turned into a keyed fingerprint that can only be compared within
this one run, because the key is never saved.
"""

import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime
from urllib.parse import parse_qsl, urlsplit

from audit_studio import platforms
from audit_studio.observation import FAILURE_REASONS

EVIDENCE_VERSION = "1.0"

METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
RESOURCE_TYPES = {
    "document", "stylesheet", "image", "media", "font", "script", "texttrack", "xhr", "fetch",
    "eventsource", "websocket", "manifest", "ping", "other",
}
SOURCE_KINDS = {"script address", "inline script", "text"}
CONSENT_TYPES = {
    "ad_storage", "analytics_storage", "ad_user_data", "ad_personalization",
    "functionality_storage", "personalization_storage", "security_storage",
}
TCF_EVENT_STATUSES = {"tcloaded", "cmpuishown", "useractioncomplete"}
REMOVED_PATH = "/[path removed]"
NOT_RECORDED = "not recorded"  # a value was there, but its shape was not safe to keep


class Sanitizer:
    def __init__(self):
        self.key = secrets.token_bytes(32)
        self.custom_events = {}
        self.custom_parameters = {}
        self.conversion_labels = {}

    def fingerprint(self, value):
        text = json.dumps(value, sort_keys=True)
        return hmac.new(self.key, text.encode("ascii"), hashlib.sha256).hexdigest()

    def numbered(self, seen, raw, prefix):
        if raw not in seen:
            seen[raw] = f"{prefix} {len(seen) + 1}"
        return seen[raw]

    def event_name(self, platform, raw):
        if raw in platforms.KNOWN_EVENTS.get(platform, set()):
            return raw
        return self.numbered(self.custom_events, raw, "custom event")

    def parameter_name(self, raw):
        if raw in platforms.KNOWN_PARAMETERS or re.fullmatch(r"pr[0-9]{1,3}", raw):
            return raw
        return self.numbered(self.custom_parameters, raw, "custom parameter")


def clean_host(host):
    host = (host or "").lower()
    if not re.fullmatch(r"[a-z0-9.\-_:]{1,253}", host):
        return "[unrecognized host]"
    if re.fullmatch(r"[0-9.]+", host) or ":" in host:
        return host
    # Long digit or hex runs in a host name are often user or session identifiers.
    labels = [
        "[removed]" if re.search(r"[0-9]{7,}|[0-9a-f]{16,}", label) else label
        for label in host.split(".")
    ]
    return ".".join(labels)


def clean_page_url(url):
    parts = urlsplit(url)
    path = "/" if parts.path in ("", "/") else REMOVED_PATH
    return f"{parts.scheme}://{clean_host(parts.hostname)}{path}"


def clean_path(pattern, path):
    """Only paths that match the pattern table are kept."""
    if pattern is None:
        return "/" if path in ("", "/") else REMOVED_PATH
    match = re.search(pattern.path, path)
    conversion_id = match.groupdict().get("id")
    if conversion_id and not re.fullmatch(r"[0-9]{6,15}", conversion_id):
        # Only the ID's own position: the same characters can appear elsewhere in the path.
        return path[:match.start("id")] + "{id}" + path[match.end("id"):]
    return path


def form_values(text):
    return dict(parse_qsl(text, keep_blank_values=True))


def json_values(text):
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            return None
        return {name: value if isinstance(value, str) else json.dumps(value) for name, value in data.items()}
    except (ValueError, RecursionError):
        return None


def split_events(platform, query, body):
    """Return one set of parameters per event; a single body can carry several."""
    query_values = form_values(query)
    if not body:
        return [query_values]
    as_json = json_values(body)
    if as_json is not None:
        return [{**query_values, **as_json}]
    if platform == "ga4":
        lines = [line for line in body.splitlines() if line.strip()]
        return [{**query_values, **form_values(line)} for line in lines] or [query_values]
    return [{**query_values, **form_values(body)}]


def read_event(platform, values, path_id):
    """Pull out destination, raw event, safe-label rule and the values compared for duplicates."""
    key_names = []
    if platform == "ga4":
        destination, event = values.get("tid"), values.get("en", "")
        key_names = [n for n in values if n.startswith(("ep.", "epn.")) or re.fullmatch(r"pr[0-9]+|cu", n)]
    elif platform == "google_ads":
        tag_id = values.get("tid", "")
        destination = f"AW-{path_id}" if path_id else tag_id
        event = values.get("label", "")
        key_names = ["oid"]
    elif platform == "meta":
        destination, event = values.get("id"), values.get("ev", "")
        key_names = ["eid"]
    elif platform == "linkedin":
        destination, event = values.get("pid"), values.get("conversionId", "")
    elif platform == "microsoft_uet":
        destination = values.get("ti")
        event = values.get("evt", "") + "\n" + values.get("ea", "")
        key_names = ["ec", "el", "ev", "gv", "gc", "transaction_id", "event_id"]
    else:
        destination = values.get("pixel_code") or values.get("sdkid")
        event = values.get("event", "")
        key_names = ["event_id"]
    keys = {name: values[name] for name in key_names if values.get(name)}
    return destination, event, keys


def event_label(sanitizer, platform, raw):
    if platform == "google_ads":
        if not raw:
            return "no label"
        # A label can look like anything, including a name, so it is never kept.
        return sanitizer.numbered(sanitizer.conversion_labels, raw, "conversion label")
    if platform == "linkedin":
        if not raw:
            return "page_view"
        if re.fullmatch(r"[0-9]{1,12}", raw):
            return raw
        return sanitizer.numbered(sanitizer.custom_events, raw, "custom event")
    if platform == "microsoft_uet":
        event_type, _, action = raw.partition("\n")
        label = sanitizer.event_name(platform, event_type or "pageLoad")
        if action:
            label += ": " + sanitizer.numbered(sanitizer.custom_events, action, "custom event")
        return label
    return sanitizer.event_name(platform, raw) if raw else "unnamed"


def clean_request(sanitizer, request):
    """Return one evidence entry per event in the request."""
    parts = urlsplit(request["url"])
    pattern = platforms.find_pattern(parts.hostname, parts.path)
    platform = pattern.platform if pattern else None
    method = request["method"].upper()
    entry = {
        "method": method if method in METHODS else "OTHER",
        "host": clean_host(parts.hostname),
        "path": clean_path(pattern, parts.path),
        "resource_type": request["resource_type"] if request["resource_type"] in RESOURCE_TYPES else "other",
        "outcome": request["outcome"],
        "platform": platform,
        "destination_id": None,
        "event": None,
        "parameters": [],
        "call_fingerprint": None,
        "payload_fingerprint": None,
    }
    if request.get("proxy_only"):
        entry["proxy_only"] = True  # only the host is known for these
    if pattern is None:
        return [entry]
    if pattern.kind == "library":
        public_id = form_values(parts.query).get(pattern.id_parameter) if pattern.id_parameter else None
        entry["platform"] = platform or platforms.platform_from_id(public_id)
        entry["destination_id"] = platforms.valid_id(entry["platform"], public_id)
        return [entry]

    if request["stack"]:
        frames = [[f["url"], f["line"], f["column"]] for f in request["stack"]]
        entry["call_fingerprint"] = sanitizer.fingerprint(frames)
    path_id = re.search(pattern.path, parts.path).groupdict().get("id")
    entries = []
    for values in split_events(platform, parts.query, request["body"]):
        destination, raw_event, keys = read_event(platform, values, path_id)
        public_id = platforms.valid_id(platform, destination)
        item = dict(entry)
        item["destination_id"] = public_id
        item["event"] = event_label(sanitizer, platform, raw_event)
        item["parameters"] = [
            {"name": sanitizer.parameter_name(name), "fingerprint": sanitizer.fingerprint(keys[name])}
            for name in sorted(keys)
        ]
        item["payload_fingerprint"] = sanitizer.fingerprint([platform, destination, raw_event, keys])
        item["consent_signals"] = {
            "gcs": clean_signal(values.get("gcs"), platforms.CONSENT_SIGNAL_SHAPES["gcs"]),
            "gcd": clean_signal(values.get("gcd"), platforms.CONSENT_SIGNAL_SHAPES["gcd"]),
        }
        entries.append(item)
    return entries


def clean_signal(value, shape):
    if value is None:
        return None
    if isinstance(value, str) and re.fullmatch(shape, value):
        return value
    return NOT_RECORDED


def references_in(item):
    """Find public IDs and library addresses in page code. The code itself is not kept."""
    content = item["content"]
    found = []
    for platform in platforms.PLATFORM_NAMES:
        public_ids = sorted(set(re.findall(platforms.CODE_ID_PATTERNS[platform], content)))
        if not public_ids and platform in platforms.CODE_MARKERS:
            if re.search(platforms.CODE_MARKERS[platform], content):
                public_ids = [None]
        source_kind = item["kind"] if item["kind"] in SOURCE_KINDS else "text"
        found += [{"platform": platform, "public_id": p, "source_kind": source_kind} for p in public_ids]
    return found


def clean_consent(consent, entries):
    commands = []
    for command in consent["gtag_commands"]:
        if command["command"] not in ("default", "update"):
            continue
        values = {
            name: value
            for name, value in command["values"].items()
            if name in CONSENT_TYPES and value in ("granted", "denied")
        }
        commands.append({"command": command["command"], "values": values})
    tcf = consent["tcf"]
    gdpr_applies = tcf.get("gdpr_applies")
    event_status = tcf.get("event_status")
    signals = [entry.pop("consent_signals", None) for entry in entries]
    return {
        "status": consent["status"],
        "gtag_commands": commands,
        "tcf": {
            "present": tcf.get("present") is True,
            "gdpr_applies": gdpr_applies if isinstance(gdpr_applies, bool) else None,
            "event_status": event_status
            if isinstance(event_status, str) and event_status in TCF_EVENT_STATUSES else None,
        },
        "gcs": _signal_list(entries, signals, "gcs"),
        "gcd": _signal_list(entries, signals, "gcd"),
        "not_recorded": [
            name for name in ("gcs", "gcd")
            if any(signal and signal[name] == NOT_RECORDED for signal in signals)
        ],
    }


def _signal_list(entries, signals, name):
    seen = {}
    for entry, signal in zip(entries, signals):
        if signal and signal[name] and signal[name] != NOT_RECORDED:
            seen.setdefault(signal[name], []).append(entry["id"])
    return [{"value": value, "evidence": evidence} for value, evidence in seen.items()]


def clean_run(run, entries):
    hosts = [clean_host(host) for host in run["confirmed_hosts"]]
    reasons = list(dict.fromkeys(run["reasons"]))
    for entry in entries:
        # A blocked or failed library means the page did not run as it normally would.
        if entry["outcome"] == "loaded":
            continue
        pattern = platforms.find_pattern(entry["host"], entry["path"])
        if pattern and pattern.kind == "library":
            reasons.append("vendor_library_failed")
        elif entry["outcome"] == "failed" and entry["resource_type"] == "script" and entry["host"] in hosts:
            reasons.append("script_failed_to_load")
    reasons = list(dict.fromkeys(reasons))
    status = run["status"]
    if FAILURE_REASONS & set(reasons):
        status = "failed"
    elif status == "complete" and reasons:
        status = "partial"
    scan_time = datetime.fromisoformat(run["scan_time"]).isoformat()
    return {
        "requested_url": clean_page_url(run["requested_url"]),
        "final_url": clean_page_url(run["final_url"]),
        "confirmed_hosts": hosts,
        "scan_time": scan_time,
        "status": status,
        "reasons": reasons,
    }


def sanitize(observation):
    sanitizer = Sanitizer()
    # An error or challenge page is not the site, so nothing on it is audited.
    failed = observation["run"]["status"] == "failed" or FAILURE_REASONS & set(observation["run"]["reasons"])
    requests = [] if failed else observation["requests"]
    page_code = [] if failed else observation["page_code"]

    entries = [entry for request in requests for entry in clean_request(sanitizer, request)]
    for number, entry in enumerate(entries, start=1):
        entry["id"] = f"r{number}"
    references = [reference for item in page_code for reference in references_in(item)]
    for number, reference in enumerate(references, start=1):
        reference["id"] = f"c{number}"

    consent = observation["consent"]
    if failed:
        consent = {"status": "could_not_check", "gtag_commands": [], "tcf": {}}
    cleaned_consent = clean_consent(consent, entries)
    run = clean_run(observation["run"], entries)
    if consent["status"] == "could_not_check" and run["status"] == "complete":
        run["status"] = "partial"
        run["reasons"].append("consent_check_failed")
    return {
        "schema_version": EVIDENCE_VERSION,
        "synthetic": observation["synthetic"] is not False,
        "run": run,
        "requests": entries,
        "references": references,
        "consent": cleaned_consent,
    }
