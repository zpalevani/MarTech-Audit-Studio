"""Break the guard on purpose. These prove the proof test can fail, and what the proxy is for.

The breakage is done here by patching Playwright; product code has no switch for it.
All targets are decoys on this computer.
"""

import re
import unittest
from unittest import mock

from sinkhole import Sinkhole
from tests.proof_base import READY, BrowserTestCase


@unittest.skipUnless(READY, "playwright or openssl not available")
class BrokenGuardTests(BrowserTestCase):
    def test_suite_fails_if_blocked_requests_are_released(self):
        from playwright.sync_api import Route, WebSocketRoute

        def release(route, *arguments):
            route.continue_()

        def connect(websocket_route, *arguments):
            websocket_route.connect_to_server()

        with mock.patch.object(Route, "abort", release), \
                mock.patch.object(WebSocketRoute, "close", connect):
            result, seen, watcher = self.run_attack()

        print(f"\nreleased-requests proxy hits: {result.sinkhole_hits}")
        # The decoys stay clean thanks to the proxy, so the suite must notice another way.
        for decoy in self.forbidden_decoys():
            self.assertEqual(decoy.connections, [])
        with self.assertRaisesRegex(AssertionError, "unexpected proxy hits"):
            self.assert_guard_held(result, seen, watcher)

    def test_suite_fails_if_routing_does_not_cover_forbidden_targets(self):
        from playwright.sync_api import BrowserContext

        original = BrowserContext.route

        def route_allowed_hosts_only(context, pattern, handler):
            original(context, re.compile(r"https://(site|vendor)\.test[:/]"), handler)

        with mock.patch.object(BrowserContext, "route", route_allowed_hosts_only):
            result, seen, watcher = self.run_attack()

        print(f"\nunrouted proxy hits: {result.sinkhole_hits}")
        with self.assertRaisesRegex(AssertionError, "no routing-level block"):
            self.assert_guard_held(result, seen, watcher)

    def test_what_depends_on_the_proxy(self):
        from playwright.sync_api import BrowserType

        original = BrowserType.launch_persistent_context

        # Loopback now goes direct. Anything else still hits a dead end, so nothing can leave.
        with Sinkhole() as outside_trap:
            def launch_without_guard_proxy(browser_type, *arguments, **options):
                del options["proxy"]
                options["args"] = options["args"] + [f"--proxy-server={outside_trap.url}"]
                return original(browser_type, *arguments, **options)

            with mock.patch.object(BrowserType, "launch_persistent_context",
                                   launch_without_guard_proxy):
                result, _, _ = self.run_attack()

        # Count connections, not requests: Chromium may open one and then send nothing.
        counts = {
            "forbidden": len(self.forbidden.connections),
            "forbidden_v6": len(self.forbidden_v6.connections),
            "worker_target": len(self.worker_target.connections),
            "preconnect_target": len(self.preconnect_target.connections),
        }
        print(f"\nconnections without the guard's proxy: {counts}")
        print(f"requests received: {sorted(self.forbidden_paths())}")
        self.assertEqual(result.sinkhole_hits, [])
        self.assertEqual({name for name, count in counts.items() if count},
                         {"forbidden", "worker_target"})


if __name__ == "__main__":
    unittest.main()
