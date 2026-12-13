"""Check the measuring tools themselves, so a "zero" from them can be believed."""

import os
import socket
import time
import unittest

from sinkhole import Sinkhole
from tests.fixtures import Decoy, UdpListener
from tests.windows_observer import (ConnectionWatcher, integrity_level, list_processes,
                                    parse_netstat)


class SupportTests(unittest.TestCase):
    def test_sinkhole_refuses_any_client_and_logs_without_query(self):
        with Sinkhole() as sinkhole:
            with socket.create_connection(("127.0.0.1", sinkhole.port)) as client:
                client.sendall(b"GET http://x.test/p?secret=1 HTTP/1.1\r\n\r\n")
                self.assertIn(b"403", client.recv(100))
            self.assertEqual(sinkhole.hits, ["GET http://x.test/p"])

    def test_decoy_counts_a_silent_connection(self):
        decoy = Decoy()
        self.addCleanup(decoy.stop)
        with socket.create_connection(("127.0.0.1", decoy.port)) as client:
            client.sendall(b"GET / HTTP/1.0\r\n\r\n")
            client.recv(100)
        with socket.create_connection(("127.0.0.1", decoy.port)):
            pass
        with socket.create_connection(("127.0.0.1", decoy.port)) as client:
            client.sendall(b"GET / HTTP/1.0\r\n\r\n")
            client.recv(100)
        self.assertEqual(len(decoy.connections), 3)

    def test_udp_listener_records(self):
        listener = UdpListener()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sender.sendto(b"x", ("127.0.0.1", listener.port))
        for _ in range(50):
            if listener.datagrams:
                break
            time.sleep(0.05)
        listener.stop()
        self.assertEqual(len(listener.datagrams), 1)

    def test_netstat_parser(self):
        text = ("  TCP    127.0.0.1:5000   127.0.0.1:6000   ESTABLISHED   42\n"
                "  TCP    0.0.0.0:135      0.0.0.0:0        LISTENING     7\n"
                "  UDP    0.0.0.0:500      *:*                            9\n")
        self.assertEqual(parse_netstat(text), [("127.0.0.1:6000", 42)])

    def test_windows_process_queries(self):
        self.assertIn(os.getpid(), [pid for pid, _, _ in list_processes()])
        self.assertIsNotNone(integrity_level(os.getpid()))

    def test_netstat_watcher_sees_a_real_connection(self):
        with socket.create_server(("127.0.0.1", 0)) as server:
            port = server.getsockname()[1]
            with socket.create_connection(("127.0.0.1", port)):
                with ConnectionWatcher() as watcher:
                    while watcher.samples < 2:
                        time.sleep(0.1)
        self.assertIn((f"127.0.0.1:{port}", os.getpid()), watcher._rows)


if __name__ == "__main__":
    unittest.main()
