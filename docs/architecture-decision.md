# Architecture Decision Record 001: V1 scanner design

**Version 1.2, PROPOSED. Not approved (G2).** Owner: product-architect. Drafted by the Program Director from assessment ORT001-A2 and revised after review ORT002-G2 (revision 1 of 2). Because the architect's own advice is the source, security and QA review also carry G2. Version 1.2 applies the two fixes from ORT002-G2R. Requirements: `product-requirements-v2.md` (2.2).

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
