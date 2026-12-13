"""One table of the host, path and parameter patterns the tool recognizes.

Each pattern is marked Verified or Assumed (from internal
research reports ORT002-R1 and ORT003-R2, not published). Assumed patterns are printed as limitations in every report.
"""

import re
from dataclasses import dataclass

VERIFIED = "Verified"
ASSUMED = "Assumed"

PLATFORM_NAMES = {
    "ga4": "Google Analytics 4",
    "gtm": "Google Tag Manager",
    "google_ads": "Google Ads",
    "meta": "Meta Pixel",
    "linkedin": "LinkedIn Insight Tag",
    "microsoft_uet": "Microsoft Advertising UET",
    "tiktok": "TikTok Pixel",
}

# A public ID is only kept when it has exactly this shape.
ID_SHAPES = {
    "ga4": r"G-[A-Z0-9]{6,14}",
    "gtm": r"GTM-[A-Z0-9]{4,12}",
    "google_ads": r"AW-[0-9]{6,15}",
    "meta": r"[0-9]{6,20}",
    "linkedin": r"[0-9]{3,12}",
    "microsoft_uet": r"[0-9]{5,12}",
    "tiktok": r"[A-Z0-9]{15,25}",
}


@dataclass(frozen=True)
class Pattern:
    platform: str  # None when the ID prefix in the address decides the platform
    kind: str  # "library" or "collection"
    host: str
    path: str
    status: str
    label: str
    id_parameter: str = ""


def _host(*names):
    return "^(?:" + "|".join(re.escape(name) for name in names) + ")$"


PATTERNS = [
    Pattern(None, "library", _host("www.googletagmanager.com", "googletagmanager.com"),
            r"^/gtm\.js$", VERIFIED, "Google Tag Manager library address (gtm.js)", "id"),
    Pattern(None, "library", _host("www.googletagmanager.com", "googletagmanager.com"),
            r"^/gtag/js$", ASSUMED, "Google tag library address (gtag/js)", "id"),
    Pattern("meta", "library", _host("connect.facebook.net"),
            r"^/[a-z]{2}_[A-Z]{2}/fbevents\.js$", ASSUMED, "Meta library file name (fbevents.js)"),
    Pattern("linkedin", "library", _host("snap.licdn.com"),
            r"^/li\.lms-analytics/insight\.min\.js$", ASSUMED,
            "LinkedIn library file name (insight.min.js)"),
    Pattern("microsoft_uet", "library", _host("bat.bing.com"),
            r"^/bat\.js$", ASSUMED, "Microsoft UET library file name (bat.js)"),
    Pattern("tiktok", "library", _host("analytics.tiktok.com"),
            r"^/i18n/pixel/events\.js$", ASSUMED, "TikTok library file name (events.js)", "sdkid"),

    Pattern("ga4", "collection", r"(^|\.)(google-analytics\.com|analytics\.google\.com)$",
            r"^/g/collect$", VERIFIED, "GA4 collection hosts and path (/g/collect)"),
    Pattern("google_ads", "collection", _host("www.googleadservices.com", "googleadservices.com"),
            r"^/pagead/conversion/(?P<id>[0-9]+|\{id\})/?$", VERIFIED,
            "Google Ads conversion path (verified from example URLs only)"),
    Pattern("google_ads", "collection", _host("googleads.g.doubleclick.net"),
            r"^/pagead/viewthroughconversion/(?P<id>[0-9]+|\{id\})/?$", VERIFIED,
            "Google Ads view-through path (verified from example URLs only)"),
    Pattern("google_ads", "collection", _host("www.google.com"),
            r"^/pagead/(?:1p-conversion|1p-user-list)/(?P<id>[0-9]+|\{id\})/?$", ASSUMED,
            "Google Ads paths on www.google.com"),
    Pattern("google_ads", "collection", _host("www.google.com", "google.com"),
            r"^/ccm/collect$", ASSUMED, "Google Ads /ccm/collect path"),
    Pattern("meta", "collection", _host("www.facebook.com", "facebook.com"),
            r"^/tr/?$", VERIFIED, "Meta collection address (facebook.com/tr)"),
    Pattern("linkedin", "collection", _host("px.ads.linkedin.com"),
            r"^/collect/?$", VERIFIED, "LinkedIn collection address (image pixel only)"),
    Pattern("linkedin", "collection", _host("px4.ads.linkedin.com", "dc.ads.linkedin.com"),
            r"^/collect/?$", ASSUMED, "LinkedIn additional collection hosts"),
    Pattern("microsoft_uet", "collection", _host("bat.bing.com", "bat.bing.net"),
            r"^/action/0$", ASSUMED, "Microsoft UET send path and parameters"),
    Pattern("tiktok", "collection", _host("analytics.tiktok.com"),
            r"^/api/v2/pixel$", ASSUMED, "TikTok send path, parameters and body format"),
]

ASSUMED_PARAMETERS = [
    "GA4 request parameters tid, en and ep.*, and several events batched in one POST body",
    "TikTok event names: CompletePayment renamed to Purchase, SubmitForm renamed to Lead",
    "Text that shows an ID in page code (for example fbq('init', ...) or ttq.load(...))",
    "The accepted shape of the consent values gcs and gcd (other shapes are dropped)",
    "Treating a Google Ads request to www.google.com as a copy of the one to the "
    "googleadservices.com or doubleclick.net address",
]

# Assumed. Strict on purpose, so free text cannot slip through as a consent value.
CONSENT_SIGNAL_SHAPES = {
    "gcs": r"G1[0-9\-]{2}",
    "gcd": r"[0-9]{2}(?:[a-z][0-9]){3,6}",
}

# The values that must all match for two requests to count as the same event.
MATCHED_VALUES = {
    "ga4": "measurement ID, event name and all event parameters",
    "google_ads": "conversion ID, conversion label and transaction ID",
    "meta": "pixel ID, event name and event ID",
    "linkedin": "partner ID and conversion ID",
    "microsoft_uet": "tag ID, event type, action and event parameters",
    "tiktok": "pixel ID, event name and event ID",
}

# Text in page code that shows a library is referenced even when no ID is visible.
CODE_MARKERS = {
    "gtm": r"googletagmanager\.com/gtm\.js",
    "meta": r"connect\.facebook\.net/[a-z_A-Z]+/fbevents\.js",
    "linkedin": r"snap\.licdn\.com/li\.lms-analytics/insight\.min\.js",
    "microsoft_uet": r"bat\.bing\.com/bat\.js",
    "tiktok": r"analytics\.tiktok\.com/i18n/pixel/events\.js",
}

CODE_ID_PATTERNS = {
    "ga4": r"\b(G-(?=[A-Z0-9]*[0-9])[A-Z0-9]{8,12})\b",
    "gtm": r"\b(GTM-[A-Z0-9]{4,12})\b",
    "google_ads": r"\b(AW-[0-9]{6,15})\b",
    "meta": r"fbq\(\s*['\"]init['\"]\s*,\s*['\"]([0-9]{6,20})['\"]",
    "linkedin": r"_linkedin_partner_id\s*=\s*['\"]?([0-9]{3,12})",
    "microsoft_uet": r"\bti\s*:\s*['\"]([0-9]{5,12})['\"]",
    "tiktok": r"ttq\.load\(\s*['\"]([A-Z0-9]{15,25})['\"]",
}

# Only these event names are kept as written. Any other name could hold personal
# data, so it is replaced with "custom_event_1", "custom_event_2" and so on.
KNOWN_EVENTS = {
    "ga4": {
        "page_view", "purchase", "generate_lead", "sign_up", "add_to_cart", "remove_from_cart",
        "begin_checkout", "view_cart", "view_item", "view_item_list", "select_item",
        "add_payment_info", "add_shipping_info", "add_to_wishlist", "refund", "login", "search",
        "share", "scroll", "click", "session_start", "first_visit", "user_engagement",
        "form_start", "form_submit", "file_download",
    },
    "meta": {
        "PageView", "ViewContent", "Search", "AddToCart", "AddToWishlist", "InitiateCheckout",
        "AddPaymentInfo", "Purchase", "Lead", "CompleteRegistration", "Contact", "Subscribe",
    },
    "tiktok": {
        "Pageview", "ViewContent", "Search", "AddToCart", "AddToWishlist", "InitiateCheckout",
        "AddPaymentInfo", "Purchase", "CompletePayment", "PlaceAnOrder", "Lead", "SubmitForm",
        "CompleteRegistration", "Contact", "Subscribe", "Download",
    },
    "microsoft_uet": {"pageLoad", "custom"},
}

CONVERSION_EVENTS = {
    "ga4": {"purchase", "generate_lead", "sign_up"},
    "meta": {"Purchase", "Lead", "CompleteRegistration"},
    "tiktok": {"Purchase", "CompletePayment", "Lead", "SubmitForm", "CompleteRegistration"},
}

# Parameter names that are safe to show. Other names are numbered instead.
KNOWN_PARAMETERS = {
    "ep.transaction_id", "ep.currency", "ep.coupon", "ep.method", "ep.value", "epn.value", "cu",
    "oid", "eid", "event_id", "transaction_id", "ec", "el", "ev", "gv", "gc",
}


def is_conversion(platform, event):
    # Any Google Ads request with a label and any LinkedIn request with a conversion ID count.
    if platform == "google_ads":
        return event != "no label"
    if platform == "linkedin":
        return event != "page_view"
    # The LinkedIn check above relies on "page_view" meaning "no conversion ID".
    return event in CONVERSION_EVENTS.get(platform, set())


def find_pattern(host, path):
    for pattern in PATTERNS:
        if re.search(pattern.host, host) and re.search(pattern.path, path):
            return pattern
    return None


def valid_id(platform, value):
    if platform and isinstance(value, str) and re.fullmatch(ID_SHAPES[platform], value):
        return value
    return None


def platform_from_id(value):
    """gtm.js and gtag/js serve several products, so the ID prefix decides."""
    for platform in ("gtm", "google_ads", "ga4"):
        if valid_id(platform, value):
            return platform
    return None


def assumed_limitations():
    labels = [pattern.label for pattern in PATTERNS if pattern.status == ASSUMED]
    return labels + ASSUMED_PARAMETERS
