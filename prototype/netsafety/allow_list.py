"""Default deny: decide which method and URL combinations may be fetched."""

from dataclasses import dataclass

from address_guard import Refused, parse_url


@dataclass(frozen=True)
class AllowList:
    confirmed_hosts: frozenset            # exact hostnames; subdomains are not implied
    listed_paths: frozenset = frozenset()  # exact (host, path) pairs

    def decide(self, method, url_text):
        """Return (allowed, reason)."""
        try:
            url = parse_url(url_text)
        except Refused as error:
            return False, str(error)
        if method in ("GET", "HEAD") and url.host in self.confirmed_hosts:
            return True, "confirmed host"
        if method == "GET" and (url.host, url.path) in self.listed_paths:
            return True, "listed path"
        return False, "not on the allow list"
