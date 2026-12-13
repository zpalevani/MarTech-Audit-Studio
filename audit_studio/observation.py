"""Read and check the raw observation file.

Error messages name the field that is wrong and never repeat its contents,
because the file may hold personal data.
"""

import json
from datetime import datetime
from urllib.parse import urlsplit

from audit_studio import platforms

SCHEMA_VERSION = "1"
MAX_BYTES = 20 * 1024 * 1024

FAILURE_REASONS = {
    "dns_error", "certificate_error", "main_page_timeout", "main_page_http_error",
    "bot_challenge", "blocked_redirect", "crash_before_evidence", "access_denied",
    "robots_disallowed", "robots_unreadable",
}
PARTIAL_REASONS = {
    "time_limit", "redirect_limit", "request_limit", "size_limit", "script_failed_to_load",
    "vendor_library_failed", "check_crashed", "consent_check_failed", "robots_restricted",
    "rate_limited", "access_restricted",
}


class InputRefused(Exception):
    pass


def require(condition, message):
    if not condition:
        raise InputRefused(message)


def load_observation(path):
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
    except OSError:
        raise InputRefused("The input file could not be opened.") from None
    require(len(raw) <= MAX_BYTES, "The input file is larger than 20 MB.")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        raise InputRefused("The input file is not valid UTF-8 JSON.") from None
    check_observation(data)
    return data


def check_text(item, name, where):
    require(isinstance(item.get(name), str), f"{where}.{name} must be text.")


def check_list(item, name, where):
    value = item.get(name)
    require(
        isinstance(value, list) and all(isinstance(entry, dict) for entry in value),
        f"{where}.{name} must be a list of objects.",
    )


def check_web_address(value, where):
    try:
        parts = urlsplit(value)
        parts.port  # reading it raises an error for an impossible port number
        valid = parts.scheme in ("http", "https", "ws", "wss") and bool(parts.hostname)
    except ValueError:
        valid = False
    require(valid, f"{where} is not a valid web address.")


def check_observation(data, allow_live=False):
    """Files must be synthetic. allow_live is only for a scan made in memory just now."""
    require(isinstance(data, dict), "The input file must hold a JSON object.")
    require(
        data.get("synthetic") is True or (allow_live and data.get("synthetic") is False),
        'Only synthetic input is accepted in this stage: "synthetic" must be true.',
    )
    require(data.get("schema_version") == SCHEMA_VERSION, "Unsupported schema_version.")
    check_run(data.get("run"))
    check_list(data, "requests", "file")
    for index, request in enumerate(data["requests"]):
        check_request(request, f"requests[{index}]")
    check_list(data, "page_code", "file")
    for index, item in enumerate(data["page_code"]):
        check_text(item, "kind", f"page_code[{index}]")
        check_text(item, "content", f"page_code[{index}]")
    check_consent(data.get("consent"))


def check_run(run):
    require(isinstance(run, dict), "run must be an object.")
    for name in ("requested_url", "final_url", "scan_time", "status"):
        check_text(run, name, "run")
    check_web_address(run["requested_url"], "run.requested_url")
    check_web_address(run["final_url"], "run.final_url")
    try:
        datetime.fromisoformat(run["scan_time"])
    except ValueError:
        raise InputRefused("run.scan_time must be an ISO date and time.") from None
    for name in ("confirmed_hosts", "reasons"):
        value = run.get(name)
        require(
            isinstance(value, list) and all(isinstance(entry, str) for entry in value),
            f"run.{name} must be a list of text values.",
        )
    require(run["status"] in ("complete", "partial", "failed"), "run.status is not a known status.")
    require(
        set(run["reasons"]) <= FAILURE_REASONS | PARTIAL_REASONS,
        "run.reasons holds an unknown reason code.",
    )


def check_request(request, where):
    for name in ("method", "url", "resource_type", "outcome"):
        check_text(request, name, where)
    check_web_address(request["url"], f"{where}.url")
    require(request["outcome"] in ("loaded", "failed", "blocked"), f"{where}.outcome is unknown.")
    require(request.get("body") is None or isinstance(request["body"], str), f"{where}.body must be text or null.")
    check_list(request, "stack", where)
    for frame in request["stack"]:
        check_text(frame, "url", f"{where}.stack")
        require(
            isinstance(frame.get("line"), int) and isinstance(frame.get("column"), int),
            f"{where}.stack line and column must be whole numbers.",
        )
    parts = urlsplit(request["url"])
    pattern = platforms.find_pattern(parts.hostname, parts.path)
    # The tool blocks every address it recognizes as tracking, so a collection request that got through is wrong input.
    if pattern and pattern.kind == "collection":
        require(request["outcome"] == "blocked", f"{where} is a tracking request that is not marked blocked.")


def check_consent(consent):
    require(isinstance(consent, dict), "consent must be an object.")
    require(consent.get("status") in ("checked", "could_not_check"), "consent.status is unknown.")
    check_list(consent, "gtag_commands", "consent")
    for command in consent["gtag_commands"]:
        check_text(command, "command", "consent.gtag_commands")
        require(isinstance(command.get("values"), dict), "consent.gtag_commands.values must be an object.")
    require(isinstance(consent.get("tcf"), dict), "consent.tcf must be an object.")
