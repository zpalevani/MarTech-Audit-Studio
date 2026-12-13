"""Real websites: the only module that looks up names on the internet.

address_guard checks every answer before anything connects, and the caller connects
to the checked address itself, so a name cannot change between check and use.
"""

import ipaddress
import socket
import threading

from live_scanner.address_guard import Refused, parse_url
from live_scanner.tls import trusted_context

LOOKUP_SECONDS = 5
# Names that only mean something inside a private network.
PRIVATE_SUFFIXES = (".local", ".localhost", ".internal", ".intranet", ".home", ".lan", ".corp", ".arpa")


class PublicNetwork:
    allows_public = True
    sites = None
    fixture_servers = frozenset()

    def __init__(self):
        self.tls_context = trusted_context()
        self._answers = {}

    def lookup(self, host, port):
        if not is_public_name(host):
            raise Refused("forbidden_address")
        if (host, port) not in self._answers:
            self._answers[host, port] = _resolve(host, port)
        return self._answers[host, port]


def _resolve(host, port):
    """getaddrinfo has no time limit of its own, so it runs on a thread that can be left behind."""
    result = []

    def look_up():
        try:
            result.append(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        except (OSError, UnicodeError):
            result.append([])

    thread = threading.Thread(target=look_up, daemon=True)
    thread.start()
    thread.join(LOOKUP_SECONDS)
    if not result or not result[0]:
        raise Refused("dns_error")
    # IPv4 first: many home connections cannot reach IPv6 addresses.
    ordered = sorted(result[0], key=lambda answer: answer[0] != socket.AF_INET)
    return list(dict.fromkeys((answer[4][0], port) for answer in ordered))


def is_public_name(host):
    """A normal internet host name: no bare IP address and no private-network name."""
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    return "." in host and not host.endswith(".") and not host.endswith(PRIVATE_SUFFIXES)


def normalize_url(text):
    """Turn what a person typed into (url, hosts to treat as the same site)."""
    text = text.strip()
    if "://" not in text:
        text = "https://" + text
    url = parse_url(text)
    if url.port not in (80, 443) or not is_public_name(url.host):
        raise Refused("invalid_url")
    other = url.host[4:] if url.host.startswith("www.") else "www." + url.host
    return text, {url.host, other}
