"""Create a made-up observation of a fictional shop, for the demo.

Run with: python -m audit_studio.demo
"""

import json
from pathlib import Path

OUTPUT = Path("audit-results") / "demo-input" / "shop-observation.json"
SHOP = "https://www.fernandfig.example"


def request(url, resource_type="script", outcome="loaded", method="GET", body=None, line=None):
    stack = [] if line is None else [{"url": f"{SHOP}/assets/shop.js", "line": line, "column": 9}]
    return {
        "id": "demo", "method": method, "url": url, "resource_type": resource_type,
        "outcome": outcome, "body": body, "stack": stack,
    }


def tracking(url, line, method="GET", body=None):
    return request(url, "ping", "blocked", method, body, line)


def build_observation():
    ga4 = "https://region1.google-analytics.com/g/collect?v=2&tid=G-DEMO123456&gcs=G100&gcd=11p1p1p1p5"
    purchase = f"{ga4}&en=purchase&ep.transaction_id=ORDER-1001&cid=555.demo-visitor"
    meta = "https://www.facebook.com/tr?id=100200300400500&ev=AddToCart"
    requests = [
        request(f"{SHOP}/?utm_source=demo", "document"),
        request("https://www.googletagmanager.com/gtm.js?id=GTM-DEMO123"),
        request("https://www.googletagmanager.com/gtm.js?id=GTM-DEMO123"),
        request("https://www.googletagmanager.com/gtag/js?id=G-DEMO123456"),
        request("https://connect.facebook.net/en_US/fbevents.js"),
        request("https://bat.bing.com/bat.js"),
        request("https://chat-helper.example/widget.js", outcome="blocked"),
        # Two separate lines of the shop's code send the same purchase.
        tracking(purchase, line=40),
        tracking(purchase, line=88),
        # One line sends twice: this looks like a retry.
        tracking(meta, line=52),
        tracking(meta, line=52),
        tracking(
            "https://www.googleadservices.com/pagead/conversion/1234567890/?label=DemoLabel_123&oid=ORDER-1001",
            line=90,
        ),
    ]
    return {
        "schema_version": "1",
        "synthetic": True,
        "run": {
            "requested_url": f"{SHOP}/",
            "final_url": f"{SHOP}/",
            "confirmed_hosts": ["www.fernandfig.example"],
            "scan_time": "2026-12-12T09:30:00+00:00",
            "status": "complete",
            "reasons": [],
        },
        "requests": requests,
        "page_code": [
            {"id": "demo", "kind": "inline script", "content": '_linkedin_partner_id = "4455667";'},
        ],
        "consent": {
            "status": "checked",
            "gtag_commands": [
                {"command": "default", "values": {"ad_storage": "denied", "analytics_storage": "denied"}},
            ],
            "tcf": {"present": True, "gdpr_applies": True, "event_status": "cmpuishown"},
        },
    }


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(build_observation(), indent=2), encoding="utf-8")
    print(f"Created synthetic observation file: {OUTPUT}")


if __name__ == "__main__":
    main()
