"""The second safety layer: a proxy that refuses everything and records it.

Some browser requests never pass through request interception. The browser's only way
out is this proxy, so they stop here.
"""

import socket
import socketserver
import threading
import time

REFUSAL = b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
SELF_CHECK_TARGET = "http://proxy-self-check.invalid/"
# Keeps each connection open long enough for the tests' netstat polling to see it.
REPLY_DELAY_SECONDS = 0.5
MAX_HITS = 500


class _RefuseHandler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(2)
        data = b""
        try:
            while b"\r\n" not in data and len(data) < 65536:
                part = self.request.recv(4096)
                if not part:
                    break
                data += part
        except OSError:
            pass  # a silent connection is still recorded below
        words = data.split(b"\r\n", 1)[0].decode("ascii", "replace").split(" ")
        hit = (words[0], words[1]) if len(words) >= 2 else ("UNKNOWN", "")
        if hit[1] != SELF_CHECK_TARGET:
            if len(self.server.hits) < MAX_HITS:
                self.server.hits.append(hit)
            time.sleep(REPLY_DELAY_SECONDS)
        try:
            self.request.sendall(REFUSAL)
        except OSError:
            pass  # the client already left


class DenyProxy:
    def __enter__(self):
        self._server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _RefuseHandler)
        self._server.hits = []
        self.hits = self._server.hits
        self.port = self._server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exception_details):
        self._server.shutdown()
        self._server.server_close()

    def is_running(self):
        """Prove it really answers and refuses, rather than assume it started."""
        try:
            with socket.create_connection(("127.0.0.1", self.port), timeout=3) as client:
                client.sendall(f"GET {SELF_CHECK_TARGET} HTTP/1.1\r\n\r\n".encode("ascii"))
                return client.recv(64).startswith(b"HTTP/1.1 403")
        except OSError:
            return False
