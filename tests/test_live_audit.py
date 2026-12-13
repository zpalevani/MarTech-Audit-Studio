"""Auditing as if a site were real: public-mode rules against servers on this computer."""

import json
import socket
from unittest import mock

import pytest

from audit_app.jobs import worker_environment
from audit_app.worker import audit
from live_scanner import browser, public_network
from live_scanner.address_guard import Refused, check_target, parse_url
from live_scanner.allow_list import is_allowed
from live_scanner.fixture_network import FixtureNetwork, find_openssl
from live_scanner.public_network import PublicNetwork, normalize_url
from live_scanner.scanner import ScanRefused

pytest.importorskip("playwright")
pytestmark = pytest.mark.skipif(not find_openssl(), reason="openssl not found")


class PublicStandIn(FixtureNetwork):
    """Real-website rules (third-party files, synthetic=False) with local servers."""

    allows_public = True


PAGE = b"""<!doctype html><html><head>
<link rel="preconnect" href="https://preconnect.example">
<link rel="dns-prefetch" href="//prefetch-name.example">
<link rel="prefetch" href="https://prefetch.example/x">
<script src="https://cdn.other.example/library.js"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){ dataLayer.push(arguments); }
  gtag('consent', 'default', {ad_storage: 'denied'});
  gtag('config', 'G-ABCD1234');
</script></head><body>
<form id="order" method="post" action="/order"><input name="email" value="person@example.com"></form>
<img src="https://pixel.other.example/seen.gif">
<a id="get" href="https://www.shop.example/file.bin" download>file</a>
<script>
  document.getElementById('get').click();
  document.getElementById('order').submit();
  fetch('https://www.facebook.com/tr?id=1234567890&ev=PageView');
  fetch('https://www.facebook.com/tr?id=1234567890&ev=PageView');
  fetch('/g/collect?v=2&tid=G-ABCD1234&en=page_view');
  fetch('https://cdn.other.example/data.json');
</script></body></html>"""

SITES = {
    "www.shop.example": {"/": (200, {"Content-Type": "text/html"}, PAGE)},
    "shop.example": {"/": (301, {"Location": "https://www.shop.example/"}, b"")},
    "cdn.other.example": {"/library.js": (200, {"Content-Type": "text/javascript"}, b"window.ok = 1")},
    "pixel.other.example": {},
    "www.facebook.com": {},
}


@pytest.fixture(scope="module")
def run():
    with PublicStandIn(SITES) as network:
        result = audit("shop.example", network, settle_ms=2500)
        yield result, list(network.requests)


def test_a_live_report_is_labelled_as_observed_not_synthetic(run):
    report = run[0]["report"]
    assert report["synthetic"] is False
    assert "real website" in report["data_notice"]
    assert "SYNTHETIC" not in run[0]["html"]
    assert report["run"]["final_url"] == "https://www.shop.example/"  # bare name to www
    assert "Recommended actions" in run[0]["html"]


def test_tracking_and_forms_never_reach_a_server(run):
    requests = run[1]
    assert {r["method"] for r in requests} <= {"GET", "HEAD"}
    assert not [r for r in requests if r["host"] in ("www.facebook.com", "pixel.other.example")]
    assert not [r for r in requests if "collect" in r["path"] or r["path"] in ("/order", "/data.json")]
    assert [r for r in requests if r["path"] == "/library.js"]  # third-party script did load


def test_the_report_holds_what_was_observed(run):
    report = run[0]["report"]
    meta = [row for row in report["inventory"] if row["platform_key"] == "meta"]
    assert meta[0]["state"] == "Attempted, blocked"
    assert any(f["status"] == "Potential issue" for f in report["findings"])
    hosts = {row["host"]: row for row in report["third_party_hosts"]}
    assert hosts["cdn.other.example"]["loaded"] == 1
    assert hosts["pixel.other.example"]["blocked"] >= 1
    assert "person@example.com" not in json.dumps(run[0])


def test_the_browser_looks_up_no_names_and_connects_only_to_the_proxy(tmp_path):
    """Chromium's own network log, so DNS and preconnect are measured rather than assumed."""
    log = tmp_path / "net-log.json"
    flags = browser.CHROMIUM_FLAGS + [f"--log-net-log={log}", "--net-log-capture-mode=Default"]
    ports = []

    from live_scanner import scanner
    original = scanner.DenyProxy.__enter__

    def enter(proxy):
        original(proxy)
        ports.append(proxy.port)
        return proxy

    with mock.patch.object(browser, "CHROMIUM_FLAGS", flags), \
            mock.patch.object(scanner.DenyProxy, "__enter__", enter), \
            PublicStandIn(SITES) as network:
        audit("https://www.shop.example/", network, settle_ms=2500)

    data = json.loads(log.read_text(encoding="utf-8"))
    names = {number: name for name, number in data["constants"]["logEventTypes"].items()}
    events = [(names[e["type"]], e.get("params", {})) for e in data["events"]]
    connected = {p["address"] for name, p in events if name == "TCP_CONNECT_ATTEMPT" and "address" in p}
    assert connected == {f"127.0.0.1:{ports[0]}"}, connected
    assert not [name for name, _ in events if name.startswith("DNS_TRANSACTION")]
    # Chromium "connects" a UDP socket to a public address to see whether IPv6 works. That
    # sends nothing; this checks that no datagram was in fact sent.
    assert not [name for name, _ in events if name == "UDP_BYTES_SENT"]


@pytest.mark.parametrize("typed", [
    "http://127.0.0.1/", "http://localhost/", "http://10.0.0.5/", "http://[::1]/",
    "http://169.254.169.254/latest/meta-data/", "http://router.local/", "http://intranet/",
    "file:///c:/windows/win.ini", "https://user:pw@example.com/", "https://example.com:8443/",
    "http://2130706433/",
])
def test_private_and_odd_addresses_are_refused_before_any_browser(typed):
    with mock.patch("live_scanner.scanner.load_page") as load, pytest.raises(ScanRefused):
        audit(typed, PublicNetwork())
    load.assert_not_called()


def test_a_name_that_resolves_to_a_private_address_is_refused(monkeypatch):
    answers = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.1", 443))]
    monkeypatch.setattr(public_network.socket, "getaddrinfo", lambda *a, **k: answers)
    with pytest.raises(Refused, match="forbidden_address"):
        check_target("https://innocent.example.com/", PublicNetwork())


def test_a_slow_name_lookup_is_abandoned(monkeypatch):
    import time
    monkeypatch.setattr(public_network, "LOOKUP_SECONDS", 0.2)
    monkeypatch.setattr(public_network.socket, "getaddrinfo", lambda *a, **k: time.sleep(2))
    with pytest.raises(Refused, match="dns_error"):
        PublicNetwork().lookup("slow.example.com", 443)


def test_typed_addresses_are_completed():
    assert normalize_url(" example.com/shop ") == (
        "https://example.com/shop", {"example.com", "www.example.com"})


def test_other_hosts_only_give_up_static_files():
    def allowed(url, kind):
        return is_allowed("GET", parse_url(url), {"shop.example"}, kind, third_party_files=True)

    assert allowed("https://cdn.other.example/a.js", "script")
    assert allowed("https://fonts.other.example/a.woff2", "font")
    assert not allowed("https://cdn.other.example/a.gif", "image")
    assert not allowed("https://cdn.other.example/data.js", "xhr")
    assert not allowed("http://cdn.other.example/a.js", "script")
    assert not allowed("https://cdn.other.example/collect", "script")
    assert not allowed("https://shop.example/g/collect", "fetch")  # tagging server on own domain


def test_the_worker_gets_no_secrets_or_debug_settings(monkeypatch):
    for name in ("AUDIT_ACCESS_KEY", "TAVILY_API_KEY", "DEBUG", "PWDEBUG", "HTTPS_PROXY", "SSLKEYLOGFILE"):
        monkeypatch.setenv(name, "x")
    assert not {"AUDIT_ACCESS_KEY", "TAVILY_API_KEY", "DEBUG", "PWDEBUG", "HTTPS_PROXY",
                "SSLKEYLOGFILE"} & set(worker_environment())


TCP_WEBRTC = b"""<script>
const connection = new RTCPeerConnection({iceServers: [
  {urls: 'turn:127.0.0.1:PORT?transport=tcp', username: 'a', credential: 'b'}]});
connection.createDataChannel('x');
connection.createOffer().then((offer) => connection.setLocalDescription(offer));
</script>"""


def connections_waiting(listener):
    count = 0
    try:
        while True:
            listener.accept()[0].close()
            count += 1
    except TimeoutError:
        return count


def test_webrtc_over_tcp_cannot_get_past_the_proxy():
    from playwright.sync_api import sync_playwright

    with socket.create_server(("127.0.0.1", 0)) as decoy:
        decoy.settimeout(0.5)
        body = TCP_WEBRTC.replace(b"PORT", str(decoy.getsockname()[1]).encode())
        site = {"/": (200, {"Content-Type": "text/html"}, body)}
        with PublicStandIn({"www.shop.example": site, "shop.example": site}) as network:
            # CONTROL, unguarded and loopback only: proves the page really opens the connection.
            with sync_playwright() as playwright:
                plain = playwright.chromium.launch(channel="chromium")
                page = plain.new_page()
                page.set_content(body.decode())
                page.wait_for_timeout(3000)
                plain.close()
            assert connections_waiting(decoy) > 0, "control connected to nothing"

            audit("https://www.shop.example/", network, settle_ms=3000)
        assert connections_waiting(decoy) == 0
