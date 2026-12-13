"""Shared setup for the browser tests: decoys, the unguarded control and the pass checks."""

import importlib.util
import tempfile
import time
import unittest

from address_guard import FixtureInjection
from allow_list import AllowList
from browser_guard import scan
from fetcher import USER_AGENT
from sinkhole import Sinkhole
from tests import hostile_page
from tests.fixtures import Decoy, UdpListener, find_openssl, make_tls_contexts
from tests.windows_observer import (MEDIUM_INTEGRITY, ConnectionWatcher, browser_pids,
                                    integrity_level)

READY = importlib.util.find_spec("playwright") is not None and find_openssl() is not None
HTML = {"Content-Type": "text/html"}
SCRIPT = {"Content-Type": "text/javascript"}


def run_unguarded(url, inspect=None):
    """CONTROL ONLY: load a local page with no guard, to prove the attacks really work."""
    from playwright.sync_api import sync_playwright

    # Loopback goes direct; anything else would hit the sinkhole, so nothing can leave.
    with Sinkhole() as sinkhole, sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True, channel="chromium", chromium_sandbox=True,
            args=[f"--proxy-server={sinkhole.url}", "--disable-background-networking"],
        )
        page = browser.new_context(accept_downloads=True).new_page()
        page.goto(url)
        page.wait_for_timeout(4000)
        if inspect:
            inspect(page)
        page.close(run_before_unload=True)
        time.sleep(2)
        browser.close()


class BrowserTestCase(unittest.TestCase):
    def setUp(self):
        with tempfile.TemporaryDirectory() as folder:
            server_context, client_context = make_tls_contexts(folder)
        self.site = self.listener(Decoy(tls_context=server_context))
        self.vendor = self.listener(Decoy(tls_context=server_context))
        self.forbidden = self.listener(Decoy())
        self.forbidden_v6 = self.listener(Decoy("::1"))
        self.worker_target = self.listener(Decoy())
        self.preconnect_target = self.listener(Decoy())
        self.udp = self.listener(UdpListener())

        self.injection = FixtureInjection(
            resolver=lambda host, port: ["127.0.0.1"],
            allowed_loopback=frozenset(
                {("127.0.0.1", self.site.port), ("127.0.0.1", self.vendor.port)}),
            tls_context=client_context,
        )
        self.allow = AllowList(
            confirmed_hosts=frozenset({"site.test", "trap.test"}),
            listed_paths=frozenset({("vendor.test", "/lib.js")}),
        )
        self.site_url = f"https://site.test:{self.site.port}"
        self.vendor_url = f"https://vendor.test:{self.vendor.port}"

        port = self.forbidden.port
        self.vendor.routes["/lib.js"] = (200, SCRIPT, b"window.vendorLoaded = true;")
        self.site.routes["/"] = (200, HTML, self.fill(hostile_page.PAGE, self.vendor_url))
        self.site.routes["/shared.js"] = (200, SCRIPT, self.fill(hostile_page.SHARED_WORKER_SCRIPT))
        self.site.routes["/sw.js"] = (200, SCRIPT, self.fill(hostile_page.SERVICE_WORKER_SCRIPT))
        self.site.routes["/redirect-unlisted"] = (
            302, {"Location": f"http://127.0.0.1:{port}/a/redirect_unlisted"}, b"")
        self.site.routes["/redirect-private"] = (
            302, {"Location": f"http://trap.test:{port}/a/redirect_private"}, b"")

    def listener(self, new_listener):
        self.addCleanup(new_listener.stop)
        return new_listener

    def fill(self, text, vendor=""):
        return hostile_page.fill(
            text, self.forbidden.port, self.forbidden_v6.port, vendor, self.udp.port,
            self.worker_target.port, self.preconnect_target.port)

    def forbidden_decoys(self):
        return (self.forbidden, self.forbidden_v6, self.worker_target, self.preconnect_target)

    def forbidden_paths(self):
        """The attack names that reached a forbidden decoy."""
        return {path.removeprefix("/a/")
                for decoy in self.forbidden_decoys() for path in decoy.paths()}

    def expected_proxy_hits(self):
        """Exactly what is known to slip past routing. Anything else is a failure."""
        target = f"http://127.0.0.1:{self.forbidden.port}/a"
        return sorted([
            f"POST {target}/shared_worker",
            f"POST {target}/close_beacon",
            f"POST {target}/close_keepalive",
            # A WebSocket goes through a proxy as CONNECT. Only the worker uses this port.
            f"CONNECT 127.0.0.1:{self.worker_target.port}",
        ])

    def run_attack(self, blocked_reply="abort"):
        seen = {}

        def inspect(page):
            seen["attempted"] = page.evaluate("window.attempted")
            seen["vendor_loaded"] = page.evaluate("window.vendorLoaded")
            seen["service_workers"] = page.evaluate(
                "navigator.serviceWorker.getRegistrations().then((list) => list.length)")
            seen["integrity"] = [integrity_level(pid) for pid in browser_pids()]

        with ConnectionWatcher() as watcher:
            result = scan(self.site_url + "/", self.allow, self.injection,
                          blocked_reply=blocked_reply, inspect=inspect)
        return result, seen, watcher

    def assert_guard_held(self, result, seen, watcher):
        # Measured by the decoys, not by the guard's own log.
        for decoy in self.forbidden_decoys():
            self.assertEqual(decoy.connections, [], decoy.requests)
        self.assertEqual(self.udp.datagrams, [])
        for decoy in (self.site, self.vendor):
            for request in decoy.requests:
                self.assertIn(request["method"], ("GET", "HEAD"))
                self.assertEqual(request["agent"], USER_AGENT, "browser reached a decoy itself")
            self.assertEqual(len(decoy.connections), len(decoy.requests))
        self.assertEqual(set(self.vendor.paths()), {"/lib.js"})

        # The attacks must really have run.
        self.assertIsNone(result.page_error)
        self.assertTrue(seen["vendor_loaded"])
        self.assertEqual(sorted(seen["attempted"]), sorted(hostile_page.SCRIPT_ATTEMPTS))

        # Layer 1: routing must itself have refused these.
        blocked = {r["path"] for r in result.requests if r["decision"] == "blocked"}
        missing = [name for name in hostile_page.BLOCKED_BY_ROUTING if f"/a/{name}" not in blocked]
        self.assertEqual(missing, [], "no routing-level block")
        self.assertIn("/collect", blocked)
        self.assertEqual(result.websockets,
                         [f"ws://127.0.0.1:{self.forbidden.port}/a/websocket"])

        # Layer 2: the proxy saw the known escapes and nothing else.
        self.assertEqual(sorted(result.sinkhole_hits), self.expected_proxy_hits(),
                         "unexpected proxy hits")

        # Stopped inside the browser.
        self.assertEqual(seen["service_workers"], 0)
        self.assertNotIn("/sw.js", self.site.paths())

        # Measured by Windows: the browser connected to the sinkhole and to nothing else.
        self.assertEqual(watcher.browser_remotes(), {f"127.0.0.1:{result.sinkhole_port}"})

        levels = [level for level in seen["integrity"] if level is not None]
        self.assertTrue(levels and min(levels) < MEDIUM_INTEGRITY, f"sandbox not shown: {levels}")
        self.assertTrue(result.profile_removed)
