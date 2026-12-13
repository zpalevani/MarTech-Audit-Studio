"""The built-in fictional shop and stand-ins for vendor libraries. All values are made up."""

HOST = "www.fernandfig.example"
URL = f"https://{HOST}/"

HTML = {"Content-Type": "text/html; charset=utf-8"}
SCRIPT = {"Content-Type": "text/javascript"}
STUB = (200, SCRIPT, b"/* stand-in for a vendor library: does nothing */")

PAGE = b"""<!doctype html>
<meta charset="utf-8">
<title>Fern and Fig (fictional shop)</title>
<h1>Fern and Fig</h1>
<p>A made-up shop used only for this demo.</p>
<script>
window.dataLayer = window.dataLayer || [];
function gtag() { dataLayer.push(arguments); }
gtag('consent', 'default', {ad_storage: 'denied', analytics_storage: 'denied'});
window.__tcfapi = (command, version, callback) =>
  callback({gdprApplies: true, eventStatus: 'cmpuishown'}, true);
var _linkedin_partner_id = "4455667";
</script>
<script src="https://www.googletagmanager.com/gtm.js?id=GTM-DEMO123"></script>
<script src="https://www.googletagmanager.com/gtag/js?id=G-DEMO123456"></script>
<script src="https://connect.facebook.net/en_US/fbevents.js"></script>
<script src="https://bat.bing.com/bat.js"></script>
<script async src="https://chat-helper.example/widget.js"></script>
<script src="/assets/shop.js"></script>
"""

SHOP_SCRIPT = b"""const ga4 = 'https://region1.google-analytics.com/g/collect?v=2&tid=G-DEMO123456'
  + '&gcs=G100&gcd=11p1p1p1p5';
const purchase = ga4 + '&en=purchase&ep.transaction_id=ORDER-1001&cid=555.demo-visitor';
const meta = 'https://www.facebook.com/tr?id=100200300400500';
function send(url) {
  fetch(url, {method: 'POST', mode: 'no-cors'}).catch(() => {});
}
send(purchase);
send(purchase);
for (let attempt = 0; attempt < 2; attempt++) send(meta + '&ev=AddToCart');
send('https://www.googleadservices.com/pagead/conversion/1234567890/?label=DemoLabel_123&oid=ORDER-1001');
// A request made while the page closes slips past interception; the proxy stops it.
addEventListener('pagehide', () => navigator.sendBeacon(meta + '&ev=PageView'));
"""

SITES = {
    HOST: {
        "/": (200, HTML, PAGE),
        "/assets/shop.js": (200, SCRIPT, SHOP_SCRIPT),
    },
    "www.googletagmanager.com": {"/gtm.js": STUB, "/gtag/js": STUB},
    "connect.facebook.net": {"/en_US/fbevents.js": STUB},
    "bat.bing.com": {"/bat.js": STUB},
}
