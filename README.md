# MarTech Audit Studio

A tool that checks the marketing tags on a web page and turns what it finds into
a short list of things to verify. I built it as an experiment in AI-assisted
software development.

It comes in two parts. The public website is a demonstration with made-up data.
The application that audits real websites runs only on your own computer.

**Website:** https://web-auditor.zarapalevani.com

The website is a demonstration. Every site, ID and request in it is made up, and
it does not scan anything.

![A real audit in the local application](docs/screenshots/local-audit.png)

*The local application after auditing my own demo site. The tag IDs it lists appear
there as text only, and it says so.*

![Overview screen in light mode](docs/screenshots/overview-light.png)

![Overview screen in dark mode](docs/screenshots/overview-dark.png)

| Measurement quality | On a phone |
|---|---|
| ![List of findings](docs/screenshots/measurement-quality-light.png) | <img src="docs/screenshots/phone-overview.png" alt="Overview on a phone" width="240"> |

## Why I built it

I work in business operations and technology. Checking a website's marketing tags
is usually manual work: open the page, look at what it sends, note what looks
wrong, and explain why it matters. I wanted to see whether that could become a
repeatable product.

I also wanted to find out what it takes to direct AI agents on a real build: what
they do well, where they need checking, and how much of my time they need.

## What it does

You enter the address of a website you are allowed to audit and click Run Audit.
The application opens that one page once, in a locked-down browser, and reports:

- marketing tools it saw, such as Google Analytics and Meta Pixel
- events that may be counted twice
- consent signals, recorded as sent
- other hosts the page tried to reach
- an action plan that starts with what to verify, with the evidence for each item
- an HTML or JSON report you can download

The same observations always give the same findings. No AI model is used to run an
audit or write a report.

## What it does not do

- It does not click, type, accept a consent banner, submit a form or log in.
- It does not show that a vendor received any data.
- It does not check your vendor accounts or settings.
- It is not a legal or compliance review.
- A "Potential issue" is something to check, not a proven fault.
- "Not observed" does not mean "not installed".

It blocks the tracking requests it recognizes. It still loads scripts, style sheets
and fonts from other sites, so an unrecognized tracker could receive a visit, or
data placed in a file's address.

Several detection patterns are assumptions that I have not checked against real
vendor traffic. Each report lists them.

## How it works

```mermaid
flowchart LR
  you[Your browser] -->|access key, 127.0.0.1 only| server[Local server<br>limits and kill switch]
  server -->|one audit, hard time limit| worker[Separate worker process]
  worker --> browser[Headless Chromium]
  browser -->|every request| check[Python checks the address<br>and fetches it]
  browser -.->|anything else| proxy[Proxy that refuses everything]
  check -->|GET and HEAD, public addresses only| site[Website being audited]
  worker -->|cleaned evidence| report[Report]

  public[Visitors] --> pages[Public demo on Cloudflare Pages<br>static files, no scanning]
```

Safety rules, each covered by tests:

- The browser never talks to the internet itself. Python fetches for it, after
  checking that every address is public. Private networks, this computer, local
  files and unusual ports are refused.
- A second layer, a proxy that refuses everything, stops requests the first layer
  never sees. Chromium's own network log shows no other connection and no name lookup.
- Personal data is removed before analysis. Raw page data is never written to disk.
- The server accepts connections from this computer only, and needs a key.

## Cost and hosting

The budget for this project is zero, with no payment details on file for anything.

| Part | Where it runs | Cost |
|---|---|---|
| Public demonstration | Cloudflare Pages free plan | $0 |
| Real audits | Your computer | $0 |
| Tests and publishing | GitHub Actions, free for public repositories | $0 |

I looked at hosting the scanner and decided against it:

- Cloudflare Containers needs a paid plan.
- Cloudflare's free browser service allows 10 minutes a day and would mean
  rewriting the scanner and its safety layers.
- Cloudflare's free Zero Trust sign-in asks for payment details during setup.

The trade-off is that nobody else can use the live auditing unless they run it
themselves. For a portfolio project that is acceptable.

## Usage limits

By default the application runs at most 5 audits a day and 100 a month, one at a
time. Each audit stops after 90 seconds of browsing, 600 requests or 30 MB. To change
the daily or monthly numbers, create `audit-app-data\config.json`:

```json
{"daily_limit": 5, "monthly_limit": 100}
```

To switch auditing off, even while the application is running:

```
.venv\Scripts\python.exe -m audit_app.admin stop
```

Use `start` to switch it on again and `status` to see the counts.

## How I built it: Zara's Dev Crew

Zara's Dev Crew is my experiment in managing specialized AI agents. I wrote down
roles, rules and review steps, and an AI coding assistant coordinated the work as
Program Director. I approved scope, installs and publication.

[![Organization chart of Zara's Dev Crew](docs/org-chart/org-chart.png)](docs/org-chart/org-chart.pdf)

There are 21 agent definitions in `.claude/agents/`. Six did work on this
project so far. The other 15 form a specialist pool, available for future
assignments. The chart is also
available as [LaTeX](docs/org-chart/org-chart.tex) and
[PDF](docs/org-chart/org-chart.pdf).

## What I learned

- **Separate reviewers were worth it.** Review found a privacy leak and a false
  high-severity duplicate. The first security review of the scanner failed,
  because a redirect could reach files on the computer.
- **Real pages find real bugs.** A test page that submitted a form by itself
  stopped the whole audit, although the submission was correctly blocked.
- **Test the safety assumptions.** I expected blocking requests in the browser to
  be enough. A test showed it was not, so the design needs a second layer that
  denies everything.
- **Subject knowledge matters.** A proposed test step could have created a real
  order. A review by the marketing technology specialist replaced it.
- **Check what the product says about itself.** Review caught website wording
  that claimed more than had been verified.
- **Assign by need.** A few roles did the work on this version. The rest wait in
  the specialist pool until an assignment calls for them.
- **Approvals need design too.** Approving every routine step used too much of my
  time. I kept approval for cost, installs, risk, scope and publication.

## Project layout

| Folder | What is in it |
|---|---|
| `audit_app/` | The local application: server, limits and the audit worker. |
| `audit_studio/` | The audit engine (Python). It has no networking code. |
| `live_scanner/` | The locked-down browser scanner. |
| `web/` | The website, used by both the demo and the application. |
| `tests/` | Automated tests. |
| `docs/` | Requirements, design notes, chart, screenshots and test results. |
| `prototype/` | An early network safety experiment. |

Test results are in [docs/evidence](docs/evidence/): the
[test log](docs/evidence/clean-install-and-tests.txt) from a clean installation
and a [dependency check](docs/evidence/dependency-check.txt).

Some internal review reports and management records are mentioned in the project
documents but are not published.

## Known limits

- Live auditing has been run against very little real traffic so far. Expect pages
  that it reads incompletely or cannot read.
- Some sites serve something different, or nothing, to an automated visitor.
- A page is not scrolled, so tags that wait for scrolling are missed.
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
  point-in-time lookup.
- The website and reports were tested in Chromium only, not Firefox, Safari,
  screen readers or real phones.
- Setup steps are written and tested for Windows only.

## Run it yourself

You need these first, in this order.

1. **Python 3.13** from python.org. In the installer, tick the box that adds Python
   to PATH. Check it: open PowerShell and run `python --version`. It should show 3.13.
2. **Git for Windows** from git-scm.com. The tests use the `openssl`
   program that comes with it.
3. **A copy of the project folder.** In File Explorer, open it, click the address
   bar, type `powershell`, and press Enter.

Then run these in that PowerShell window. They use the Python inside the project,
so you do not need to "activate" anything.

Create a private Python folder for this project (skip if `.venv` exists):

```
python -m venv .venv
```

Install the packages and the Chromium browser. Both download from the internet:

```
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m playwright install chromium
```

Run the tests:

```
.venv\Scripts\python.exe -m pytest
```

A test marked "skipped" did not run. Some scanner tests are skipped if Playwright or
openssl is missing.

### Offline demo

Create a made-up observation file, turn it into a report, then open
`audit-results\demo\report.html` in your browser:

```
.venv\Scripts\python.exe -m audit_studio.demo
.venv\Scripts\python.exe -m audit_studio analyze audit-results\demo-input\shop-observation.json --run-name demo
```

Results older than 30 days are deleted each time you run `analyze`. To do it on demand:

```
.venv\Scripts\python.exe -m audit_studio delete-expired
```

Only files the tool wrote are deleted.

The number the command hands back when it finishes (the exit code) means:
0 complete, 2 refused (bad input or command), 3 partial scan, 4 failed scan.

### Website on your computer

```
.venv\Scripts\python.exe web\build.py
.venv\Scripts\python.exe -m http.server 8000 --bind 127.0.0.1 --directory web\dist
```

Open http://127.0.0.1:8000. Press Ctrl+C to stop. More in [web/README.md](web/README.md).

### Audit a real website

Only audit websites you own or have permission to audit.

```
.venv\Scripts\python.exe -m audit_app
```

Open the link it prints, which includes your access key. Press Ctrl+C to stop.
To keep the same key between runs, set `AUDIT_ACCESS_KEY` to 24 or more random
characters.

### If something goes wrong

- **"python is not recognized":** reinstall Python and tick the PATH box.
- **A test says openssl was not found:** install Git for Windows.
- **The scanner says "Playwright is not installed":** install the packages again.
- **A command cannot find a file:** check that you are in the project folder.

## Credits and license

Sixteen agent definitions are adapted from a public collection. See
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). No open-source license is granted
for the rest of this repository.

Designed by Zara Palevani. Built with Zara's Dev Crew.
