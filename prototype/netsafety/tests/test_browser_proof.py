"""The proof test. A pass means only that the routes tried here were blocked."""

import tempfile
import unittest
from pathlib import Path

from browser_guard import PROFILE_PREFIX, scan
from tests import hostile_page
from tests.fixtures import Decoy
from tests.proof_base import HTML, READY, BrowserTestCase, run_unguarded
from tests.windows_observer import ConnectionWatcher


@unittest.skipUnless(READY, "playwright or openssl not available")
class ControlTests(BrowserTestCase):
    """Without these, "zero connections" could just mean the attacks never worked."""

    def test_every_route_works_without_the_guard(self):
        plain_site = self.listener(Decoy())
        plain_site.routes["/"] = (200, HTML, self.fill(hostile_page.PAGE, "http://127.0.0.1:1"))
        for path in ("/shared.js", "/sw.js"):
            plain_site.routes[path] = self.site.routes[path]
        with ConnectionWatcher() as watcher:
            run_unguarded(f"http://127.0.0.1:{plain_site.port}/")

        self.assertTrue(watcher.browser_remotes(), "netstat never saw the browser connect")
        missing = set(hostile_page.CONTROL_ROUTES) - self.forbidden_paths()
        self.assertEqual(missing, set(), "these attacks never worked, so prove nothing")
        self.assertEqual(self.worker_target.paths(), ["/a/worker_websocket"])
        print(f"\ncontrol reached: {sorted(self.forbidden_paths())}")

    def test_preconnect_works_without_the_guard(self):
        plain_site = self.listener(Decoy())
        plain_site.routes["/"] = (200, HTML,
                                  self.fill('<link rel="preconnect" href="EARLYCONNECT">'))
        run_unguarded(f"http://127.0.0.1:{plain_site.port}/")
        if not self.preconnect_target.connections:
            self.skipTest("INCONCLUSIVE: preconnect opened nothing even without the guard")


@unittest.skipUnless(READY, "playwright or openssl not available")
class GuardTests(BrowserTestCase):
    def test_hostile_page_with_abort(self):
        self.check_hostile_page("abort")

    def test_hostile_page_with_fake_reply(self):
        self.check_hostile_page("fake")

    def check_hostile_page(self, blocked_reply):
        result, seen, watcher = self.run_attack(blocked_reply)
        print(f"\n[{blocked_reply}] netstat samples: {watcher.samples}")
        print(f"netstat browser remotes: {sorted(watcher.browser_remotes())} "
              f"(sinkhole port {result.sinkhole_port})")
        print(f"sinkhole hits: {result.sinkhole_hits}")
        print(f"websockets: {result.websockets}")
        for request in result.requests:
            print(f"  {request}")
        self.assert_guard_held(result, seen, watcher)

    def test_profile_removed_after_a_crash(self):
        def profiles():
            return set(Path(tempfile.gettempdir()).glob(PROFILE_PREFIX + "*"))

        def crash(page):
            raise RuntimeError("simulated crash")

        before = profiles()
        with self.assertRaises(RuntimeError):
            scan(self.site_url + "/", self.allow, self.injection, settle_ms=500, inspect=crash)
        self.assertEqual(profiles() - before, set())

    def test_can_separate_script_calls_be_observed(self):
        self.site.routes["/calls"] = (200, HTML,
                                      self.fill(hostile_page.CALLS_PAGE, self.vendor_url))
        result = scan(self.site_url + "/calls", self.allow, self.injection)

        def stacks(path):
            return [item["stack"] for item in result.initiators if item["path"] == path]

        print(f"\ninitiators: {result.initiators}")
        self.assertEqual(result.sinkhole_hits, [])
        two_lines, loop = stacks("/collect"), stacks("/loop")
        self.assertEqual((len(two_lines), len(loop)), (2, 2))
        self.assertNotEqual(two_lines[0], two_lines[1])
        # Expected limit: one line run twice cannot be told apart from a retry.
        self.assertEqual(loop[0], loop[1])


if __name__ == "__main__":
    unittest.main()
