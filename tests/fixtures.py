"""Builders for synthetic observation files. Every ID and value here is made up."""

import json
from urllib.parse import urlencode

PAGE = "https://shop.example/"

IDS = {
    "ga4": "G-TEST123456",
    "gtm": "GTM-TEST123",
    "google_ads": "AW-123456789",
    "meta": "111222333444555",
    "linkedin": "1234567",
    "microsoft_uet": "87654321",
    "tiktok": "CTEST1234567890ABCDE",
}

OTHER_IDS = {
    "ga4": "G-OTHER12345",
    "google_ads": "AW-987654321",
    "meta": "999888777666555",
    "linkedin": "7654321",
    "microsoft_uet": "12345678",
    "tiktok": "COTHER234567890ABCDE",
}

# Two conversion-style events per platform, for "same" and "different" fixtures.
EVENTS = {
    "ga4": ("purchase", "sign_up"),
    "google_ads": ("abcDEF123label", "xyzXYZ789label"),
    "meta": ("Purchase", "Lead"),
    "linkedin": ("111222", "333444"),
    "microsoft_uet": ("buy", "signup"),
    "tiktok": ("Purchase", "Lead"),
}


def request(url, method="GET", resource_type="script", outcome="loaded", body=None, call=None):
    stack = []
    if call is not None:
        stack = [{"url": "https://shop.example/app.js", "line": call, "column": 5}]
    return {
        "id": "input-id",
        "method": method,
        "url": url,
        "resource_type": resource_type,
        "outcome": outcome,
        "body": body,
        "stack": stack,
    }


def library(platform, outcome="loaded"):
    public_id = IDS[platform]
    urls = {
        "ga4": f"https://www.googletagmanager.com/gtag/js?id={public_id}",
        "gtm": f"https://www.googletagmanager.com/gtm.js?id={public_id}",
        "google_ads": f"https://www.googletagmanager.com/gtag/js?id={public_id}",
        "meta": "https://connect.facebook.net/en_US/fbevents.js",
        "linkedin": "https://snap.licdn.com/li.lms-analytics/insight.min.js",
        "microsoft_uet": "https://bat.bing.com/bat.js",
        "tiktok": f"https://analytics.tiktok.com/i18n/pixel/events.js?sdkid={public_id}",
    }
    return request(urls[platform], outcome=outcome)


def hit(platform, event=None, public_id=None, call=1, method="GET", extra=None):
    """One blocked collection request."""
    public_id = public_id or IDS[platform]
    event = event or EVENTS[platform][0]
    extra = extra or {}
    body = None
    if platform == "ga4":
        query = {"v": "2", "tid": public_id, "en": event, **extra}
        url = "https://region1.google-analytics.com/g/collect?" + urlencode(query)
    elif platform == "google_ads":
        digits = public_id.removeprefix("AW-")
        query = {"label": event, **extra}
        url = f"https://www.googleadservices.com/pagead/conversion/{digits}/?" + urlencode(query)
    elif platform == "meta":
        url = "https://www.facebook.com/tr?" + urlencode({"id": public_id, "ev": event, **extra})
    elif platform == "linkedin":
        query = {"pid": public_id, "conversionId": event, **extra}
        url = "https://px.ads.linkedin.com/collect/?" + urlencode(query)
    elif platform == "microsoft_uet":
        query = {"ti": public_id, "evt": "custom", "ea": event, **extra}
        url = "https://bat.bing.com/action/0?" + urlencode(query)
    else:
        url = "https://analytics.tiktok.com/api/v2/pixel"
        body = json.dumps({"pixel_code": public_id, "event": event, **extra})
        method = "POST" if method == "GET" else method
    return request(url, method=method, resource_type="image", outcome="blocked", body=body, call=call)


def code(platform):
    public_id = IDS[platform]
    snippets = {
        "ga4": f"gtag('config', '{public_id}');",
        "gtm": f"(function(w,d,s,l,i){{}})(window,document,'script','dataLayer','{public_id}');",
        "google_ads": f"gtag('config', '{public_id}');",
        "meta": f"fbq('init', '{public_id}');",
        "linkedin": f'_linkedin_partner_id = "{public_id}";',
        "microsoft_uet": f'window.uetq = window.uetq || []; var o = {{ti: "{public_id}"}};',
        "tiktok": f"ttq.load('{public_id}');",
    }
    return {"id": "code-id", "kind": "inline script", "content": snippets[platform]}


def observation(requests=(), page_code=(), consent=None, status="complete", reasons=()):
    return {
        "schema_version": "1",
        "synthetic": True,
        "run": {
            "requested_url": PAGE,
            "final_url": PAGE,
            "confirmed_hosts": ["shop.example"],
            "scan_time": "2026-12-12T10:00:00+00:00",
            "status": status,
            "reasons": list(reasons),
        },
        "requests": list(requests),
        "page_code": list(page_code),
        "consent": consent
        or {
            "status": "checked",
            "gtag_commands": [],
            "tcf": {"present": False, "gdpr_applies": None, "event_status": None},
        },
    }
