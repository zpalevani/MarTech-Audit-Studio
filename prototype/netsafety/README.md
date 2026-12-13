# Network safety prototype (PROTO-001)

**Disposable. Not product code.** It uses only fake local web pages. Do not point it at a real website.

The question it tests: can a hidden (headless) browser loading a hostile page reach a forbidden address or deliver a tracking request?

**Answer so far:** not for the routes tried here, on this computer, **as long as both barriers are on**. Raw output is in `test-results.txt`.

## Two barriers, both essential

1. **Request routing.** Each request is paused, checked, fetched by Python and handed back.
2. **Dead-end proxy (sinkhole).** The browser's only way out is a local server that refuses everything.

Routing alone is **not** enough. These get past it, and only the proxy stops them:

| Request | What the proxy sees |
|---|---|
| POST from a shared worker | the POST |
| Beacon and keepalive POST while the page closes | the POSTs |
| WebSocket opened inside a worker | `CONNECT` host and port (how a WebSocket travels through a proxy) |
| Download link | `CONNECT` host and port |

These are also missing from the guard's request log, so a report could not list them as designed (requirement N-01).

With the proxy removed (test with local decoys only), the browser opened connections to forbidden decoys. No request data arrived in that run. We assume Chromium's own local-network protection stopped it; that is not confirmed, and it must not be relied on.

## Files

| File | Job |
|---|---|
| `address_guard.py` | Is this address safe to connect to? |
| `allow_list.py` | Is this method and URL on the approved list? |
| `fetcher.py` | Fetches, checks every redirect, enforces limits |
| `browser_guard.py` | Runs the browser and routes its requests |
| `sinkhole.py` | The dead-end proxy |
| `request_log.py` | Records what the guard saw |

## Run the tests

In PowerShell, from the project folder:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v -s prototype/netsafety -t prototype/netsafety
```

- `FAIL` means something got through, something unexpected reached the proxy, or an attack could not be shown to run.
- `skipped ... INCONCLUSIVE` means the attack did not work even without the guard, so nothing is proved about it.
- `OK` covers only the routes that actually ran.

## Abort or fake reply for blocked requests?

Both were run. In these tests both kept the decoys untouched and left the same escapes to the proxy. The tests give no safety reason to prefer one. They do not show which changes page behaviour less.

## Not tested

- **DNS lookups and dns-prefetch.** No honest way to watch them here without admin rights or contacting a real DNS server.
- **Preconnect.** It opened nothing even without the guard, so blocking it is unproven.
- **QUIC:** only the WebTransport route was observed (no packets with the guard). HTTP/3 upgrade from a real server was not tested.
- TURN over TCP, external app links, CSP violation reports, prerender and speculation rules, `fetchLater`.
- Public addresses, real networks, proxies or antivirus, real websites.

## What a pass cannot prove

- That no bypass exists. Browser updates can change which requests escape routing.
- `netstat` samples TCP repeatedly, not continuously, and all targets are on this computer.
- The sandbox check only shows that one browser process runs below normal Windows trust.
- Profile cleanup is tested after a Python error, not after a killed process.

## Known limits of the design (for the product build)

- A GET to a confirmed host, or to a listed library path with any query string, can carry data out.
- A redirect to another site for a script or image is returned under the original address, which bypasses the browser's same-origin protection.
- Repeated response headers collapse to the last one.
- Error text in the log may include a full address with its query string.
- Some refusals are logged as "allowed" and not as "blocked".
- Listed library entries accept unencrypted `http`.
- Over-long host names can raise an unexpected error (the request is still blocked).
- The page wait ignores the scan time budget.
- Cookies and most headers are not passed on. Compressed responses are refused.
- Page redirects that change host, port or scheme are refused; relative links may resolve wrongly after a redirect.
- Name lookup has no time limit. Requests are fetched one at a time.
- Script call stacks are recorded for the main page only.
- Leftover profiles are not cleaned up at next start (N-05).
- The environment variables `SSL_CERT_FILE` and `SSL_CERT_DIR` can change which certificates Python trusts.
