"""NEXUSWAVE-NETWORK - cut connections, wrong answers and the connection limit of the TLS transport.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import contextlib
import io
import json
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from nexuswave_network import transport
from nexuswave_network.discovery import MAX_DATAGRAM
from nexuswave_network.policy import parse_endpoint
from test_transport import OPENSSL, VALID, Authority


@unittest.skipIf(OPENSSL is None, "openssl is not installed")
class CutConnectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        authority = Authority(Path(temporary.name), "authority")
        server_cert, server_key = authority.issue("server", "nexuswave-server", VALID)
        node_cert, node_key = authority.issue("node", "node-a", VALID)
        common = {"enabled": True, "ca_file": authority.root_file, "host": "127.0.0.1"}
        cls.server_config = dict(common, node_id="nexuswave-server", port=0, timeout_s=2,
                                 cert_file=server_cert, key_file=server_key)
        cls.node_config = dict(common, node_id="node-a", server_name="nexuswave-server", timeout_s=5,
                               cert_file=node_cert, key_file=node_key)

    def server(self, **changes):
        lines = []
        server = transport.TransportServer(transport.TransportConfig(**{**self.server_config, **changes}), report=lines.append)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 10)
        self.addCleanup(server.close)
        return server, lines

    def node(self, server):
        return transport.TransportConfig(**self.node_config, port=server.address[1])

    def wait_for(self, condition):
        deadline = time.monotonic() + 15
        while not condition() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(condition())

    def send_raw(self, server, data):
        with transport.TransportClient(self.node(server)) as client:
            client._secure.sendall(data)

    def test_every_broken_frame_is_refused_and_the_server_goes_on(self):
        server, lines = self.server()
        cases = [b"\x00\x00", struct.pack("!I", 0), struct.pack("!I", MAX_DATAGRAM + 1), struct.pack("!I", 2**32 - 1),
                 struct.pack("!I", 50) + b"short", struct.pack("!I", 2) + b"{}", struct.pack("!I", 3) + b"\xff\xfe\x00"]
        for count, case in enumerate(cases, 1):
            self.send_raw(server, case)
            self.wait_for(lambda: server.refused >= count)
        with transport.TransportClient(self.node(server)) as client:
            self.assertGreaterEqual(client.heartbeat(), 0)
        self.assertEqual((server.accepted, server.refused), (1, len(cases)), lines)

    def test_a_silent_connection_is_dropped_after_the_timeout(self):
        server, lines = self.server(timeout_s=0.3)
        with transport.TransportClient(self.node(server)):
            self.wait_for(lambda: server.refused == 1)

    def test_no_more_connections_than_the_limit(self):
        server, lines = self.server(max_connections=1)
        with transport.TransportClient(self.node(server)) as first:
            first.heartbeat()
            with self.assertRaises(transport.TransportError), transport.TransportClient(self.node(server)) as second:
                second.heartbeat()
            self.wait_for(lambda: "refused: too many connections" in lines)

    def answering(self, answer):
        """A listener that reads one announcement, gives `answer(message)` and closes."""
        context = transport.server_context(transport.TransportConfig(**self.server_config))
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)

        def serve():
            connection, _ = listener.accept()
            with connection, context.wrap_socket(connection, server_side=True) as secure:
                message = json.loads(transport._read_frame(secure, 10))
                data = answer(message)
                if data is not None:
                    secure.sendall(data)

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 10)
        return transport.TransportConfig(**self.node_config, port=listener.getsockname()[1])

    def test_answers_that_are_not_a_confirmation(self):
        def frame(value):
            data = value if isinstance(value, bytes) else json.dumps(value).encode()
            return struct.pack("!I", len(data)) + data

        cases = {
            "nothing": (lambda m: None, "without confirming"),
            "half": (lambda m: struct.pack("!I", 40) + b"{", "connection refused"),
            "not json": (lambda m: frame(b"yes"), "connection refused"),
            "a list": (lambda m: frame([1]), "does not belong"),
            "another message": (lambda m: frame({"correlation_id": "x", "result": "ack"}), "does not belong"),
            "nack": (lambda m: frame({"correlation_id": m["msg_id"], "result": "nack"}), "refused the announcement"),
            "nested": (lambda m: frame(b"[" * MAX_DATAGRAM), "connection refused|does not belong"),
        }
        for name, (answer, expected) in cases.items():
            with self.subTest(name), transport.TransportClient(self.answering(answer)) as client:
                with self.assertRaisesRegex(transport.TransportError, expected):
                    client.heartbeat()

    def test_a_port_that_is_taken_is_not_shared_in_silence(self):
        with socket.create_server(("127.0.0.1", 0)) as taken:
            if sys.platform == "win32":
                self.skipTest("Windows lets a second socket take the port")
            with self.assertRaises(OSError):
                transport.TransportServer(transport.TransportConfig(**{**self.server_config,
                                                                       "port": taken.getsockname()[1]}))

    def test_the_command_line_says_why_it_refuses(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "node.json"
            with socket.create_server(("127.0.0.1", 0)) as free:
                port = free.getsockname()[1]
            for text in ("{", "[]", json.dumps({"enabled": False}), json.dumps({**self.node_config, "port": port}),
                         json.dumps({**self.node_config, "cert_file": "missing.pem", "port": port})):
                path.write_text(text, encoding="utf-8")
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = transport.main(["send", "--config", str(path)])
                self.assertEqual(code, 1, text)
                self.assertTrue(out.getvalue().startswith("refused: "), out.getvalue())


class MappedAddressTest(unittest.TestCase):
    def test_a_public_address_written_as_ipv6_needs_encryption(self):
        for url in ("http://[::ffff:8.8.8.8]/", "mqtt://[::ffff:0.0.0.0]", "ws://[::ffff:224.0.0.1]"):
            with self.assertRaises(ValueError, msg=url):
                parse_endpoint(url)
        self.assertEqual(parse_endpoint("https://[::ffff:8.8.8.8]/").scheme, "https")
        self.assertEqual(parse_endpoint("http://[::ffff:192.168.1.4]:80").port, 80)


if __name__ == "__main__":
    unittest.main()
