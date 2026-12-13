"""Keep a list of what the guard saw. Query strings are never stored."""

from urllib.parse import urlsplit


def _host_and_path(url):
    try:
        parts = urlsplit(url)
        return parts.hostname or "", parts.path
    except ValueError:
        return "(unreadable)", ""


class RequestLog:
    def __init__(self):
        self.requests = []
        self.initiators = []

    def add(self, method, url, decision, reason):
        host, path = _host_and_path(url)
        self.requests.append(
            {"method": method, "host": host, "path": path, "decision": decision, "reason": reason}
        )

    def add_initiator(self, event):
        """Store where in the page's scripts a request came from (Chrome DevTools event)."""
        host, path = _host_and_path(event["request"]["url"])
        initiator = event.get("initiator", {})
        frames = initiator.get("stack", {}).get("callFrames", [])
        self.initiators.append({
            "method": event["request"]["method"],
            "host": host,
            "path": path,
            "type": initiator.get("type"),
            "stack": [
                (_host_and_path(frame["url"])[1], frame["lineNumber"], frame["columnNumber"])
                for frame in frames
            ],
        })
