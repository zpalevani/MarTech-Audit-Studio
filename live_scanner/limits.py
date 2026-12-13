"""Scan limits (L-01). Hitting one makes the scan Partial."""

import time
from dataclasses import dataclass

from live_scanner.address_guard import Refused


@dataclass(frozen=True)
class Limits:
    seconds: float = 60
    redirects: int = 10
    requests: int = 500
    bytes: int = 20 * 1024 * 1024  # counted after decompression


class Budget:
    """What is left of the limits, shared by every request in one scan."""

    def __init__(self, limits=None):
        self.limits = limits or Limits()
        self.deadline = time.monotonic() + self.limits.seconds
        self.requests_left = self.limits.requests
        self.bytes_left = self.limits.bytes
        self.reached = set()

    def stop(self, code):
        self.reached.add(code)
        raise Refused(code)

    def seconds_left(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            self.stop("time_limit")
        return remaining

    def take_request(self):
        if self.requests_left <= 0:
            self.stop("request_limit")
        self.requests_left -= 1

    def take_bytes(self, count):
        self.bytes_left -= count
        if self.bytes_left < 0:
            self.stop("size_limit")
