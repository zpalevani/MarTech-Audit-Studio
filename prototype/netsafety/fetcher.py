"""Fetch one allowed request in Python, checking every redirect hop before following it."""

import http.client
import socket
import ssl
import threading
import time
from dataclasses import dataclass
from urllib.parse import urljoin

from address_guard import DEFAULT_PORTS, Refused, check_target, parse_url

USER_AGENT = "netsafety-prototype"
REDIRECT_STATUSES = (301, 302, 303, 307, 308)
# Anything else is dropped. "Link" and "Refresh" in particular can start new connections.
RETURNED_HEADERS = (
    "content-type",
    "content-security-policy",
    "access-control-allow-origin",
    "access-control-allow-credentials",
    "x-content-type-options",
)


class Budget:
    """Limits shared by every request in one scan."""

    def __init__(self, seconds=60, max_requests=500, max_bytes=20 * 1024 * 1024):
        self.deadline = time.monotonic() + seconds
        self.requests_left = max_requests
        self.bytes_left = max_bytes

    def seconds_left(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise Refused("time limit reached")
        return remaining

    def take_request(self):
        if self.requests_left <= 0:
            raise Refused("request limit reached")
        self.requests_left -= 1

    def take_bytes(self, count):
        self.bytes_left -= count
        if self.bytes_left < 0:
            raise Refused("size limit reached")


@dataclass
class Response:
    status: int
    headers: dict
    body: bytes
    final_url: str


def fetch(method, url, allow_list, budget, injection=None, record=None,
          same_origin_only=False, max_redirects=10):
    """Return a Response, or raise Refused. "record" is told about every hop."""
    for _ in range(max_redirects + 1):
        try:
            allowed, reason = allow_list.decide(method, url)
            if not allowed:
                raise Refused(reason)
            target = check_target(url, injection)
            budget.take_request()
        except Refused as error:
            _record(record, method, url, "blocked", str(error))
            raise
        _record(record, method, url, "allowed", reason)

        try:
            status, headers, body = _send(method, target, budget, injection)
        except Refused as error:
            # Without this the log would show "allowed" for something never delivered.
            _record(record, method, url, "failed", str(error))
            raise
        if status not in REDIRECT_STATUSES:
            returned = {name: headers[name] for name in RETURNED_HEADERS if name in headers}
            return Response(status, returned, body, url)

        if "location" not in headers:
            raise Refused("redirect without a destination")
        next_url = urljoin(url, headers["location"])
        # The page would treat the new content as if it came from the first address.
        if same_origin_only and _origin(next_url) != _origin(url):
            _record(record, method, next_url, "blocked", "page redirect changes origin")
            raise Refused("page redirect changes origin")
        url = next_url
    raise Refused("too many redirects")


def _record(record, method, url, decision, reason):
    if record:
        record(method, url, decision, reason)


def _origin(url):
    parsed = parse_url(url)
    return parsed.scheme, parsed.host, parsed.port


def _cut_connection(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass  # already closed


def _send(method, target, budget, injection):
    url = target.url
    sock = None
    timer = None
    try:
        # Connect to the checked IP, so there is no second name lookup to tamper with.
        sock = socket.create_connection((target.ip, url.port), timeout=budget.seconds_left())
        if url.scheme == "https":
            context = injection.tls_context if injection else None
            context = context or ssl.create_default_context()
            sock = context.wrap_socket(sock, server_hostname=url.host)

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
            "Accept-Encoding": "identity",
            "Connection": "close",
        })
        response = connection.getresponse()
        headers = {name.lower(): value for name, value in response.getheaders()}
        if headers.get("content-encoding", "identity").lower() != "identity":
            raise Refused("compressed response (not supported in this prototype)")

        chunks = []
        while chunk := response.read1(65536):
            budget.take_bytes(len(chunk))
            chunks.append(chunk)
        budget.seconds_left()  # a cut connection can look like a normal end of data
        if response.length:
            raise Refused("response ended early")
        return response.status, headers, b"".join(chunks)
    except (OSError, ValueError, http.client.HTTPException) as error:
        budget.seconds_left()
        raise Refused(f"connection failed: {type(error).__name__}") from error
    finally:
        if timer:
            timer.cancel()
        if sock:
            sock.close()
