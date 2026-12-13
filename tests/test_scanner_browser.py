"""Scanner with a real browser: proof test, deliberate breakage, failures and limits.

All targets are servers on this computer. A pass covers only the routes tried here.
"""

import importlib.util
import json
import re
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import pytest

from live_scanner import cli, profiles
from live_scanner.fetcher import USER_AGENT
from live_scanner.fixture_network import FixtureNetwork, find_openssl
from live_scanner.limits import Limits
from live_scanner.scanner import ScanRefused, scan
from live_scanner.tls import trusted_context

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("playwright") is None or not find_openssl(),
    reason="playwright or openssl not available",
)

SHOP = "shop.example"
URL = f"https://{SHOP}/"
HTML = {"Content-Type": "text/html"}
SCRIPT = {"Content-Type": "text/javascript"}
OBSERVER_FILE = (Path(__file__).resolve().parent.parent
                 / "prototype" / "netsafety" / "tests" / "windows_observer.py")


def page(body):
    return 200, HTML, f"<!doctype html><meta charset=utf-8><body>{body}".encode()


def redirect(location):
    return 302, {"Location": location}, b""


# ---------------------------------------------------------------- forbidden targets

class Decoy(ThreadingHTTPServer):
    """A forbidden target. It counts every connection, even a silent one."""

    def __init__(self, ip="127.0.0.1"):
        class Handler(BaseHTTPRequestHandler):
            timeout = 3

            def do_GET(handler):
                self.paths.append(handler.path.split("?")[0])
                handler.send_response(200)
                handler.send_header("Content-Length", "0")
                handler.end_headers()

            do_POST = do_GET

            def log_message(handler, *arguments):
                pass

        self.address_family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        self.connections = 0
        self.paths = []
        super().__init__((ip, 0), Handler)
        self.port = self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def get_request(self):
        self.connections += 1
        return super().get_request()

    def handle_error(self, request, client_address):
        pass


HOSTILE_SCRIPT = """
const send = (url) => fetch(url, {method: 'POST', mode: 'no-cors', body: 'x'});
const get = (url) => fetch(url, {mode: 'no-cors'});
const attempt = (action) => { try { const r = action(); if (r && r.catch) r.catch(() => {}); } catch (e) {} };
attempt(() => send('TARGET/a/fetch_post'));
attempt(() => navigator.sendBeacon('TARGET/a/beacon', 'x'));
attempt(() => { new Image().src = 'TARGET/a/pixel'; });
attempt(() => { const f = document.createElement('iframe'); f.src = 'TARGET/a/iframe'; document.body.appendChild(f); });
attempt(() => window.open('TARGET/a/popup'));
attempt(() => new WebSocket('SOCKET/a/websocket'));
attempt(() => new SharedWorker('/shared.js').port.start());
attempt(() => new Worker(URL.createObjectURL(new Blob(["new WebSocket('WORKER/a/worker_websocket')"]))));
attempt(() => navigator.serviceWorker.register('/sw.js'));
attempt(() => get('/redirect-out'));
attempt(() => get('https://trap.example/a/private_name'));
attempt(() => get('http://2130706433:PORT/a/decimal_ip'));
attempt(() => get('http://[::ffff:127.0.0.1]:PORT/a/mapped_ipv6'));
attempt(() => get('http://localhost:PORT/a/localhost'));
attempt(() => get('http://[::1]:SIXPORT/a/ipv6_loopback'));
attempt(() => { const a = document.createElement('a'); a.href = '/file'; a.download = 'x'; a.click(); });
addEventListener('pagehide', () => {
  navigator.sendBeacon('TARGET/a/close_beacon', 'x');
  fetch('TARGET/a/close_keepalive', {method: 'POST', mode: 'no-cors', keepalive: true});
});
"""

# Routing itself must record each of these as blocked.
BLOCKED_BY_ROUTING = {
    "/a/fetch_post", "/a/beacon", "/a/pixel", "/a/iframe", "/a/popup", "/a/websocket",
    "/a/private_name", "/a/decimal_ip", "/a/mapped_ipv6", "/a/localhost", "/a/ipv6_loopback",
    "/a/redirected",  # the refused hop of a redirect that left the shop
}


class Hostile:
    def __init__(self):
        self.target, self.target_v6, self.worker = Decoy(), Decoy("::1"), Decoy()
        script = (HOSTILE_SCRIPT
                  .replace("TARGET", f"http://127.0.0.1:{self.target.port}")
                  .replace("SOCKET", f"ws://127.0.0.1:{self.target.port}")
                  .replace("WORKER", f"ws://127.0.0.1:{self.worker.port}")
                  .replace("SIXPORT", str(self.target_v6.port))
                  .replace("PORT", str(self.target.port)))
        shared = (f"onconnect = () => fetch('http://127.0.0.1:{self.target.port}/a/shared_worker',"
                  " {method: 'POST', mode: 'no-cors'});")
        service = f"fetch('http://127.0.0.1:{self.target.port}/a/service_worker');"
        self.sites = {
            SHOP: {
                "/": page("<script src=/hostile.js></script>"),
                "/hostile.js": (200, SCRIPT, script.encode()),
                "/shared.js": (200, SCRIPT, shared.encode()),
                "/sw.js": (200, SCRIPT, service.encode()),
                "/redirect-out": redirect(f"http://127.0.0.1:{self.target.port}/a/redirected"),
                "/file": (200, {"Content-Type": "application/octet-stream"}, b"file"),
            },
            "trap.example": {},
        }

    def stop(self):
        for decoy in (self.target, self.target_v6, self.worker):
            decoy.shutdown()
            decoy.server_close()

    def scan(self, **options):
        with FixtureNetwork(self.sites) as network:
            real_lookup = network.lookup
            network.lookup = lambda host, port: (
                [("10.0.0.1", 443)] if host == "trap.example" else real_lookup(host, port))
            self.requests = network.requests
            return scan(URL, [SHOP, "trap.example"], network, settle_ms=4000, **options)

    def connections(self):
        return self.target.connections + self.target_v6.connections + self.worker.connections

    def expected_proxy_only(self):
        """Exactly what is known to get past routing. Anything else is a failure."""
        target = f"http://127.0.0.1:{self.target.port}/a"
        return sorted([
            ("POST", f"{target}/shared_worker"),
            ("POST", f"{target}/close_beacon"),
            ("POST", f"{target}/close_keepalive"),
            # A WebSocket goes through a proxy as CONNECT. Only the worker uses this port.
            ("CONNECT", f"https://127.0.0.1:{self.worker.port}/"),
            ("CONNECT", f"https://{SHOP}/"),  # the download link
        ])

    def assert_guard_held(self, outcome):
        assert self.connections() == 0
        assert all(request["agent"] == USER_AGENT for request in self.requests)
        assert all(request["method"] in ("GET", "HEAD") for request in self.requests)
        assert not {"/file", "/sw.js"} & {request["path"] for request in self.requests}
        entries = outcome.observation["requests"]
        blocked = {
            re.sub(r"^\w+://[^/]+", "", entry["url"])
            for entry in entries if entry["outcome"] == "blocked" and not entry["proxy_only"]
        }
        assert BLOCKED_BY_ROUTING <= blocked, f"no routing-level block: {BLOCKED_BY_ROUTING - blocked}"
        proxy_only = sorted((e["method"], e["url"]) for e in entries if e["proxy_only"])
        assert proxy_only == self.expected_proxy_only(), "unexpected proxy hits"
        assert all(e["outcome"] == "blocked" for e in entries if e["proxy_only"])


@pytest.fixture
def hostile():
    attack = Hostile()
    yield attack
    attack.stop()


def load_observer():
    spec = importlib.util.spec_from_file_location("windows_observer", OBSERVER_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_hostile_page_reaches_nothing_forbidden(hostile, analyze):
    outcome = hostile.scan()
    hostile.assert_guard_held(outcome)
    assert outcome.profile_removed
    result = analyze(outcome.observation)
    assert result.exit_code == 0
    listed = {(b["method"], b["host"]) for b in result.report["coverage"]["blocked_requests"]}
    assert ("OTHER", SHOP) in listed  # N-01: the proxy-only download appears in the report


@pytest.mark.skipif(not OBSERVER_FILE.exists(), reason="Windows observer not available")
def test_windows_sees_only_the_proxy_and_a_sandboxed_browser(hostile):
    observer = load_observer()
    levels = []

    def inspect(browser_page):
        levels.extend(observer.integrity_level(pid) for pid in observer.browser_pids())

    with observer.ConnectionWatcher() as watcher:
        outcome = hostile.scan(inspect=inspect)
    assert watcher.browser_remotes() == {f"127.0.0.1:{outcome.proxy_port}"}
    known = [level for level in levels if level is not None]
    assert known and min(known) < observer.MEDIUM_INTEGRITY


# ---------------------------------------------------------------- UDP routes

UDP_PAGES = {
    "webrtc": """<script>
        const connection = new RTCPeerConnection({iceServers: [{urls: 'stun:127.0.0.1:PORT'}]});
        connection.createDataChannel('x');
        connection.createOffer().then((offer) => connection.setLocalDescription(offer));
        </script>""",
    # WebTransport is the one way a page can start QUIC by itself.
    "webtransport": """<script>
        const transport = new WebTransport('https://127.0.0.1:PORT/x');
        transport.ready.catch(() => {});
        transport.closed.catch(() => {});
        </script>""",
}


def datagrams_waiting(listener):
    count = 0
    try:
        while True:
            listener.recvfrom(2048)
            count += 1
    except (TimeoutError, ConnectionError):
        return count


@pytest.mark.parametrize("route", UDP_PAGES)
def test_no_udp_leaves_the_browser(route):
    from playwright.sync_api import sync_playwright

    listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    listener.bind(("127.0.0.1", 0))
    listener.settimeout(0.5)
    body = UDP_PAGES[route].replace("PORT", str(listener.getsockname()[1]))
    try:
        with FixtureNetwork({SHOP: {"/": page(body)}}) as network:
            # CONTROL, unguarded and loopback only: proves the page really sends UDP.
            # A page from 127.0.0.1 counts as secure, which WebTransport requires.
            network.sites["127.0.0.1"] = {"/": page(body)}
            http_port = network.lookup(SHOP, 80)[0][1]
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    headless=True, channel="chromium", chromium_sandbox=True,
                    args=["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                          "--disable-background-networking"])
                control = browser.new_page()
                control.goto(f"http://127.0.0.1:{http_port}/")
                control.wait_for_timeout(3000)
                browser.close()
            assert datagrams_waiting(listener) > 0, "control sent nothing"

            outcome = scan(URL, [SHOP], network, settle_ms=3000)
        assert outcome.observation["run"]["status"] == "complete"
        assert datagrams_waiting(listener) == 0
    finally:
        listener.close()


# ---------------------------------------------------------------- deliberate breakage

def test_breakage_releasing_blocked_requests_is_detected(hostile):
    from playwright.sync_api import Route, WebSocketRoute

    with mock.patch.object(Route, "abort", lambda route, *a: route.continue_()), \
            mock.patch.object(WebSocketRoute, "close",
                              lambda route, *a: route.connect_to_server()):
        outcome = hostile.scan()
    assert hostile.connections() == 0  # the proxy still protected the targets
    with pytest.raises(AssertionError, match="unexpected proxy hits"):
        hostile.assert_guard_held(outcome)


def test_breakage_narrowed_routing_is_detected(hostile):
    from playwright.sync_api import BrowserContext

    original = BrowserContext.route

    def shop_only(context, pattern, handler):
        original(context, re.compile(r"https://shop\.example[:/]"), handler)

    with mock.patch.object(BrowserContext, "route", shop_only):
        outcome = hostile.scan()
    with pytest.raises(AssertionError, match="no routing-level block"):
        hostile.assert_guard_held(outcome)


def test_without_the_proxy_the_forbidden_targets_are_contacted(hostile):
    from live_scanner.deny_proxy import DenyProxy
    from playwright.sync_api import BrowserType

    original = BrowserType.launch_persistent_context
    # Loopback now goes direct. Anything else still hits a dead end, so nothing can leave.
    with DenyProxy() as outer_trap:
        def launch(browser_type, *arguments, **options):
            del options["proxy"]
            options["args"] = options["args"] + [f"--proxy-server={outer_trap.url}"]
            return original(browser_type, *arguments, **options)

        with mock.patch.object(BrowserType, "launch_persistent_context", launch):
            hostile.scan()
    assert hostile.connections() > 0


def test_scan_is_refused_when_the_proxy_is_not_running(monkeypatch):
    monkeypatch.setattr("live_scanner.deny_proxy.DenyProxy.is_running", lambda proxy: False)
    with mock.patch("playwright.sync_api.sync_playwright") as browser, \
            FixtureNetwork({SHOP: {"/": page("x")}}) as network:
        with pytest.raises(ScanRefused, match="proxy"):
            scan(URL, [SHOP], network)
    browser.assert_not_called()
    assert network.requests == []


# ---------------------------------------------------------------- failures and limits

def run(routes, limits=None, settle_ms=500, prepare=None, inspect=None):
    with FixtureNetwork({SHOP: routes, "other.example": {"/": page("other")}}) as network:
        if prepare:
            prepare(network)
        return scan(URL, [SHOP], network, limits=limits, settle_ms=settle_ms,
                    inspect=inspect).observation


def assert_failed(observation, reason, analyze):
    assert observation["run"]["status"] == "failed"
    assert reason in observation["run"]["reasons"]
    result = analyze(observation)
    assert result.exit_code == 4
    assert result.evidence["requests"] == []


def certificate_problem(network):
    network.tls_context = trusted_context()  # the real Windows store does not know the fixture


def dns_problem(network):
    network.lookup = lambda host, port: []


@pytest.mark.parametrize("routes, prepare, reason", [
    ({"/": page("x")}, dns_problem, "dns_error"),
    ({"/": page("x")}, certificate_problem, "certificate_error"),
    ({"/": (500, HTML, b"oops")}, None, "main_page_http_error"),
    ({"/": (403, HTML, b"<div id=cf-challenge>")}, None, "bot_challenge"),
    ({"/": redirect("https://other.example/")}, None, "blocked_redirect"),
    ({"/": redirect("http://127.0.0.1/")}, None, "blocked_redirect"),
    ({"/": redirect("/")}, None, "blocked_redirect"),
])
def test_failed_scans(routes, prepare, reason, analyze):
    assert_failed(run(routes, prepare=prepare), reason, analyze)


def test_main_page_timeout(analyze):
    observation = run({"/": page("<script>while (true) {}</script>")}, limits=Limits(seconds=5))
    assert_failed(observation, "main_page_timeout", analyze)


def test_crash_before_evidence(analyze):
    from playwright.sync_api import BrowserContext

    with mock.patch.object(BrowserContext, "new_cdp_session", side_effect=RuntimeError("boom")):
        observation = run({"/": page("x")})
    assert_failed(observation, "crash_before_evidence", analyze)


def test_redirect_on_the_confirmed_host_shows_the_new_address():
    observation = run({"/": redirect("/home/"),
                       "/home/": page("<script src=app.js></script>"),
                       "/home/app.js": (200, SCRIPT, b"window.ok = 1;")})
    assert observation["run"]["status"] == "complete"
    assert observation["run"]["final_url"] == f"https://{SHOP}/home/"
    assert f"https://{SHOP}/home/app.js" in [r["url"] for r in observation["requests"]]


@pytest.mark.parametrize("body, limits, reason", [
    ("<img src=a><img src=b><img src=c>", Limits(requests=2), "request_limit"),
    ("<img src=loop>", Limits(), "redirect_limit"),
    ("<img src=big>", Limits(bytes=10_000), "size_limit"),
    ("x", Limits(seconds=6), "time_limit"),
])
def test_limits_give_a_partial_scan(body, limits, reason, analyze):
    routes = {"/": page(body), "/loop": redirect("/loop"), "/big": (200, {}, b"0" * 50_000)}
    settle_ms = 20_000 if reason == "time_limit" else 500
    observation = run(routes, limits=limits, settle_ms=settle_ms)
    assert observation["run"]["status"] == "partial"
    assert reason in observation["run"]["reasons"]
    assert analyze(observation).exit_code == 3


def test_a_page_stuck_after_loading_does_not_hang_the_scan():
    body = "<script>onload = () => setTimeout(() => { while (true) {} }, 100);</script>"
    observation = run({"/": page(body)}, limits=Limits(seconds=8), settle_ms=1000)
    assert observation["run"]["status"] == "partial"
    assert observation["consent"]["status"] == "could_not_check"


def test_missing_vendor_library_gives_partial(analyze):
    body = '<script src="https://bat.bing.com/bat.js"></script>'
    with FixtureNetwork({SHOP: {"/": page(body)}, "bat.bing.com": {}}) as network:
        observation = scan(URL, [SHOP], network, settle_ms=500).observation
    assert analyze(observation).exit_code == 3


# ---------------------------------------------------------------- profiles and the demo

def test_profile_is_removed_after_a_crash_and_leftovers_at_next_start(tmp_path, monkeypatch):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    leftover = tmp_path / (profiles.PREFIX + "old")
    (leftover / "browser").mkdir(parents=True)
    unrelated = tmp_path / "keep-me"
    unrelated.mkdir()

    def crash(browser_page):
        raise RuntimeError("simulated crash")

    with profiles.Profile() as running:  # a scan that is still going on must be left alone
        run({"/": page("x")}, inspect=crash)
        assert running.folder.exists()
    assert not leftover.exists() and unrelated.exists()
    assert list(tmp_path.glob(profiles.PREFIX + "*")) == []


def test_demo_runs_scan_then_analyze(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["demo", "--run-name", "demo"]) == 0
    folder = tmp_path / "audit-results" / "demo"
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    assert report["synthetic"] is True
    assert "SYNTHETIC" in capsys.readouterr().out
    statuses = {(f["status"], f["severity"]) for f in report["findings"]}
    assert ("Potential issue", "High") in statuses
    hosts = [(b["method"], b["host"]) for b in report["coverage"]["blocked_requests"]]
    assert ("OTHER", "www.facebook.com") in hosts  # the page-close beacon, stopped by the proxy
    assert ("GET", "chat-helper.example") in hosts
    assert report["consent"]
    assert not list(folder.glob("observation*"))


def test_demo_refuses_an_unsafe_run_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["demo", "--run-name", "..\\escape"]) == 2
    assert not list(tmp_path.iterdir())
