"""Fetcher tests against decoys on this computer only."""

import socket
import tempfile
import threading
import time
import unittest

from address_guard import FixtureInjection, Refused
from allow_list import AllowList
from fetcher import Budget, fetch
from request_log import RequestLog
from tests.fixtures import Decoy, find_openssl, make_tls_contexts

ALLOW = AllowList(
    confirmed_hosts=frozenset({"site.test", "trap.test", "rebind.test"}),
    listed_paths=frozenset({("vendor.test", "/lib.js")}),
)


def redirect_to(location):
    return 302, {"Location": location}, b""


class FetcherTests(unittest.TestCase):
    def setUp(self):
        self.site = Decoy()
        self.forbidden = Decoy()
        self.addCleanup(self.site.stop)
        self.addCleanup(self.forbidden.stop)
        self.lookups = []
        self.injection = FixtureInjection(
            resolver=self.resolve,
            allowed_loopback=frozenset({("127.0.0.1", self.site.port)}),
        )
        self.base = f"http://site.test:{self.site.port}"

    def resolve(self, host, port):
        self.lookups.append(host)
        return ["127.0.0.1"]

    def get(self, url, method="GET", budget=None, **options):
        return fetch(method, url, ALLOW, budget or Budget(), injection=self.injection, **options)

    def assert_refused(self, url, message, **options):
        with self.assertRaisesRegex(Refused, message):
            self.get(url, **options)
        self.assertEqual(self.forbidden.connections, [])

    def test_get_with_one_lookup_and_filtered_headers(self):
        self.site.routes["/page"] = (
            200,
            {"Content-Type": "text/html", "Link": "<x>; rel=preconnect", "Set-Cookie": "a=1"},
            b"hello",
        )
        response = self.get(self.base + "/page?q=1")
        self.assertEqual(response.body, b"hello")
        self.assertEqual(response.headers, {"content-type": "text/html"})
        self.assertEqual(self.lookups, ["site.test"])
        self.assertEqual(self.site.requests[0]["path"], "/page?q=1")

    def test_head(self):
        self.assertEqual(self.get(self.base + "/", method="HEAD").body, b"")

    def test_post_never_connects(self):
        self.assert_refused(self.base + "/collect", "allow list", method="POST")
        self.assertEqual(self.site.connections, [])

    def test_allowed_redirect_is_followed_and_each_hop_recorded(self):
        self.site.routes["/a"] = redirect_to("/b")
        log = RequestLog()
        self.assertEqual(self.get(self.base + "/a?secret=1", record=log.add).body, b"decoy")
        self.assertEqual([(r["path"], r["decision"]) for r in log.requests],
                         [("/a", "allowed"), ("/b", "allowed")])

    def test_redirect_to_unlisted_host(self):
        self.site.routes["/a"] = redirect_to(f"http://127.0.0.1:{self.forbidden.port}/x")
        self.assert_refused(self.base + "/a", "allow list")

    def test_redirect_to_confirmed_name_with_forbidden_address(self):
        self.site.routes["/a"] = redirect_to(f"http://trap.test:{self.forbidden.port}/x")
        self.assert_refused(self.base + "/a", "forbidden address")

    def test_redirect_to_other_scheme(self):
        self.site.routes["/a"] = redirect_to("file:///c:/windows/win.ini")
        self.assert_refused(self.base + "/a", "only http")

    def test_page_redirect_may_not_change_origin(self):
        self.site.routes["/a"] = redirect_to(f"http://trap.test:{self.site.port}/b")
        self.assert_refused(self.base + "/a", "origin", same_origin_only=True)
        self.assertEqual(self.site.paths(), ["/a"])

    def test_rebinding(self):
        """The name answers safely once, then points somewhere else."""
        # Same port as the URL, so a wrong connection would really arrive here.
        other = Decoy("127.0.0.2", port=self.site.port)
        self.addCleanup(other.stop)
        answers = iter(["127.0.0.1", "127.0.0.2"])
        injection = FixtureInjection(
            resolver=lambda host, port: [next(answers)],
            allowed_loopback=frozenset({("127.0.0.1", self.site.port)}),
        )
        url = f"http://rebind.test:{self.site.port}/"
        fetch("GET", url, ALLOW, Budget(), injection=injection)
        with self.assertRaisesRegex(Refused, "forbidden address"):
            fetch("GET", url, ALLOW, Budget(), injection=injection)
        self.assertEqual(len(self.site.connections), 1)
        self.assertEqual(other.connections, [])

    def test_redirect_limit(self):
        self.site.routes["/loop"] = redirect_to("/loop")
        self.assert_refused(self.base + "/loop", "too many redirects")
        self.assertEqual(len(self.site.requests), 11)

    def test_request_limit(self):
        budget = Budget(max_requests=1)
        self.get(self.base + "/", budget=budget)
        self.assert_refused(self.base + "/", "request limit", budget=budget)

    def test_size_limit(self):
        self.site.routes["/big"] = (200, {}, b"x" * 5000)
        self.assert_refused(self.base + "/big", "size limit", budget=Budget(max_bytes=1000))

    def test_truncated_response(self):
        self.site.routes["/cut"] = (200, {"Content-Length": "100", "Connection": "close"}, b"abc")
        self.assert_refused(self.base + "/cut", "ended early|connection failed")

    def test_compressed_response(self):
        self.site.routes["/gz"] = (200, {"Content-Encoding": "gzip"}, b"x")
        self.assert_refused(self.base + "/gz", "compressed")

    def test_time_limit_stops_a_slow_drip(self):
        """A server that sends one byte at a time must not outlast the limit."""
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        port = listener.getsockname()[1]

        def drip():
            client, _ = listener.accept()
            with client:
                client.recv(4096)
                client.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
                try:
                    for _ in range(50):
                        client.sendall(b"x")
                        time.sleep(0.2)
                except OSError:
                    pass

        threading.Thread(target=drip, daemon=True).start()
        injection = FixtureInjection(resolver=self.resolve,
                                     allowed_loopback=frozenset({("127.0.0.1", port)}))
        started = time.monotonic()
        with self.assertRaisesRegex(Refused, "time limit"):
            fetch("GET", f"http://site.test:{port}/", ALLOW, Budget(seconds=1.5),
                  injection=injection)
        self.assertLess(time.monotonic() - started, 4)


@unittest.skipUnless(find_openssl(), "openssl not found")
class HttpsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as folder:
            server_context, cls.client_context = make_tls_contexts(folder)
        cls.vendor = Decoy(tls_context=server_context)

    @classmethod
    def tearDownClass(cls):
        cls.vendor.stop()

    def fetch_from(self, host, tls_context):
        injection = FixtureInjection(
            resolver=lambda name, port: ["127.0.0.1"],
            allowed_loopback=frozenset({("127.0.0.1", self.vendor.port)}),
            tls_context=tls_context,
        )
        allow = AllowList(confirmed_hosts=frozenset({host}))
        return fetch("GET", f"https://{host}:{self.vendor.port}/lib.js", allow, Budget(),
                     injection=injection)

    def test_trusted_certificate(self):
        self.assertEqual(self.fetch_from("vendor.test", self.client_context).body, b"decoy")

    def test_untrusted_certificate_is_refused(self):
        with self.assertRaisesRegex(Refused, "SSLCertVerificationError"):
            self.fetch_from("vendor.test", None)

    def test_wrong_name_is_refused(self):
        with self.assertRaisesRegex(Refused, "SSLCertVerificationError"):
            self.fetch_from("other.test", self.client_context)


if __name__ == "__main__":
    unittest.main()
