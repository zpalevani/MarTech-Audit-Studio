"""Open one page in headless Chromium so that only Python ever talks to a server."""

import json
import re
import time
from dataclasses import dataclass, field

from live_scanner.address_guard import Refused, parse_url
from live_scanner.allow_list import check_navigation
from live_scanner.fetcher import DENIED_STATUSES, fetch, fetch_robots, path_allowed
from live_scanner.page_capture import capture, unchecked_consent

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
# Refusals that mean "the tool stopped it". Anything else was tried and did not work.
BLOCKING_CODES = {
    "not_allowed", "forbidden_address", "forbidden_port", "invalid_url",
    "external_scanning_disabled", "cross_origin_redirect", "request_limit", "time_limit",
    "robots_disallowed", "robots_unreadable", "rate_limited", "access_stopped",
}
CHALLENGE_MARKERS = (b"cf-challenge", b"captcha", b"challenge-platform")


@dataclass
class PageResult:
    final_url: str
    failures: set = field(default_factory=set)
    problems: set = field(default_factory=set)
    page_code: list = field(default_factory=list)
    consent: dict = field(default_factory=unchecked_consent)


class _PageLoad:
    def __init__(self, url, confirmed_hosts, network, budget, recorder):
        self.confirmed_hosts = confirmed_hosts
        self.network = network
        self.budget = budget
        self.recorder = recorder
        self.result = PageResult(final_url=url)
        self.page = None
        self.loading = True
        self.next_url = None
        self.delivered = False  # true once the browser has been given the page itself
        self.stopped = None  # set by the site's first refusal; nothing more is sent to it
        self.robots = {}

    def is_main_document(self, request):
        try:
            return (request.is_navigation_request() and request.frame.parent_frame is None
                    and request.frame.page == self.page)
        except Exception:  # popups can ask before their frame exists
            return False

    def closed_to_robots(self, url):
        """Only real websites are asked. Each robots.txt is read once per scan."""
        if not getattr(self.network, "allows_public", False):
            return False
        parsed = parse_url(url)
        if parsed.host not in self.confirmed_hosts:
            return False  # files from other hosts are loaded as part of the page
        site = (parsed.scheme, parsed.host, parsed.port)
        if site not in self.robots:
            try:
                self.robots[site] = fetch_robots(url, self.confirmed_hosts, self.network,
                                                 self.budget)
            except Refused as refusal:
                self.robots[site] = refusal.code  # remembered, so it is not asked again
        rules = self.robots[site]
        if isinstance(rules, str):
            raise Refused(rules)
        return not path_allowed(url, rules)

    def check_site_rules(self, url):
        """Raise Refused if the analyzed site does not want this address requested."""
        if parse_url(url).host not in self.confirmed_hosts:
            return
        if self.stopped:
            raise Refused(self.stopped)
        if self.closed_to_robots(url):
            raise Refused("robots_disallowed")

    def handle_route(self, route):
        from playwright.sync_api import Error as PlaywrightError

        request = route.request
        try:
            main = self.is_main_document(request)
            try:
                self._answer(route, request, main)
            except Refused as refusal:
                self._record_refusal(request, refusal, main)
                # "aborted" keeps the page on screen when it tries to move on by itself,
                # for example by submitting a form. The attempt is still blocked.
                route.abort("aborted" if main and self.delivered else "blockedbyclient")
            except Exception:  # fail closed: any bug must block, not allow
                self.result.problems.add("check_crashed")
                self._record(request, "blocked")
                route.abort("blockedbyclient")
        except PlaywrightError:
            pass  # the page closed before an answer could be given

    def _answer(self, route, request, main):
        response = fetch(request.method, request.url, self.confirmed_hosts, self.network,
                         self.budget, follow_redirects=not main,
                         resource_type=request.resource_type, permit=self.check_site_rules)
        if response.redirect_to:
            self._record(request, "loaded")
            self.next_url = response.redirect_to
            route.abort("aborted")  # "aborted" leaves no error page behind
            return
        marked = "cf-mitigated" in response.headers
        challenged = marked or response.status in (403, 429, 503) and any(
            marker in response.body.lower() for marker in CHALLENGE_MARKERS)
        refused = (parse_url(request.url).host in self.confirmed_hosts
                   and (challenged or response.status in DENIED_STATUSES))
        if refused:
            self.stopped = "rate_limited" if response.status == 429 else "access_stopped"
        unusable = main and (response.status >= 400 or marked)
        if unusable and not self.delivered:
            # An error or challenge page is not the site, so it is never shown or analyzed.
            if challenged:
                self.result.failures.add("bot_challenge")
            elif response.status in DENIED_STATUSES:
                self.result.failures.add("access_denied")
            else:
                self.result.failures.add("main_page_http_error")
            route.abort("aborted")
            return
        if refused:
            self.result.problems.add(
                "rate_limited" if response.status == 429 else "access_restricted")
        if unusable:  # the page moved on by itself; what is already on screen is kept
            self._record(request, "failed")
            route.abort("aborted")
            return
        self._record(request, "loaded" if response.status < 400 else "failed")
        if main:
            self.result.final_url = request.url
        self.delivered = self.delivered or main
        route.fulfill(status=response.status, headers=response.headers, body=response.body)

    def _record(self, request, outcome, url=None):
        self.recorder.add(request.method, url or request.url, request.resource_type, outcome,
                          body=request.post_data_buffer)

    def _record_refusal(self, request, refusal, main):
        outcome = "blocked" if refusal.code in BLOCKING_CODES else "failed"
        if refusal.url and refusal.url != request.url:
            # A later redirect hop was refused: list both the hop and the original.
            self._record(request, outcome, url=refusal.url)
            self._record(request, "failed")
        else:
            self._record(request, outcome)
        page_itself = main and self.loading and not self.delivered
        if not page_itself and refusal.code in ("robots_disallowed", "robots_unreadable"):
            self.result.problems.add("robots_restricted")
        if page_itself:
            if refusal.code in ("dns_error", "certificate_error", "robots_disallowed",
                                "robots_unreadable"):
                self.result.failures.add(refusal.code)
            elif refusal.code in ("access_stopped", "rate_limited"):
                self.result.failures.add("access_denied")
            elif refusal.code == "time_limit":
                self.result.failures.add("main_page_timeout")
            elif refusal.code in BLOCKING_CODES:
                self.result.failures.add("blocked_redirect")
            else:
                self.result.failures.add("crash_before_evidence")

    def handle_websocket(self, websocket_route):
        # Not calling connect_to_server() means no server is ever contacted.
        try:
            self.budget.take_request()
        except Refused:
            pass  # it is closed either way
        self.recorder.add("GET", websocket_route.url, "websocket", "blocked")
        websocket_route.close()

    def navigate(self, url):
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        redirects = 0
        while url:
            self.next_url = None
            try:
                # The only place the browser is told where to go, so every destination is checked here.
                check_navigation(url, self.confirmed_hosts)
                if self.closed_to_robots(url):
                    self.result.failures.add("robots_disallowed")
                    return
            except Refused as refusal:
                if refusal.code in ("dns_error", "certificate_error", "robots_unreadable"):
                    self.result.failures.add(refusal.code)
                    return
                if refusal.code == "time_limit":
                    self.result.failures.add("main_page_timeout")
                    return
                self.recorder.add("GET", url, "document", "blocked")
                self.result.failures.add("blocked_redirect")
                return
            try:
                self.page.goto(url, timeout=self.budget.seconds_left() * 1000,
                               wait_until="commit")
            except (PlaywrightTimeout, Refused):
                self.result.failures.add("main_page_timeout")
                return
            except PlaywrightError:
                if not self.next_url and not self.result.failures:
                    self.result.failures.add("crash_before_evidence")
            url = self.next_url
            if url:
                redirects += 1
                if redirects > self.budget.limits.redirects:
                    self.budget.reached.add("redirect_limit")
                    self.result.failures.add("blocked_redirect")
                    return

    def wait_for_load(self):
        """A page that never finishes reading its own HTML has failed. One that is only
        slow to finish loading is still worth reading.
        """
        from playwright.sync_api import Error as PlaywrightError

        try:
            self.page.wait_for_function("() => document.readyState !== 'loading'",
                                        timeout=self.budget.seconds_left() * 1000)
        except (PlaywrightError, Refused):
            self.result.failures.add("main_page_timeout")
            return
        try:
            self.page.wait_for_load_state("load", timeout=min(self.budget.seconds_left(), 20) * 1000)
        except (PlaywrightError, Refused):
            pass

    def observe(self, settle_ms, inspect):
        self.wait_for_load()
        if self.result.failures:
            return
        try:
            left_ms = self.budget.seconds_left() * 1000
            self.page.wait_for_timeout(min(settle_ms, left_ms))
            if left_ms < settle_ms:
                self.budget.reached.add("time_limit")  # the page was not watched as long as planned
        except Refused:
            pass  # already noted as a reached limit
        try:
            # A few seconds are allowed even at the time limit, to read what did load.
            remaining = max(self.budget.deadline - time.monotonic(), 3)
            self.result.page_code, self.result.consent = capture(self.page, remaining * 1000)
        except Exception:
            self.result.problems.add("check_crashed")
        if inspect:
            inspect(self.page)


def load_page(url, confirmed_hosts, network, budget, proxy, recorder, profile_folder,
              settle_ms, inspect=None):
    from playwright.sync_api import sync_playwright

    load = _PageLoad(url, confirmed_hosts, network, budget, recorder)
    _write_preferences(profile_folder)
    try:
        with sync_playwright() as playwright:
            context = playwright.chromium.launch_persistent_context(
                str(profile_folder),
                headless=True,
                channel="chromium",
                chromium_sandbox=True,
                # "<-loopback>" removes Chromium's habit of skipping the proxy for localhost.
                proxy={"server": proxy.url, "bypass": "<-loopback>"},
                args=CHROMIUM_FLAGS,
                service_workers="block",
                accept_downloads=False,
                permissions=[],
            )
            try:
                context.route("**/*", load.handle_route)
                context.route_web_socket(re.compile(".*"), load.handle_websocket)
                keeper = context.pages[0]  # stays open to process events after the close
                load.page = context.new_page()
                devtools = context.new_cdp_session(load.page)
                devtools.on("Network.requestWillBeSent", recorder.add_initiator)
                devtools.send("Network.enable")
                load.navigate(url)
                load.loading = False
                if not load.result.failures:
                    load.observe(settle_ms, inspect)
                load.page.close(run_before_unload=True)
                keeper.wait_for_timeout(1500)  # lets requests made while closing arrive
            finally:
                context.close()
    except Refused:
        raise
    except Exception:
        if load.loading:
            load.result.failures.add("crash_before_evidence")
        else:
            load.result.problems.add("check_crashed")
    return load.result


def _write_preferences(profile_folder):
    default_folder = profile_folder / "Default"
    default_folder.mkdir()
    (default_folder / "Preferences").write_text(json.dumps(PROFILE_PREFERENCES), encoding="utf-8")
