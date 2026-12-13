"""Collect what the page tried to load or send, in the observation file's format.

This is RAW data (full addresses and bodies). audit_studio cleans it before saving.
"""

from collections import defaultdict, deque
from urllib.parse import urlsplit

MAX_ENTRIES = 1000
MAX_URL_CHARS = 8000
MAX_BODY_BYTES = 64 * 1024
MAX_ALL_BODIES_BYTES = 4 * 1024 * 1024
UNREADABLE_URL = "https://unreadable.invalid/"


def _readable(url):
    try:
        parts = urlsplit(url)
        parts.port
        if parts.scheme in ("http", "https", "ws", "wss") and parts.hostname:
            return url
    except ValueError:
        pass
    return UNREADABLE_URL


class Recorder:
    def __init__(self):
        self.entries = []
        self.dropped = False  # true once anything was left out, so the scan is marked partial
        self._stacks = defaultdict(deque)
        self._body_bytes_left = MAX_ALL_BODIES_BYTES

    def add(self, method, url, resource_type, outcome, body=None, proxy_only=False):
        if len(self.entries) >= MAX_ENTRIES:
            self.dropped = True
            return
        if len(url) > MAX_URL_CHARS:
            self.dropped = True
            url = url[:MAX_URL_CHARS]
        self.entries.append({
            "method": method, "url": _readable(url), "resource_type": resource_type,
            "outcome": outcome, "body": self._keep_body(body), "proxy_only": proxy_only,
        })

    def _keep_body(self, body):
        if body is None or len(body) > min(MAX_BODY_BYTES, self._body_bytes_left):
            return None
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            return None
        self._body_bytes_left -= len(body)
        return text

    def add_initiator(self, event):
        """Remember which script lines started a request (a Chrome DevTools event)."""
        frames = []
        stack = event.get("initiator", {}).get("stack")
        while stack and len(frames) < 30:
            frames += [
                {"url": frame["url"], "line": frame["lineNumber"], "column": frame["columnNumber"]}
                for frame in stack.get("callFrames", [])
            ]
            stack = stack.get("parent")
        key = (event["request"]["method"], event["request"]["url"])
        if (key in self._stacks or len(self._stacks) < MAX_ENTRIES) and len(self._stacks[key]) < 20:
            self._stacks[key].append(frames[:30])

    def add_proxy_hits(self, hits):
        """Requests that only the proxy stopped. They belong in the report too (N-01)."""
        for method, target in hits:
            if method == "CONNECT":
                # An encrypted request shows the proxy only the host and port.
                url = f"https://{target.removesuffix(':443')}/"
            else:
                url = target
            self.add(method, url, "other", "blocked", proxy_only=True)

    def requests(self):
        result = []
        for number, entry in enumerate(self.entries, start=1):
            waiting = self._stacks.get((entry["method"], entry["url"]))
            stack = waiting.popleft() if waiting and not entry["proxy_only"] else []
            result.append({"id": f"q{number}", **entry, "stack": stack})
        return result
