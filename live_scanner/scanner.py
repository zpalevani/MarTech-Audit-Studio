"""Run one scan with all three layers and build the observation file.

Layers: request interception, fetch-and-return in Python, and the deny-all proxy.
"""

import importlib.util
from dataclasses import dataclass
from datetime import datetime, timezone

from live_scanner.address_guard import Refused, parse_url
from live_scanner.browser import load_page
from live_scanner.deny_proxy import DenyProxy
from live_scanner.limits import Budget
from live_scanner.profiles import Profile, remove_leftovers
from live_scanner.recorder import Recorder


class ScanRefused(Exception):
    """The scan did not start."""


@dataclass
class ScanOutcome:
    observation: dict
    proxy_port: int
    proxy_only: int
    profile_removed: bool


def scan(url, confirmed_hosts, network, limits=None, settle_ms=2000, inspect=None):
    """network is a fixture network: the only kind of target this build can reach."""
    confirmed = frozenset(host.lower() for host in confirmed_hosts)
    try:
        host = parse_url(url).host
    except Refused:
        raise ScanRefused("The address is not a plain http or https address.") from None
    if host not in confirmed:
        raise ScanRefused("The address's host was not confirmed for scanning.")
    if host not in network.sites:
        raise ScanRefused("External website scanning is disabled. Only built-in fixtures can be scanned.")
    if importlib.util.find_spec("playwright") is None:
        raise ScanRefused("Playwright is not installed.")

    remove_leftovers()
    started = datetime.now(timezone.utc)
    recorder = Recorder()
    budget = Budget(limits)
    with DenyProxy() as proxy:
        if not proxy.is_running():
            raise ScanRefused("The blocking proxy is not running, so nothing was scanned.")
        with Profile() as profile:
            page = load_page(url, confirmed, network, budget, proxy, recorder,
                             profile.browser_folder, settle_ms, inspect)
        # Read after the browser has closed, so requests made while closing are included.
        recorder.add_proxy_hits(proxy.hits)

    reasons = page.failures | page.problems | budget.reached
    status = "failed" if page.failures else "partial" if reasons else "complete"
    observation = {
        "schema_version": "1",
        "synthetic": True,  # true by construction: only built-in fixtures can be reached
        "run": {
            "requested_url": url,
            "final_url": page.final_url,
            "confirmed_hosts": sorted(confirmed),
            "scan_time": started.isoformat(timespec="seconds"),
            "status": status,
            "reasons": sorted(reasons),
        },
        "requests": recorder.requests(),
        "page_code": page.page_code,
        "consent": page.consent,
    }
    proxy_only = sum(1 for entry in observation["requests"] if entry["proxy_only"])
    return ScanOutcome(observation, proxy.port, proxy_only, profile.removed)
