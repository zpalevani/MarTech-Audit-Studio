"""Default deny: which method and URL combinations may be fetched (N-01)."""

from live_scanner.address_guard import Refused, parse_url

# NOT APPROVED. This list only serves the demo shop. A real list needs citations,
# security review and Founder approval before use.
ALLOW_LIST_VERSION = "demo-1"
VENDOR_LIBRARIES = frozenset({
    ("www.googletagmanager.com", "/gtm.js"),
    ("www.googletagmanager.com", "/gtag/js"),
    ("connect.facebook.net", "/en_US/fbevents.js"),
    ("snap.licdn.com", "/li.lms-analytics/insight.min.js"),
    ("bat.bing.com", "/bat.js"),
    ("analytics.tiktok.com", "/i18n/pixel/events.js"),
})


def check_navigation(url_text, confirmed_hosts):
    """A page the browser is sent to must be http or https on a confirmed host.

    This keeps out file:, data: and network-share addresses, other hosts and listed
    vendor files, which may be loaded by a page but are never a page themselves.
    """
    if parse_url(url_text).host not in confirmed_hosts:
        raise Refused("not_allowed")


def is_allowed(method, url, confirmed_hosts):
    """url is a ParsedUrl. Subdomains of a confirmed host are not implied."""
    if method in ("GET", "HEAD") and url.host in confirmed_hosts:
        return True
    # Listed libraries must be encrypted, so nobody on the way can swap the script.
    return method == "GET" and url.scheme == "https" and (url.host, url.path) in VENDOR_LIBRARIES
