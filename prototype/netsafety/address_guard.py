"""Decide whether a URL may be connected to, and to which exact IP address."""

import ipaddress
import re
import socket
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
    """The request is not allowed. The message says why."""


@dataclass(frozen=True)
class FixtureInjection:
    """For test code only: it is passed as a function argument and built nowhere else."""

    resolver: object            # function(host, port) -> list of IP strings
    allowed_loopback: frozenset  # exact (ip, port) pairs
    tls_context: object = None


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


def parse_url(url_text):
    # Different parsers treat spaces, backslashes and non-ASCII differently, so refuse them.
    if any(char <= " " or char >= "\x7f" or char == "\\" for char in url_text):
        raise Refused("URL has spaces, backslashes, control or non-ASCII characters")
    try:
        parts = urlsplit(url_text)
        port = parts.port
    except ValueError as error:
        raise Refused(f"URL cannot be read: {error}") from error
    if parts.scheme not in DEFAULT_PORTS:
        raise Refused("only http and https are allowed")
    if "@" in parts.netloc or not parts.hostname:
        raise Refused("URL has embedded credentials or no host")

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
    except ValueError as error:
        raise Refused("invalid IPv6 address") from error
    if "%" in host:
        raise Refused("IPv6 zone identifiers are not allowed")


def _require_plain_hostname(host):
    if not HOSTNAME_PATTERN.match(host):
        raise Refused("unusual hostname (trailing dot, percent sign or other symbol)")
    if NUMERIC_LABEL_PATTERN.match(host.split(".")[-1]):
        try:
            # Accepts only four plain decimal numbers without leading zeros.
            ipaddress.IPv4Address(host)
        except ValueError as error:
            raise Refused("unusual IPv4 notation") from error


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


def system_resolver(host, port):
    try:
        results = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as error:
        raise Refused(f"name lookup failed: {error}") from error
    return [result[4][0] for result in results]


def _is_literal_address(host):
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def check_target(url_text, injection=None):
    """Return the URL plus the one IP address the caller must connect to."""
    url = parse_url(url_text)
    if _is_literal_address(url.host):
        addresses = [url.host]
    else:
        resolver = injection.resolver if injection else system_resolver
        addresses = resolver(url.host, url.port)
    if not addresses:
        raise Refused("name lookup returned no address")

    # Every address must pass: one forbidden answer poisons the whole name.
    for address in addresses:
        if _is_fixture_address(address, url.port, injection):
            continue
        if not is_public_address(address):
            raise Refused(f"forbidden address {address}")
        if url.port not in DEFAULT_PORTS.values():
            raise Refused(f"forbidden port {url.port}")

    return CheckedTarget(url=url, ip=addresses[0])


def _is_fixture_address(address, port, injection):
    if injection is None or (address, port) not in injection.allowed_loopback:
        return False
    return ipaddress.ip_address(address).is_loopback
