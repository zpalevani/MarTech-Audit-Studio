"""Fetch one request in Python, checking every redirect hop before following it (N-04)."""

import http.client
import socket
import ssl
import threading
import zlib
from dataclasses import dataclass
from urllib.parse import urljoin

from live_scanner.address_guard import DEFAULT_PORTS, Refused, check_target, parse_url
from live_scanner import robots
from live_scanner.allow_list import check_navigation, is_allowed

USER_AGENT = robots.PRODUCT_TOKEN
REDIRECT_STATUSES = (301, 302, 303, 307, 308)
# Anything else is dropped. "Link" and "Refresh" in particular can start new connections.
RETURNED_HEADERS = (
    "content-type",
    "content-security-policy",
    "access-control-allow-origin",
    "access-control-allow-credentials",
    "x-content-type-options",
    "cf-mitigated",  # Cloudflare's mark on a challenge page
)
# Answers that mean "you may not": stricter than the robots.txt standard, on purpose.
DENIED_STATUSES = (401, 403, 407, 429, 451)


@dataclass
class Response:
    status: int
    headers: dict
    body: bytes
    redirect_to: str = None


def fetch(method, url, confirmed_hosts, network, budget, follow_redirects=True,
          resource_type=None, permit=None):
    """Return a Response, or raise Refused naming the hop that was refused.

    follow_redirects=False is for the page itself. A redirect is checked and then handed
    back, so the browser can navigate there and show the right address.
    permit(url) is asked about every address before it is requested, redirects included.
    """
    hops = 0
    while True:
        try:
            budget.take_request()
            if not follow_redirects:
                check_navigation(url, confirmed_hosts)
            parsed = parse_url(url)
            if not is_allowed(method, parsed, confirmed_hosts, resource_type,
                              getattr(network, "allows_public", False)):
                raise Refused("not_allowed")
            if permit:
                permit(url)
            target = check_target(url, network)
            status, headers, body = _send(method, target, network, budget)
            if status not in REDIRECT_STATUSES:
                returned = {name: headers[name] for name in RETURNED_HEADERS if name in headers}
                return Response(status, returned, body)

            if "location" not in headers:
                raise Refused("bad_response")
            try:
                next_url = urljoin(url, headers["location"])
            except ValueError:
                raise Refused("bad_response") from None
            if not follow_redirects:
                url = next_url  # so a refusal names the destination
                check_navigation(next_url, confirmed_hosts)
                return Response(status, {}, b"", redirect_to=next_url)
            # The browser would treat the new content as if it came from the first address.
            if _origin(next_url) != _origin(url):
                url = next_url
                raise Refused("cross_origin_redirect")
            url = next_url
            hops += 1
            if hops > budget.limits.redirects:
                budget.stop("redirect_limit")
        except Refused as refusal:
            refusal.url = url
            raise


def fetch_robots(url, confirmed_hosts, network, budget):
    """Return the robots.txt rules for the site that url is on.

    No file means no restrictions. A refusal, a server error or an unreadable answer
    raises Refused("robots_unreadable"), so the site is treated as closed.
    """
    parsed = parse_url(url)
    address = f"{parsed.scheme}://{parsed.host}/robots.txt"
    for _ in range(budget.limits.redirects + 1):
        try:
            check_navigation(address, confirmed_hosts)
            status, headers, body = _send("GET", check_target(address, network), network, budget)
            if status in REDIRECT_STATUSES:
                address = urljoin(address, headers.get("location", ""))
                continue
        except Refused as refusal:
            # These would stop the page itself too, and say more than "closed by robots.txt".
            if refusal.code in ("dns_error", "certificate_error", "forbidden_address",
                                "external_scanning_disabled", "time_limit"):
                raise
            raise Refused("robots_unreadable") from None
        if status == 200:
            return robots.parse(body.decode("utf-8", "replace"))
        if 400 <= status < 500 and status not in DENIED_STATUSES:
            return robots.ALLOW_ALL
        break
    raise Refused("robots_unreadable")


def path_allowed(url, rules):
    parsed = parse_url(url)
    return robots.is_allowed(rules, parsed.path + (f"?{parsed.query}" if parsed.query else ""))


def _origin(url):
    parsed = parse_url(url)
    return parsed.scheme, parsed.host, parsed.port


def _cut_connection(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass  # already closed


def _collect_headers(response):
    collected = {}
    for name, value in response.getheaders():
        collected.setdefault(name.lower(), []).append(value)
    if len(set(collected.get("location", []))) > 1:
        raise Refused("bad_response")
    if "location" in collected:
        collected["location"] = collected["location"][:1]
    # Joined, not overwritten: dropping a second security policy would weaken the page's own rules.
    return {name: ", ".join(values) for name, values in collected.items()}


def _new_decompressor(encoding, first_bytes):
    if encoding == "gzip":
        return zlib.decompressobj(16 + zlib.MAX_WBITS)
    # "deflate" arrives with or without a zlib header, depending on the server.
    has_header = len(first_bytes) >= 2 and first_bytes[0] & 0x0F == 8 \
        and int.from_bytes(first_bytes[:2], "big") % 31 == 0
    return zlib.decompressobj(zlib.MAX_WBITS if has_header else -zlib.MAX_WBITS)


def _read_body(response, encoding, budget):
    if encoding not in ("identity", "gzip", "deflate"):
        raise Refused("unsupported_encoding")
    decompressor = None
    chunks = []
    received = 0
    while chunk := response.read1(65536):
        budget.seconds_left()
        received += len(chunk)
        if received > budget.limits.bytes:
            budget.stop("size_limit")
        if encoding != "identity":
            decompressor = decompressor or _new_decompressor(encoding, chunk)
            # max_length stops a small "zip bomb" from filling memory before it is counted.
            chunk = decompressor.decompress(chunk, max(budget.bytes_left, 0) + 1)
        budget.take_bytes(len(chunk))
        chunks.append(chunk)
    budget.seconds_left()  # a cut connection can look like a normal end of data
    if response.length:
        raise Refused("bad_response")
    if decompressor and (not decompressor.eof or decompressor.unused_data):
        raise Refused("bad_response")
    return b"".join(chunks)


def _send(method, target, network, budget):
    url = target.url
    sock = None
    timer = None
    try:
        # Connect to the checked address, so there is no second lookup to tamper with.
        sock = socket.create_connection((target.ip, target.port), timeout=budget.seconds_left())
        if url.scheme == "https":
            sock = network.tls_context.wrap_socket(sock, server_hostname=url.host)

        # A socket timeout restarts on every byte; this timer enforces the total limit.
        timer = threading.Timer(budget.seconds_left(), _cut_connection, [sock])
        timer.daemon = True
        timer.start()

        connection = http.client.HTTPConnection(url.host, url.port)
        connection.default_port = DEFAULT_PORTS[url.scheme]
        connection.auto_open = 0  # never let http.client reconnect by hostname
        connection.sock = sock
        path = url.path + (f"?{url.query}" if url.query else "")
        connection.request(method, path, headers={
            "User-Agent": USER_AGENT,
            "Accept": "*/*",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "close",
        })
        response = connection.getresponse()
        headers = _collect_headers(response)
        encoding = headers.get("content-encoding", "identity").strip().lower()
        body = b"" if method == "HEAD" else _read_body(response, encoding, budget)
        return response.status, headers, body
    except ssl.SSLCertVerificationError:
        raise Refused("certificate_error") from None
    except zlib.error:
        raise Refused("bad_response") from None
    except (OSError, ValueError, http.client.HTTPException):
        budget.seconds_left()
        raise Refused("connection_failed") from None
    finally:
        if timer:
            timer.cancel()
        if sock:
            sock.close()
