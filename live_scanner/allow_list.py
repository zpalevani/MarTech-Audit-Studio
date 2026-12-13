"""Default deny: which method and URL combinations may be fetched (N-01)."""

from audit_studio import platforms
from live_scanner.address_guard import Refused, parse_url

# Tag loaders that may be fetched from their vendors. For real websites, is_allowed
# also lets through scripts, style sheets and fonts from other hosts.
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


# What a real page may need from another host in order to run its tags.
THIRD_PARTY_ENDINGS = {
    "script": (".js", ".mjs"),
    "stylesheet": (".css",),
    "font": (".woff", ".woff2", ".ttf", ".otf"),
}
COLLECTION_ENDINGS = ("/collect", "/collect/", "/tr", "/tr/")


def is_tracking_address(url):
    """Sending to these would record an event, so they are never fetched from any host.

    The endings also catch tagging servers that run on the audited site's own domain.
    """
    pattern = platforms.find_pattern(url.host, url.path)
    return bool(pattern and pattern.kind == "collection") or url.path.endswith(COLLECTION_ENDINGS)


def is_allowed(method, url, confirmed_hosts, resource_type=None, third_party_files=False):
    """url is a ParsedUrl. Subdomains of a confirmed host are not implied.

    third_party_files is for real websites: scripts, style sheets and fonts from other
    hosts. Images, frames and data calls to other hosts stay blocked.
    """
    if is_tracking_address(url):
        return False
    if method in ("GET", "HEAD") and url.host in confirmed_hosts:
        return True
    # Listed libraries must be encrypted, so nobody on the way can swap the script.
    if method != "GET" or url.scheme != "https":
        return False
    if (url.host, url.path) in VENDOR_LIBRARIES:
        return True
    return third_party_files and url.path.endswith(THIRD_PARTY_ENDINGS.get(resource_type, ()))
