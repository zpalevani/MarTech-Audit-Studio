"""Local stand-ins for websites: the only thing this build can scan.

Fictional and vendor host names all lead to two servers on this computer. The HTTPS
certificate is made at run time, lives in a temporary folder and is deleted with it.
"""

import shutil
import ssl
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from live_scanner.address_guard import Refused
from live_scanner.tls import trusted_context

LOOPBACK = "127.0.0.1"


def find_openssl():
    found = shutil.which("openssl")
    if found:
        return found
    git = shutil.which("git")
    if git:
        # PowerShell usually cannot see the openssl that ships inside Git for Windows.
        git_root = Path(git).resolve().parent.parent
        for folder in ("usr/bin", "mingw64/bin", "ucrt64/bin"):
            candidate = git_root / folder / "openssl.exe"
            if candidate.exists():
                return str(candidate)
    return None


class _SiteHandler(BaseHTTPRequestHandler):
    timeout = 5

    def _answer(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        self.server.requests.append(
            {"host": host, "method": self.command, "path": self.path,
             "agent": self.headers.get("User-Agent", "")})
        pages = self.server.sites.get(host, {})
        status, headers, body = pages.get(self.path.split("?")[0], (404, {}, b"not found"))
        headers = list(headers.items()) if isinstance(headers, dict) else list(headers)
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        if not any(name.lower() == "content-length" for name, _ in headers):
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_GET = do_HEAD = do_POST = _answer

    def log_message(self, *arguments):
        pass


class _SiteServer(ThreadingHTTPServer):
    def __init__(self, sites, requests, tls_context=None):
        super().__init__((LOOPBACK, 0), _SiteHandler)
        self.sites = sites
        self.requests = requests
        self.tls_context = tls_context
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(5)
        if self.tls_context:
            sock = self.tls_context.wrap_socket(sock, server_side=True,
                                                do_handshake_on_connect=False)
        return sock, address

    def handle_error(self, request, client_address):
        pass  # a client hanging up early is normal here


class FixtureNetwork:
    """sites is {host: {path: (status, headers, body)}}."""

    def __init__(self, sites):
        self.sites = sites
        self.requests = []

    def __enter__(self):
        openssl = find_openssl()
        if not openssl:
            raise RuntimeError("openssl was not found (it is installed with Git for Windows).")
        with tempfile.TemporaryDirectory() as folder:
            certificate = Path(folder) / "fixture-cert.pem"
            private_key = Path(folder) / "fixture-key.pem"
            names = ",".join(f"DNS:{host}" for host in self.sites)
            subprocess.run(
                [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                 "-keyout", str(private_key), "-out", str(certificate),
                 "-subj", "/CN=fixture-network",
                 "-addext", f"subjectAltName={names}",
                 "-addext", "keyUsage=critical,digitalSignature,keyCertSign"],
                check=True, capture_output=True,
            )
            server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            server_context.load_cert_chain(certificate, private_key)
            self.tls_context = trusted_context(certificate)
        self._https = _SiteServer(self.sites, self.requests, server_context)
        self._http = _SiteServer(self.sites, self.requests)
        self.fixture_servers = frozenset(
            (LOOPBACK, server.server_address[1]) for server in (self._https, self._http))
        return self

    def __exit__(self, *exception_details):
        for server in (self._https, self._http):
            server.shutdown()
            server.server_close()

    def lookup(self, host, port):
        """The fixture version of a name lookup. No real lookup exists in this package."""
        if host not in self.sites:
            raise Refused("external_scanning_disabled")
        server = self._https if port == 443 else self._http
        return [(LOOPBACK, server.server_address[1])]
