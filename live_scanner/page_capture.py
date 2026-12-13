"""Read consent signals (FR-05) and page code from the loaded page.

Everything returned by the page is untrusted, so types and sizes are checked here.
"""

MAX_ITEMS = 300
MAX_ITEM_CHARS = 200_000
MAX_ALL_CHARS = 2_000_000

CAPTURE_SCRIPT = """async () => {
  const commands = [];
  for (const item of Array.from(window.dataLayer || []).slice(0, 1000)) {
    if (item && item[0] === 'consent' && typeof item[2] === 'object' && commands.length < 100) {
      const values = Object.entries(item[2] || {}).slice(0, 20).map(
        ([name, value]) => [name.slice(0, 40), String(value).slice(0, 40)]);
      commands.push({command: String(item[1]).slice(0, 20), values: Object.fromEntries(values)});
    }
  }
  const tcf = {present: typeof window.__tcfapi === 'function',
               gdpr_applies: null, event_status: null};
  if (tcf.present) {
    window.__tcfapi('addEventListener', 2, (data) => {
      tcf.gdpr_applies = data && data.gdprApplies;
      tcf.event_status = data && data.eventStatus;
    });
    await new Promise((done) => setTimeout(done, 300));
  }
  // Cut inside the page, so a huge page is never copied out whole.
  let left = 2000000;
  const code = [];
  const keep = (kind, content) => {
    const part = String(content).slice(0, Math.min(200000, left));
    left -= part.length;
    code.push({kind, content: part});
  };
  for (const script of Array.from(document.scripts).slice(0, 300)) {
    if (script.src) keep('script address', script.src);
    else keep('inline script', script.textContent);
  }
  keep('text', document.body ? document.body.innerText : '');
  return {commands, tcf, code};
}"""


def unchecked_consent():
    return {"status": "could_not_check", "gtag_commands": [], "tcf": {}}


def capture(page, timeout_ms):
    """Return (page_code, consent). Raises if the page does not answer in time."""
    # wait_for_function is used because, unlike evaluate, it has a time limit.
    found = page.wait_for_function(CAPTURE_SCRIPT, timeout=timeout_ms).json_value()
    return _clean_code(found.get("code")), _clean_consent(found)


def _clean_code(items):
    page_code = []
    characters_left = MAX_ALL_CHARS
    for item in (items or [])[:MAX_ITEMS + 1]:
        if not isinstance(item, dict) or not isinstance(item.get("content"), str):
            continue
        content = item["content"][:min(MAX_ITEM_CHARS, characters_left)]
        characters_left -= len(content)
        if content:
            page_code.append({"id": f"p{len(page_code) + 1}", "kind": str(item.get("kind")),
                              "content": content})
    return page_code


def _clean_consent(found):
    commands = []
    for item in (found.get("commands") or [])[:100]:
        values = item.get("values")
        if not isinstance(values, dict):
            continue
        commands.append({
            "command": str(item.get("command"))[:20],
            "values": {str(name)[:40]: str(value)[:40] for name, value in list(values.items())[:20]},
        })
    tcf = found.get("tcf") or {}
    gdpr_applies = tcf.get("gdpr_applies")
    event_status = tcf.get("event_status")
    return {
        "status": "checked",
        "gtag_commands": commands,
        "tcf": {
            "present": tcf.get("present") is True,
            "gdpr_applies": gdpr_applies if isinstance(gdpr_applies, bool) else None,
            "event_status": event_status[:40] if isinstance(event_status, str) else None,
        },
    }
