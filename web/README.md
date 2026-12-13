# Demo website

A portfolio demonstration with made-up data. It is a static site: plain files, no
server code, and it does not scan any website. "Run Demo Audit" replays results
that were computed when the site was built.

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

## Put it on Cloudflare Pages (needs the Founder's approval first)

Nothing here deploys by itself. "Cloudflare Pages" is Cloudflare's hosting for
static sites. These steps are from general knowledge and have **not** been tried
for this project, so menu names may differ.

### Option A: upload the built folder (recommended)

No Git connection and no build settings.

1. Build the site (above).
2. In the Cloudflare dashboard open **Workers & Pages**, create a **Pages**
   project and choose to upload files (Direct Upload).
3. Name the project, for example `web-auditor`.
4. Upload the **contents** of `web\dist\` and deploy.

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
