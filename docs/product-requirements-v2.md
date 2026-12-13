# MarTech Audit Studio - MVP Requirements 2.3

**Superseded in part for V2 (2026-12-12).** Real websites can now be analyzed by the local application. For real websites the fetcher also loads scripts, style sheets and fonts from other public hosts, so the stricter "listed hosts only" rule below no longer describes the code, and unrecognized tracking is not guaranteed to be blocked. See the scope correction in `product-requirements.md` and the README. The rest of this document is kept as the record of the offline stage.

**Version 2.3.** Status (2026-12-12): the offline engine is built (`audit_studio\`), authorized by the D7 amendment after G1-OFFLINE and G2-OFFLINE passed. A live scanner is built for development use (`live_scanner\`). It can scan only a built-in fictional shop. External website scanning is not authorized and stays disabled until full G2 network security approval and separate Founder authorization. Owner: Program Director. G1 owner: martech-domain-expert.

Detection sources: `docs/reviews/ORT002-R1-martech-domain-expert-report.md` and `ORT003-R2-martech-domain-expert-report.md` (internal reports, not published). Version 2.3 is the one extra revision the Founder authorized (F10).

**Offline stage (built):** synthetic, offline input only. The tool reads a raw observation file, sanitizes it, applies the rules and writes reports. In scope: FR-02 to FR-12, FR-13 as `analyze` and `delete-expired` commands, FR-14 statuses as recorded in the observation file, D-01 to D-04, R-01 to R-04. FR-01 and N-01 to N-06 (live scanning) wait for full G2 approval. Every report made from synthetic input says so.

## 1. Vision and customers

Unchanged from V1: turn manual marketing technology audits into standardized advisory products for enterprise marketing operations teams, digital marketing consultancies, analytics teams and martech service providers.

This MVP is a first-pass inventory and triage tool. It is not a full measurement audit.

## 2. Scope decisions

- One page per scan. No clicks, form entry, login or consent choice.
- Platforms: GA4, Google Tag Manager, Google Ads, Meta Pixel, LinkedIn Insight Tag, Microsoft Advertising UET, TikTok Pixel. Microsoft Clarity is excluded.
- Real tracking delivery is blocked by default.
- Local storage only.
- The running product sends nothing to any AI model.

## 3. Terms

**Detection state** (per platform and ID):

| State | Meaning |
|---|---|
| Referenced | Appears in page code or text only |
| Loaded | The vendor library was fetched |
| Attempted, blocked | A collection request was created and stopped by the tool |
| Not observed | Nothing seen. This never means "not installed" |
| Could not check | The check failed to run |

The tool never says data was sent, received or accepted. Every "Not observed" says that blocking or withheld consent may have prevented loading, and the report lists every blocked host and script.

**Finding status:** Observation, Potential issue, Could not check.

**Scan status:**
- **Complete:** the page loaded and all checks ran.
- **Partial:** the page loaded, but a limit was reached, a script from the confirmed host or a listed vendor library failed to load, or a check crashed.
- **Failed:** no auditable page.

Blocking unlisted third parties alone does not make a scan Partial; it is disclosed. In a Partial or Failed scan, unfinished checks are "Could not check", never "Not observed".

**Duplicate indicator:** two or more blocked attempts in one page load that match on every column below. Preflight requests are ignored.

| Platform | Destination ID | Event | Key parameters |
|---|---|---|---|
| GA4 | Measurement ID | Event name | All event parameters |
| Google Ads | Conversion ID | Conversion label | Transaction ID |
| Meta | Pixel ID | Event name | Event ID |
| LinkedIn | Partner ID | Conversion ID | None |
| Microsoft UET | Tag ID | Event type and action | Event parameters |
| TikTok | Pixel ID | Event name | Event ID |

Request parameter names per platform are fixed in each detection rule; most are still unverified.

**Retry rule:** if a repeat cannot be told apart from a retry (same payload, same originating script call), report an Observation, not a Potential issue. Only repeats with separate originating calls are a Potential issue.

A repeated container or library load is a Low-severity hygiene indicator. Several different IDs are not duplicates.

**Conversion events:** GA4 `purchase`, `generate_lead`, `sign_up`; Meta `Purchase`, `Lead`, `CompleteRegistration`; TikTok `Purchase`, `CompletePayment` (older name), `Lead`, `SubmitForm`, `CompleteRegistration`; any Google Ads request with a conversion label; any LinkedIn request with a conversion ID. Microsoft, custom and unlisted events are not conversion events.

**Sensitive data:** email addresses, phone numbers, names, postal addresses, cookie values, user, session, click and device identifiers, tokens, request bodies, and any URL path, query, fragment or event name containing one. Public tag IDs are not sensitive.

## 4. Functional requirements and their tests

"Fixture" means a local synthetic test page with expected results written before the code.

| ID | Requirement | Acceptance test |
|---|---|---|
| FR-01 | Accept one http or https URL. Require the user to confirm, for each scan, the exact hostnames they are authorized to scan (repeatable option; subdomains are not implied). Record as "user-declared". A redirect to an unconfirmed host stops the scan | Invalid schemes and embedded credentials rejected; without confirmation a test server receives zero requests; unconfirmed redirect stops |
| FR-02 | Report GA4 detection state, measurement ID and event names | One fixture for each detection state |
| FR-03 | Report GTM state and container IDs (GTM has no send state) | One fixture for each applicable state |
| FR-04 | Report Google Ads, Meta, LinkedIn, Microsoft UET and TikTok states and public IDs | One fixture for each state, per platform |
| FR-05 | Record consent signals: `gtag('consent', 'default' or 'update')` commands and their values; `gcs` and `gcd` raw; IAB TCF `__tcfapi` presence, `gdprApplies`, `eventStatus`. Never infer compliance, or that consent mode is configured from `gcd` alone | Fixtures with and without each signal |
| FR-06 | Flag duplicate indicators as in section 3 | True duplicate, different-ID, different-event, retry and preflight fixtures, per platform |
| FR-07 | Inventory: platform, public ID, detection state, evidence reference, coverage statement | Every fixture detection appears once |
| FR-08 | Each finding has every field in section 5 | Automated field check |
| FR-09 | Rate severity and confidence separately using section 6 | A fixture for each confidence level (High, Medium, Low, Unable to verify) and severity (High, Medium, Low, Informational) |
| FR-10 | Potential issues give a confirmation step, then a conditional fix. Observations state "No remediation required". Could not check states how to complete the check | Every rule has its text; domain expert review |
| FR-11 | Self-contained HTML report: coverage and limitations first, findings sorted by severity then confidence; all site-derived text escaped; no remote resources | Hostile fixture runs no script; report makes no requests |
| FR-12 | Versioned JSON with the same findings and IDs as the HTML | Schema check and HTML/JSON comparison |
| FR-13 | Command line: scan (URL, confirmed hosts, run name) and delete expired results. Output always under `audit-results/`. Exit codes: complete, partial, failed, refused | One test per command and exit code; a run name cannot escape the folder |
| FR-14 | Failed: DNS error, certificate error, main-page timeout, main-page HTTP error, bot challenge, blocked redirect, crash before evidence is saved. Partial: the Partial cases in section 3. Certificate errors are never ignored. An error or challenge page is not audited as the site | One fixture per failure |

## 5. Finding structure

Identifier, category, title, status, rule ID and version, evidence, detection method, severity, confidence, business impact, remediation, validation requirements, limitations, scan time, requested and final URL (sanitized), consent context ("no interaction"). Identical fixture runs give identical finding identifiers.

## 6. Ratings

| Confidence | Definition |
|---|---|
| High | A matching blocked attempt with its ID was observed (observed, not proven reproducible) |
| Medium | The library loaded, with no matching attempt |
| Low | Code or text reference only |
| Unable to verify | The check could not run, or needs account access |

| Severity | Definition |
|---|---|
| Critical | Reserved. No V1 rule produces it |
| High | Duplicate indicator on a conversion event, retries ruled out |
| Medium | Duplicate indicator on any other event |
| Low | Hygiene indicator, such as a repeated library or container load |
| Informational | Inventory and consent observations, including repeats that may be retries |

**Rule evidence:** each release rule cites a verified vendor source or a recorded observation. Observation outside the test suite needs Founder approval.

## 7. Safety, privacy and reliability

Each row is a requirement and its test.

| ID | Requirement | Acceptance test |
|---|---|---|
| N-01 | Default deny. Allow only GET/HEAD to confirmed hosts and GET for entries on a versioned host-and-path list: vendor libraries and their required configuration downloads, named consent platforms and common script hosts. Owner: martech-domain-expert, with citations; security review and Founder approval before use | Every blocked request appears in the report; unlisted host receives nothing |
| N-02 | No delivery of tracking requests: POST, beacons, pixels, WebSockets and requests during page close are blocked. Service workers blocked | Decoy servers receive nothing |
| N-03 | Block loopback, private, link-local, shared, multicast, reserved and metadata addresses, IPv4 and IPv6, including mapped and alternate notations. Ports 80 and 443 only. Connect to the address that was checked | Address-form and DNS-rebinding tests |
| N-04 | Check every redirect hop against address and path rules before following. No automatic following | Redirect from an allowed URL to a forbidden one is refused |
| N-05 | Fresh browser profile per scan, deleted afterwards, including after a crash (leftovers removed at next start). Chromium sandbox on. No downloads or permissions. WebRTC, QUIC, prefetch, preconnect and non-HTTP protocols disabled. A local proxy, if used, accepts only this scan's browser | Profile gone after normal and crashed runs; sandbox confirmed on; download and protocol tests; another proxy client is refused |
| N-06 | A test-only resolver and certificate trust allow local fixtures. The same test-only injection names the exact loopback addresses and ports allowed; all other N-03 rules still apply. Not reachable from command line, environment or configuration | Test that no user input enables it |
| D-01 | Remove sensitive data in memory before writing anything, including from URL paths and fragments | Planted values appear in no output or log |
| D-02 | Never store cookie values, request bodies or full query strings. Compare values with a keyed fingerprint under a random per-scan key that is then discarded | Inspection of all output files |
| D-03 | Delete results older than 30 days at the start of each run and on command. Delete only files the tool created | Aged tool files removed; other files kept |
| D-04 | No telemetry or uploads | No unexpected outbound connection |
| L-01 | (Starting values, unvalidated) 60 seconds, 10 redirects, 500 requests, 20 MB after decompression per scan. Hitting one gives Partial | One test per limit |
| R-01 | Runs locally on Windows, no paid APIs, documented installation | Clean-machine install |
| R-02 | Dependencies approved, version-locked, vulnerability-checked | Recorded check before release |
| R-03 | Detection rules read only saved sanitized evidence, separate from reporting | Rules re-run from a saved file give identical findings |
| R-04 | Terminal control characters stripped; secret check before commits | Hostile-string test; check record |

**Stated limits, shown in reports:** loading vendor libraries still contacts the vendor; the audited site sees a visit; tracking proxied through a confirmed host by GET cannot be told apart from content; blocking may change page behavior and hide tags. Safeguards must pass their tests before any external scan.

## 8. Out of scope

V1's list (legal compliance certification, GA4 and GTM account validation, missing-conversion confirmation, authenticated auditing, automated remediation, external deployment, paid, Slack and MCP integrations, multi-client management, graphical interface), plus: multiple pages, clicks and form submissions, consent interaction, server-side verification, comparing before and after consent.

The V2 and V3 roadmaps are unchanged from V1.

## 9. MVP acceptance criteria

1. Every requirement in sections 4 and 7 has a test that passed, with raw evidence.
2. Every expected fixture result matches, with no findings on negative fixtures.
3. Three fixture runs give identical results apart from timestamps and run IDs.
4. Tests make no external requests; vendors are simulated.
5. Every finding traces to evidence and a rule.
6. A person new to the project installs it on a clean Windows machine from the instructions alone.
7. No blocking finding remains. "Blocking" means a safety bypass, an unsupported claim in output, or a failed requirement.
8. The Founder approves the release.
9. Potential issues are never presented as confirmed defects. Test: every potential issue in HTML and JSON has that status, a confirmation step and a conditional fix, and no report text calls it confirmed.

Commercial measures: kept in an internal document that is not published.

## 10. Decisions and open items

The Founder confirmed default deny, the Clarity exclusion, the conversion events and the scan limits (F2 to F4).

The proof test showed that separate script calls can be observed on the main page, and that one line run twice looks like a retry. Abort versus fake response remains with G2. Request patterns still marked Assumed are shown as limitations in reports.

## Development constraints

- Offline components may be built after G1 and the offline part of G2 are approved.
- Full G2 security approval is required before any external website scanning is integrated or enabled.
- Independent domain, architecture, security and quality reviews are required.
- Use synthetic test sites before any authorized external scan.
- Technology choices are justified in the architecture record.
