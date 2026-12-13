# MarTech Audit Studio (offline stage)

## What it does

It reads an "observation file": a record of what a web page tried to load and send.
From that it makes a report listing marketing tags (Google Analytics, Meta Pixel
and others), possible double counting, and consent signals.

- `report.html`: open it in a browser.
- `report.json`: the same findings, for other programs.
- `evidence.json`: the cleaned data the findings are based on.

## What it does not do

- It does not visit or scan any website. It only accepts made-up (synthetic) files.
- It does not show that data was sent or received.
- It does not check legal compliance or your vendor accounts.
- A "Potential issue" is something to check, not a proven defect.
- "Not observed" does not mean "not installed".
- Several detection patterns are still assumptions. Each report lists them.

## Known limits

- The `"synthetic": true` label is taken on trust. Use only files the demo or tests made.
- Privacy cleaning judges by shape. A name in a host name, or a phone number used as a
  platform ID or LinkedIn conversion ID, could be kept. An all-digit host is not redacted.
- Very large input (up to 20 MB) has no cap on requests, events or IDs and could stall.
- Someone with write access to this computer could misuse linked folders under
  `audit-results`. A read-only expired file stops analysis until you remove it.
- Old results are deleted only in the folder you run the command from.
- A Google tag with a `GT-` ID is ignored.
- Two Meta or LinkedIn purchases with no event ID can be flagged as duplicates even if
  their values differ.
- If a library loads, a second ID only mentioned in code also shows as "Loaded".
- One failed library turns every unseen platform into "Could not check".
- The test that forbids network libraries uses a list, so it cannot catch every way.
- Package versions are pinned but not hash-checked or checked for vulnerabilities.
- You need Python (built with 3.13) from python.org before the setup below.

## Set up (once)

Open a terminal in the project folder. A "virtual environment" (`.venv`) is a
private folder for this project's Python add-ons. If `.venv` already exists,
skip both commands.

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The second command downloads packages from the internet.

## Run the demo

1. Create a made-up observation file for a fictional shop.

```
.venv\Scripts\python.exe -m audit_studio.demo
```

2. Turn it into a report.

```
.venv\Scripts\python.exe -m audit_studio analyze audit-results\demo-input\shop-observation.json --run-name demo
```

3. Open `audit-results\demo\report.html`.

## Live scanner demo (external scanning disabled)

`live_scanner` opens a page in a hidden browser, blocks tracking, and makes the report.
It can only scan a fictional shop built into it. There is no way to give it an address.

```
.venv\Scripts\python.exe -m live_scanner demo
```

It needs Playwright 1.66.0 with Chromium (installed separately, not in `requirements.txt`)
and Git for Windows. The result is synthetic and appears under `audit-results\`.

Limits: the vendor libraries are empty stand-ins. A request made while a page closes is
listed only by host name, not as a tracking attempt. The host-and-path list is not approved.
DNS lookups, preconnect and most of QUIC are untested. It is not safe to use on real sites.

## Delete old results

Results older than 30 days are deleted each time you run `analyze`. To do it on demand:

```
.venv\Scripts\python.exe -m audit_studio delete-expired
```

Only files the tool wrote are deleted. The demo input file and your own files stay.

## Exit codes

The number the command hands back when it finishes:
0 complete, 2 refused (bad input or command), 3 partial scan, 4 failed scan.

## Run the tests

```
.venv\Scripts\python.exe -m pytest
```
