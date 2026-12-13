# MarTech Audit Studio

**From marketing technology signals to actionable business intelligence.**

A product by Zara's Dev Crew. Founder and product owner: Zara Palevani.

A marketing technology audit turned into a repeatable product: it lists the tags
a page uses, flags possible double counting, records consent signals, and turns
them into a prioritized action plan. Every example in this repository is
**synthetic**. No real website was audited.

**Live demo:** https://web-auditor.pages.dev

![Executive summary of a demo audit](docs/screenshots/executive-summary.png)

| Audit report | On a phone |
|---|---|
| ![Tag inventory in the report](docs/screenshots/report-inventory.png) | <img src="docs/screenshots/report-phone.png" alt="Report on a phone" width="240"> |

## Zara's Dev Crew

[![Organization chart of Zara's Dev Crew](docs/org-chart/org-chart.png)](docs/org-chart/org-chart.pdf)

Chart source: [LaTeX](docs/org-chart/org-chart.tex), also as
[PDF](docs/org-chart/org-chart.pdf) and [PNG](docs/org-chart/org-chart.png).

## How it is built

- `audit_studio/`: the offline audit engine (Python). It has no networking code.
- `live_scanner/`: a browser-based scanner, limited to a built-in fictional shop.
- `web/`: the static demonstration website.
- `tests/`: automated tests. On 12 December 2026, 396 tests passed on a clean
  installation: [full log](docs/evidence/clean-install-and-tests.txt) and
  [dependency check](docs/evidence/dependency-check.txt).
- `.claude/agents/`: the AI specialist definitions. An AI assistant coordinated
  them; the chart above shows which ones did work.

Some internal review reports and management records are mentioned in the project
documents but are not published.

Third-party material is credited in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
No open-source license is granted for the rest of this repository.

## What it does

It reads an "observation file": a record of what a web page tried to load and send.
From that it makes a report listing marketing tags (Google Analytics, Meta Pixel
and others), possible double counting, and consent signals.

- `report.html`: open it in a browser.
- `report.json`: the same findings, for other programs.
- `evidence.json`: the cleaned data the findings are based on.

## What it does not do

- The offline tool does not visit or scan any website. It only accepts made-up (synthetic) files.
- The live scanner can only scan a built-in fictional shop on this computer (see below).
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
- Package versions are pinned but not hash-checked. The vulnerability check is a
  point-in-time lookup: see [docs/evidence](docs/evidence/).
- The website and reports were tested in Chromium only, not Firefox, Safari,
  screen readers or real phones.
- Setup steps are written and tested for Windows only.

## Set up from a fresh copy (once)

You need these three things first. Install them in this order.

1. **Python 3.13** from python.org. In the installer, tick the box that adds Python
   to PATH. Check it: open PowerShell and run `python --version`. It should show 3.13.
2. **Git for Windows** from git-scm.com. The live scanner demo uses the `openssl`
   program that comes with it. You do not need to use Git itself for this.
3. **A copy of the project folder.** Open it in PowerShell: in File Explorer, click
   the address bar, type `powershell`, and press Enter.

Then run these steps in that PowerShell window, from the project folder. They use the
full path to Python inside the project, so you do not need to "activate" anything.

**Step 1. Create the private Python folder (`.venv`).** This is a folder for this
project's Python add-ons. Skip it if `.venv` already exists.

```
python -m venv .venv
```

**Step 2. Install the packages.** This downloads them from the internet.

```
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**Step 3. Download the Chromium browser.** The Playwright package in step 2 does not
include the browser. The live scanner needs it. This downloads from the internet.

```
.venv\Scripts\python.exe -m playwright install chromium
```

**Step 4. Run the tests.**

```
.venv\Scripts\python.exe -m pytest
```

A test marked "skipped" did not run. Some scanner tests are skipped if Playwright or
openssl is missing.

## Run the offline demo

1. Create a made-up observation file for a fictional shop.

```
.venv\Scripts\python.exe -m audit_studio.demo
```

2. Turn it into a report.

```
.venv\Scripts\python.exe -m audit_studio analyze audit-results\demo-input\shop-observation.json --run-name demo
```

3. Open `audit-results\demo\report.html` in your browser.

Run these from the project folder. Results are written under `audit-results\`.

## Live scanner demo (external scanning disabled)

`live_scanner` opens a built-in fictional shop in a hidden Chromium browser, blocks
tracking requests, and makes a report. It can only scan that fictional shop, served from
this computer. There is no way to give it a web address. Scanning real websites is
disabled. Turning it on needs full network security approval and a separate decision
from the Founder.

```
.venv\Scripts\python.exe -m live_scanner demo
```

Optional: add `--run-name mydemo` to choose the result folder name. Without it, the
folder name starts with `live-demo-` and includes the date and time. The result is
synthetic and appears under `audit-results\`.

Limits:

- The vendor libraries are empty stand-ins that do nothing.
- A request made while a page closes is listed only by host name, not as a tracking attempt.
- The list of allowed hosts and paths is not approved.
- DNS lookups, preconnect and most of QUIC are untested. The Founder accepted this for
  development use only.

Before any external scan, these must be done (from the security review):

- Label proxy-only requests.
- Mark a scan Partial when records are dropped.
- Add size caps to the report step. The 20 MB cap is not applied there yet.
- Control inherited environment variables.
- Add DNS time limits.
- Check whether the temporary browser profile keeps page data after a killed run.

## Delete old results

Results older than 30 days are deleted each time you run `analyze`. To do it on demand:

```
.venv\Scripts\python.exe -m audit_studio delete-expired
```

Only files the tool wrote are deleted. The demo input file and your own files stay.

## Exit codes

The number the command hands back when it finishes:
0 complete, 2 refused (bad input or command), 3 partial scan, 4 failed scan.

## Preview the demo website

The demo website is in `web\`. See `web\README.md` for the build, the preview and the
Cloudflare steps. To preview it on your computer:

```
.venv\Scripts\python.exe web\build.py
.venv\Scripts\python.exe -m http.server 8000 --bind 127.0.0.1 --directory web\dist
```

Open http://127.0.0.1:8000 in your browser. Press Ctrl+C in PowerShell to stop the
preview. Opening `index.html` directly from the folder will not work.

## Troubleshooting

- **"python is not recognized":** reinstall Python and tick the PATH box.
- **The live scanner says openssl was not found:** install Git for Windows (setup step 2).
- **The live scanner says "Playwright is not installed":** run setup step 2.
- **A command cannot find a file:** check that you are in the project folder.
