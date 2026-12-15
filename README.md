# MarTech Audit Studio

A public-facing marketing technology intelligence and measurement assessment tool.
It looks at the marketing tags a public web page shows to a visitor and turns them
into a short list of things to verify. I built it as an experiment in AI-assisted
software development.

## Two Ways to Experience MarTech Audit Studio

| | Public interactive demonstration | Local application |
|---|---|---|
| Where | https://web-auditor.zarapalevani.com | Your own computer |
| Websites analyzed | Four invented demo sites | A public website address that you enter |
| Data | Made up. Results were computed in advance | Observed in one visit to the page |
| Setup | None. Open the link | Python and Git. Instructions are written for Windows |
| Reports | View, HTML, JSON, print to PDF | View, HTML, JSON, print to PDF |
| Cost | $0 | $0 |
| Good for | Seeing what a report looks like | Looking at a real page |

To analyze a real website, go to the [Quick Start](#quick-start).

### What the public website offers

Pick one of four invented sites and click **Analyze Demo Site**. You can then
browse the technology inventory, the possible measurement issues with their
evidence, the consent signals and the action plan, and open or download the report.
It shows how the product presents results.

**You cannot enter a real website address there.** The public site is a set of
static files with no scanner behind it. Every site, ID and request in it is made
up, and it does not scan anything. Analyzing real websites needs a running program
and a browser, and I chose to keep those on the user's own computer. The reasons
are in [Why it runs on your computer](#why-it-runs-on-your-computer).

### What the local application looks like

![The local application before an analysis](docs/screenshots/local-app.png)

*The local application, ready for a website address.*

![Result of analyzing zarapalevani.com in the local application](docs/screenshots/real-analysis.png)

*A real result from my own website, 15 December 2026 (UTC).*

### What the public demonstration looks like

![Demonstration overview in light mode](docs/screenshots/overview-light.png)

![Demonstration overview in dark mode](docs/screenshots/overview-dark.png)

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

You enter a website address and click **Analyze Website**. The application opens
that one page once, in a locked-down browser, and reports:

- marketing tools it saw, such as Google Analytics and Meta Pixel, with public IDs
- events that may be counted twice
- consent signals, recorded as sent
- other hosts the page tried to reach
- an action plan that starts with what to verify, with the evidence for each item

You can download the report as HTML or JSON, or save it as a PDF from the print
button.

The same observations always give the same findings. No AI model is used to run an
analysis or write a report.

I tested it on my own website, and the Google Analytics and Google Tag Manager IDs
it reported matched what I had installed. That is one site and two IDs, not proof
of accuracy elsewhere. The [validation record](docs/evidence/real-site-validation.md)
says what it covers.

## Pilot Scope: In Scope and Out of Scope

The objective of this pilot is to demonstrate how preliminary marketing technology discovery and measurement assessments can be standardized and automated using publicly observable website signals.

### In Scope

| Assessment area | Pilot capabilities |
|---|---|
| Technology discovery | Identification of supported marketing and analytics technologies |
| Tracking identifiers | Public measurement, container, pixel, conversion and partner IDs |
| Event tracking | Observation of page views, purchases, leads, engagement and other recognized events that the page sends during the visit |
| Measurement quality | Identification of potential duplicate events and conversions |
| Implementation hygiene | Identification of repeated tracking library and container loads |
| Consent signals | Observation of Google consent commands, raw consent parameters and IAB TCF signals |
| Network visibility | Identification of observed network destinations and tracking requests |
| Business impact | Potential measurement implications and recommended validation steps |
| Reporting | Interactive reports and HTML, JSON and PDF exports |

### Marketing Technology Platform Coverage

| Platform | Included in pilot | Real-world validation |
|---|---|---|
| Google Analytics 4 | Yes | Confirmed on my website |
| Google Tag Manager | Yes | Confirmed on my website |
| Google Ads | Yes | Not yet independently validated |
| Meta Pixel | Yes | Not yet independently validated |
| LinkedIn Insight Tag | Yes | Not yet independently validated |
| Microsoft Advertising UET | Yes | Not yet independently validated |
| TikTok Pixel | Yes | Not yet independently validated |

"Confirmed on my website" means the tag ID matched what I had installed. It does not cover events or consent signals.

Platform coverage indicates implemented detection rules, not guaranteed detection accuracy. Several detection patterns remain assumptions requiring further validation.

### Out of Scope

| Assessment area | Excluded capabilities |
|---|---|
| Enterprise analytics | Adobe Analytics, Adobe Experience Platform and other unsupported analytics platforms |
| Customer data platforms | CDP implementation and configuration assessments |
| Server-side tagging | Server-side tracking and conversion API validation |
| Account configuration | GA4, advertising platform and tag management account settings |
| Data layer | Comprehensive data layer completeness and accuracy assessments |
| Customer journeys | Multi-page journeys, checkout flows and form submission testing |
| Consent management | Interactive consent acceptance and rejection testing |
| Regulatory compliance | GDPR, privacy and other legal compliance assessments |
| Data accuracy | Confirmation that vendors receive, process or report tracking data correctly |
| Attribution | Attribution model accuracy and advertising performance assessments |
| Security | Penetration testing and vulnerability assessments |
| Public scanning service | Cloud-hosted, multi-user real website analysis |
| Historical monitoring | Scheduled assessments, historical comparisons and automated alerts |

### Pilot Operating Boundaries

- One publicly accessible page per analysis.
- No login, clicks, form submissions or consent interactions.
- Respect recognized website access restrictions and robots.txt rules.
- Real website analysis runs locally on the user's computer.
- Default limits of five analyses per day and 100 per month.
- No additional infrastructure spending or public exposure of the user's computer.
- Potential issues require further professional validation.

The pilot is intended to support preliminary discovery, measurement assessment and the identification of advisory opportunities. It does not replace a comprehensive consulting engagement.

## What is built, what is checked and what is not

**Implemented.** The features described under [What it does](#what-it-does), the
safety rules under [How it works](#how-it-works), usage limits, the public
demonstration and automated publishing.

**Validated**, meaning there is evidence for it:

| Claim | Evidence | How far it goes |
|---|---|---|
| Tag IDs are read correctly | [Validation record](docs/evidence/real-site-validation.md) | Two IDs on one site, my own |
| Tests pass on a clean installation | [Test log](docs/evidence/clean-install-and-tests.txt): 472 passed, 12 December 2026 | Windows, Chromium |
| Safety for local use | An independent security review by an AI specialist, which I approved (report not published) | One person on their own computer. Not public use, and not a certification |
| Publishing works | [GitHub Actions run](https://github.com/zpalevani/MarTech-Audit-Studio/actions/runs/49447656790) | The public demonstration only |

**Not yet validated:** accuracy on other websites, reading of events, consent
signals and duplicates against real vendor traffic, and other browsers.

**Not built:** everything under [Future Opportunities](#future-opportunities).

## What it does not do

It reads only what an ordinary visit to a public page shows. It is not a
penetration test, a vulnerability scanner or a full review of an analytics setup.

- It does not click, type, accept a consent banner, submit a form or log in.
- It does not try to get around logins, CAPTCHAs, paywalls or bot protection.
- It does not show that a vendor received any data.
- It does not check your vendor accounts or settings.
- It is not a legal or compliance review.
- A "Potential issue" is something to check, not a proven fault.
- "Not observed" does not mean "not installed".

Several detection patterns are assumptions that I have not checked against real
vendor traffic. Each report lists them.

## When it stops, and your responsibility

- It reads the site's `robots.txt` first. It does not open a page, or a file from
  that site, that is closed to it. If `robots.txt` cannot be read, it does not open
  the page.
- When the site refuses a request, answers that there are too many, or shows a bot
  check it recognizes, it sends that site nothing more.
- It identifies itself as `martech-audit-studio-scanner` and sends no cookies.

It cannot read a website's terms of use, and passing these checks does not mean
you are permitted to analyze that site. Following the site's terms is up to the
person using the tool. "The site" means the address you enter, with and without
`www`. Files that a page loads from other host names are fetched as part of the
page, without checking their `robots.txt`.

It blocks the tracking requests it recognizes. It still loads scripts, style sheets
and fonts from other sites, so an unrecognized tracker could receive a visit, or
data placed in a file's address.

## Quick Start

For first-time setup on Windows. Allow time for two downloads.

### 1. Install the prerequisites

- **Python 3.13** from python.org. In the installer, tick the box that adds Python
  to PATH.
- **Git for Windows** from git-scm.com.

Open **PowerShell** (press the Windows key, type `powershell`, press Enter) and
check both:

```
python --version
git --version
```

The first should show 3.13.

### 2. Get a copy of the project

This creates a `MarTech-Audit-Studio` folder inside the folder PowerShell is in,
then moves into it:

```
git clone https://github.com/zpalevani/MarTech-Audit-Studio.git
cd MarTech-Audit-Studio
```

### 3. Install what it needs

Create a private Python folder for this project, then install the packages and
the Chromium browser. The last two commands download from the internet.

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m playwright install chromium
```

You do not need to "activate" anything.

### 4. Start the application

```
.venv\Scripts\python.exe -m audit_app
```

It prints a line that starts with `Open http://127.0.0.1:8787/`. Copy the whole
link, including the part after `#`, into your browser. That part is your access
key. Leave the PowerShell window open.

### 5. Analyze a website

Type the address in **Website address** and click **Analyze Website**. It can take
up to two minutes. Analyze only sites you are entitled to analyze, and check the
site's terms first.

### 6. Export the report

Under **Reports**, choose **Print or save as PDF**, **Download HTML** or
**Download JSON**. Do this before you reload the page or run another analysis.
Host names are shown as seen, so check the hosts list before you share a report.

### 7. Shut it down

Click the PowerShell window and press **Ctrl+C**. Then close the browser tab.

### Returning users

Open PowerShell and go to your project folder. If you cloned it into the folder
PowerShell starts in:

```
cd MarTech-Audit-Studio
.venv\Scripts\python.exe -m audit_app
```

Open the new link it prints. Press **Ctrl+C** when you are done.

To get updates first, run `git pull`. If `requirements.txt` changed, repeat the
two install commands in step 3.

To keep the same key between runs, set `AUDIT_ACCESS_KEY` to 24 or more random
characters. A key you set yourself is not printed, so type it into the
**Access key** box.

## Why it runs on your computer

Running real analysis locally was a deliberate architectural decision, not a
missing step. Four constraints drove it.

- **Cost.** The budget for running this project is zero, with no payment details
  on file for any of it.
- **Security.** A public scanner lets strangers tell a server which addresses to
  open. It would need its own access control, abuse protection and security
  review. The review I have covers one person on their own computer only. The
  local server accepts connections from that computer only.
- **Privacy.** When you run it yourself, the addresses you analyze and what the
  pages send do not pass through a server of mine.
- **Infrastructure.** A scanner needs a running program and a real browser.
  The public site is only static files.

| Part | Where it runs | Cost |
|---|---|---|
| Public demonstration | Cloudflare Pages free plan | $0 |
| Analysis of real websites | Your computer | $0 |
| Tests and publishing | GitHub Actions, free for public repositories | $0 |

When I looked at hosting the scanner:

- Cloudflare Containers needs a paid plan.
- Cloudflare's free browser service allows 10 minutes a day and would mean
  rewriting the scanner and its safety layers.
- Cloudflare's free Zero Trust sign-in asks for payment details during setup.

The trade-off is that nobody else can analyze a real website unless they run the
application themselves. For a portfolio project that is acceptable.

The zero refers to running the product. Building it used an AI coding assistant,
and I did not measure that usage in a way I can report.

## Usage limits

By default the application runs at most 5 analyses a day and 100 a month, one at a
time. Each stops after 90 seconds of browsing, 600 requests or 30 MB. To change the
daily or monthly numbers, create `audit-app-data\config.json`:

```json
{"daily_limit": 5, "monthly_limit": 100}
```

To switch analysis off, even while the application is running:

```
.venv\Scripts\python.exe -m audit_app.admin stop
```

Use `start` to switch it on again and `status` to see the counts.

## How it works

```mermaid
flowchart TD
  you[Your browser] -->|access key, this computer only| server[Local server<br>daily limit and kill switch]
  server -->|one analysis, hard time limit| worker[Separate worker process]
  worker --> robots{"Allowed by robots.txt?"}
  robots -->|no| stop[Stop and say why]
  robots -->|yes| browser[Headless Chromium]
  browser -->|every request| check[Python checks the address<br>and fetches it]
  browser -.->|anything else| proxy[Proxy that refuses everything]
  check -->|GET and HEAD, public addresses only| site[Website being analyzed]
  check -->|cleaned evidence| rules[Fixed rules]
  rules --> report[Report: screen, HTML, JSON, PDF]

  visitor[Visitor] --> pages[Public demonstration on Cloudflare Pages<br>static files, made-up data, no scanning]
```

Safety rules, each covered by tests:

- The browser never talks to the internet itself. Python fetches for it, after
  checking that every address is public. Private networks, this computer, local
  files and unusual ports are refused.
- A second layer, a proxy that refuses everything, stops requests the first layer
  never sees. Chromium's own network log shows no other connection and no name lookup.
- Values recognized as identifying a person are removed or replaced before analysis.
  Host names are kept as seen. The tool saves no raw page data, and the temporary browser
  profile is deleted after each analysis.
- The server accepts connections from this computer only, and needs a key.

## Automated deployment

The public demonstration is published by GitHub Actions to Cloudflare Pages. The
pipeline is in [.github/workflows/deploy.yml](.github/workflows/deploy.yml).

1. A change arrives on the `main` branch, or I start the workflow by hand.
2. The tests run on Windows. If they fail, nothing is published.
3. The website is built, then uploaded to the existing `web-auditor` Pages project
   with a pinned version of Cloudflare's `wrangler` tool.

The Cloudflare token and account ID are stored as GitHub secrets, not in the
code. The token needs one permission: Cloudflare Pages, Edit.

**Verified on 15 December 2026 (UTC):** the
[release run](https://github.com/zpalevani/MarTech-Audit-Studio/actions/runs/49447656790)
tested and published V2. It succeeded on the third attempt. The publishing error
I looked at was a secret with extra lines pasted into it. After publishing, 29
files at web-auditor.pages.dev matched a local build. On my own domain,
Cloudflare also adds its analytics script, which the site's security policy blocks.

This publishes the demonstration only. It does not host the scanner.

## Building and Leading an AI-Powered Development Team

I run operations for a living, so I treated this as a staffing problem as much as
a technical one. I set up 21 AI specialists, 16 of them adapted from a public
collection, wrote down how they should be given work and reviewed, and had an AI coding assistant act as Program Director. I kept
final approval.

[![Organization chart of Zara's Dev Crew](docs/org-chart/org-chart.png)](docs/org-chart/org-chart.pdf)

The definitions are in `.claude/agents/`, and the chart is also available as
[LaTeX](docs/org-chart/org-chart.tex) and [PDF](docs/org-chart/org-chart.pdf).

### Allocating specialists

Six of the 21 did work. The other 15 form a specialist pool, available for future
assignments. A roster is a list of options, not a team that all needs to be busy.
I matched model cost to the job: a cheaper model for structured, routine work and a
stronger one for engineering and review.

In the second version the coordinating assistant wrote the code itself and used a
specialist mainly for independent security review. The changes touched the same
files and depended on each other, so splitting them would have added handoffs.

### Delegation and accountability

Each assignment was meant to state the objective, inputs, expected output and
acceptance criteria. Each deliverable had one owner and a normal limit of two
revisions before it came back to me. The aim was to save specialist reports as
delivered, so a reviewer could read the original and not a summary. That was not
perfect: a few early ones were typed in afterwards. Accountability stayed
with me: an agent can recommend a release, but it cannot approve one.

### Independent review

Reviewers did not review their own work. This was the part with the clearest
return. Review found a privacy leak, a false high-severity duplicate, a redirect
that could reach files on the computer, and wording that claimed all tracking was
blocked when it was not.

Review was not enough by itself. Tests caught a page that stalled an analysis by
submitting a form. Looking at the printed pages caught a PDF of a real website
headed "SYNTHETIC DATA". The reviewers mostly read code, so they are not a
substitute for running it and reading what comes out.

### Governance

Rules are useful when they protect something specific: no publishing without
approval, no spending, no scanning of private networks. Rules also grow. Early on,
planning documents and readiness reports were piling up ahead of the product, and
I stopped that. I also learned to check the files, not only the status report. The
assistant once told me a change had not been applied when it had.

### Approval bottlenecks

I started by approving nearly every routine step. That used too much of my time
and made me the bottleneck, and an approval given for everything carries little
weight. I changed the rule: I decide on cost, installs, security risk, scope,
destructive actions and publication. Ordinary engineering decisions go ahead
without me.

### Cost management

The hard limit shaped the design. Hosting the scanner would have meant a paid plan
or payment details, so real analysis runs on the user's computer and the public
site is a static demonstration. I accepted less reach to keep the cost at zero.

### What multiple agents did and did not prove

What I saw: separate roles made it easier to ask for one thing at a time, and an
independent reviewer found problems the builder had missed. Subject knowledge
helped too. A marketing technology review replaced a test step that could have
created a real order.

What I cannot claim: I did not build the same product with a single agent, and I
did not track time or cost in a comparable way. I have no evidence that 21 agents,
or six, were faster, cheaper or better than one capable assistant with good review.
Coordination has its own costs: handoffs lose context, reviews take time, and more
reports do not mean more progress. My working view is to start with one builder,
add an independent reviewer where mistakes are expensive, and add other
specialists only when a task needs them.

## Future Opportunities

None of these is built, scheduled or promised. They are directions I could take
if there were a reason to.

| Opportunity | Today | What it would take |
|---|---|---|
| Secure public hosting | Local only | A hosting budget, sign-in, abuse protection and a new security review |
| Usage controls for many users | Daily and monthly limits and an off switch for one user | Limits for each user, monitoring and a way to block misuse |
| Scheduled assessments | Each analysis is started by hand | A scheduler that respects site rules and limits |
| Historical comparisons | Each report stands alone | Secure storage, a retention rule and a way to show what changed |
| Validation of more platforms | Seven platforms covered, two IDs confirmed on one real site | Test sites with known setups for each platform |
| Cross-platform accessibility | Windows setup, tested in Chromium | macOS and Linux setup, other browsers, screen readers and real phones |
| Consulting workflow integration | HTML, JSON and PDF exports | Report templates, client records and hand-off into the tools a team already uses |

## Project layout

| Folder | What is in it |
|---|---|
| `audit_app/` | The local application: server, limits and the worker. |
| `audit_studio/` | The analysis engine (Python). It has no networking code. |
| `live_scanner/` | The locked-down browser scanner. |
| `web/` | The website, used by both the demonstration and the application. |
| `tests/` | Automated tests. |
| `docs/` | Requirements, design notes, chart, screenshots and test results. |
| `prototype/` | An early network safety experiment. |

Test results are in [docs/evidence](docs/evidence/): the
[test log](docs/evidence/clean-install-and-tests.txt) from a clean installation,
a [dependency check](docs/evidence/dependency-check.txt) and the
[validation record](docs/evidence/real-site-validation.md).

Some internal review reports and management records are mentioned in the project
documents but are not published.

## Known limits

- Real websites tested so far are very few. Expect pages that are read incompletely
  or cannot be read.
- Some sites serve something different, or nothing, to an automated visitor.
- A bot check or paywall that looks like an ordinary page may be analyzed as one.
- A page is not scrolled, so tags that wait for scrolling are missed.
- The security review and tests are not a security certification.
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

## For developers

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

Only files the tool wrote are deleted. The number the command hands back when it
finishes (the exit code) means: 0 complete, 2 refused (bad input or command),
3 partial scan, 4 failed scan.

### Website on your computer

```
.venv\Scripts\python.exe web\build.py
.venv\Scripts\python.exe -m http.server 8000 --bind 127.0.0.1 --directory web\dist
```

Open http://127.0.0.1:8000. Press Ctrl+C to stop. More in [web/README.md](web/README.md).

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
