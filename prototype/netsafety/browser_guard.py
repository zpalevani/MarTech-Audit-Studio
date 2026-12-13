"""Open one page in headless Chromium so that only Python ever talks to the network."""

import json
import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from address_guard import Refused
from fetcher import Budget, fetch
from request_log import RequestLog
from sinkhole import Sinkhole

PROFILE_PREFIX = "netsafety-profile-"
# Do not add --disable-features here: it would replace the list Playwright passes itself.
CHROMIUM_FLAGS = [
    "--disable-quic",
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--dns-prefetch-disable",
    "--no-pings",
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-sync",
    # The browser itself may not look up any name; only the local proxy address works.
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
]
PROFILE_PREFERENCES = {
    "net": {"network_prediction_options": 2},  # 2 = never prefetch or preconnect
    "webrtc": {"ip_handling_policy": "disable_non_proxied_udp"},
}


@dataclass
class ScanResult:
    requests: list = field(default_factory=list)
    initiators: list = field(default_factory=list)
    websockets: list = field(default_factory=list)
    sinkhole_hits: list = field(default_factory=list)
    page_error: str = None
    profile_removed: bool = False
    sinkhole_port: int = None


def scan(url, allow_list, injection=None, budget=None, settle_ms=4000,
         blocked_reply="abort", inspect=None):
    """Load one page. "inspect" is called with the page while the browser is still open."""
    # Imported here so the other modules and tests work without Playwright installed.
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    budget = budget or Budget()
    log = RequestLog()
    result = ScanResult(requests=log.requests, initiators=log.initiators)

    def handle_route(route):
        request = route.request
        try:
            try:
                response = fetch(
                    request.method, request.url, allow_list, budget,
                    injection=injection, record=log.add,
                    same_origin_only=request.is_navigation_request(),
                )
                route.fulfill(status=response.status, headers=response.headers,
                              body=response.body)
                return
            except Refused:
                pass  # already recorded by fetch
            except Exception as error:  # fail closed: any bug must block, not allow
                log.add(request.method, request.url, "blocked", f"error: {type(error).__name__}")
            if blocked_reply == "fake":
                route.fulfill(status=204, body=b"")
            else:
                route.abort("blockedbyclient")
        except PlaywrightError as error:
            log.add(request.method, request.url, "unanswered", type(error).__name__)

    def handle_websocket(websocket_route):
        # Not calling connect_to_server() means no server is ever contacted.
        result.websockets.append(websocket_route.url.split("?")[0])
        websocket_route.close()

    profile = Path(tempfile.mkdtemp(prefix=PROFILE_PREFIX))
    try:
        _write_preferences(profile)
        # The sinkhole outlives the browser so requests made while closing are still caught.
        with Sinkhole() as sinkhole:
            result.sinkhole_hits = sinkhole.hits
            result.sinkhole_port = sinkhole.port
            with sync_playwright() as playwright:
                context = playwright.chromium.launch_persistent_context(
                    str(profile),
                    headless=True,
                    channel="chromium",
                    chromium_sandbox=True,
                    # "<-loopback>" removes Chromium's habit of skipping the proxy for localhost.
                    proxy={"server": sinkhole.url, "bypass": "<-loopback>"},
                    args=CHROMIUM_FLAGS,
                    service_workers="block",
                    accept_downloads=False,
                    permissions=[],
                )
                try:
                    context.route("**/*", handle_route)
                    context.route_web_socket(re.compile(".*"), handle_websocket)
                    keeper = context.pages[0]  # stays open to process events after the close
                    page = context.new_page()
                    devtools = context.new_cdp_session(page)
                    devtools.on("Network.requestWillBeSent", log.add_initiator)
                    devtools.send("Network.enable")
                    try:
                        page.goto(url, timeout=budget.seconds_left() * 1000)
                        page.wait_for_timeout(settle_ms)
                    except PlaywrightError as error:
                        result.page_error = str(error).splitlines()[0]
                    if inspect:
                        inspect(page)
                    page.close(run_before_unload=True)
                    keeper.wait_for_timeout(1500)
                finally:
                    context.close()
            time.sleep(1)
    finally:
        result.profile_removed = _remove_profile(profile)
    return result


def _write_preferences(profile):
    default_folder = profile / "Default"
    default_folder.mkdir()
    (default_folder / "Preferences").write_text(json.dumps(PROFILE_PREFERENCES), encoding="utf-8")


def _remove_profile(profile):
    for _ in range(10):
        shutil.rmtree(profile, ignore_errors=True)
        if not profile.exists():
            return True
        time.sleep(0.3)  # Windows releases browser files a moment after exit
    return False
