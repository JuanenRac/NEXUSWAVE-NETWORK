"""NEXUSWAVE-NETWORK - TLS with a certificate on both sides, between two processes.

Every certificate and key is created by the test in a temporary folder with the `openssl` program and deleted at the end.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import dataclasses
import json
import os
import queue
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_network.discovery import build_hello
from nexuswave_network.transport import (TransportClient, TransportConfig, TransportError, TransportServer,
                                         load_transport_config)

OPENSSL = shutil.which("openssl")
ENVIRONMENT = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
WAIT_S = 20.0
VALID = ("20200101000000Z", "20991231000000Z")
EXPIRED = ("20000101000000Z", "20010101000000Z")

OPENSSL_CONFIG = """
[ca]
default_ca = issuing
[issuing]
database = index.txt
serial = serial
new_certs_dir = .
default_md = sha256
policy = any
unique_subject = no
[any]
commonName = supplied
[req]
distinguished_name = names
[names]
[authority]
basicConstraints = critical,CA:TRUE
keyUsage = critical,keyCertSign,cRLSign
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid:always
"""


class Authority:
    """A certificate authority that lives in a temporary folder."""

    def __init__(self, folder: Path, name: str) -> None:
        self.folder = folder / name
        self.folder.mkdir()
        (self.folder / "openssl.cnf").write_text(OPENSSL_CONFIG, encoding="ascii")
        (self.folder / "index.txt").write_text("", encoding="ascii")
        self._openssl("req", "-x509", *self._new_key("ca"), "-out", "ca.pem", "-days", "3650", "-subj", f"/CN={name}",
                      "-config", "openssl.cnf", "-extensions", "authority")

    @property
    def root_file(self) -> str:
        return str(self.folder / "ca.pem")

    def _new_key(self, name: str) -> list[str]:
        return ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", f"{name}.key"]

    def _openssl(self, *arguments: str) -> None:
        subprocess.run([OPENSSL, *arguments], cwd=self.folder, check=True, capture_output=True, timeout=WAIT_S)

    def issue(self, label: str, node_id: str, validity: tuple[str, str] = VALID) -> tuple[str, str]:
        """A certificate for both ends of a connection; returns the two paths the configuration asks for."""
        (self.folder / f"{label}.ext").write_text(
            "basicConstraints = critical,CA:FALSE\nkeyUsage = critical,digitalSignature\n"
            "extendedKeyUsage = serverAuth,clientAuth\nsubjectKeyIdentifier = hash\n"
            f"authorityKeyIdentifier = keyid\nsubjectAltName = DNS:{node_id}\n", encoding="ascii")
        self._openssl("req", "-new", *self._new_key(label), "-out", f"{label}.csr", "-subj", f"/CN={node_id}",
                      "-config", "openssl.cnf")
        self._openssl("ca", "-batch", "-notext", "-rand_serial", "-config", "openssl.cnf", "-cert", "ca.pem",
                      "-keyfile", "ca.key", "-in", f"{label}.csr", "-out", f"{label}.pem", "-extfile", f"{label}.ext",
                      "-startdate", validity[0], "-enddate", validity[1])
        return str(self.folder / f"{label}.pem"), str(self.folder / f"{label}.key")


class Process:
    """`python -m nexuswave_network.transport serve` in its own process, with its output read line by line."""

    def __init__(self, config: Path) -> None:
        self.process = subprocess.Popen(
            [sys.executable, "-m", "nexuswave_network.transport", "serve", "--config", str(config)],
            env=ENVIRONMENT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self._lines: queue.Queue = queue.Queue()
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        for line in self.process.stdout:
            self._lines.put(line.strip())

    def line(self) -> str:
        return self._lines.get(timeout=WAIT_S)

    def stop(self) -> None:
        self.process.kill()
        self.process.wait(timeout=WAIT_S)
        self._reader.join(timeout=WAIT_S)
        self.process.stdout.close()


class OpensslIsPresent(unittest.TestCase):
    def test_the_ci_has_openssl(self):
        # Without this, the tests below would be skipped there without anybody noticing.
        if os.environ.get("CI"):
            self.assertIsNotNone(OPENSSL)


@unittest.skipUnless(OPENSSL, "the openssl program is not installed")
class TransportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temporary.name)
        ours = Authority(cls.folder, "installation")
        other = Authority(cls.folder, "stranger")
        cls.authority, cls.other_authority = ours.root_file, other.root_file
        cls.issued = {
            "server": ours.issue("server", "server-1"),
            "node": ours.issue("node", "node-a"),
            "second": ours.issue("second", "node-b"),
            "old-node": ours.issue("old-node", "node-a", EXPIRED),
            "old-server": ours.issue("old-server", "server-1", EXPIRED),
            "foreign-node": other.issue("foreign-node", "node-a"),
            "foreign-server": other.issue("foreign-server", "server-1"),
        }

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def config(self, label: str, **changes) -> Path:
        public, own = self.issued[label]
        values = {"enabled": True, "node_id": "server-1" if "server" in label else "node-a", "host": "127.0.0.1",
                  "port": 0, "server_name": "server-1", "ca_file": self.authority, "cert_file": public,
                  "key_file": own}
        values.update(changes)
        path = self.folder / f"{self.id().rsplit('.', 1)[-1]}-{label}.json"
        path.write_text(json.dumps(values), encoding="utf-8")
        return path

    def serve(self, label: str = "server", **changes) -> tuple[Process, int]:
        server = Process(self.config(label, **changes))
        self.addCleanup(server.stop)
        first = server.line()
        self.assertTrue(first.startswith("listening on 127.0.0.1 "), first)
        return server, int(first.rsplit(" ", 1)[1])

    def send(self, label: str, port: int, **changes) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "nexuswave_network.transport", "send", "--config",
             str(self.config(label, port=port, **changes))],
            env=ENVIRONMENT, capture_output=True, text=True, timeout=WAIT_S * 2)

    def assert_refused(self, result: subprocess.CompletedProcess) -> None:
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(result.stdout.startswith("refused: "), result.stdout + result.stderr)

    def test_two_processes_with_their_certificates(self):
        server, port = self.serve()
        result = self.send("node", port)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.startswith("confirmed in "), result.stdout)
        self.assertEqual(server.line(), "accepted: node-a")

    def test_an_expired_node_certificate_is_refused(self):
        server, port = self.serve()
        self.assert_refused(self.send("old-node", port))
        line = server.line()
        self.assertIn("certificate has expired", line)

    def test_a_node_certificate_of_another_authority_is_refused(self):
        server, port = self.serve()
        self.assert_refused(self.send("foreign-node", port))
        line = server.line()
        self.assertIn("CERTIFICATE_VERIFY_FAILED", line)

    def test_an_expired_server_certificate_is_refused_by_the_node(self):
        server, port = self.serve("old-server")
        result = self.send("node", port)
        self.assert_refused(result)
        self.assertIn("certificate has expired", result.stdout)
        self.assertTrue(server.line().startswith("refused: "))

    def test_a_server_of_another_authority_is_refused_by_the_node(self):
        server, port = self.serve("foreign-server", ca_file=self.other_authority)
        result = self.send("node", port)
        self.assert_refused(result)
        self.assertIn("CERTIFICATE_VERIFY_FAILED", result.stdout)
        self.assertTrue(server.line().startswith("refused: "))

    def test_a_server_with_another_name_is_refused_by_the_node(self):
        server, port = self.serve()
        result = self.send("node", port, server_name="server-2")
        self.assert_refused(result)
        self.assertIn("CERTIFICATE_VERIFY_FAILED", result.stdout)
        self.assertTrue(server.line().startswith("refused: "))

    def test_a_node_cannot_announce_another(self):
        server, port = self.serve()
        result = self.send("second", port, node_id="node-a")
        self.assert_refused(result)
        self.assertIn("does not allow to announce node-a", server.line())

    def test_a_node_outside_the_list_is_refused(self):
        server, port = self.serve(allowed_peers=["node-a"])
        self.assert_refused(self.send("second", port, node_id="node-b"))
        self.assertIn("not of an allowed node", server.line())
        self.assertEqual(self.send("node", port).returncode, 0)
        self.assertEqual(server.line(), "accepted: node-a")

    def test_a_caller_without_certificate_is_refused(self):
        server, port = self.serve()
        context = ssl.create_default_context(cafile=self.authority)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        answer = b""
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=WAIT_S) as connection:
                with context.wrap_socket(connection, server_hostname="server-1") as secure:
                    secure.sendall(build_hello("node-a", 1))
                    answer = secure.recv(100)
        except OSError:
            pass
        self.assertEqual(answer, b"")
        self.assertIn("certificate", server.line().lower())

    def test_unencrypted_bytes_are_refused(self):
        server, port = self.serve()
        with socket.create_connection(("127.0.0.1", port), timeout=WAIT_S) as connection:
            connection.sendall(build_hello("node-a", 1))
            self.assertTrue(server.line().startswith("refused: "))

    def test_a_message_that_is_too_long_is_refused(self):
        server, port = self.serve()
        config = load_transport_config(self.config("node", port=port))
        with TransportClient(config) as client:
            client._secure.sendall((1_000_000).to_bytes(4, "big"))
            self.assertIn("message length out of range", server.line())

    def test_several_announcements_on_one_connection_and_close(self):
        server = TransportServer(load_transport_config(self.config("server")))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            config = load_transport_config(self.config("node", port=server.address[1]))
            with TransportClient(config) as client:
                for _ in range(3):
                    self.assertGreaterEqual(client.heartbeat(), 0.0)
        finally:
            server.close()
            thread.join(timeout=WAIT_S)
        self.assertFalse(thread.is_alive())
        self.assertEqual(server.accepted, 3)
        self.assertEqual(server.monitor.state("node-a", time.monotonic()), "up")

    def test_a_public_address_is_not_listened_on(self):
        for host in ("8.8.8.8", "0.0.0.0", "localhost"):
            with self.subTest(host), self.assertRaises(ValueError):
                TransportServer(load_transport_config(self.config("server", host=host)))

    def test_files_that_cannot_be_used_are_refused(self):
        of_another = self.issued["second"][1]
        for changes in ({"key_file": of_another}, {"ca_file": str(self.folder / "absent.pem")}):
            with self.subTest(changes), self.assertRaises(TransportError):
                TransportClient(load_transport_config(self.config("node", **changes)))


class ConfigurationTest(unittest.TestCase):
    def test_the_transport_is_off_unless_enabled(self):
        self.assertFalse(TransportConfig().enabled)
        for build in (TransportServer, TransportClient):
            with self.subTest(build.__name__), self.assertRaisesRegex(TransportError, "off"):
                build(TransportConfig())

    def test_the_example_file_is_off(self):
        config = load_transport_config(ROOT / "docs" / "transport.config.example.json")
        self.assertFalse(config.enabled)

    def test_every_setting_is_documented_with_its_default(self):
        text = (ROOT / "docs" / "CONFIGURATION.md").read_text(encoding="utf-8")
        for field in dataclasses.fields(TransportConfig):
            with self.subTest(field.name):
                shown = json.dumps(list(field.default) if field.name == "allowed_peers" else field.default)
                self.assertIn(f"| `{field.name}` | {shown} |", text)

    def test_values_that_are_refused(self):
        complete = {"enabled": True, "node_id": "node-a", "ca_file": "a", "cert_file": "b", "key_file": "c"}
        TransportConfig(**complete)
        for changes in ({"enabled": "yes"}, {"node_id": "Node A"}, {"key_file": ""}, {"port": 70000}, {"port": "1"},
                        {"timeout_s": 0}, {"timeout_s": float("nan")}, {"max_connections": 0},
                        {"allowed_peers": "node-a"}, {"allowed_peers": [1]}):
            with self.subTest(changes), self.assertRaises(ValueError):
                TransportConfig(**dict(complete, **changes))

    def test_an_unknown_setting_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "transport.json"
            for text in ('{"enable": true}', "[]"):
                path.write_text(text, encoding="utf-8")
                with self.subTest(text), self.assertRaises(ValueError):
                    load_transport_config(path)

    def test_no_private_key_in_the_repository(self):
        marker = ("PRIVATE " + "KEY-----").encode("ascii")
        for path in ROOT.rglob("*"):
            if path.is_file() and ".git" not in path.parts and "__pycache__" not in path.parts:
                with self.subTest(path.name):
                    self.assertNotIn(marker, path.read_bytes())


if __name__ == "__main__":
    unittest.main()
