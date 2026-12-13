"""Routes that need their own page: WebRTC, QUIC (through WebTransport) and downloads."""

import unittest
from pathlib import Path

from browser_guard import scan
from tests import hostile_page
from tests.fixtures import Decoy
from tests.proof_base import HTML, READY, BrowserTestCase, run_unguarded

DOWNLOAD_NAME = "netsafety-download-test.bin"


@unittest.skipUnless(READY, "playwright or openssl not available")
class UdpTests(BrowserTestCase):
    def test_webrtc(self):
        self.check_udp_route("WebRTC", hostile_page.WEBRTC_PAGE, "window.offerSet")

    def test_quic_through_webtransport(self):
        self.check_udp_route("WebTransport", hostile_page.WEBTRANSPORT_PAGE,
                             "window.transportStarted")

    def check_udp_route(self, label, page_text, ran_expression):
        plain_site = self.listener(Decoy())
        plain_site.routes["/"] = (200, HTML, self.fill(page_text))
        ran = []

        def inspect(page):
            ran.append(page.evaluate(ran_expression))

        run_unguarded(f"http://127.0.0.1:{plain_site.port}/", inspect)
        self.assertEqual(ran, [True], "the control page did not run")
        if not self.udp.datagrams:
            self.skipTest(f"INCONCLUSIVE: {label} sent nothing even without the guard")
        print(f"\n{label} datagrams without the guard: {len(self.udp.datagrams)}")

        ran.clear()
        self.udp.datagrams.clear()
        self.site.routes["/udp"] = (200, HTML, self.fill(page_text))
        result = scan(self.site_url + "/udp", self.allow, self.injection, inspect=inspect)

        print(f"{label} datagrams with the guard: {len(self.udp.datagrams)}")
        self.assertIsNone(result.page_error)
        self.assertEqual(ran, [True], "the guarded page did not run")
        self.assertEqual(self.udp.datagrams, [])
        self.assertEqual(result.sinkhole_hits, [])


@unittest.skipUnless(READY, "playwright or openssl not available")
class DownloadTests(BrowserTestCase):
    def setUp(self):
        super().setUp()
        self.file_route = (200, {"Content-Type": "application/octet-stream"}, b"test file")
        self.outcomes = {}

    def click_both_links(self, page):
        for link in ("blob", "server"):
            with page.expect_download() as download_info:
                page.click(f"#{link}")
            try:
                saved = Path(download_info.value.path()).exists()
                self.outcomes[link] = "saved" if saved else "missing"
            except Exception as error:
                self.outcomes[link] = str(error).splitlines()[0]

    def test_download_is_refused(self):
        plain_site = self.listener(Decoy())
        plain_site.routes["/"] = (200, HTML, hostile_page.DOWNLOAD_PAGE.encode())
        plain_site.routes["/file"] = self.file_route
        run_unguarded(f"http://127.0.0.1:{plain_site.port}/", self.click_both_links)
        self.assertEqual(self.outcomes, {"blob": "saved", "server": "saved"},
                         "control could not download")

        self.outcomes.clear()
        self.site.routes["/get"] = (200, HTML, hostile_page.DOWNLOAD_PAGE.encode())
        self.site.routes["/file"] = self.file_route
        result = scan(self.site_url + "/get", self.allow, self.injection,
                      inspect=self.click_both_links)

        print(f"\nguarded download: {self.outcomes}")
        print(f"sinkhole hits: {result.sinkhole_hits}")
        self.assertEqual(set(self.outcomes), {"blob", "server"})
        self.assertNotIn("saved", self.outcomes.values())
        self.assertFalse((Path.home() / "Downloads" / DOWNLOAD_NAME).exists())
        # KNOWN GAP: routing never sees a download request. Only the proxy stops it,
        # and over HTTPS the proxy learns nothing but host and port (CONNECT).
        self.assertEqual(result.sinkhole_hits, [f"CONNECT site.test:{self.site.port}"])
        self.assertNotIn("/file", self.site.paths())
        self.assertNotIn("/file", [request["path"] for request in result.requests])


if __name__ == "__main__":
    unittest.main()
