"""NEXUSWAVE-NETWORK - tests of the simulated discovery on the loopback.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

import contextlib
import io
import json
import socket
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_network import discovery
from nexuswave_network.link import UP, LinkMonitor


class MessageTest(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(discovery.parse_hello(discovery.build_hello("mpx-1", 5)), "mpx-1")

    def test_what_is_not_an_announcement_is_refused(self):
        good = json.loads(discovery.build_hello("mpx-1", 5))
        changes = [{"msg_type": "node.command"}, {"schema_version": "9"}, {"source": "MPX 1"}, {"source": 3},
                   {"timestamp_ms": -1}, {"timestamp_ms": True}, {"payload": []}, {"extra": 1}]
        datagrams = [json.dumps({**good, **change}).encode() for change in changes]
        datagrams += [b"", b"\xff", b"[]", b"{", b"[" * 1000, b" " * (discovery.MAX_DATAGRAM + 1)]
        for datagram in datagrams:
            with self.assertRaises(ValueError, msg=datagram[:40]):
                discovery.parse_hello(datagram)

    def test_a_bad_node_id_is_not_announced(self):
        with self.assertRaises(ValueError):
            discovery.build_hello("a/b", 1)


class LoopbackTest(unittest.TestCase):
    def setUp(self):
        self.listener = discovery.Listener(LinkMonitor())
        self.addCleanup(self.listener.close)

    def test_an_announced_node_is_up(self):
        discovery.announce("mpx-1", self.listener.address, 1)
        self.assertEqual(self.listener.receive(10.0, timeout_s=2.0), "mpx-1")
        self.assertEqual(self.listener.monitor.snapshot(10.0), {"mpx-1": UP})

    def test_garbage_is_counted_and_records_nothing(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sender.sendto(b"hello", self.listener.address)
            sender.sendto(b"x" * 4000, self.listener.address)
        self.assertIsNone(self.listener.receive(0.0, timeout_s=2.0))
        self.assertIsNone(self.listener.receive(0.0, timeout_s=2.0))
        self.assertEqual(self.listener.refused, 2)
        self.assertEqual(self.listener.monitor.snapshot(0.0), {})

    def test_nothing_waiting(self):
        self.assertIsNone(self.listener.receive(0.0))
        self.assertEqual(self.listener.refused, 0)

    def test_only_loopback(self):
        with self.assertRaises(ValueError):
            discovery.Listener(LinkMonitor(), host="0.0.0.0")
        for host in ("", "192.0.2.1", "localhost", "127.0.0.1 "):
            with self.subTest(host=host), self.assertRaises(ValueError):
                discovery.Listener(LinkMonitor(), host=host)
        with self.assertRaises(ValueError):
            discovery.announce("a", ("192.0.2.1", 9), 1)

    def test_command_line(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(discovery.main(["node-a", "node-b"]), 0)
            self.assertEqual(discovery.main(["No Such"]), 1)
        self.assertIn("node-a: up\nnode-b: up\n", output.getvalue())


if __name__ == "__main__":
    unittest.main()
