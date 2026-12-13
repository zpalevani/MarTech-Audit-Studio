"""Local stand-ins: decoy web servers, a UDP listener and a throwaway certificate."""

import shutil
import socket
import ssl
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CERTIFICATE_NAMES = ("site.test", "vendor.test", "trap.test")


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


def make_tls_contexts(directory):
    """Return (server_context, client_context) using a certificate made just now."""
    certificate = Path(directory) / "test-cert.pem"
    private_key = Path(directory) / "test-key.pem"
    alternative_names = ",".join(f"DNS:{name}" for name in CERTIFICATE_NAMES)
    subprocess.run(
        [find_openssl(), "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
         "-keyout", str(private_key), "-out", str(certificate),
         "-subj", "/CN=netsafety-test",
         "-addext", f"subjectAltName={alternative_names}",
         "-addext", "keyUsage=critical,digitalSignature,keyCertSign"],
        check=True, capture_output=True,
    )
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(certificate, private_key)
    client_context = ssl.create_default_context(cafile=str(certificate))
    return server_context, client_context


class _DecoyHandler(BaseHTTPRequestHandler):
    timeout = 5

    def _answer(self):
        self.server.requests.append({
            "method": self.command,
            "path": self.path,
            "agent": self.headers.get("User-Agent", ""),
        })
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        if self.path.endswith("/a/hold_open"):
            time.sleep(3)  # keeps the connection visible to netstat
        route = self.server.routes.get(self.path.split("?")[0], (200, {}, b"decoy"))
        status, headers, body = route
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        if "Content-Length" not in headers:
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_GET = do_HEAD = do_POST = do_OPTIONS = _answer

    def log_message(self, *arguments):
        pass


class Decoy(ThreadingHTTPServer):
    """Counts every connection, even one that never sends a request."""

    def __init__(self, ip="127.0.0.1", tls_context=None, port=0):
        self.address_family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        super().__init__((ip, port), _DecoyHandler)
        self.ip = ip
        self.port = self.server_address[1]
        self.tls_context = tls_context
        self.connections = []
        self.requests = []
        self.routes = {}
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def get_request(self):
        sock, address = super().get_request()
        self.connections.append(address)
        sock.settimeout(5)
        if self.tls_context:
            # The handshake is left to the worker thread so one bad client cannot stall others.
            sock = self.tls_context.wrap_socket(sock, server_side=True,
                                                do_handshake_on_connect=False)
        return sock, address

    def handle_error(self, request, client_address):
        pass  # hostile clients hang up mid-request; the connection is already counted

    def paths(self):
        return [request["path"].split("?")[0] for request in self.requests]

    def stop(self):
        self.shutdown()
        self.server_close()


class UdpListener:
    def __init__(self):
        self.datagrams = []
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.bind(("127.0.0.1", 0))
        self._socket.settimeout(0.2)
        self.port = self._socket.getsockname()[1]
        self._running = True
        self._thread = threading.Thread(target=self._listen, daemon=True)
        self._thread.start()

    def _listen(self):
        while self._running:
            try:
                self.datagrams.append(self._socket.recvfrom(2048)[1])
            except TimeoutError:
                continue
            except OSError:
                continue  # Windows reports a reset here when a peer port closes

    def stop(self):
        self._running = False
        self._thread.join()
        self._socket.close()
