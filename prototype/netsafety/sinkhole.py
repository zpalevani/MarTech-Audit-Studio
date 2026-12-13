"""A dead-end proxy: it refuses everything and logs it. Catches traffic that escapes routing."""

import socketserver
import threading
import time

REFUSAL = b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
# Keeps each connection open long enough for the tests' netstat polling to see it.
REPLY_DELAY_SECONDS = 0.5


class _RefuseHandler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(2)
        try:
            data = self.request.recv(4096)
        except OSError:
            data = b""
        # Silent connections count too, so they are logged as well.
        self.server.hits.append(_describe(data))
        time.sleep(REPLY_DELAY_SECONDS)
        try:
            self.request.sendall(REFUSAL)
        except OSError:
            pass  # the client already left


def _describe(data):
    first_line = data.split(b"\r\n", 1)[0].decode("ascii", "replace")
    words = first_line.split(" ")
    if len(words) < 2:
        return "(no readable request)"
    return f"{words[0]} {words[1].split('?')[0]}"


class Sinkhole:
    def __enter__(self):
        self._server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _RefuseHandler)
        self._server.hits = []
        self.hits = self._server.hits
        self.port = self._server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exception_details):
        self._server.shutdown()
        self._server.server_close()
