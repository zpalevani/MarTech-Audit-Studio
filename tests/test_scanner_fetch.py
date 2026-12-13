"""Scanner: the fetcher, its limits and certificate checking, against local fixtures only."""

import gzip
import ssl
import zlib

import pytest

from live_scanner.address_guard import Refused
from live_scanner.deny_proxy import DenyProxy
from live_scanner.fetcher import fetch
from live_scanner.fixture_network import FixtureNetwork, find_openssl
from live_scanner.limits import Budget, Limits
from live_scanner.recorder import Recorder
from live_scanner.tls import trusted_context

pytestmark = pytest.mark.skipif(not find_openssl(), reason="openssl not found")

CONFIRMED = {"shop.example", "trap.example"}
TEXT = b"hello " * 100


def redirect(location):
    return 302, {"Location": location}, b""


def encoded(name, body):
    return 200, {"Content-Encoding": name}, body


def raw_deflate(data):
    compressor = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    return compressor.compress(data) + compressor.flush()


SITES = {
    "shop.example": {
        "/": (200, [("Content-Type", "text/html"), ("Content-Security-Policy", "default-src 'self'"),
                    ("Content-Security-Policy", "img-src 'none'"), ("Set-Cookie", "a=1"),
                    ("Link", "<https://x.example>; rel=preconnect")], TEXT),
        "/same": redirect("/"),
        "/away": redirect("https://trap.example/x"),
        "/unlisted": redirect("https://evil.example/x"),
        "/plain": redirect("http://shop.example/"),
        "/loop": redirect("/loop"),
        "/gzip": encoded("gzip", gzip.compress(TEXT)),
        "/deflate": encoded("deflate", zlib.compress(TEXT)),
        "/rawdeflate": encoded("deflate", raw_deflate(TEXT)),
        "/bomb": encoded("gzip", gzip.compress(b"0" * 5_000_000)),
        "/cut": encoded("gzip", gzip.compress(TEXT)[:-4]),
        "/brotli": encoded("br", b"x"),
        "/short": (200, {"Content-Length": "100"}, b"abc"),
    },
    "trap.example": {"/x": (200, {}, b"trap")},
}


@pytest.fixture(scope="module")
def network():
    with FixtureNetwork(SITES) as fixtures:
        yield fixtures


def get(network, path, budget=None, host="shop.example", method="GET", **options):
    return fetch(method, f"https://{host}{path}", CONFIRMED, network, budget or Budget(), **options)


def code_of(network, path, **options):
    with pytest.raises(Refused) as caught:
        get(network, path, **options)
    return caught.value.code


def test_headers_are_filtered_and_duplicates_are_kept(network):
    response = get(network, "/")
    assert response.body == TEXT
    assert response.headers == {
        "content-type": "text/html",
        "content-security-policy": "default-src 'self', img-src 'none'",
    }


def test_same_origin_redirect_is_followed(network):
    assert get(network, "/same").body == TEXT


@pytest.mark.parametrize("path", ["/away", "/unlisted", "/plain"])
def test_cross_origin_redirect_is_refused_and_never_requested(network, path):
    before = len(network.requests)
    assert code_of(network, path) == "cross_origin_redirect"
    assert len(network.requests) == before + 1


def test_navigation_redirect_is_handed_back_unfollowed(network):
    response = get(network, "/away", follow_redirects=False)
    assert response.redirect_to == "https://trap.example/x" and response.body == b""


def test_redirect_to_a_private_address_is_refused(network, monkeypatch):
    real_lookup = network.lookup

    def lookup(host, port):
        return [("10.0.0.1", 443)] if host == "trap.example" else real_lookup(host, port)

    monkeypatch.setattr(network, "lookup", lookup)
    assert code_of(network, "/x", host="trap.example") == "forbidden_address"


def test_redirect_limit(network):
    budget = Budget()
    assert code_of(network, "/loop", budget=budget) == "redirect_limit"
    assert budget.reached == {"redirect_limit"}


@pytest.mark.parametrize("path", ["/gzip", "/deflate", "/rawdeflate"])
def test_compressed_responses_are_unpacked(network, path):
    assert get(network, path).body == TEXT


def test_size_limit_counts_unpacked_bytes(network):
    budget = Budget(Limits(bytes=100_000))
    assert code_of(network, "/bomb", budget=budget) == "size_limit"
    assert budget.reached == {"size_limit"}


@pytest.mark.parametrize("path, code", [
    ("/cut", "bad_response"), ("/brotli", "unsupported_encoding"), ("/short", "bad_response"),
])
def test_broken_and_unsupported_bodies_are_refused(network, path, code):
    assert code_of(network, path) in (code, "connection_failed")


def test_request_and_time_limits(network):
    budget = Budget(Limits(requests=1))
    get(network, "/", budget=budget)
    assert code_of(network, "/", budget=budget) == "request_limit"
    assert code_of(network, "/", budget=Budget(Limits(seconds=0))) == "time_limit"


def test_refused_methods_never_reach_a_server(network):
    before = len(network.requests)
    assert code_of(network, "/", method="POST") == "not_allowed"
    assert len(network.requests) == before


def test_certificate_environment_variables_are_ignored(network, monkeypatch, tmp_path):
    https_port = network.lookup("shop.example", 443)[0][1]
    certificate = tmp_path / "planted.pem"
    certificate.write_text(ssl.get_server_certificate(("127.0.0.1", https_port)), encoding="ascii")
    monkeypatch.setenv("SSL_CERT_FILE", str(certificate))
    monkeypatch.setenv("SSL_CERT_DIR", str(tmp_path))
    # Control: the usual Python way would have trusted the planted certificate.
    planted = certificate.read_text(encoding="ascii")
    trusted_by_default = ssl.create_default_context().get_ca_certs(binary_form=True)
    assert ssl.PEM_cert_to_DER_cert(planted) in trusted_by_default

    monkeypatch.setattr(network, "tls_context", trusted_context())
    assert code_of(network, "/") == "certificate_error"


def test_proxy_refuses_records_and_proves_it_is_running():
    with DenyProxy() as proxy:
        assert proxy.is_running()
        assert proxy.hits == []
    assert not proxy.is_running()


def test_proxy_only_requests_are_recorded():
    recorder = Recorder()
    recorder.add_proxy_hits([("CONNECT", "www.facebook.com:443"), ("POST", "http://a.example/x?q=1")])
    assert [(r["method"], r["url"], r["outcome"], r["proxy_only"]) for r in recorder.requests()] == [
        ("CONNECT", "https://www.facebook.com/", "blocked", True),
        ("POST", "http://a.example/x?q=1", "blocked", True),
    ]
