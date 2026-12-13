# Demo website

A portfolio demonstration with made-up data. It is a static site: plain files, no
server code, and it does not scan any website. "Analyze Demo Site" replays results
that were computed when the site was built.

**Status: published** at https://web-auditor.zarapalevani.com. The review (WEB-QA) was a conditional pass; its six fixes
were applied and passed re-review. Browser tests are in `tests\test_web_browser.py`.

## Build

From the project root:

```
.venv\Scripts\python.exe web\build.py
```

This runs the real audit engine on the fictional sites in `web\scenarios.py` and
writes the finished website to `web\dist\`. It also reads the name and model of
each agent in `.claude\agents\` for the "Behind the Build" page. Nothing else
from those files is published.

## Preview on your computer

```
.venv\Scripts\python.exe -m http.server 8000 --bind 127.0.0.1 --directory web\dist
```

Open http://127.0.0.1:8000 in a browser. Press Ctrl+C to stop. Opening
`index.html` directly from the folder will not work, because browsers block
scripts there.

This preview does not apply the security rules in `_headers`; Cloudflare Pages
does.

## Put it on Cloudflare Pages (each release needs the Founder's approval)

Nothing here deploys by itself. "Cloudflare Pages" is Cloudflare's hosting for
static sites. The `wrangler` steps in option A were used for the first release.
The dashboard steps and option B have not been tried.

### Option A: upload the built folder (recommended)

No Git connection and no build settings. It uses Cloudflare's command-line tool,
`wrangler`, which must be installed and signed in.

1. Build the site (above).
2. Create the project (first time only):
   `wrangler pages project create web-auditor --production-branch main`
3. Publish the built folder:
   `wrangler pages deploy web/dist --project-name web-auditor --branch main`

The dashboard's **Direct Upload** of the contents of `web\dist\` does the same.

### Option B: let Cloudflare build from Git

This requires pushing the code, which needs separate approval. A push to the
production branch then publishes automatically.

| Setting | Value |
|---|---|
| Build command | `pip install -r requirements.txt && python web/build.py` |
| Build output folder | `web/dist` |
| Environment variable | `PYTHON_VERSION` = `3.13` |

The `.claude\agents\` folder must be in the repository, or the build stops.

### Custom domain: web-auditor.zarapalevani.com

1. Open the Pages project, then **Custom domains**, then **Set up a custom domain**.
2. Enter `web-auditor.zarapalevani.com`.
3. If `zarapalevani.com` is managed in the same Cloudflare account, approve the
   DNS record it offers. ("DNS" is the internet's address book.)
4. If it is managed elsewhere, add a `CNAME` record there: name `web-auditor`,
   target `<project-name>.pages.dev`. Do this **after** step 2.
5. Wait for the domain to show as active.

### After publishing

- Open the site and run each of the four demo audits.
- In the browser's developer tools, confirm the `Content-Security-Policy` header
  is present and the console shows no errors.
- To undo: in the project's deployment list, roll back to the previous
  deployment, or remove the custom domain.

## Folders

- `src\`: the pages, style sheet, scripts and `_headers` you edit.
- `dist\`: the built site. Do not edit it; rebuild instead.
