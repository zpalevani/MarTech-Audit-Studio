"""Decide whether a URL may be contacted, and at which exact address (N-03, N-06).

Real websites are reachable only through public_network.PublicNetwork, and only at
public addresses. A fixture network can reach nothing but its own servers on this computer.
"""

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

# Python's "is_global" lets these through, or their meaning differs between versions.
EXTRA_BLOCKED_NETWORKS = [
    ipaddress.ip_network(network)
    for network in (
        "100.64.0.0/10",     # shared carrier space
        "168.63.129.16/32",  # Azure platform address, looks public
        "192.88.99.0/24",    # 6to4 relay
        "64:ff9b::/96",      # NAT64: hides an IPv4 address inside IPv6
        "2001::/32",         # Teredo: same problem
        "2002::/16",         # 6to4: same problem
        "fec0::/10",         # old site-local IPv6
    )
]
HOSTNAME_PATTERN = re.compile(r"^[a-z0-9_-]+(\.[a-z0-9_-]+)*$")
# If the last label looks like a number, browsers read the whole host as IPv4.
NUMERIC_LABEL_PATTERN = re.compile(r"^([0-9]+|0x[0-9a-f]*)$")
DEFAULT_PORTS = {"http": 80, "https": 443}


class Refused(Exception):
    """A request is not allowed or could not be completed.

    Only a fixed code is carried, never an address, so query strings cannot leak into logs.
    """

    def __init__(self, code, url=None):
        super().__init__(code)
        self.code = code
        self.url = url  # the redirect hop concerned, kept for the raw observation only


@dataclass(frozen=True)
class ParsedUrl:
    scheme: str
    host: str
    port: int
    path: str
    query: str


@dataclass(frozen=True)
class CheckedTarget:
    url: ParsedUrl
    ip: str
    port: int


def parse_url(url_text):
    # Different parsers treat spaces, backslashes and non-ASCII differently, so refuse them.
    if any(char <= " " or char >= "\x7f" or char == "\\" for char in url_text):
        raise Refused("invalid_url")
    try:
        parts = urlsplit(url_text)
        port = parts.port
    except ValueError:
        raise Refused("invalid_url") from None
    if parts.scheme not in DEFAULT_PORTS or "@" in parts.netloc or not parts.hostname:
        raise Refused("invalid_url")

    host = parts.hostname.lower()
    if parts.netloc.startswith("["):
        _require_plain_ipv6(host)
    else:
        _require_plain_hostname(host)

    return ParsedUrl(
        scheme=parts.scheme,
        host=host,
        port=DEFAULT_PORTS[parts.scheme] if port is None else port,
        path=parts.path or "/",
        query=parts.query,
    )


def _require_plain_ipv6(host):
    try:
        ipaddress.IPv6Address(host)
    except ValueError:
        raise Refused("invalid_url") from None
    if "%" in host:
        raise Refused("invalid_url")


def _require_plain_hostname(host):
    too_long = len(host) > 253 or any(len(label) > 63 for label in host.split("."))
    if too_long or not HOSTNAME_PATTERN.match(host):
        raise Refused("invalid_url")
    if NUMERIC_LABEL_PATTERN.match(host.split(".")[-1]):
        try:
            # Accepts only four plain decimal numbers without leading zeros.
            ipaddress.IPv4Address(host)
        except ValueError:
            raise Refused("invalid_url") from None


def is_public_address(address_text):
    if "%" in address_text:
        return False
    try:
        address = ipaddress.ip_address(address_text)
    except ValueError:
        return False
    if address.version == 6 and address.ipv4_mapped is not None:
        return False
    if any(address in network for network in EXTRA_BLOCKED_NETWORKS):
        return False
    return address.is_global and not (
        address.is_multicast
        or address.is_reserved
        or address.is_loopback
        or address.is_link_local
        or address.is_private
        or address.is_unspecified
    )


def _literal_address(host):
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def check_target(url_text, network):
    """Return the URL plus the one address the caller must connect to."""
    url = parse_url(url_text)
    if url.port != DEFAULT_PORTS["http"] and url.port != DEFAULT_PORTS["https"]:
        raise Refused("forbidden_port")
    if _literal_address(url.host):
        answers = [(url.host, url.port)]
    else:
        answers = network.lookup(url.host, url.port)
    if not answers:
        raise Refused("dns_error")

    # Every answer must pass: one forbidden address poisons the whole name.
    for ip, port in answers:
        if (ip, port) in network.fixture_servers and ipaddress.ip_address(ip).is_loopback:
            continue
        if not is_public_address(ip):
            raise Refused("forbidden_address")
        # Fixture networks never leave this computer, even for a safe public address.
        if not getattr(network, "allows_public", False):
            raise Refused("external_scanning_disabled")

    ip, port = answers[0]
    return CheckedTarget(url=url, ip=ip, port=port)
