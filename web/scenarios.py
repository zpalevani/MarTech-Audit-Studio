"""Fictional sites for the portfolio demo. Every name, address and ID is made up.

Each scenario is an observation file, the same input the audit engine reads.
"""

SCAN_TIME = "2026-12-12T09:30:00+00:00"


def request(site, url, resource_type="script", outcome="loaded", line=None):
    stack = [] if line is None else [{"url": f"{site}/assets/site.js", "line": line, "column": 9}]
    return {
        "id": "demo", "method": "GET", "url": url, "resource_type": resource_type,
        "outcome": outcome, "body": None, "stack": stack,
    }


def library(site, url, outcome="loaded"):
    return request(site, url, "script", outcome)


def tracking(site, url, line):
    return request(site, url, "ping", "blocked", line)


def observation(site, requests, page_code=(), commands=(), tcf=None, status="complete", reasons=()):
    host = site.removeprefix("https://")
    return {
        "schema_version": "1",
        "synthetic": True,
        "run": {
            "requested_url": f"{site}/", "final_url": f"{site}/", "confirmed_hosts": [host],
            "scan_time": SCAN_TIME, "status": status, "reasons": list(reasons),
        },
        "requests": [request(site, f"{site}/", "document"), *requests],
        "page_code": [
            {"id": "demo", "kind": "inline script", "content": content} for content in page_code
        ],
        "consent": {
            "status": "checked",
            "gtag_commands": list(commands),
            "tcf": tcf or {"present": False, "gdpr_applies": None, "event_status": None},
        },
    }


GTM = "https://www.googletagmanager.com/gtm.js?id="
GTAG = "https://www.googletagmanager.com/gtag/js?id="
GA4_HIT = "https://region1.google-analytics.com/g/collect?v=2&tid="
META_LIBRARY = "https://connect.facebook.net/en_US/fbevents.js"


def online_shop():
    site = "https://www.fernandfig.example"
    purchase = f"{GA4_HIT}G-DEMO123456&en=purchase&ep.transaction_id=ORDER-1001"
    meta = "https://www.facebook.com/tr?id=100200300400500&ev=AddToCart"
    ads = "/pagead/{}/1234567890/?label=DemoLabel_123&oid=ORDER-1001"
    requests = [
        library(site, GTM + "GTM-DEMO123"),
        library(site, GTM + "GTM-DEMO123"),
        library(site, GTAG + "G-DEMO123456"),
        library(site, META_LIBRARY),
        library(site, "https://bat.bing.com/bat.js"),
        request(site, "https://chat-helper.example/widget.js", outcome="blocked"),
        # Two different lines of the shop's code send the same purchase.
        tracking(site, purchase, 40),
        tracking(site, purchase, 88),
        # One line sends twice, which looks like a retry.
        tracking(site, meta, 52),
        tracking(site, meta, 52),
        # Google Ads copies one conversion to a second address.
        tracking(site, "https://www.googleadservices.com" + ads.format("conversion"), 90),
        tracking(site, "https://www.google.com" + ads.format("1p-conversion"), 91),
    ]
    return observation(site, requests, page_code=['_linkedin_partner_id = "4455667";'])


def tidy_site():
    site = "https://www.harborlane.example"
    requests = [
        library(site, GTM + "GTM-HARBOR1"),
        library(site, GTAG + "G-HARBOR1234"),
        library(site, "https://snap.licdn.com/li.lms-analytics/insight.min.js"),
        tracking(site, f"{GA4_HIT}G-HARBOR1234&en=page_view", 20),
        tracking(site, "https://px.ads.linkedin.com/collect/?pid=7788990&fmt=gif", 31),
    ]
    return observation(site, requests)


def consent_banner():
    site = "https://www.northpier.example"
    consent = "&gcs=G100&gcd=11p1p1p1p5"
    denied = {
        "ad_storage": "denied", "analytics_storage": "denied",
        "ad_user_data": "denied", "ad_personalization": "denied",
    }
    requests = [
        library(site, GTAG + "G-PIER987654"),
        library(site, META_LIBRARY),
        tracking(site, f"{GA4_HIT}G-PIER987654&en=page_view{consent}", 12),
        tracking(site, "https://www.facebook.com/tr?id=500400300200100&ev=PageView", 27),
    ]
    return observation(
        site,
        requests,
        commands=[{"command": "default", "values": denied}],
        tcf={"present": True, "gdpr_applies": True, "event_status": "cmpuishown"},
    )


def interrupted_scan():
    site = "https://www.quillmuseum.example"
    requests = [
        library(site, GTAG + "G-QUILL12345"),
        library(site, "https://analytics.tiktok.com/i18n/pixel/events.js", outcome="blocked"),
        tracking(site, f"{GA4_HIT}G-QUILL12345&en=page_view", 15),
    ]
    return observation(site, requests, status="partial", reasons=["time_limit"])


SCENARIOS = [
    {
        "id": "online-shop",
        "name": "Online shop: possible double counting",
        "description": "Fern and Fig, a fictional shop. One purchase leaves the page twice.",
        "build": online_shop,
    },
    {
        "id": "tidy-site",
        "name": "Tidy site: nothing flagged",
        "description": "Harbor Lane Advisory, a fictional consultancy with a simple tag setup.",
        "build": tidy_site,
    },
    {
        "id": "consent-banner",
        "name": "Consent banner showing",
        "description": "North Pier Travel, a fictional site. Consent defaults are set to denied and "
                       "tags still try to send. The tool records these signals and does not judge them.",
        "build": consent_banner,
    },
    {
        "id": "partial-scan",
        "name": "Partial scan: limits reached",
        "description": "Quill Museum, a fictional site. The scan stopped early, so unseen tools are "
                       "reported as not checked rather than absent.",
        "build": interrupted_scan,
    },
]
