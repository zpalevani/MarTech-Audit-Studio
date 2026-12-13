# Architecture Decision Record 001: V1 scanner design

**Superseded in part (2026-12-12).** The local application now analyzes real public websites, so statements below that external scanning is disabled describe the V1 stage.

**Version 1.3, PROPOSED.** G2 is split (amended D7). The offline components are built (G2-OFFLINE PASS). The network design stays conditional until full G2 security approval. `live_scanner\` is built for development use only, with external scanning disabled. Owner: product-architect. Because the architect's own advice is the source, security and QA review also carry G2. Requirements: `product-requirements-v2.md` (2.3).

## Offline components (built)

```
raw observation file (synthetic) -> load and check -> sanitizer (in memory)
  -> sanitized evidence file -> detection rules -> findings -> HTML and JSON reports
```

| Module in `audit_studio/` | Job |
|---|---|
| `observation.py` | Read and validate the raw observation file |
| `sanitize.py` | Remove sensitive data; replace compared values with keyed fingerprints |
| `platforms.py` | One table of host, path and parameter patterns, each marked Verified or Assumed |
| `detect.py`, `duplicates.py`, `consent.py` | Pure functions over sanitized evidence |
| `findings.py` | Findings, recommendations, severity, confidence, stable identifiers |
| `report_json.py`, `report_html.py` | Versioned JSON; Jinja2 HTML with auto-escaping |
| `retention.py`, `cli.py` | 30-day deletion; `analyze` and `delete-expired` commands |

**Raw observation file (JSON)**, the contract a future collector must produce:

| Section | Fields |
|---|---|
| top | `schema_version`, `synthetic` |
| `run` | `requested_url`, `final_url`, `confirmed_hosts`, `scan_time`, `status` (complete, partial, failed), `reasons` |
| `requests[]` | `id`, `method`, `url`, `resource_type`, `outcome` (loaded, failed, blocked), `body` (text or null), `stack[]` of `url`, `line`, `column` |
| `page_code[]` | `id`, `kind` (script address, inline script, text), `content` |
| `consent` | `status` (checked, could_not_check), `gtag_commands[]` of `command`, `values`; `tcf` of `present`, `gdpr_applies`, `event_status` |

**Evidence file (after cleaning):** `schema_version`, `synthetic`, cleaned `run`; `requests[]` of `id`, `method`, `host`, cleaned `path`, `resource_type`, `outcome`, `platform`, `destination_id`, `event`, `parameters`, `call_fingerprint`, `payload_fingerprint`; `references[]` of `id`, `platform`, `public_id`, `source_kind`; `consent` as above plus raw `gcs` and `gcd`. Cleaning keeps only what is known to be safe. Request bodies and page code are never saved.

**Rules:**
- `analyze` refuses any file without `synthetic: true`. A bad input file gets a clear message without echoing its contents.
- Finding identifiers come from rule ID, platform, public ID and event, never from fingerprints or timestamps. Ties have a fixed order.
- A request body with several events gives one evidence entry per event. A repeat with no call stack is treated as a possible retry.
- Deletion removes only files the tool recorded as its own, inside `audit-results/`.

**Boundary:** `audit_studio` has no `scan` command and may import `urllib.parse` but not `socket`, `ssl`, `http`, `urllib.request`, `asyncio`, `subprocess`, `requests`, `httpx`, `playwright` or `prototype`. A test enforces this, and one full analysis runs with network connections disabled.

## Network result so far

The proof test showed that browser request interception alone is not enough: shared-worker and page-close requests, worker WebSockets and download links bypass it and reach only the proxy. **A deny-all proxy is a mandatory second layer** with interception plus fetch-and-return, and a scan must not start without it. Requests stopped only by the proxy must still appear in reports (N-01). DNS lookups, QUIC beyond WebTransport and preconnect are untested. The Founder accepted these as untested for development use only. The design is not approved for external scanning. Before external scanning, the security review requires: labelling proxy-only requests, marking scans Partial when records are dropped, size caps, controlling inherited environment variables, DNS time limits, and checking whether the temporary browser profile keeps page data after a killed run.

## Context

V1 must observe what one web page does without clicks, block real tracking delivery, protect the user's network, and run locally on Windows with no paid services.

## Options

| Option | For | Against |
|---|---|---|
| A. Download the HTML only | Small, repeatable, easier to secure | Misses tags added by JavaScript; cannot show attempts |
| B. Headless browser | Sees requests and script behavior | Larger, runs untrusted code, less repeatable, harder to secure |
| C. Both | Observes at least as much as B and cross-checks | Two paths to maintain |

## Decision (proposed)

Option B, in Python with Playwright and Chromium (approved in principle, D1; installation needs separate approval).

**Why Python:** it is already in the Founder's stack, a beginner can read it, and Playwright offers a Python library. Jinja2 for escaped HTML; pytest for tests.

## Components and data flow

```
command line -> permission and URL check -> browser + network guard
  -> sanitizer (in memory) -> sanitized evidence file -> detection rules
  -> findings -> HTML and JSON reports
```

- Rules are plain functions that read only the evidence file.
- No database, plugin system or AI model at runtime.
- The guard records every request it sees. It cannot record what bypasses it, and reports say so.

## Network safety design: two candidates, chosen by the proof test

**Candidate 1: interception plus local proxy.** Browser request interception applies the host-and-path list; a local proxy resolves names, rejects forbidden addresses and connects to the checked address. **Path rules have only one layer:** for HTTPS a proxy normally sees only the host, and a vendor host may serve both libraries and tracking.

**Candidate 2: fetch and return.** The browser makes no direct connections. Python fetches each allowed request after checking the full URL and resolved address, then returns it to the page.

Both:
- Every redirect hop is checked before it is followed; no automatic following.
- Service workers are blocked. Playwright's documentation says they can hide requests from interception (https://playwright.dev/python/docs/network).
- Fresh profile deleted after each scan, sandbox on, no downloads or permissions, WebRTC, QUIC, prefetch and non-HTTP protocols disabled.
- A local proxy, if used, is written with Python's standard library (no new dependency) and accepts only this scan's browser.
- "Confirmed site" means the exact hostnames the user confirmed.

Browser behavior above is background knowledge and **unverified**, apart from the cited statement.

## Default deny (Founder decision)

Proposed: block everything not on the approved list. Consequence: safer, but tags loaded through unlisted hosts are missed. Reports list blocked hosts and scripts.

## Test design

- Local fixtures imitate HTTPS vendor hosts.
- An injected resolver and test certificate trust exist only in test code. No command-line, environment or configuration path enables them, and a test proves it.
- The same test-only injection names the exact loopback addresses and ports allowed. All other N-03 rules still apply.
- The same resolver drives DNS-rebinding tests.

## Disposable proof test (needs Founder authorization)

This breaks the circle where G2 needs evidence that only code can give. The code is throwaway and is not reused without review. Dependency installation needs separate approval.

Cover: redirects from allowed URLs; POST, beacons, image pixels and requests during page close; iframes, popups, shared and service workers; WebSockets; DNS prefetch, preconnect, QUIC, WebRTC; Chromium background traffic and localhost proxy bypass; IPv4 and IPv6 private, metadata and alternate address forms; DNS rebinding; confirmation that the sandbox is on; abort versus fake response; whether separate originating script calls can be observed; and, if a local proxy is used, refusal of connections from any process other than this scan's browser.

**Pass rule:** zero forbidden connections, measured outside the tool's own log using decoy servers and operating-system or network observation. Passing shows only that the tested routes were blocked, not that no bypass exists. **Failure reopens the design.** G2 stays conditional until the test passes.

## Consequences

- Better observation than A, at the price of more security work.
- Blocking changes page behavior, so some tags may be missed.
- Browser updates and vendor rule changes are ongoing maintenance.
- Windows installation, antivirus and proxy problems are untested.

## Relative size (not time estimates)

Large: network guard; fixtures and tests. Medium: browser collection, sanitizer, platform rules, duplicate rules, findings. Small: command line, reports, documentation.
