"""Serve the website and the audit endpoint on this computer only.

Every audit needs the access key. The server listens on 127.0.0.1 and has no setting
that makes it reachable from another computer.
"""

import functools
import hmac
import json
import secrets
import socket
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from audit_app.jobs import AuditFailed, run_audit
from audit_app.quota import LimitReached

HOST = "127.0.0.1"
MAX_REQUEST_BYTES = 4096
MAX_WRONG_KEYS = 20
LIVE_MARKER = '<head>\n  <meta name="audit-api" content="live">'


def security_headers(site_folder):
    """The same headers the public website sends, read from its _headers file."""
    lines = (site_folder / "_headers").read_text(encoding="utf-8").splitlines()
    return [tuple(part.strip() for part in line.split(":", 1)) for line in lines if line.startswith("  ")]


class AppServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # on Windows, reuse would let two programs share the port

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, port, site_folder, access_key, quota, audit=run_audit):
        handler = functools.partial(Handler, directory=str(site_folder))
        super().__init__((HOST, port), handler)
        self.site_folder = site_folder
        self.access_key = access_key or secrets.token_urlsafe(24)
        self.quota = quota
        self.audit = audit
        self.headers = security_headers(site_folder)
        self.wrong_keys = 0
        self.running = threading.Lock()  # one browser at a time
        self.hosts = {f"{HOST}:{self.server_port}", f"localhost:{self.server_port}"}


class Handler(SimpleHTTPRequestHandler):
    timeout = 30

    def end_headers(self):
        for name, value in self.server.headers:
            self.send_header(name, value)
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *arguments):
        pass  # request lines could hold addresses

    def send_json(self, status, content):
        body = json.dumps(content).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def known_host(self):
        # Stops another site from reaching this server by pointing its own name at 127.0.0.1.
        if self.headers.get("Host") in self.server.hosts:
            return True
        self.send_error(403)
        return False

    def do_GET(self):
        if not self.known_host():
            return
        if self.path.split("?")[0] in ("/", "/index.html"):
            page = (self.server.site_folder / "index.html").read_text(encoding="utf-8")
            body = page.replace("<head>", LIVE_MARKER, 1).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def do_HEAD(self):
        if self.known_host():
            super().do_HEAD()

    def list_directory(self, path):
        self.send_error(404)

    def read_body(self):
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return b""
        if not 0 < length <= MAX_REQUEST_BYTES:
            self.rfile.read(max(0, min(length, 100_000)))
            return b""
        return self.rfile.read(length)

    def do_POST(self):
        if not self.known_host():
            return
        # The body is read before any refusal: Windows drops the reply to unread data.
        sent = self.read_body()
        refusal = self.refusal()
        if refusal:
            self.send_json(refusal[0], {"message": refusal[1]})
            return
        try:
            request = json.loads(sent)
            url = request["url"]
            if not isinstance(url, str) or request.get("authorized") is not True:
                raise ValueError
        except (ValueError, KeyError, TypeError):
            self.send_json(400, {"message": "Enter an address and confirm you may audit it."})
            return
        if not self.server.running.acquire(blocking=False):
            self.send_json(429, {"message": "An audit is already running. Wait for it to finish."})
            return
        try:
            self.server.quota.take()
            self.send_json(200, self.server.audit(url))
        except LimitReached as reached:
            self.send_json(429, {"message": str(reached)})
        except AuditFailed as failure:
            self.send_json(422, {"message": str(failure)})
        finally:
            self.server.running.release()

    def refusal(self):
        """Return (status, message) if the caller may not start an audit."""
        if self.path != "/api/audit":
            return 404, "Not found."
        if self.headers.get("Origin") != f"http://{self.headers.get('Host')}":
            return 403, "This request did not come from the application's own page."
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return 415, "Send JSON."
        if self.server.wrong_keys >= MAX_WRONG_KEYS:
            return 429, "Too many wrong access keys. Restart the application."
        sent = self.headers.get("Authorization", "").removeprefix("Bearer ")
        if not hmac.compare_digest(sent.encode("utf-8"), self.server.access_key.encode("utf-8")):
            self.server.wrong_keys += 1
            return 401, "The access key is wrong or missing."
        return None
